"""Construct canonical Division and Jurisdiction models from verified pipeline data.

This stage is deliberately offline. It consumes already-normalized,
already-resolved, canonically-verified records and performs no acquisition,
lookup, or network validation.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from civic_schemas.jurisdiction import ClassificationEnum
from civic_schemas.shared.administrative_level import AdministrativeLevel
from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.relationship import (
    RelationshipType,
    TargetModel,
    relationship_id,
)
from src.admin_levels import governing_level
from src.administrative_ordering import in_display_order, posts_in_display_order
from src.jurisdiction_names import StateGovernmentNames, jurisdiction_name
from src.jurisdiction_websites import jurisdiction_website
from src.models.division import (
    Boundary,
    Division,
    DivisionMetadata,
    Geometry,
    Population,
)
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization
from src.models.post import Post
from src.models.shared.identifiers import Identifier
from src.models.shared.relationship import Relationship
from src.models.shared.source import Source, Sourcing
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_rule_engine import derive_jurisdiction_candidate
from src.ocdid_validation import (
    OCDIDValidationResult,
    OCDIDValidationStatus,
)
from src.organizations import resolve_organizations, resolve_posts
from src.resolve_government import CensusDivisionRecord
from src.sources.census_2020_population import (
    CENSUS_DAY,
    POPULATION_FIELD,
    DecennialPopulationTable,
)
from src.sources.census_tiger import series_asof
from src.sources.division_names import (
    DivisionNames,
    ListedDivisionName,
    load_division_names,
)
from src.sources.division_relationships import DivisionRelationships
from src.sources.jurisdiction_websites import (
    JurisdictionWebsites,
    load_jurisdiction_websites,
)
from src.sources.nces_lea_directory import LeaDirectory, LeaDirectoryEntry
from src.sources.place_legislative_districts import (
    LEGISLATIVE_DISTRICT_ID_TYPES,
    Chamber,
    PlaceDistricts,
    PlaceLegislativeDistricts,
)
from src.sources.usagov_state_governments import StateWebsites
from src.sources.website_checks import WebsiteChecks
from src.utils.feature_flags import compute_feature_flags, merge_feature_flags
from src.utils.record_timestamps import carry_timestamps


class GovernedCounty(BaseModel):
    """A county a city governs, with its verified OCD identity.

    ``sources`` are further sources for the link, such as the publication a
    listed consolidation cites.
    """

    model_config = ConfigDict(frozen=True)

    division: CensusDivisionRecord
    validation: OCDIDValidationResult
    sources: list[Source] = []


class CanonicalModels(BaseModel):
    """Canonical records produced for one verified government/division pair.

    ``organizations`` are the government's bodies, in display order, each
    naming ``jurisdiction`` as its ``jurisdiction_id``. ``posts`` are the
    seats of those bodies, in display order, each naming one of them as its
    ``organization_id``. ``counties`` are the counties the government also
    governs, if any.
    """

    model_config = ConfigDict(frozen=True)

    division: Division
    jurisdiction: Jurisdiction
    organizations: list[Organization] = []
    posts: list[Post] = []
    counties: list[Division] = []


_JURISDICTION_CLASSIFICATION = {
    GovernmentType.STATE: ClassificationEnum.GOVERNMENT,
    GovernmentType.COUNTY: ClassificationEnum.GOVERNMENT,
    GovernmentType.MUNICIPAL: ClassificationEnum.GOVERNMENT,
    GovernmentType.TOWNSHIP_MCD: ClassificationEnum.GOVERNMENT,
    GovernmentType.SCHOOL_DISTRICT: ClassificationEnum.SCHOOL_SYSTEM,
}


def _require_verified_ocdid(validation: OCDIDValidationResult) -> str:
    if validation.status is not OCDIDValidationStatus.VERIFIED:
        raise ValueError("canonical model construction requires a VERIFIED OCDID")
    if validation.canonical_ocdid is None:
        raise ValueError("verified OCDID result requires canonical_ocdid")

    parsed = OCDIdParsed.parse_ocdid(validation.canonical_ocdid)
    if parsed.type != "ocd-division":
        raise ValueError("canonical Division construction requires an ocd-division ID")

    return validation.canonical_ocdid


def _cite(source: Source, paths: list[str]) -> Sourcing:
    """Cite one source for each of ``paths``."""
    sourcing = Sourcing()
    for path in paths:
        sourcing.add(path, source)
    return sourcing


def _source_observation_time(source: Source, *, label: str):
    """Return a stable timestamp carried by the source snapshot."""
    observed_at = source.retrieval_date or source.publication_date
    if observed_at is None:
        raise ValueError(
            f"{label} requires retrieval_date or publication_date for deterministic output"
        )
    return observed_at


COUNTY_ID_TYPES = ("countyfp", "county_names")
NCES_STATE_ID_TYPE = "st_leaid"
# Abbreviations in NCES district names ("AUSTIN ISD"), spelled out to compare
# them with TIGER/Line names and in a display name taken from NCES.
SCHOOL_DISTRICT_ABBREVIATIONS: dict[str, tuple[str, ...]] = {
    "isd": ("independent", "school", "district"),
    "cisd": ("consolidated", "independent", "school", "district"),
    "usd": ("unified", "school", "district"),
    "sd": ("school", "district"),
    "dist": ("district",),
}
# Abbreviations an NCES name keeps in capitals when it is put in title case.
UPPERCASE_ABBREVIATIONS = frozenset({"JUSD", "CUSD", "UFSD", "CSD", "ESD", "HSD", "RSD", "PK"})
_STATE_CODE = re.compile(r"\s*\(\d+\)\s*$")
_WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")
SCHOOL_DISTRICT_GEOGRAPHY = "school_district"
# Incorporated places and census designated places (both ``place``),
# consolidated cities, and county subdivisions.
PLACE_TYPE_GEOGRAPHIES = frozenset({"place", "consolidated_city", "county_subdivision"})
# Divisions named by their TIGER/Line ``NAME`` ("Sausalito", "Austin
# Independent School District"). Others take the Open Civic Data name, which
# for a place is the legal name ("Sausalito city") and for a school district
# the lowercase NCES form ("austin isd").
TIGER_NAME_GEOGRAPHIES = PLACE_TYPE_GEOGRAPHIES | {SCHOOL_DISTRICT_GEOGRAPHY}
# Divisions whose TIGER/Line ``NAMELSAD`` (the name with its legal/statistical
# area description, "Sausalito city", "Travis County") is recorded as a
# ``census`` / ``namelsad`` identifier: every geography whose TIGER/Line layer
# has the column. School district layers have none.
NAMELSAD_IDENTIFIER_GEOGRAPHIES = PLACE_TYPE_GEOGRAPHIES | {
    "county",
    "state_legislative_district",
    "congressional_district",
}
# The geography the Census place relationship files link to state
# legislative districts.
PLACE_GEOGRAPHY = "place"
LEGISLATIVE_DISTRICT_ID_TYPE_VALUES = tuple(LEGISLATIVE_DISTRICT_ID_TYPES.values())


def _place_districts(
    division: CensusDivisionRecord,
    place_legislative_districts: PlaceLegislativeDistricts | None,
) -> list[tuple[Chamber, PlaceDistricts]]:
    """The state legislative districts the relationship files list for a place."""
    if place_legislative_districts is None or division.geography_type != PLACE_GEOGRAPHY:
        return []
    found = []
    for chamber in Chamber:
        entry = place_legislative_districts.for_place(division.geoid, chamber)
        if entry is not None:
            found.append((chamber, entry))
    return found


def _nces_leaid(division: CensusDivisionRecord) -> str | None:
    """The NCES ``LEAID`` of a school district: its state FIPS code and TIGER LEA code."""
    return f"{division.state_fips}{division.lea}" if division.lea else None


def _lea_directory_entry(
    division: CensusDivisionRecord, lea_directory: LeaDirectory | None
) -> LeaDirectoryEntry | None:
    """The directory entry for a school district's ``LEAID``, when the directory is cited."""
    leaid = _nces_leaid(division)
    if leaid is None or lea_directory is None or lea_directory.source is None:
        return None
    return lea_directory.entry_for(leaid)


