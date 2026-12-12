"""
Jurisdiction creation decision tree.

Implements the logic to determine whether a Jurisdiction
should be created for a given Division, and what classification it should have.

Decision tree (in priority order):
  1. Exact override always wins
  2. Statistical LSADs → no jurisdiction
  3. Legislative district types → legislature jurisdiction
  4. School district types → school_system jurisdiction
  5. Known non-governing types → no jurisdiction
  6. General government types (place, county, anc, etc.) → government jurisdiction
  7. Unknown → no jurisdiction, flag for manual review

NOTE: Council_district and ward are handled by stripping it from the OCD ID and using the
parent entity type. A leaf division creates a jurisdiction for its
parent (e.g., a city council district creates a city government jurisdiction).

Assumptions:
- Open Civic Data Division identifiers are reliable.
   - If a locality (place, county, subdivision, etc) crosses a county boundary,
     it's parent parent segment will be the state. Division identifiers do not
     assign divisions that cross boundaries to more than one parent.
    - If the generator pipeline has created a division that is not included in
      the Open Civic Data repository (mostly cousubs), the NAMESALD suffix (CCD
      OR MCD, OR CCP)
- We are currently focused on non-triable data. We hope to expand to include
  tribal jurisdictions.

Definition of a Jurisdiction:
https://open-civic-data.readthedocs.io/en/latest/data/jurisdiction.html
Here are the reference documents:

https://www.census.gov/library/reference/code-lists/legal-status-codes.html

https://www.census.gov/library/reference/code-lists/class-codes.html

https://www.census.gov/library/reference/code-lists/functional-status-codes.html

https://www2.census.gov/geo/pdfs/reference/mtfccs2025.pdf (edit


ToDo:
1. Do we need to pass government identifiers beyond the LSAD code? Or, is LSAD sufficient for the classification rules we want to implement? Are there any other codes that would be useful to pass for more granular decisioning? (e.g. FUNCSTAT, CLASSFP, MTFCC)
- NAMELSAD
- LSAD
- CLASSFP
- MTFCC
- FUNCSTAT
2. Are the LSAD codes in the STATISTICAL_LSADS correct and complete?
3. Do we want to handle MCD (minor civil divisions)
4. Are the non-parent entity types correct and complete?
Currently only "council_district". Should it include "ward" # or "precinct"
5. We need to handle parent entities (state, county, etc). Check if we are
handling through GOVERNMENT_TYPES code path. If passed a division
which is a parent entity we should create a Jurisdiction object. (Used in
building ancestor Jurisdictions.)
6. Verify the SCHOOL_CLASSES segment identifiers for school districts in the
Open Civic Data repo.
7. Verify the GOVERNMENT_TYPES segment identifiers for governing bodies in the
Open Civic Data repo.
8. Write code to do a specific AI lookup on how to handle LSAD code "27" (sub-county district)
"""

from __future__ import annotations

from pydantic import BaseModel

from civic_schemas.jurisdiction import ClassificationEnum
from civic_schemas.shared.administrative_level import REPRESENTATION_SUBDIVISIONS
from civic_schemas.shared.ocdid import OCDIdParsed
from src.admin_levels import governing_division_ocdid
from src.data.lsad_mapper import LSADCode, get_lsad_map
from src.special_districts import SPECIAL_DISTRICT_TYPES, classify_special_district
from src.utils.ocdid import ocdid_parser

LSAD_CODES: dict[str, LSADCode] = get_lsad_map()


class JurisdictionSeed(BaseModel):
    has_jurisdiction: bool
    classification: str | None = None
    jurisdiction_name: str | None = None
    jurisdiction_type_suffix: str | None = None
    reason: str | None = None


# LSAD codes that indicate purely statistical geographies with no governing body.
# Source: https://www2.census.gov/geo/pdfs/reference/LSADCodes.pdf
STATISTICAL_LSADS = {
    "05",  # AK Census Area
    "15",  # CDP (Census Designated Place — unincorporated, no government)
    "28",
    "29",
    "30",
    "31",
    "32",
    "33",
    "34",
    "35",
    "36",
    "37",
    "38",
    "39",
    "42",
    "46",
    "47",
    "54",
    "55",
    "56",
}

# OCD division segment keys that indicate a legislative district.
LEGISLATIVE_TYPES = {"cd", "sldu", "sldl"}

# Division types that are purely geographic / statistical with no governing body.
NON_JURISDICTION_DIVISION_TYPES = {
    "vtd",
    "zcta",
    "tract",
    "blockgroup",
    "block",
    "ua",
    "msa",
    "csa",
    "division",
    "region",
}

# Division types that correspond to elected school boards.
# TODO: Verify where this Open Civic Data are these fair dinkum segment identifiers
SCHOOL_CLASSES = {
    "elementary_school_district",
    "secondary_school_district",
    "unified_school_district",
    "school_district",
    "special_school_administrative_area",
}

