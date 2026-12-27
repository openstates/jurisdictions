"""Organizations established by a Jurisdiction's charter or statute.

The bodies of a government (council, board, commission) are stable data this
pipeline populates on ``Jurisdiction.organizations``. Both Jurisdiction
builders take them from ``resolve_organizations``, which writes each body
listed for the Jurisdiction in ``config/governing_bodies.yaml`` (see
``src.sources.governing_bodies``). Every field written is cited to every
source of the body's entry, and the Organization is dated by the latest of
those sources. The owning Jurisdiction fills in each organization's and
post's ids and links.

Organizations and their posts are returned in display order (see
``src.administrative_ordering``), so every Jurisdiction file lists them that
way.
"""

from src.administrative_ordering import in_display_order
from src.models.organization import Organization
from src.models.shared.source import Sourcing
from src.sources.governing_bodies import (
    GoverningBodies,
    GoverningBody,
    load_governing_bodies,
)


def _organization(body: GoverningBody) -> Organization:
    observed_at = max(source.retrieval_date for source in body.sources)
    sourcing = Sourcing()
    paths = ["name", "classification", "jurisdiction_id"]
    if body.total_seats is not None:
        paths.append("total_seats")
    if body.term_rules is not None:
        paths.append("term_rules")
    for path in paths:
        for source in body.sources:
            sourcing.add(path, source)
    return Organization(
        jurisdiction_id=body.jurisdiction,
        name=body.name,
        classification=body.classification,
        total_seats=body.total_seats,
        term_rules=body.term_rules,
        sourcing=sourcing,
        accurate_asof=observed_at,
        created_at=observed_at,
        updated_at=observed_at,
    )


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