def _without_state_code(name: str) -> str:
    """``name`` without the state's district number NCES appends ("(4244)")."""
    return _STATE_CODE.sub("", name).strip()


def _name_words(name: str) -> list[str]:
    """``name``'s words in lowercase, school district abbreviations spelled out."""
    words: list[str] = []
    for word in _without_state_code(name).casefold().replace(".", "").split():
        words.extend(SCHOOL_DISTRICT_ABBREVIATIONS.get(word, (word,)))
    return words


def _nces_display_name(name: str) -> str:
    """An NCES name for display: school district abbreviations spelled out, and
    an all-capitals name in title case with its other abbreviations kept in
    capitals."""
    all_capitals = name == name.upper()
    words: list[str] = []
    for word in name.split():
        expansion = SCHOOL_DISTRICT_ABBREVIATIONS.get(word.casefold().replace(".", ""))
        if expansion is not None:
            words.extend(part.capitalize() for part in expansion)
        elif not all_capitals or word in UPPERCASE_ABBREVIATIONS:
            words.append(word)
        else:
            words.append(_WORD.sub(lambda match: match.group(0).capitalize(), word.lower()))
    return " ".join(words)


def _nces_school_district_name(
    division: CensusDivisionRecord, directory_entry: LeaDirectoryEntry | None
) -> str | None:
    """A school district's NCES name, when it differs from its TIGER/Line name.

    The names agree when the NCES name, its abbreviations spelled out and
    case and state code ignored, is the TIGER name or its first words
    ("Albertville City" for "Albertville City School District"). A
    differing name is returned without its state code, its school district
    abbreviations spelled out, and in title case when NCES writes it in
    capitals.
    """
    if directory_entry is None or not directory_entry.name or not division.name:
        return None
    nces_words = _name_words(directory_entry.name)
    tiger_words = _name_words(division.name)
    if tiger_words[: len(nces_words)] == nces_words:
        return None
    return _nces_display_name(_without_state_code(directory_entry.name))


