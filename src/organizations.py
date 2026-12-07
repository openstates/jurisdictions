"""Organizations and seats established by a Jurisdiction's charter or statute.

The bodies of a government (council, board, standing committees) and their
seats (Posts) are stable data this pipeline populates on
``Jurisdiction.organizations``. Both Jurisdiction builders take them from
``resolve_organizations``, so connecting a charter source means implementing
that one function. The owning Jurisdiction fills in each organization's and
post's ids and links.
"""

from src.models.organization import Organization


def resolve_organizations(jurisdiction_ocdid: str) -> list[Organization]:
    """Return the organizations, with their posts, for ``jurisdiction_ocdid``.

    No charter source is connected yet, so this returns an empty list for
    every jurisdiction.
    """
    return []
