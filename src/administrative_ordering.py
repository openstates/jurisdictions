"""Sort keys that order records from the broadest government to the narrowest.

Lists of representatives are usually shown federal, state, county, city, then
school and special districts, and within one government the executive first,
then the legislature by chamber, then the courts. These functions compute that
order through Division → Jurisdiction → Organization → Post → Membership →
Person. They are pure: they take the records they need, make no network
calls, and write nothing to the records.

A government sorts at the first of its ``administrative_levels``: the level
of the unit its OCD ID names. A consolidated government such as San Francisco
(``locality``, ``administrativeArea2``) therefore sorts with the cities. A
school system or special district sorts at the level of the area its OCD ID
places it in, after the general government at that level.

A Post's rank within its Organization comes from its ``role`` title, read
through ``civic_role`` into the Google Civic Information API roles
vocabulary. Titles the table does not list are ``otherRole``.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from civic_schemas.division import Division
from civic_schemas.ids import key_link, linked_id
from civic_schemas.jurisdiction import ClassificationEnum, Jurisdiction
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization, OrganizationClassificationEnum
from civic_schemas.person import Person
from civic_schemas.post import Post, PostClassificationEnum
from civic_schemas.shared.administrative_level import AdministrativeLevel
from civic_schemas.shared.ocdid import OCDIdParsed
from src.admin_levels import governing_level

#: Kinds of government, in the order they sort within one level.
JURISDICTION_ORDER: tuple[str, ...] = (
    ClassificationEnum.GOVERNMENT,
    ClassificationEnum.SCHOOL_SYSTEM,
    ClassificationEnum.TRANSIT_AUTHORITY,
    ClassificationEnum.SPECIAL_PURPOSE_DISTRICT,
    ClassificationEnum.ADVISORY_BOARD,
    ClassificationEnum.BOUNDARY_AUTHORITY,
)

#: Kinds of Organization, in the order they sort within one government. The
#: government as a whole comes first; kinds not listed come last.
ORGANIZATION_ORDER: tuple[str, ...] = (
    OrganizationClassificationEnum.GOVERNMENT,
    OrganizationClassificationEnum.EXECUTIVE,
    OrganizationClassificationEnum.LEGISLATURE,
    OrganizationClassificationEnum.UPPER,
    OrganizationClassificationEnum.LOWER,
    OrganizationClassificationEnum.JUDICIARY,
    OrganizationClassificationEnum.LEGISLATIVE_BODY,
    OrganizationClassificationEnum.DEPARTMENT,
    OrganizationClassificationEnum.AGENCY,
    OrganizationClassificationEnum.AUTHORITY,
    OrganizationClassificationEnum.BOARD,
    OrganizationClassificationEnum.COMMISSION,
    OrganizationClassificationEnum.ADVISORY_BOARD,
    OrganizationClassificationEnum.COMMITTEE,
)

#: Google Civic Information API roles, in the order they sort within one
#: Organization.
CIVIC_ROLES: tuple[str, ...] = (
    "headOfState",
    "headOfGovernment",
    "deputyHeadOfGovernment",
    "governmentOfficer",
    "executiveCouncil",
    "legislatorUpperBody",
    "legislatorLowerBody",
    "highestCourtJudge",
    "judge",
    "schoolBoard",
    "specialPurposeOfficer",
    "otherRole",
)

_TITLE_ROLES: dict[str, str] = {
    title: role
    for role, titles in {
        "headOfState": ("president",),
        "headOfGovernment": (
            "governor",
            "mayor",
            "county executive",
            "county mayor",
            "chief executive",
            "first selectman",
        ),
        "deputyHeadOfGovernment": (
            "vice president",
            "lieutenant governor",
            "deputy mayor",
            "vice mayor",
        ),
        "governmentOfficer": (
            "attorney general",
            "secretary of state",
            "treasurer",
            "state treasurer",
            "county treasurer",
            "controller",
            "comptroller",
            "auditor",
            "state auditor",
            "county auditor",
            "superintendent of public instruction",
            "insurance commissioner",
            "commissioner of public lands",
            "sheriff",
            "district attorney",
            "prosecuting attorney",
            "assessor",
            "clerk",
            "county clerk",
            "city clerk",
            "city attorney",
        ),
        "legislatorUpperBody": ("senator", "us senator", "state senator"),
        "legislatorLowerBody": (
            "representative",
            "us representative",
            "state representative",
            "assemblymember",
            "assembly member",
            "delegate",
        ),
        "highestCourtJudge": ("chief justice", "justice", "supreme court justice"),
        "judge": ("judge",),
        "schoolBoard": (
            "school board director",
            "school board member",
            "school board trustee",
        ),
    }.items()
    for title in titles
}


def civic_role(title: str | None) -> str:
    """The Google Civic Information API role for a Post's ``role`` title.

    Case, periods, and repeated spaces are ignored, so ``U.S. Senator`` and
    ``us senator`` both give ``legislatorUpperBody``. A title the table does
    not list, or no title, gives ``otherRole``.
    """
    if title is None:
        return "otherRole"
    normalized = " ".join(title.replace(".", "").casefold().split())
    return _TITLE_ROLES.get(normalized, "otherRole")


def natural_key(text: str | None) -> tuple[tuple[int, int | str], ...]:
    """A key that orders numbers within text by value: ``District 2`` before ``District 10``."""
    return tuple(
        (0, int(chunk)) if chunk.isdigit() else (1, chunk)
        for chunk in re.split(r"(\d+)", (text or "").casefold())
        if chunk
    )


def _rank(value: Any, order: Sequence[str]) -> int:
    """Position of ``value`` in ``order``; values not listed rank last."""
    text = getattr(value, "value", value)
    for position, listed in enumerate(order):
        if text == getattr(listed, "value", listed):
            return position
    return len(order)


def _jurisdiction_level(jurisdiction: Jurisdiction) -> AdministrativeLevel:
    if jurisdiction.administrative_levels:
        return jurisdiction.administrative_levels[0]
    if jurisdiction.ocdid is not None:
        return governing_level(jurisdiction.ocdid)
    return AdministrativeLevel.SPECIAL


def jurisdiction_sort_key(jurisdiction: Jurisdiction) -> tuple:
    """Sort key for a Jurisdiction: its first level, its kind, then its name.

    A Jurisdiction with no ``administrative_levels`` takes the level of the
    unit that governs its OCD ID; with neither, it sorts last.
    """
    return (
        _jurisdiction_level(jurisdiction),
        _rank(jurisdiction.classification, JURISDICTION_ORDER),
        natural_key(jurisdiction.name),
        jurisdiction.ocdid or "",
        str(jurisdiction.id),
    )


def division_sort_key(division: Division, government: Jurisdiction | None = None) -> tuple:
    """Sort key for a Division, given the Jurisdiction that governs it, if any.

    The Division sorts at its government's level. Without one it takes the
    level of the unit that governs its OCD ID, so a council district sorts
    with its city and a state legislative district with its state. Within a
    level a parent sorts before its child, a general government's Division
    before a special district's, then by name with numbers in natural order.
    """
    if government is not None:
        level = _jurisdiction_level(government)
        kind = _rank(government.classification, JURISDICTION_ORDER)
    else:
        level = (
            governing_level(division.ocdid)
            if division.ocdid is not None
            else AdministrativeLevel.SPECIAL
        )
        kind = 0
    depth = (
        len(OCDIdParsed.parse_ocdid(division.ocdid).get_segments())
        if division.ocdid is not None
        else 0
    )
    return (
        level,
        depth,
        kind,
        natural_key(division.display_name),
        division.ocdid or "",
        str(division.id),
    )


def _member_of(organization: Organization, jurisdiction: Jurisdiction) -> bool:
    link = jurisdiction.ocdid or jurisdiction.id
    return organization.jurisdiction_id is not None and key_link(
        organization.jurisdiction_id
    ) == key_link(link)


def organization_sort_key(organization: Organization, jurisdiction: Jurisdiction) -> tuple:
    """Sort key for an Organization of ``jurisdiction``: its government, its kind, then its name.

    Raises ``ValueError`` when ``organization`` does not belong to
    ``jurisdiction``.
    """
    if organization.id is None or not _member_of(organization, jurisdiction):
        raise ValueError(
            f"{organization.name!r} is not an organization of "
            f"{jurisdiction.ocdid or jurisdiction.id}"
        )
    return jurisdiction_sort_key(jurisdiction) + _organization_rank(organization)


def _organization_rank(organization: Organization) -> tuple:
    """An Organization's place within its government."""
    return (
        _rank(organization.classification, ORGANIZATION_ORDER),
        natural_key(organization.name),
        str(organization.id),
    )


