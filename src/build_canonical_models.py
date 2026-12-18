"""Construct canonical Division and Jurisdiction models from verified pipeline data.

This stage is deliberately offline. It consumes already-normalized,
already-resolved, canonically-verified records and performs no acquisition,
lookup, or network validation.
"""

from __future__ import annotations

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
from src.models.division import (
    Boundary,
    Division,
    Geometry,
)
from src.models.jurisdiction import Jurisdiction
from src.models.shared.identifiers import Identifier
from src.models.shared.relationship import Relationship
from src.models.shared.source import Source, Sourcing
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_rule_engine import derive_jurisdiction_candidate
from src.ocdid_validation import (
    OCDIDValidationResult,
    OCDIDValidationStatus,
)
from src.organizations import resolve_organizations
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import series_asof
from src.utils.deterministic_id import generate_id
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

    ``counties`` are the counties the government also governs, if any.
    """

    model_config = ConfigDict(frozen=True)

    division: Division
    jurisdiction: Jurisdiction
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


def _division_identifiers(
    division: CensusDivisionRecord,
) -> list[Identifier]:
    counties = division.counties
    values: list[tuple[str, str, str | None]] = [
        ("census", "geoid", division.geoid),
        ("census", "geoidfq", division.geoidfq),
        ("census", "statefp", division.state_fips),
        *(("census", "countyfp", code) for code in (counties.countyfp if counties else [])),
        *(("census", "county_names", name) for name in (counties.names if counties else [])),
        ("census", "placefp", division.place_fips),
        ("census", "cousubfp", division.cousub_fips),
        ("census", "concityfp", division.concity_fips),
        ("nces", "lea", division.lea),
        ("census", "lsad", division.lsad),
        ("census", "classfp", division.classfp),
        ("census", "mtfcc", division.mtfcc),
        ("census", "funcstat", division.funcstat),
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
) -> list[str]:
    names: list[str] = []
    for value in (division.name, division.namelsad):
        if value and value != display_name and value not in names:
            names.append(value)
    return names


def build_division(
    *,
    division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
) -> Division:
    """Build a canonical Division from resolved geography and verified OCD identity."""
    canonical_ocdid = _require_verified_ocdid(validation)
    parsed = OCDIdParsed.parse_ocdid(canonical_ocdid)
    identifiers = _division_identifiers(division)
    display_name = validation.canonical_name or division.name

    release = division.geometry_source.release
    geometry = Geometry(
        valid_from=series_asof(release) if release else None,
        boundary=Boundary(),
        url=division.geometry_url,
    )

    sourcing = _cite(
        division.geometry_source,
        [
            "display_name",
            *dict.fromkeys(
                f"identifiers.{identifier.authority}.{identifier.id_type}"
                for identifier in identifiers
                if identifier.id_type not in COUNTY_ID_TYPES
            ),
            "geometries",
        ],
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

    return Division(
        ocdid=canonical_ocdid,
        country=parsed.country,
        display_name=display_name,
        other_names=_other_division_names(
            division,
            display_name=display_name,
        ),
        geometries=[geometry],
        sourcing=sourcing,
        identifiers=identifiers,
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
    governed_counties: Sequence[CensusDivisionRecord] = (),
    prior: Jurisdiction | None = None,
) -> Jurisdiction:
    """Build a canonical Jurisdiction governing one verified canonical Division.

    A city that also governs ``governed_counties`` lists ``administrativeArea2``
    after its own level, cited to the counties' TIGER records as well as the
    government listing. A municipal government whose Division is a county
    lists ``administrativeArea2``, then ``locality``.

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
    sourcing = _cite(
        government.source,
        [
            "administrative_levels",
            "name",
            "classification",
            "identifiers.census.gus_pid",
            "url",
        ],
    )
    if governed_counties:
        if AdministrativeLevel.ADMINISTRATIVE_AREA_2 not in levels:
            levels.append(AdministrativeLevel.ADMINISTRATIVE_AREA_2)
        for county in governed_counties:
            sourcing.add("administrative_levels", county.geometry_source)
    if (
        government.government_type is GovernmentType.MUNICIPAL
        and levels[0] is AdministrativeLevel.ADMINISTRATIVE_AREA_2
        and AdministrativeLevel.LOCALITY not in levels
    ):
        levels.append(AdministrativeLevel.LOCALITY)

    jurisdiction = Jurisdiction(
        ocdid=jurisdiction_ocdid,
        administrative_levels=levels,
        organizations=resolve_organizations(jurisdiction_ocdid),
        name=government.name,
        url=government.website,
        classification=classification,
        identifiers=[
            Identifier(
                authority="census",
                id_type="gus_pid",
                value=government.census_government_id,
            )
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


def _governed_by(
    division: Division,
    jurisdiction: Jurisdiction,
    sources: list[Source],
) -> Division:
    """``division`` pointing at ``jurisdiction``, the link cited to ``sources``."""
    sourcing = division.sourcing.model_copy(deep=True)
    for source in sources:
        sourcing.add("jurisdiction_id", source)
    return division.model_copy(
        update={"jurisdiction_id": jurisdiction.ocdid, "sourcing": sourcing}
    )


def _within_governed_county(
    division: Division,
    resolved_division: CensusDivisionRecord,
    governed_counties: Sequence[GovernedCounty],
) -> Division:
    """``division`` lying within the one county it is linked to, when the city governs it.

    The link is the list of counties the Census record lies in; a record that
    lies in exactly one county lies within it. The relationship is cited to
    the source of that list.
    """
    link = resolved_division.counties
    if link is None or len(link.countyfp) != 1:
        return division
    geoid = f"{resolved_division.state_fips}{link.countyfp[0]}"
    county = next(
        (governed for governed in governed_counties if governed.division.geoid == geoid),
        None,
    )
    if county is None:
        return division
    target_id = generate_id(_require_verified_ocdid(county.validation))
    relationship = Relationship(
        id=relationship_id(division.id, RelationshipType.WITHIN, target_id),
        relationship_type=RelationshipType.WITHIN,
        target_model=TargetModel.DIVISION,
        target_id=target_id,
    )
    sourcing = division.sourcing.model_copy(deep=True)
    sourcing.add(f"relationships.{relationship.id}", link.countyfp_source)
    return division.model_copy(
        update={
            "relationships": [*division.relationships, relationship],
            "sourcing": sourcing,
        }
    )


def build_canonical_models(
    *,
    government: GovernmentRecord,
    resolved_division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
    governed_counties: Sequence[GovernedCounty] = (),
    prior_division: Division | None = None,
    prior_jurisdiction: Jurisdiction | None = None,
    prior_counties: Sequence[Division] = (),
) -> CanonicalModels:
    """Build the canonical models for one verified pipeline record.

    ``governed_counties`` are the counties the government also governs. Each
    county's Division points at the government's Jurisdiction, and the link
    is cited to the government listing and the county's TIGER record, whose
    class code marks it as governed by a city. A county the listing does not
    name for the government is also cited to the place-by-county link that
    puts the city in it. A city whose record lies in exactly one county, and
    governs that county, records that it lies ``within`` the county's
    Division.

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
    division = build_division(
        division=next(
            (record for record in records if record.geoid == validation.canonical_geoid),
            resolved_division,
        ),
        validation=validation,
    )
    division = _within_governed_county(division, resolved_division, separate)
    jurisdiction = build_jurisdiction(
        government=government,
        division=division,
        governed_counties=[county.division for county in governed_counties],
        prior=prior_jurisdiction,
    )
    division = _governed_by(
        division,
        jurisdiction,
        [
            government.source,
            *(
                source
                for governed in same
                for source in (governed.division.geometry_source, *governed.sources)
            ),
        ],
    )
    division = carry_timestamps(division, prior_division)

    priors = {prior.ocdid: prior for prior in prior_counties}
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
        county = _governed_by(
            build_division(division=governed.division, validation=governed.validation),
            jurisdiction,
            sources,
        )
        counties.append(carry_timestamps(county, priors.get(county.ocdid)))

    return CanonicalModels(
        division=division,
        jurisdiction=jurisdiction,
        counties=counties,
    )


def validate_canonical_models(models: CanonicalModels) -> CanonicalModels:
    """Revalidate canonical models entirely from in-memory serialized data."""
    return CanonicalModels.model_validate(models.model_dump())
