"""Identify the government of a special district.

A special district (water, transit, park, sanitation, port, …) may or may not
have a government of its own, and its kind varies. The jurisdiction seed asks
``classify_special_district`` before falling back to manual review; when it
returns a classification, the pipeline creates that Jurisdiction and the
Division points at it.
"""

from civic_schemas.jurisdiction import ClassificationEnum
from civic_schemas.shared.administrative_level import DivisionClassificationEnum

#: OCD segment types that name a special-purpose district.
SPECIAL_DISTRICT_TYPES: frozenset[str] = frozenset(
    member.value
    for member in (
        DivisionClassificationEnum.SPECIAL_DISTRICT,
        DivisionClassificationEnum.SPECIAL_PURPOSE_DISTRICT,
        DivisionClassificationEnum.TRANSIT,
        DivisionClassificationEnum.WATER,
        DivisionClassificationEnum.SEWER,
        DivisionClassificationEnum.SANITATION,
        DivisionClassificationEnum.PARK_DISTRICT,
        DivisionClassificationEnum.HEALTH_CARE,
    )
)


def classify_special_district(
    division_ocdid: str, lsad_code: str | None
) -> ClassificationEnum | None:
    """Return the kind of government that governs a special district, or None.

    None means the district's government is not identified and the Division
    is left for manual review. No classifier is connected yet, so this
    returns None for every district.
    """
    return None