# Division types that create a general government jurisdiction.
# `anc` = DC Advisory Neighborhood Commission — an elected governing body.
# TODO: These are not in the Open Civic Data repo as segment identifiers. How do
# we identify these? By name? By LSAD code?
# "cousub",
# "submcd",
# "aiannh",
# "aits",
# "anc",
GOVERNMENT_TYPES = {
    "country",
    "state",
    "county",
    "place",
    "cousub",
    "submcd",
    "aiannh",
    "aits",
    "anc",
}

# Division segment keys that indicate a sub-division whose jurisdiction belongs
# to the PARENT entity (not to itself). Strip these before resolving type.

# refs:
#   ward: https://github.com/search?q=repo%3Aopencivicdata%2Focd-division-ids+ward%3A&type=code&p=3
NON_PARENT_ENTITY_TYPES = frozenset(t.value for t in REPRESENTATION_SUBDIVISIONS)

# The generated LSAD map is the source of truth for descriptions and associated
# entity names. These sets describe which mapped LSADs are non-governing purely
# statistical geographies in the current decision tree.
STATISTICAL_LSAD_ENTITIES = frozenset(
    {
        "Alaska Native Village Statistical Area",
        "American Indian Joint Use Area",
        "Census Designated Place",
        "Census Division",
        "Census Region",
        "Combined New England City and Town Area",
        "Combined Statistical Area",
        "Consolidated Metropolitan Statistical Area and Metropolitan Statistical Area",
        "Metropolitan and Micropolitan Statistical Area",
        "Metropolitan Division",
        "New England City and Town Division",
        "New England City and Town Metropolitan and Micropolitan Statistical Area",
        "New England County Metropolitan Area",
        "Oklahoma Tribal Statistical Area",
        "Primary Metropolitan Statistical Area",
        "State-designated Tribal Statistical Area",
        "Tribal Designated Statistical Area",
        "Urban Area",
        "Urban Growth Area",
    }
)

STATISTICAL_LSAD_DESCRIPTIONS = frozenset(
    {
        "CCD (suffix)",
        "Census Area (suffix)",
        "census subarea (suffix)",
        "census subdistrict (suffix)",
    }
)


def _split_associated_entities(entity_text: str) -> set[str]:
    return {entity.strip() for entity in entity_text.split(",") if entity.strip()}


def _resolve_lsad_code(lsad_code: str | None, ocdid: str) -> LSADCode | None:
    if lsad_code is None:
        return None

    if lsad_code not in LSAD_CODES:
        raise ValueError(f"Unknown LSAD code '{lsad_code}' for OCD ID '{ocdid}'")

    return LSAD_CODES[lsad_code]


def _is_statistical_lsad(lsad_code: LSADCode) -> bool:
    entities = _split_associated_entities(lsad_code.associated_geographic_entity)
    return bool(entities & STATISTICAL_LSAD_ENTITIES) or (
        lsad_code.lsad_description in STATISTICAL_LSAD_DESCRIPTIONS
    )


def _extract_primary_division_type(parsed_ocdid: dict) -> str:
    """Return the most-specific governing division type, ignoring parent-entity
    sub-types (e.g. council_district).

    Args:
        parsed_ocdid: Dict produced by ``ocdid_parser()``.

    Returns:
        The primary division type string (e.g. "place", "anc", "county").
    """
    # Skip metadata keys that don't represent geographic division types.
    parent_entity_keys = {"base", "country", "state", "district", "territory"}
    div_keys = [k for k in parsed_ocdid if k not in parent_entity_keys]

    # Strip council_district (and other parent-entity sub-types) so the parent
    # type is used for classification decisions.
    div_keys = [k for k in div_keys if k not in NON_PARENT_ENTITY_TYPES]

    return div_keys[-1] if div_keys else "unknown"


def derive_jurisdiction_ocdid(
    division_ocdid: str, classification: str = "government"
) -> str:
    """Derive the jurisdiction OCD ID governing ``division_ocdid``.

    Representation subdivisions (wards, council districts, precincts) are
    governed by the division they subdivide.
    """
    segments = OCDIdParsed.parse_ocdid(
        governing_division_ocdid(division_ocdid)
    ).get_segments()
    division_part = "/".join(f"{key}:{value}" for key, value in segments)
    return f"ocd-jurisdiction/{division_part}/{classification}"


def division_jurisdiction_id(
    division_ocdid: str, lsad_code: str | None = None
) -> str | None:
    """The OCD ID of the Jurisdiction that governs ``division_ocdid``, or None.

    Follows the jurisdiction seed, so a Division points at the Jurisdiction the
    pipeline creates for it: a school district at its ``school_system``, a
    city at its ``government``. Returns None when the seed creates no
    jurisdiction (a statistical CDP, an unclassified special district), rather
    than an id that no record will have.
    """
    seed = infer_jurisdiction_seed(ocdid=division_ocdid, lsad_code=lsad_code)
    if not seed.has_jurisdiction:
        return None
    return derive_jurisdiction_ocdid(
        division_ocdid, seed.classification or "government"
    )


