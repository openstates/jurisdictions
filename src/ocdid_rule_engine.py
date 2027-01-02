"""Construct provenance-rich OCD ID candidates.

This stage proposes candidate OCDIDs from normalized governments and
resolved Census geography. It does not validate candidates against the
canonical Open Civic Data corpus; exact canonical validation belongs to
Phase 8.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum

from pydantic import BaseModel, ConfigDict

from civic_schemas.shared.ocdid import OCDIdParsed
from src.normalize_government import GovernmentRecord, GovernmentType
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import INDEPENDENT_CITY_CLASS_CODE, TigerRecord

RULE_VERSION = "1"


class ExceptionCategory(str, Enum):
    """Supported categories of explicit OCDID exceptions."""

    IDENTIFIER_OVERRIDE = "identifier_override"
    HIERARCHY_OVERRIDE = "hierarchy_override"
    SLUG_NAME_OVERRIDE = "slug_name_override"
    GEOGRAPHY_MAPPING_OVERRIDE = "geography_mapping_override"


class OCDIDException(BaseModel):
    """Provenance for an explicit exception applied to a candidate."""

    model_config = ConfigDict(frozen=True)

    name: str
    category: ExceptionCategory
    version: str = RULE_VERSION


class OCDIDCandidate(BaseModel):
    """One proposed OCD ID plus the rule and transformations that produced it.

    ``census_geoid`` is the Census GEOID that Open Civic Data records, in its
    ``census_geoid`` column, for the division the candidate names. When it is
    set, validation looks the division up by that identifier first.
    """

    model_config = ConfigDict(frozen=True)

    value: str
    rule: str
    rule_version: str
    transformations: tuple[str, ...]
    hierarchy: tuple[str, ...]
    exception: OCDIDException | None = None
    census_geoid: str | None = None


def slug_segment(value: str) -> str:
    """Apply the existing simple lowercase/underscore OCD segment style."""
    return "_".join(value.strip().lower().split())


def _state_segment(government: GovernmentRecord) -> str:
    state = government.state.strip().lower()
    if not state:
        raise ValueError("government state is required for OCDID generation")
    return f"state:{state}"


def _division_candidate(
    *,
    hierarchy: tuple[str, ...],
    rule: str,
    transformations: tuple[str, ...],
    exception: OCDIDException | None = None,
    census_geoid: str | None = None,
) -> OCDIDCandidate:
    value = "ocd-division/" + "/".join(hierarchy)

    # Root policy requires OCD IDs to pass through the authorized parser.
    OCDIdParsed.parse_ocdid(value)

    return OCDIDCandidate(
        value=value,
        rule=rule,
        rule_version=RULE_VERSION,
        transformations=transformations,
        hierarchy=hierarchy,
        exception=exception,
        census_geoid=census_geoid,
    )


def _jurisdiction_candidate(
    *,
    hierarchy: tuple[str, ...],
    rule: str,
    transformations: tuple[str, ...],
    exception: OCDIDException | None = None,
) -> OCDIDCandidate:
    value = "ocd-jurisdiction/" + "/".join(hierarchy)

    OCDIdParsed.parse_ocdid(value)

    return OCDIDCandidate(
        value=value,
        rule=rule,
        rule_version=RULE_VERSION,
        transformations=transformations,
        hierarchy=hierarchy,
        exception=exception,
    )


def _is_dc(government: GovernmentRecord) -> bool:
    return government.state.strip().upper() == "DC"


def _dc_candidate(rule: str, transformation: str) -> OCDIDCandidate:
    # Washington, DC is represented canonically with a district segment.
    # Its Census state equivalent and county equivalent cover the same area,
    # and Open Civic Data lists no state, county or place id for either.
    return _division_candidate(
        hierarchy=(
            "country:us",
            "district:dc",
        ),
        rule=rule,
        transformations=(
            "state_code.lower",
            transformation,
        ),
        exception=OCDIDException(
            name="dc.district_segment",
            category=ExceptionCategory.HIERARCHY_OVERRIDE,
        ),
    )


def _state_candidate(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> OCDIDCandidate:
    del division

    if _is_dc(government):
        return _dc_candidate("state.dc", "state_segment.to_district")

    hierarchy = (
        "country:us",
        _state_segment(government),
    )
    return _division_candidate(
        hierarchy=hierarchy,
        rule="state.default",
        transformations=("state_code.lower",),
    )


class _CountySegment(BaseModel):
    """The county segment of a candidate and how it departs from ``county:``."""

    model_config = ConfigDict(frozen=True)

    segment: str
    transformations: tuple[str, ...] = ()
    exception: OCDIDException | None = None


# Census LSAD codes of Alaska's county equivalents, and the segment type Open
# Civic Data names each with: a borough (04), city and borough (03) or
# municipality (12) is ``borough:<name>``, a census area (05) ``census_area:<name>``.
_ALASKA_SEGMENT_TYPES = {
    "03": "borough",
    "04": "borough",
    "12": "borough",
    "05": "census_area",
}


def _county_segment(
    government: GovernmentRecord, county: str, lsad: str | None = None
) -> _CountySegment:
    state = government.state.strip().upper()
    if state == "AK" and lsad in _ALASKA_SEGMENT_TYPES:
        segment_type = _ALASKA_SEGMENT_TYPES[lsad]
        return _CountySegment(
            segment=f"{segment_type}:{county}",
            transformations=(f"county_segment.to_{segment_type}",),
            exception=OCDIDException(
                name="alaska.county_equivalent_segment",
                category=ExceptionCategory.GEOGRAPHY_MAPPING_OVERRIDE,
            ),
        )
    # Open Civic Data names every Louisiana county equivalent ``parish:<name>``.
    if state == "LA":
        return _CountySegment(
            segment=f"parish:{county}",
            transformations=("county_segment.to_parish",),
            exception=OCDIDException(
                name="louisiana.parish_segment",
                category=ExceptionCategory.GEOGRAPHY_MAPPING_OVERRIDE,
            ),
        )
    return _CountySegment(segment=f"county:{county}")


def _county_candidate(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> OCDIDCandidate:
    if _is_dc(government):
        return _dc_candidate("county.dc", "county_segment.to_district")

    county = slug_segment(division.name)
    if not county:
        raise ValueError("resolved county name is required for OCDID generation")

    segment = _county_segment(government, county, division.lsad)
    hierarchy = (
        "country:us",
        _state_segment(government),
        segment.segment,
    )
    return _division_candidate(
        hierarchy=hierarchy,
        rule="county.default",
        transformations=(
            "state_code.lower",
            "division_name.slug",
            *segment.transformations,
        ),
        exception=segment.exception,
    )


def generate_governed_county_candidate(
    government: GovernmentRecord,
    county: CensusDivisionRecord,
    *,
    state_counties: Iterable[TigerRecord],
) -> OCDIDCandidate:
    """Generate the OCD Division ID candidate for a county a city governs.

    ``state_counties`` holds the TIGER county records to compare names with.
    Open Civic Data names an independent city ``county:<name>_city`` when
    another county in its state has the same name (``county:baltimore_city``
    beside ``county:baltimore``), and ``county:<name>`` otherwise.
    """
    shares_name = county.classfp == INDEPENDENT_CITY_CLASS_CODE and any(
        record.geography == "county"
        and record.statefp == county.state_fips
        and record.geoid != county.geoid
        and record.name == county.name
        for record in state_counties
    )
    if not shares_name:
        return _county_candidate(government, county)

    hierarchy = (
        "country:us",
        _state_segment(government),
        f"county:{slug_segment(county.name)}_city",
    )
    return _division_candidate(
        hierarchy=hierarchy,
        rule="county.independent_city",
        transformations=(
            "state_code.lower",
            "division_name.slug",
            "independent_city.suffix",
        ),
        exception=OCDIDException(
            name="independent_city.shared_county_name",
            category=ExceptionCategory.SLUG_NAME_OVERRIDE,
        ),
    )


def _consolidated_county_candidate(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> OCDIDCandidate:
    # A consolidated government with no Census place of its own is held on
    # the county it governs, as Open Civic Data advises for Nashville,
    # Louisville, Athens, Augusta and Butte.
    if _is_dc(government):
        return _dc_candidate("municipality.dc", "county_segment.to_district")
    county = _county_candidate(government, division)
    return county.model_copy(update={"rule": "municipality.consolidated_county"})


def _municipal_candidate(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> OCDIDCandidate:
    place = slug_segment(division.name)
    if not place:
        raise ValueError("resolved place name is required for OCDID generation")

    hierarchy = (
        "country:us",
        _state_segment(government),
        f"place:{place}",
    )
    return _division_candidate(
        hierarchy=hierarchy,
        rule="municipality.default",
        transformations=(
            "state_code.lower",
            "division_name.slug",
        ),
    )


def _mcd_candidate(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> OCDIDCandidate:
    if not government.county_name:
        raise ValueError("county name is required for MCD OCDID generation")

    county = slug_segment(government.county_name)
    place = slug_segment(division.name)

    if not county or not place:
        raise ValueError("county and resolved MCD names are required")

    # Census geography is a county subdivision, but existing U.S. civic OCD
    # identifiers represent functioning towns/townships as place segments.
    segment = _county_segment(government, county)
    hierarchy = (
        "country:us",
        _state_segment(government),
        segment.segment,
        f"place:{place}",
    )
    return _division_candidate(
        hierarchy=hierarchy,
        rule="mcd.civic_place",
        transformations=(
            "state_code.lower",
            "county_name.slug",
            "division_name.slug",
            *segment.transformations,
        ),
        exception=segment.exception,
    )


def _school_candidate(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> OCDIDCandidate:
    if not government.county_name:
        raise ValueError("county name is required for school district OCDID generation")

    county = slug_segment(government.county_name)
    school = slug_segment(division.name)
    if not county or not school:
        raise ValueError(
            "county and resolved school district names are required for OCDID generation"
        )

    # Open Civic Data files a school district under the county of its government
    # and names it after NCES, so the roster row is found by the district's
    # GEOID, which Open Civic Data records without a type prefix.
    segment = _county_segment(government, county)
    hierarchy = (
        "country:us",
        _state_segment(government),
        segment.segment,
        f"school_district:{school}",
    )
    return _division_candidate(
        hierarchy=hierarchy,
        rule="school.county",
        transformations=(
            "state_code.lower",
            "county_name.slug",
            "division_name.slug",
            *segment.transformations,
        ),
        exception=segment.exception,
        census_geoid=division.geoid,
    )


def generate_candidate(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> OCDIDCandidate:
    """Generate an OCD Division ID candidate.

    Explicit exceptions are evaluated before the corresponding general
    behavior. Phase 8 determines whether the resulting candidate is canonical.
    """
    if government.government_type is GovernmentType.STATE:
        return _state_candidate(government, division)

    if government.government_type is GovernmentType.COUNTY:
        return _county_candidate(government, division)

    if government.government_type is GovernmentType.MUNICIPAL:
        if division.geography_type == "county":
            return _consolidated_county_candidate(government, division)
        return _municipal_candidate(government, division)

    if government.government_type is GovernmentType.TOWNSHIP_MCD:
        return _mcd_candidate(government, division)

    if government.government_type is GovernmentType.SCHOOL_DISTRICT:
        return _school_candidate(government, division)

    raise ValueError(
        f"no ordinary OCDID rule for government type "
        f"{government.government_type.value!r}"
    )


def derive_jurisdiction_candidate(
    division_ocdid: str,
    *,
    classification: str = "government",
) -> OCDIDCandidate:
    """Derive a jurisdiction OCDID from an authorized parsed division OCDID.

    Council districts are representation subdivisions whose governing
    jurisdiction belongs to the parent division. The exception is explicit and
    provenance-bearing instead of being implemented by duplicated regexes.
    """
    parsed = OCDIdParsed.parse_ocdid(division_ocdid)

    if parsed.type != "ocd-division":
        raise ValueError("jurisdiction candidates require an ocd-division input")

    parts = parsed.get_ocdid_parts()
    hierarchy = tuple(parts[1:])

    if hierarchy and hierarchy[-1].startswith("council_district:"):
        hierarchy = hierarchy[:-1] + (classification,)
        return _jurisdiction_candidate(
            hierarchy=hierarchy,
            rule="jurisdiction.parent_inheritance",
            transformations=(
                "division_ocdid.parse",
                "council_district.strip",
                "jurisdiction_namespace",
                "classification.append",
            ),
            exception=OCDIDException(
                name="council_district.parent_jurisdiction",
                category=ExceptionCategory.HIERARCHY_OVERRIDE,
            ),
        )

    hierarchy = hierarchy + (classification,)
    return _jurisdiction_candidate(
        hierarchy=hierarchy,
        rule="jurisdiction.default",
        transformations=(
            "division_ocdid.parse",
            "jurisdiction_namespace",
            "classification.append",
        ),
    )