def _division_identifiers(
    division: CensusDivisionRecord,
    place_districts: Sequence[tuple[Chamber, PlaceDistricts]] = (),
    st_leaid: str | None = None,
) -> list[Identifier]:
    counties = division.counties
    namelsad = (
        division.namelsad
        if division.geography_type in NAMELSAD_IDENTIFIER_GEOGRAPHIES
        else None
    )
    values: list[tuple[str, str, str | None]] = [
        ("census", "geoid", division.geoid),
        ("census", "geoidfq", division.geoidfq),
        ("census", "statefp", division.state_fips),
        *(("census", "countyfp", code) for code in (counties.countyfp if counties else [])),
        *(("census", "county_names", name) for name in (counties.names if counties else [])),
        ("census", "placefp", division.place_fips),
        ("census", "cousubfp", division.cousub_fips),
        ("census", "concityfp", division.concity_fips),
        ("nces", "lea", _nces_leaid(division)),
        ("nces", "st_leaid", st_leaid),
        ("usgs", "gnis", division.gnis),
        ("census", "lsad", division.lsad),
        ("census", "classfp", division.classfp),
        ("census", "mtfcc", division.mtfcc),
        ("census", "funcstat", division.funcstat),
        ("census", "namelsad", namelsad),
        *(
            ("census", LEGISLATIVE_DISTRICT_ID_TYPES[chamber], code)
            for chamber, entry in place_districts
            for code in entry.codes
        ),
    ]

    return [
        Identifier(
            authority=authority,
            id_type=id_type,
            value=value,
        )
        for authority, id_type, value in values
        if value is not None
    ]


def _other_division_names(
    division: CensusDivisionRecord,
    *,
    display_name: str,
    listed: Sequence[ListedDivisionName],
) -> list[tuple[str, Source]]:
    """Each other name with its citation: the TIGER names, then the listed ones."""
    names: list[tuple[str, Source]] = []
    seen = {display_name}
    candidates = [
        *((value, division.geometry_source) for value in (division.name, division.namelsad)),
        *((entry.name, entry.source) for entry in listed),
    ]
    for value, source in candidates:
        if value and value not in seen:
            seen.add(value)
            names.append((value, source))
    return names


def _division_population(
    division: CensusDivisionRecord,
    government: GovernmentRecord | None,
    decennial_population: DecennialPopulationTable | None,
) -> tuple[Population, Source] | None:
    """The Division's population and its citation, or None when no source has one.

    A government-units record is authoritative for the area it governs: its
    figure is used, and if it reports none the population stays empty. A
    Census place with no government-units record falls back to the 2020
    decennial count.
    """
    if government is not None:
        if government.population is None:
            return None
        asof = (
            str(government.population_year)
            if government.population_year is not None
            else None
        )
        return (
            Population(value=government.population, asof=asof),
            government.source,
        )

    if decennial_population is None or division.geography_type != "place":
        return None
    count = decennial_population.pop100(division.geoid)
    if count is None:
        return None
    return (
        Population(value=count, asof=CENSUS_DAY),
        decennial_population.source,
    )