def infer_jurisdiction_seed(
    ocdid: str,
    lsad_code: str | None = None,
    is_statistical: bool | None = None,
    exact_override: dict | None = None,
) -> JurisdictionSeed:
    """Determine whether and what kind of Jurisdiction to create for a Division.

    Implements a decision tree to determine if a Division should have a
    corresponding Jurisdiction, and if so, what classification it should have.
    The decision is based on the Division's OCD ID, LSAD code, FUNCSTAT code,  and any explicit
    flags or overrides provided.

    Args:
        ocdid: The Division OCD ID.
        lsad_code: Census LSAD code for the Division (optional).
        is_statistical: Explicit flag marking division as statistical (optional).
        exact_override: Dict with keys ``has_jurisdiction``, ``classification``,
            ``jurisdiction_name``, ``jurisdiction_type_suffix`` — always wins.

    Returns:
        JurisdictionSeed with classification and creation decision.
    """
    lsad_code_obj = _resolve_lsad_code(lsad_code, ocdid)

    # 1. Exact override always wins.
    # Use this to handle updates to specific records based on manual review and challenges
    if exact_override:
        return JurisdictionSeed(
            has_jurisdiction=exact_override["has_jurisdiction"],
            classification=exact_override.get("classification"),
            jurisdiction_name=exact_override.get("jurisdiction_name"),
            jurisdiction_type_suffix=exact_override.get("jurisdiction_type_suffix"),
            reason="exact override",
        )

    # 2. Explicit statistical flags or statistical LSAD code.
    if is_statistical is True or (
        lsad_code_obj is not None and _is_statistical_lsad(lsad_code_obj)
    ):
        return JurisdictionSeed(
            has_jurisdiction=False,
            reason="statistical geography",
        )
    # Returns a deconstructed id.
    parsed = ocdid_parser(ocdid)

    # Returns the primary division (last segment) for any division
    # Ignores parent divisions: {"base", "country", "state", "district",
    # "territory"}
    # Could be anything below state: congressional district, state legislative
    # district, county, place, anc, council_district, etc. We use this to
    # determine jurisdiction creation and classification rules.
    # TODO: Need to handle parent entities
    division_type = _extract_primary_division_type(parsed)

    # 3. Legislative district.
    if division_type in LEGISLATIVE_TYPES:
        return JurisdictionSeed(
            has_jurisdiction=True,
            classification=ClassificationEnum.LEGISLATURE.value,
            jurisdiction_type_suffix=ClassificationEnum.LEGISLATURE.value,
            reason="legislative district",
        )

    # 4. School district.
    if division_type in SCHOOL_CLASSES:
        return JurisdictionSeed(
            has_jurisdiction=True,
            classification=ClassificationEnum.SCHOOL_SYSTEM.value,
            jurisdiction_type_suffix=ClassificationEnum.SCHOOL_SYSTEM.value,
            reason="school district geography",
        )

    # 5. Known non-governing types.
    if division_type in NON_JURISDICTION_DIVISION_TYPES:
        return JurisdictionSeed(
            has_jurisdiction=False,
            reason="non-governing geography",
        )

    # 6: LSAD code "27" (sub-county district)
    # because it is sometimes a legal entity (an incorporated place) and sometimes just a statistical or
    # economic area. This needs a special AI lookup to determine what it is.
    if lsad_code == "27":
        return disambiguate_subcounty_district(
            lsad_code=lsad_code_obj,
            ocdid_parsed=parsed,
            jurisdiction_seed=JurisdictionSeed(
                has_jurisdiction=True,
                classification=ClassificationEnum.GOVERNMENT.value,
                jurisdiction_type_suffix=ClassificationEnum.GOVERNMENT.value,
                reason="sub-county district with ambiguous legal status; AI lookup required",
            ),
        )

    # 7. General government fallback.
    if division_type in GOVERNMENT_TYPES:
        return JurisdictionSeed(
            has_jurisdiction=True,
            classification=ClassificationEnum.GOVERNMENT.value,
            jurisdiction_type_suffix=ClassificationEnum.GOVERNMENT.value,
            reason="general government fallback",
        )

    # 8. Special district: ask the classifier which government, if any, it has.
    if division_type in SPECIAL_DISTRICT_TYPES:
        classification = classify_special_district(ocdid, lsad_code)
        if classification is not None:
            return JurisdictionSeed(
                has_jurisdiction=True,
                classification=classification.value,
                jurisdiction_type_suffix=classification.value,
                reason="special district classified",
            )

    # 9. Unknown — safest default is no automatic jurisdiction.
    return JurisdictionSeed(
        has_jurisdiction=False,
        reason=f"unknown division type '{division_type}'; manual review required",
    )


def disambiguate_subcounty_district(
    lsad_code: LSADCode,
    ocdid_parsed: dict[str, str],
    jurisdiction_seed: JurisdictionSeed,
) -> JurisdictionSeed:
    """Call an AI function to determine how to handle LSAD code "27" (sub-county
    district), which is sometimes a legal entity (an incorporated place) and
    sometimes just a statistical or economic area. This function would use the
    ocdid_parsed data to make the determination."""

    # NOT YET IMPLEMENTED:
    _ = (lsad_code, ocdid_parsed)

    return jurisdiction_seed
