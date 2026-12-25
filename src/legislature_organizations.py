"""A state legislature as Organizations, with a Post for each seat.

A bicameral legislature is one Organization with its two chambers under it
(``parent_id``): the Senate classified ``upper`` and the House ``lower``. A
unicameral legislature, as Nebraska's, is one Organization that holds its
seats itself. Every one of them belongs to the state government Jurisdiction
Open States names.

Each Open States district paired with a Census district (see
``src.legislative_districts``) is a ``district`` Post of its chamber: its
label is the district's name, its ``role`` the member's title, its
``maximum_memberships`` the district's seat count (two for each Washington
House district), and its ``division_id`` the district's Division. A district
whose chamber elects designated seats gives one Post per seat, each naming
the one district (Idaho's ``1A`` and ``1B`` both represent ``sldl:1``). A
district that was not paired has no Post, but its seats still count in its
chamber's ``total_seats``.
"""

from __future__ import annotations

from uuid import UUID

from civic_schemas.organization import OrganizationClassificationEnum, organization_id
from civic_schemas.post import PostClassificationEnum, post_id
from src.administrative_ordering import in_display_order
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


def _posts(chamber: OpenStatesChamber, matches: LegislativeDistrictMatches) -> list[Post]:
    return [
        Post(
            label=entry.name,
            role=entry.title,
            classification=PostClassificationEnum.DISTRICT,
            division_id=match.validation.canonical_ocdid,
            maximum_memberships=entry.seats,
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
    parent_id: UUID | None,
    openstates_id: str,
    total_seats: int,
    posts: list[Post],
    post_sources: list[Source],
    openstates_source: Source,
) -> Organization:
    observed_at = openstates_source.retrieval_date
    if observed_at is None:
        raise ValueError("the Open States source requires retrieval_date")
    own_id = organization_id(jurisdiction_id, name, parent_id)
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
    for post in posts:
        for source in post_sources:
            sourcing.add(f"posts.{post_id(own_id, post.label)}", source)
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
        posts=posts,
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
) -> list[Organization]:
    """The Organizations of ``legislature``, with their Posts, in display order.

    Each Organization and Post is cited to ``openstates_source``; a Post of a
    chamber listed in ``seated`` is also cited to that listing's source.
    """
    seated = seated or LegislativeSeats()

    def post_sources(chamber: OpenStatesChamber) -> list[Source]:
        listing = seated.for_chamber(legislature.state, chamber.chamber_type)
        return [openstates_source, *((listing.source,) if listing else ())]

    if legislature.unicameral:
        (chamber,) = legislature.chambers
        return in_display_order(
            [
                _organization(
                    name=legislature.name,
                    classification=OrganizationClassificationEnum.LEGISLATURE,
                    jurisdiction_id=legislature.jurisdiction_id,
                    parent_id=None,
                    openstates_id=legislature.organization_id,
                    total_seats=chamber.seats,
                    posts=_posts(chamber, matches),
                    post_sources=post_sources(chamber),
                    openstates_source=openstates_source,
                )
            ]
        )

    body = _organization(
        name=legislature.name,
        classification=OrganizationClassificationEnum.LEGISLATURE,
        jurisdiction_id=legislature.jurisdiction_id,
        parent_id=None,
        openstates_id=legislature.organization_id,
        total_seats=sum(chamber.seats for chamber in legislature.chambers),
        posts=[],
        post_sources=[],
        openstates_source=openstates_source,
    )
    chambers = [
        _organization(
            name=chamber.name,
            classification=CHAMBER_CLASSIFICATIONS[chamber.chamber_type],
            jurisdiction_id=legislature.jurisdiction_id,
            parent_id=body.id,
            openstates_id=chamber.organization_id,
            total_seats=chamber.seats,
            posts=_posts(chamber, matches),
            post_sources=post_sources(chamber),
            openstates_source=openstates_source,
        )
        for chamber in legislature.chambers
    ]
    return in_display_order([body, *chambers])