def build_division(
    *,
    division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
    government: GovernmentRecord | None = None,
    decennial_population: DecennialPopulationTable | None = None,
    place_legislative_districts: PlaceLegislativeDistricts | None = None,
    division_names: DivisionNames | None = None,
    lea_directory: LeaDirectory | None = None,
) -> Division:
    """Build a canonical Division from resolved geography and verified OCD identity.

    ``government`` is the government-units record for the government that
    governs this Division, if any; ``decennial_population`` is the 2020
    census fallback for places without one.

    A place-type Division (incorporated place, census designated place,
    consolidated city, county subdivision) and a school district are named
    by their TIGER/Line ``NAME``; other Divisions by their Open Civic Data
    name. A Division built from a TIGER/Line layer that has ``NAMELSAD``
    (``NAMELSAD_IDENTIFIER_GEOGRAPHIES``) records it as a ``census`` /
    ``namelsad`` identifier. ``other_names`` lists the TIGER/Line ``NAME``
    and ``NAMELSAD`` that differ from ``display_name``, cited to TIGER, then
    each name listed for the Division in ``division_names`` (defaulting to
    ``config/division_names.yaml``), cited to its entry's source. A name is
    listed once.

    A place lists, after its other identifiers, each state legislative
    district ``place_legislative_districts`` gives it: ``census`` /
    ``sldust`` for the upper chamber, then ``census`` / ``sldlst`` for the
    lower, one per district sorted by code, each cited to the relationship
    files that list it.

    A school district whose NCES directory name differs from its TIGER/Line
    name is named by the directory, cited to it, and its TIGER name moves to
    ``other_names``. The names agree when the directory name, its
    abbreviations (``ISD``, ``USD``, ``SD``) spelled out and case and state
    code ignored, is the TIGER name or its first words. A differing name is
    written in title case when the directory gives it in capitals, without
    the state's district number ("Sausalito Marin City" for 0636000, whose
    TIGER name is "Sausalito Elementary School District").

    A school district lists its seven-digit NCES ``LEAID`` (``nces`` /
    ``lea``: its state FIPS code and TIGER/Line LEA code), cited to TIGER.
    When ``lea_directory`` lists that ``LEAID``, the directory is also cited
    for it, and the state's own id for the district follows as ``nces`` /
    ``st_leaid``, as the directory publishes it, cited to the directory.
    """
    canonical_ocdid = _require_verified_ocdid(validation)
    parsed = OCDIdParsed.parse_ocdid(canonical_ocdid)
    place_districts = _place_districts(division, place_legislative_districts)
    directory_entry = _lea_directory_entry(division, lea_directory)
    identifiers = _division_identifiers(
        division,
        place_districts,
        st_leaid=directory_entry.st_leaid if directory_entry is not None else None,
    )
    display_name = (
        division.name
        if division.geography_type in TIGER_NAME_GEOGRAPHIES
        else validation.canonical_name or division.name
    )
    listed_names = (
        division_names if division_names is not None else load_division_names()
    ).for_division(canonical_ocdid)
    nces_name = (
        _nces_school_district_name(division, directory_entry)
        if division.geography_type == SCHOOL_DISTRICT_GEOGRAPHY
        else None
    )
    if nces_name is not None:
        display_name = nces_name

    release = division.geometry_source.release
    geometry = Geometry(
        valid_from=series_asof(release) if release else None,
        boundary=Boundary(),
        land_area_m2=division.land_area_m2,
        water_area_m2=division.water_area_m2,
        url=division.geometry_url,
    )

    sourcing = Sourcing()
    if nces_name is not None and lea_directory is not None:
        sourcing.add("display_name", lea_directory.source)
    else:
        sourcing.add("display_name", division.geometry_source)
    for path in (
        *dict.fromkeys(
            f"identifiers.{identifier.authority}.{identifier.id_type}"
            for identifier in identifiers
            if identifier.id_type not in COUNTY_ID_TYPES
            and identifier.id_type not in LEGISLATIVE_DISTRICT_ID_TYPE_VALUES
            and identifier.id_type != NCES_STATE_ID_TYPE
        ),
        "geometries",
    ):
        sourcing.add(path, division.geometry_source)
    if directory_entry is not None and lea_directory is not None:
        sourcing.add("identifiers.nces.lea", lea_directory.source)
        if directory_entry.st_leaid is not None:
            sourcing.add(f"identifiers.nces.{NCES_STATE_ID_TYPE}", lea_directory.source)
    for chamber, entry in place_districts:
        for source in entry.sources:
            sourcing.add(
                f"identifiers.census.{LEGISLATIVE_DISTRICT_ID_TYPES[chamber]}", source
            )
    if division.counties is not None:
        sourcing.add("identifiers.census.countyfp", division.counties.countyfp_source)
        if division.counties.names and division.counties.names_source is not None:
            sourcing.add(
                "identifiers.census.county_names", division.counties.names_source
            )
    if validation.aliases and validation.aliases_sources:
        identifiers += [
            Identifier(authority="ocd", id_type="alias", value=alias)
            for alias in validation.aliases
        ]
        for source in validation.aliases_sources:
            sourcing.add("identifiers.ocd.alias", source)
    other_names = _other_division_names(
        division, display_name=display_name, listed=listed_names
    )
    for _, source in other_names:
        sourcing.add("other_names", source)
    metadata = None
    population = _division_population(division, government, decennial_population)
    if population is not None:
        value, population_source = population
        metadata = DivisionMetadata(population=value)
        sourcing.add(POPULATION_FIELD, population_source)

    return Division(
        ocdid=canonical_ocdid,
        country=parsed.country,
        display_name=display_name,
        other_names=[name for name, _ in other_names],
        geometries=[geometry],
        sourcing=sourcing,
        identifiers=identifiers,
        metadata=metadata,
        jurisdiction_id=None,
        accurate_asof=_source_observation_time(
            division.geometry_source,
            label="division geometry source",
        ),
        created_at=_source_observation_time(
            division.geometry_source,
            label="division geometry source",
        ),
        updated_at=_source_observation_time(
            division.geometry_source,
            label="division geometry source",
        ),
    )


