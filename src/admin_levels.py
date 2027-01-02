"""Classify OCD IDs by administrative level.

An OCD ID takes the level of its deepest segment that names a governmental
unit. Segments that merely subdivide a unit (``council_district``, ``ward``,
``board_of_education``) do not shift the level, so a county's council
districts take the county's level and a city's take the city's.

Level definitions live in ``civic_schemas.shared.administrative_level``.
"""

from civic_schemas.ids import key_link, linked_id
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.organization import Organization
from civic_schemas.post import Post
from civic_schemas.shared.administrative_level import (
    REPRESENTATION_SUBDIVISIONS,
    US_SEGMENT_LEVELS,
    US_SEGMENT_PARENT_LEVELS,
    AdministrativeLevel,
)
from civic_schemas.shared.ocdid import OCDIdParsed


def segment_level(segment: str, parent: str | None) -> AdministrativeLevel | None:
    """The level of a ``segment`` type whose parent segment type is ``parent``.

    None for a type with no defined level.
    """
    if parent is not None and (parent, segment) in US_SEGMENT_PARENT_LEVELS:
        return US_SEGMENT_PARENT_LEVELS[(parent, segment)]
    return US_SEGMENT_LEVELS.get(segment)  # type: ignore[call-overload]


def _segments(ocdid: str) -> list[tuple[str, str]]:
    """The ID's ordered ``key:value`` segments.

    A Jurisdiction ID's trailing classification (``/government``) names no
    unit and is excluded.
    """
    return OCDIdParsed.parse_ocdid(ocdid).get_segments()


def _segment_levels(ocdid: str) -> list[tuple[str, AdministrativeLevel | None]]:
    """Each segment's value with its level, read in the context of its parent."""
    levels: list[tuple[str, AdministrativeLevel | None]] = []
    parent: str | None = None
    for key, value in _segments(ocdid):
        levels.append((value, segment_level(key, parent)))
        parent = key
    return levels


def classify_level(ocdid: str) -> AdministrativeLevel:
    """Return the administrative level of `ocdid`'s most specific segment."""
    level = AdministrativeLevel.COUNTRY
    for _value, candidate in _segment_levels(ocdid):
        if candidate is not None:
            level = candidate
    return level


def governing_level(ocdid: str) -> AdministrativeLevel:
    """Return the level of the unit that governs `ocdid`.

    Subdivisions resolve to the unit they belong to, so a county council
    district governs at ``ADMINISTRATIVE_AREA_2`` and a city ward at
    ``LOCALITY``.
    """
    level = AdministrativeLevel.COUNTRY
    for _value, candidate in _segment_levels(ocdid):
        if candidate is not None and candidate.is_governing_unit:
            level = candidate
    return level


def post_levels(
    post: Post, organization: Organization, jurisdiction: Jurisdiction
) -> list[AdministrativeLevel]:
    """The levels of the government a Post belongs to.

    A Post has no level of its own: it takes ``administrative_levels`` from
    the Jurisdiction of ``organization``, the Organization that holds it. The
    Division a seat is elected from does not decide its level, so a U.S.
    senator is at ``country`` and a state legislator at
    ``administrativeArea1``.

    Raises ``ValueError`` when ``organization`` does not hold ``post`` or
    does not belong to ``jurisdiction``.
    """
    if linked_id(post.organization_id) != organization.id:
        raise ValueError(f"post {post.label!r} is not held by {organization.name!r}")
    if organization.jurisdiction_id is None or key_link(
        organization.jurisdiction_id
    ) != key_link(jurisdiction.ocdid or jurisdiction.id):
        raise ValueError(
            f"{organization.name!r} is not an organization of {jurisdiction.ocdid}"
        )
    return list(jurisdiction.administrative_levels)


def _division_ocdid(segments: list[tuple[str, str]]) -> str:
    return "ocd-division/" + "/".join(f"{key}:{value}" for key, value in segments)


def governing_division_ocdid(division_ocdid: str) -> str:
    """The division whose government governs ``division_ocdid``.

    Trailing representation subdivisions (wards, council districts, precincts,
    legislative districts) are removed; a division with a government of its
    own, including a school or special district, is returned unchanged.
    """
    segments = _segments(division_ocdid)
    while len(segments) > 1 and segments[-1][0] in REPRESENTATION_SUBDIVISIONS:
        segments.pop()
    return _division_ocdid(segments)


def jurisdiction_division_ocdid(jurisdiction_ocdid: str) -> str:
    """The division a Jurisdiction OCD ID is built on, without its classification."""
    return _division_ocdid(_segments(jurisdiction_ocdid))


def jurisdiction_governs_division(jurisdiction_ocdid: str, division_ocdid: str) -> bool:
    """Whether ``jurisdiction_ocdid`` can be the government of ``division_ocdid``.

    The jurisdiction's division and the division's governing division must
    lie on one branch of the hierarchy: equal (a city and its council
    district), above (a county governing a CDP nested under it), or below (a
    special district serving a CDP). A state-level CDP's county is not in its
    OCD ID; ``graph_integrity`` confirms it from Census identifiers.
    """
    governed = _segments(governing_division_ocdid(division_ocdid))
    jurisdiction = _segments(jurisdiction_ocdid)
    shorter = min(len(governed), len(jurisdiction))
    return governed[:shorter] == jurisdiction[:shorter]