def _seat_rank(post: Post) -> int:
    """0 for a seat that represents the whole jurisdiction, 1 for a district seat."""
    if post.classification is not None:
        return 0 if post.classification is PostClassificationEnum.AT_LARGE else 1
    return 0 if post.division_id is None else 1


def post_sort_key(
    post: Post, organization: Organization, jurisdiction: Jurisdiction
) -> tuple:
    """Sort key for a Post held by ``organization``, an Organization of ``jurisdiction``.

    Posts sort by their Organization, then by the Civic role of their title,
    then seats representing the whole jurisdiction before district seats,
    then by label with numbers in natural order.

    Raises ``ValueError`` when ``organization`` does not hold ``post`` or
    does not belong to ``jurisdiction``.
    """
    if linked_id(post.organization_id) != organization.id:
        raise ValueError(
            f"post {post.label!r} is not held by {organization.name!r}"
        )
    return organization_sort_key(organization, jurisdiction) + _post_rank(post)


def _post_rank(post: Post) -> tuple:
    """A Post's place within its Organization."""
    return (
        _rank(civic_role(post.role), CIVIC_ROLES),
        _seat_rank(post),
        natural_key(post.label),
        str(post.id),
    )


def in_display_order[O: Organization](organizations: Iterable[O]) -> list[O]:
    """``organizations`` in display order: the order a Jurisdiction's Organizations are written in."""
    return sorted(organizations, key=_organization_rank)