def _jurisdiction_classification(
    government: GovernmentRecord,
) -> ClassificationEnum:
    try:
        return _JURISDICTION_CLASSIFICATION[government.government_type]
    except KeyError as error:
        raise ValueError(
            "no Phase 9 Jurisdiction classification for government type "
            f"{government.government_type.value!r}"
        ) from error


def build_jurisdiction(
    *,
    government: GovernmentRecord,
    division: Division,
    record: CensusDivisionRecord,
    governed_counties: Sequence[CensusDivisionRecord] = (),
    prior: Jurisdiction | None = None,
    state_names: StateGovernmentNames | None = None,
    website_checks: WebsiteChecks | None = None,
    lea_directory: LeaDirectory | None = None,
    jurisdiction_websites: JurisdictionWebsites | None = None,
    state_websites: StateWebsites | None = None,
) -> Jurisdiction:
    """Build a canonical Jurisdiction governing one verified canonical Division.

    ``record`` is the TIGER record ``division`` was built from. The
    Jurisdiction's ``name`` and ``other_names`` come from
    ``src.jurisdiction_names.jurisdiction_name``, with ``state_names`` for a
    state government and the District of Columbia government, and for a
    school district the NCES name in ``lea_directory`` when it differs from
    the TIGER name; ``name`` and each of ``other_names`` are cited to the
    sources they were taken from.
    Its ``url`` comes from ``src.jurisdiction_websites.jurisdiction_website``:
    the website listed for it in ``jurisdiction_websites`` (defaulting to
    ``config/jurisdiction_websites.yaml``); for a state or district
    government, the USA.gov directory's in ``state_websites``; otherwise a
    listed website whose check in ``website_checks`` loads, the NCES
    ``lea_directory`` listing a school district's. Without one, ``url`` is
    empty and uncited. The member roster and meeting pages of its bodies
    are written on their Organizations, not here.

    A city that also governs ``governed_counties`` lists ``administrativeArea2``
    after its own level, cited to the counties' TIGER records as well as the
    government listing. A municipal government always lists ``locality``,
    after the level of its own Division when that is higher: a city held on
    its county lists ``administrativeArea2``, then ``locality``, and the
    District of Columbia lists ``administrativeArea1``,
    ``administrativeArea2``, then ``locality``.

    ``prior`` is the record already on disk for the same OCD ID, if any; its
    ``feature_flags`` carry forward so a regeneration never drops a flag, its
    ``created_at`` carries forward unchanged, and its ``updated_at`` is kept
    when the content has not changed.
    """
    observed_at = _source_observation_time(
        government.source,
        label="government source",
    )
    classification = _jurisdiction_classification(government)
    jurisdiction_candidate = derive_jurisdiction_candidate(
        division.ocdid,
        classification=classification.value,
    )
    jurisdiction_ocdid = jurisdiction_candidate.value

    levels = [governing_level(jurisdiction_ocdid)]
    nces_name = None
    if (
        record.geography_type == SCHOOL_DISTRICT_GEOGRAPHY
        and lea_directory is not None
        and lea_directory.source is not None
    ):
        name = _nces_school_district_name(record, _lea_directory_entry(record, lea_directory))
        if name is not None:
            nces_name = (name, lea_directory.source)
    named = jurisdiction_name(
        government, record, state_names=state_names, nces_name=nces_name
    )
    website = jurisdiction_website(
        government,
        record,
        jurisdiction_ocdid=jurisdiction_ocdid,
        website_checks=website_checks,
        lea_directory=lea_directory,
        listed_websites=(
            jurisdiction_websites
            if jurisdiction_websites is not None
            else load_jurisdiction_websites()
        ),
        state_websites=state_websites,
    )
    sourcing = _cite(
        government.source,
        [
            "administrative_levels",
            "classification",
            "identifiers.census.gus_pid",
            *(
                ["identifiers.census.gus_unit_type"]
                if government.unit_type_code is not None
                else []
            ),
        ],
    )
    for source in named.sources:
        sourcing.add("name", source)
    for source in named.other_name_sources:
        sourcing.add("other_names", source)
    for source in website.sources:
        sourcing.add("url", source)
    if governed_counties:
        if AdministrativeLevel.ADMINISTRATIVE_AREA_2 not in levels:
            levels.append(AdministrativeLevel.ADMINISTRATIVE_AREA_2)
        for county in governed_counties:
            sourcing.add("administrative_levels", county.geometry_source)
    if (
        government.government_type is GovernmentType.MUNICIPAL
        and AdministrativeLevel.LOCALITY not in levels
    ):
        levels.append(AdministrativeLevel.LOCALITY)

    jurisdiction = Jurisdiction(
        ocdid=jurisdiction_ocdid,
        administrative_levels=levels,
        name=named.name,
        other_names=named.other_names,
        url=website.url,
        classification=classification,
        identifiers=[
            Identifier(
                authority="census",
                id_type="gus_pid",
                value=government.census_government_id,
            ),
            *(
                [
                    Identifier(
                        authority="census",
                        id_type="gus_unit_type",
                        value=government.unit_type_code,
                    )
                ]
                if government.unit_type_code is not None
                else []
            ),
        ],
        sourcing=sourcing,
        accurate_asof=observed_at,
        created_at=observed_at,
        updated_at=observed_at,
    )
    jurisdiction.feature_flags = merge_feature_flags(
        prior.feature_flags if prior is not None else None,
        compute_feature_flags(jurisdiction),
    )
    return carry_timestamps(jurisdiction, prior)


