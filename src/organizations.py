"""Organizations and seats established by a Jurisdiction's charter or statute.

The bodies of a government (council, board, standing committees) and their
seats (Posts) are stable data this pipeline populates on
``Jurisdiction.organizations``. Both Jurisdiction builders take them from
``resolve_organizations``, so connecting a charter source means implementing
that one function. The owning Jurisdiction fills in each organization's and
post's ids and links.

Organizations and their posts are returned in display order (see
``src.administrative_ordering``), so every Jurisdiction file lists them that
way.
"""

from src.administrative_ordering import in_display_order
from src.models.organization import Organization


def _charter_organizations(jurisdiction_ocdid: str) -> list[Organization]:
    """The organizations a charter or statute establishes for ``jurisdiction_ocdid``.

    No charter source is connected yet, so this is empty for every
    jurisdiction.
    """
    return []


def resolve_organizations(jurisdiction_ocdid: str) -> list[Organization]:
    """Return the organizations, with their posts, for ``jurisdiction_ocdid``, in display order."""
    return in_display_order(_charter_organizations(jurisdiction_ocdid))
