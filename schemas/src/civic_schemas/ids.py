"""Deterministic UUID5 identifiers for records.

A record's identifier is ``uuid5(NAMESPACE_URL, key)``: a one-way hash of a
stable key, such as an OCDid. The same key always yields the same identifier,
and no mutable fact about the record (timestamps, website, geometry,
provenance) affects it.
"""

from uuid import NAMESPACE_URL, UUID, uuid5


def generate_id(key: str) -> UUID:
    """Return the UUID5 identifier for a stable key, such as an OCDid."""
    return uuid5(NAMESPACE_URL, key)