def jurisdiction_organizations(
    jurisdiction: Jurisdiction,
    organizations: Sequence[Organization] | None = None,
) -> list[Organization]:
    """The bodies of ``jurisdiction``, in display order.

    ``organizations`` are the government's bodies, such as a state's
    legislature; when omitted they come from ``resolve_organizations``, which
    writes the bodies listed for the Jurisdiction in
    ``config/governing_bodies.yaml``. Raises ``ValueError`` for a body that
    names another Jurisdiction.
    """
    bodies = (
        resolve_organizations(jurisdiction.ocdid)
        if organizations is None
        else in_display_order(organizations)
    )
    for body in bodies:
        if body.jurisdiction_id != jurisdiction.ocdid:
            raise ValueError(
                f"Organization {body.name!r} belongs to {body.jurisdiction_id}, "
                f"not {jurisdiction.ocdid}"
            )
    return bodies


def organization_posts(
    organizations: Sequence[Organization], posts: Sequence[Post]
) -> list[Post]:
    """The seats of ``organizations``, in display order.

    Raises ``ValueError`` for a Post that names none of them.
    """
    bodies = {body.ocdid for body in organizations}
    for post in posts:
        if post.organization_id not in bodies:
            raise ValueError(
                f"Post {post.label!r} belongs to organization {post.organization_id}, "
                "which this government does not have"
            )
    return posts_in_display_order(organizations, posts)


