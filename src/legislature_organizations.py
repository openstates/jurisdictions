"""A state legislature as Organizations, and a Post for each seat.

A bicameral legislature is one Organization with its two chambers under it
(``parent_id``): the Senate classified ``upper`` and the House ``lower``. A
unicameral legislature, as Nebraska's, is one Organization that holds its
seats itself. Every one of them belongs to the state government Jurisdiction
Open States names.

Each Open States district paired with a Census district (see
``src.legislative_districts``) is a ``district`` Post of its chamber, a
record of its own naming the chamber in ``organization_id``: its label is
the district's name, its ``role`` the member's title, its
``maximum_memberships`` the district's seat count (two for each Washington
House district), and its ``division_id`` the district's Division. A district
whose chamber elects designated seats gives one Post per seat, each naming
the one district (Idaho's ``1A`` and ``1B`` both represent ``sldl:1``). A
district that was not paired has no Post, but its seats still count in its
chamber's ``total_seats``.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from civic_schemas.organization import OrganizationClassificationEnum
from civic_schemas.post import PostClassificationEnum
from src.administrative_ordering import in_display_order, posts_in_display_order
from src.legislative_districts import LegislativeDistrictMatches
from src.models.organization import Organization
from src.models.post import Post
from src.models.shared.identifiers import Identifier
from src.models.shared.source import Source, Sourcing
from src.sources.legislative_seats import LegislativeSeats
from src.sources.openstates_metadata import OpenStatesChamber, OpenStatesLegislature

CHAMBER_CLASSIFICATIONS = {
    "upper": OrganizationClassificationEnum.UPPER,
    "lower": OrganizationClassificationEnum.LOWER,
    "unicameral": OrganizationClassificationEnum.LEGISLATURE,
}
OPENSTATES_AUTHORITY = "openstates"
OPENSTATES_ID_TYPE = "organization"
#: The fields of a Post, each cited to the sources of its district.
POST_FIELDS = (
    "organization_id",
    "label",
    "role",
    "classification",
    "division_id",
    "maximum_memberships",
)


class LegislatureRecords(BaseModel):
    """A legislature's Organizations and their Posts, each in display order."""

    model_config = ConfigDict(frozen=True)

    organizations: list[Organization]
    posts: list[Post]


def _observed_at(openstates_source: Source):
    if openstates_source.retrieval_date is None:
        raise ValueError("the Open States source requires retrieval_date")
    return openstates_source.retrieval_date


def _posts(
    chamber: OpenStatesChamber,
    matches: LegislativeDistrictMatches,
    *,
    organization: Organization,
    sources: list[Source],
    openstates_source: Source,
) -> list[Post]:
    observed_at = _observed_at(openstates_source)
    sourcing = Sourcing()
    for path in POST_FIELDS:
        for source in sources:
            sourcing.add(path, source)
    return [
        Post(
            organization_id=organization.ocdid,
            label=entry.name,
            role=entry.title,
            classification=PostClassificationEnum.DISTRICT,
            division_id=match.validation.canonical_ocdid,
            maximum_memberships=entry.seats,
            sourcing=sourcing.model_copy(deep=True),
            accurate_asof=observed_at,
            created_at=observed_at,
            updated_at=observed_at,
        )
        for match in matches.matched
        if match.chamber_type == chamber.chamber_type
        for entry in match.districts
    ]


def _organization(
    *,
    name: str,
    classification: OrganizationClassificationEnum,
    jurisdiction_id: str,
    parent_id: str | None,
    openstates_id: str,
    total_seats: int,
    openstates_source: Source,
) -> Organization:
    observed_at = _observed_at(openstates_source)
    sourcing = Sourcing()
    for path in (
        "name",
        "classification",
        "jurisdiction_id",
        *(("parent_id",) if parent_id is not None else ()),
        "total_seats",
        f"identifiers.{OPENSTATES_AUTHORITY}.{OPENSTATES_ID_TYPE}",
    ):
        sourcing.add(path, openstates_source)
    return Organization(
        jurisdiction_id=jurisdiction_id,
        parent_id=parent_id,
        name=name,
        classification=classification,
        identifiers=[
            Identifier(
                authority=OPENSTATES_AUTHORITY,
                id_type=OPENSTATES_ID_TYPE,
                value=openstates_id,
            )
        ],
        total_seats=total_seats,
        sourcing=sourcing,
        accurate_asof=observed_at,
        created_at=observed_at,
        updated_at=observed_at,
    )


def build_legislature_organizations(
    legislature: OpenStatesLegislature,
    matches: LegislativeDistrictMatches,
    *,
    openstates_source: Source,
    seated: LegislativeSeats | None = None,
) -> LegislatureRecords:
    """The Organizations of ``legislature`` and their Posts, each in display order.

    Each Organization and Post is cited to ``openstates_source``; a Post of a
    chamber listed in ``seated`` is also cited to that listing's source.
    """
    seated = seated or LegislativeSeats()

    def post_sources(chamber: OpenStatesChamber) -> list[Source]:
        listing = seated.for_chamber(legislature.state, chamber.chamber_type)
        return [openstates_source, *((listing.source,) if listing else ())]

    if legislature.unicameral:
        (chamber,) = legislature.chambers
        body = _organization(
            name=legislature.name,
            classification=OrganizationClassificationEnum.LEGISLATURE,
            jurisdiction_id=legislature.jurisdiction_id,
            parent_id=None,
            openstates_id=legislature.organization_id,
            total_seats=chamber.seats,
            openstates_source=openstates_source,
        )
        organizations = [body]
        posts = _posts(
            chamber,
            matches,
            organization=body,
            sources=post_sources(chamber),
            openstates_source=openstates_source,
        )
    else:
        body = _organization(
            name=legislature.name,
            classification=OrganizationClassificationEnum.LEGISLATURE,
            jurisdiction_id=legislature.jurisdiction_id,
            parent_id=None,
            openstates_id=legislature.organization_id,
            total_seats=sum(chamber.seats for chamber in legislature.chambers),
            openstates_source=openstates_source,
        )
        organizations = [body]
        posts = []
        for chamber in legislature.chambers:
            organization = _organization(
                name=chamber.name,
                classification=CHAMBER_CLASSIFICATIONS[chamber.chamber_type],
                jurisdiction_id=legislature.jurisdiction_id,
                parent_id=body.ocdid,
                openstates_id=chamber.organization_id,
                total_seats=chamber.seats,
                openstates_source=openstates_source,
            )
            organizations.append(organization)
            posts += _posts(
                chamber,
                matches,
                organization=organization,
                sources=post_sources(chamber),
                openstates_source=openstates_source,
            )
    return LegislatureRecords(
        organizations=in_display_order(organizations),
        posts=posts_in_display_order(organizations, posts),
    )
