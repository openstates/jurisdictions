"""Deterministic UUID5 identifiers for records.

A record's identifier is ``uuid5(NAMESPACE_URL, key)``: a one-way hash of a
stable key, such as an OCDid. The same key always yields the same identifier,
and no mutable fact about the record (timestamps, website, geometry,
provenance) affects it.

Key parts are normalized before hashing, so values that differ only in how
they are written give the same id:

- text (names, labels) is Unicode NFC, trimmed, with runs of whitespace
  collapsed, and lowercased (``key_text``);
- times are converted to UTC at second precision (``key_time``);
- a link to a Division or Jurisdiction by OCD ID is replaced by the id that
  OCD ID gives, so a link by OCD ID and a link by id give the same key
  (``key_link``).
"""

import unicodedata
from datetime import UTC, date, datetime
from uuid import NAMESPACE_URL, UUID, uuid5


def generate_id(key: str) -> UUID:
    """Return the UUID5 identifier for a stable key, such as an OCDid."""
    return uuid5(NAMESPACE_URL, key)


def key_text(text: str | None) -> str:
    """Text as it appears in an id key: NFC, trimmed, single-spaced, lowercase."""
    if text is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def key_time(value: datetime | date | None) -> str:
    """A date or time as it appears in an id key: UTC, to the second."""
    if value is None:
        return ""
    if not isinstance(value, datetime):
        return value.isoformat()
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def key_link(value: str | UUID | None) -> str:
    """A link as it appears in an id key: the target's id.

    An OCD ID is replaced by the id it gives (``generate_id(ocdid)``), so a
    link written either way gives the same key.
    """
    if value is None:
        return ""
    if isinstance(value, UUID):
        return str(value)
    if value.startswith("ocd-"):
        return str(generate_id(value))
    return str(UUID(value))
