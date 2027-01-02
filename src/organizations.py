"""Organizations established by a Jurisdiction's charter or statute.

The bodies of a government (council, board, commission) are stable data this
pipeline writes as Organization records, each naming its Jurisdiction in
``jurisdiction_id``. ``resolve_organizations`` writes each body listed for
the Jurisdiction in ``config/governing_bodies.yaml`` (see
``src.sources.governing_bodies``). Every field written is cited to every
source of the body's entry, except the body's website and contact details,
each cited to its own source. The body's listed pages, such as its member
roster and meeting calendar, are its ``metadata.urls`` in the listed order,
each cited to its own source. The Organization is dated by the latest of
those sources. Each Organization derives its own id and OCD ID from its
Jurisdiction's OCD ID and its name.

``resolve_posts`` writes each seat listed for a body as a Post naming the
Organization by its OCD ID. Every field of the seat is cited to every source
of the body's entry, and the Post is dated by the latest of those sources.

Organizations and Posts are returned in display order (see
``src.administrative_ordering``).
"""

from collections.abc import Sequence

from civic_schemas.jurisdiction import URLObject
from civic_schemas.shared.metadata import Metadata
from src.administrative_ordering import in_display_order, posts_in_display_order
from src.models.organization import Organization
from src.models.post import Post
from src.models.shared.contact import ContactDetail
from src.models.shared.source import Sourcing
from src.sources.governing_bodies import (
    GoverningBodies,
    GoverningBody,
    ListedPost,
    load_governing_bodies,
)


def _organization(body: GoverningBody) -> Organization:
    observed_at = max(
        source.retrieval_date
        for source in [
            *body.sources,
            *(page.source for page in body.urls),
            *([body.url.source] if body.url is not None else []),
            *(contact.source for contact in body.contact_details),
        ]
    )
    sourcing = Sourcing()
    paths = ["name", "classification", "jurisdiction_id"]
    if body.total_seats is not None:
        paths.append("total_seats")
    if body.term_rules is not None:
        paths.append("term_rules")
    for path in paths:
        for source in body.sources:
            sourcing.add(path, source)
    if body.url is not None:
        sourcing.add("url", body.url.source)
    for contact in body.contact_details:
        sourcing.add("contact_details", contact.source)
    metadata = None
    if body.urls:
        metadata = Metadata(
            urls=[
                URLObject(url_type=page.url_type, url=page.url).model_dump(mode="json")
                for page in body.urls
            ]
        )
        for page in body.urls:
            sourcing.add("metadata.urls", page.source)
    return Organization(
        jurisdiction_id=body.jurisdiction,
        name=body.name,
        classification=body.classification,
        total_seats=body.total_seats,
        term_rules=body.term_rules,
        url=str(body.url.url) if body.url is not None else None,
        contact_details=[
            ContactDetail(type=contact.type, value=contact.value, label=contact.label)
            for contact in body.contact_details
        ],
        metadata=metadata,
        sourcing=sourcing,
        accurate_asof=observed_at,
        created_at=observed_at,
        updated_at=observed_at,
    )


def _post(organization: Organization, body: GoverningBody, seat: ListedPost) -> Post:
    observed_at = max(source.retrieval_date for source in body.sources)
    paths = ["organization_id", "label"]
    if seat.other_labels:
        paths.append("other_labels")
    if seat.role is not None:
        paths.append("role")
    paths.append("classification")
    if seat.division_id is not None:
        paths.append("division_id")
    paths.append("maximum_memberships")
    if seat.concurrent:
        paths.append("concurrent")
    if seat.selection is not None:
        paths.append("selection")
    if seat.is_partisan is not None:
        paths.append("is_partisan")
    sourcing = Sourcing()
    for path in paths:
        for source in body.sources:
            sourcing.add(path, source)
    return Post(
        organization_id=organization.ocdid,
        label=seat.label,
        other_labels=list(seat.other_labels),
        role=seat.role,
        classification=seat.classification,
        division_id=seat.division_id,
        maximum_memberships=seat.maximum_memberships,
        concurrent=seat.concurrent,
        selection=seat.selection,
        is_partisan=seat.is_partisan,
        sourcing=sourcing,
        accurate_asof=observed_at,
        created_at=observed_at,
        updated_at=observed_at,
    )


def resolve_posts(
    organizations: Sequence[Organization],
    *,
    governing_bodies: GoverningBodies | None = None,
) -> list[Post]:
    """Return the seats listed for ``organizations``, in display order.

    Each Organization is matched to its entry by Jurisdiction and name.
    ``governing_bodies`` defaults to ``config/governing_bodies.yaml``.
    """
    bodies = governing_bodies if governing_bodies is not None else load_governing_bodies()
    posts = [
        _post(organization, body, seat)
        for organization in organizations
        for body in bodies.for_jurisdiction(str(organization.jurisdiction_id))
        if body.name == organization.name
        for seat in body.posts
    ]
    return posts_in_display_order(organizations, posts)


def resolve_organizations(
    jurisdiction_ocdid: str,
    *,
    governing_bodies: GoverningBodies | None = None,
) -> list[Organization]:
    """Return the organizations of ``jurisdiction_ocdid``, in display order.

    ``governing_bodies`` defaults to ``config/governing_bodies.yaml``.
    """
    bodies = governing_bodies if governing_bodies is not None else load_governing_bodies()
    return in_display_order(
        [_organization(body) for body in bodies.for_jurisdiction(jurisdiction_ocdid)]
    )