def posts_in_display_order[P: Post](
    organizations: Iterable[Organization], posts: Iterable[P]
) -> list[P]:
    """``posts`` in display order: by their Organization's place among
    ``organizations`` (see ``in_display_order``), then by their place within it.

    A Post whose Organization is not among ``organizations`` sorts last.
    """
    places = {
        organization.id: index
        for index, organization in enumerate(in_display_order(organizations))
    }
    return sorted(
        posts,
        key=lambda post: (
            places.get(linked_id(post.organization_id), len(places)),
            _post_rank(post),
        ),
    )


def post_sort_keys(
    jurisdictions: Iterable[Jurisdiction],
    organizations: Iterable[Organization],
    posts: Iterable[Post],
) -> dict[UUID, tuple]:
    """``post_sort_key`` for every Post of ``organizations`` that belong to ``jurisdictions``, by Post id."""
    jurisdictions = list(jurisdictions)
    owners: dict[UUID, tuple[Organization, Jurisdiction]] = {}
    for organization in organizations:
        jurisdiction = next(
            (j for j in jurisdictions if _member_of(organization, j)), None
        )
        if jurisdiction is not None and organization.id is not None:
            owners[organization.id] = (organization, jurisdiction)
    keys: dict[UUID, tuple] = {}
    for post in posts:
        owner = owners.get(linked_id(post.organization_id))
        if owner is not None and post.id is not None:
            keys[post.id] = post_sort_key(post, *owner)
    return keys


def _held_on(membership: Membership, asof: datetime) -> bool:
    started = membership.valid_from is None or membership.valid_from <= asof
    ongoing = membership.valid_to is None or asof < membership.valid_to
    return started and ongoing


def person_sort_key(
    person: Person,
    memberships: Iterable[Membership],
    post_keys: Mapping[UUID, tuple],
    asof: datetime,
) -> tuple:
    """Sort key for a Person: the highest-ranked Post they hold on ``asof``.

    ``post_keys`` is ``post_sort_keys`` of the governments being listed, and
    ``asof`` a timezone-aware datetime. Only memberships of ``person`` in a
    Post of ``post_keys`` held on ``asof`` count. People who share a Post,
    or hold none, sort by ``sort_name``, else ``name``; people holding no Post
    sort after every office holder.
    """
    held = [
        post_keys[linked_id(membership.post_id)]
        for membership in memberships
        if linked_id(membership.person_id) == person.id
        and linked_id(membership.post_id) in post_keys
        and _held_on(membership, asof)
    ]
    office = (0, min(held)) if held else (1, ())
    return office + (
        natural_key(person.sort_name or person.name),
        natural_key(person.name),
        str(person.id),
    )