def governed_by(
    division: Division,
    jurisdiction_id: str,
    sources: list[Source],
) -> Division:
    """``division`` pointing at the Jurisdiction ``jurisdiction_id``, cited to ``sources``."""
    sourcing = division.sourcing.model_copy(deep=True)
    for source in sources:
        sourcing.add("jurisdiction_id", source)
    return division.model_copy(
        update={"jurisdiction_id": jurisdiction_id, "sourcing": sourcing}
    )


def related(
    division: Division,
    relationship_type: RelationshipType,
    target: Division,
    *sources: Source,
) -> Division:
    """``division`` recording ``relationship_type`` toward ``target``, cited to ``sources``."""
    relationship = Relationship(
        id=relationship_id(division.id, relationship_type, target.id),
        relationship_type=relationship_type,
        target_model=TargetModel.DIVISION,
        target_id=target.ocdid,
    )
    sourcing = division.sourcing.model_copy(deep=True)
    for source in sources:
        sourcing.add(f"relationships.{relationship.id}", source)
    return division.model_copy(
        update={
            "relationships": [*division.relationships, relationship],
            "sourcing": sourcing,
        }
    )


def _relate_written_divisions(
    written: list[tuple[CensusDivisionRecord, Division]],
    resolved_division: CensusDivisionRecord,
    listed: DivisionRelationships,
) -> list[Division]:
    """The Divisions of one build, each recording how its area compares with the others'.

    ``written`` pairs each Division with the Census record it was built from;
    the first is the government's own. A listed relationship is recorded on
    its holder when both of its geographies are written here. Otherwise the
    government's Division lies ``within`` the one county its record lies in,
    when that county is written here, cited to the source of its county list.
    """
    by_geoidfq = {
        record.geoidfq: index
        for index, (record, _) in enumerate(written)
        if record.geoidfq is not None
    }
    divisions = [division for _, division in written]
    for entry in listed.relationships:
        holder = by_geoidfq.get(entry.holder)
        target = by_geoidfq.get(entry.target)
        if holder is None or target is None:
            continue
        divisions[holder] = related(
            divisions[holder], entry.relationship_type, divisions[target], entry.source
        )

    own_record = written[0][0]
    link = resolved_division.counties
    if link is None or len(link.countyfp) != 1:
        return divisions
    county_geoid = f"{resolved_division.state_fips}{link.countyfp[0]}"
    county = next(
        (
            index
            for index, (record, _) in enumerate(written)
            if index > 0 and record.geography_type == "county" and record.geoid == county_geoid
        ),
        None,
    )
    if county is None:
        return divisions
    county_geoidfq = written[county][0].geoidfq
    if (
        own_record.geoidfq is not None
        and county_geoidfq is not None
        and listed.between(own_record.geoidfq, county_geoidfq) is not None
    ):
        return divisions
    divisions[0] = related(
        divisions[0], RelationshipType.WITHIN, divisions[county], link.countyfp_source
    )
    return divisions


def build_canonical_models(
    *,
    government: GovernmentRecord,
    resolved_division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
    governed_counties: Sequence[GovernedCounty] = (),
    prior_division: Division | None = None,
    prior_jurisdiction: Jurisdiction | None = None,
    prior_counties: Sequence[Division] = (),
    division_relationships: DivisionRelationships | None = None,
    organizations: Sequence[Organization] | None = None,
    posts: Sequence[Post] = (),
    state_names: StateGovernmentNames | None = None,
    website_checks: WebsiteChecks | None = None,
    lea_directory: LeaDirectory | None = None,
    place_legislative_districts: PlaceLegislativeDistricts | None = None,
    jurisdiction_websites: JurisdictionWebsites | None = None,
    state_websites: StateWebsites | None = None,
    division_names: DivisionNames | None = None,
) -> CanonicalModels:
    """Build the canonical models for one verified pipeline record.

    ``organizations`` are the government's bodies (see
    ``jurisdiction_organizations``) and ``posts`` their seats (see
    ``organization_posts``). When ``organizations`` is omitted, the bodies
    and their seats come from ``config/governing_bodies.yaml``, and
    ``posts`` adds to those seats. ``state_names`` the state government names,
    defaulting to the repository's file; and ``jurisdiction_websites``,
    ``state_websites``, ``website_checks`` and ``lea_directory`` the inputs
    to the Jurisdiction's ``url``. See ``build_jurisdiction``.

    ``place_legislative_districts`` are the state legislative districts each
    Census place lies in; the government's Division lists its own when it is
    a place. ``division_names`` are researched other names of Divisions,
    defaulting to the repository's file. See ``build_division``.

    ``governed_counties`` are the counties the government also governs. Each
    county's Division points at the government's Jurisdiction, and the link
    is cited to the government listing and the county's TIGER record, whose
    class code marks it as governed by a city. A county the listing does not
    name for the government is also cited to the place-by-county link that
    puts the city in it.

    ``division_relationships`` lists how two Census geographies' areas
    compare, each cited to a government source: a Division written here
    records each entry it holds whose other geography is also written here,
    as Philadelphia city ``equals`` Philadelphia County and each of New York
    City's counties lies ``within`` the city. Otherwise a city whose record
    lies in exactly one county, and governs that county, lies ``within`` the
    county's Division.

    A governed county whose OCD ID validates to the government's own
    canonical OCD ID is the same division under another Open Civic Data id,
    as ``place:san_francisco`` is ``county:san_francisco``. One Division is
    written for both, from the Census record whose GEOID Open Civic Data
    gives the canonical id, and its link is also cited to the county's.

    ``prior_division``, ``prior_jurisdiction`` and ``prior_counties`` are the
    records already on disk for the same OCD IDs, if any. Each new record
    keeps its prior's ``created_at``, and its ``updated_at`` when the content
    has not changed.
    """
    same = [
        governed
        for governed in governed_counties
        if governed.validation.canonical_ocdid == validation.canonical_ocdid
    ]
    separate = [
        governed
        for governed in governed_counties
        if governed.validation.canonical_ocdid != validation.canonical_ocdid
    ]
    records = [resolved_division, *(governed.division for governed in same)]
    own_record = next(
        (record for record in records if record.geoid == validation.canonical_geoid),
        resolved_division,
    )
    division = build_division(
        division=own_record,
        validation=validation,
        government=government,
        place_legislative_districts=place_legislative_districts,
        division_names=division_names,
        lea_directory=lea_directory,
    )
    jurisdiction = build_jurisdiction(
        government=government,
        division=division,
        record=own_record,
        governed_counties=[county.division for county in governed_counties],
        prior=prior_jurisdiction,
        state_names=state_names,
        website_checks=website_checks,
        lea_directory=lea_directory,
        jurisdiction_websites=jurisdiction_websites,
        state_websites=state_websites,
    )
    division = governed_by(
        division,
        jurisdiction.ocdid,
        [
            government.source,
            *(
                source
                for governed in same
                for source in (governed.division.geometry_source, *governed.sources)
            ),
        ],
    )

    counties = []
    for governed in separate:
        sources = [
            government.source,
            governed.division.geometry_source,
            *governed.sources,
        ]
        place_link = resolved_division.counties
        county_code = governed.division.geoid[len(governed.division.state_fips):]
        if county_code != government.county_fips and place_link is not None:
            sources.append(place_link.countyfp_source)
        counties.append(
            governed_by(
                build_division(
                    division=governed.division,
                    validation=governed.validation,
                    division_names=division_names,
                ),
                jurisdiction.ocdid,
                sources,
            )
        )

    division, *counties = _relate_written_divisions(
        [
            (own_record, division),
            *((governed.division, county) for governed, county in zip(separate, counties)),
        ],
        resolved_division,
        division_relationships or DivisionRelationships(),
    )
    division = carry_timestamps(division, prior_division)
    priors = {prior.ocdid: prior for prior in prior_counties}
    counties = [carry_timestamps(county, priors.get(county.ocdid)) for county in counties]

    bodies = jurisdiction_organizations(jurisdiction, organizations)
    if organizations is None:
        posts = [*resolve_posts(bodies), *posts]
    return CanonicalModels(
        division=division,
        jurisdiction=jurisdiction,
        organizations=bodies,
        posts=organization_posts(bodies, posts),
        counties=counties,
    )


def validate_canonical_models(models: CanonicalModels) -> CanonicalModels:
    """Revalidate canonical models entirely from in-memory serialized data."""
    return CanonicalModels.model_validate(models.model_dump())
