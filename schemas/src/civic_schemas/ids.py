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
  OCD ID gives, and a link to any other record by OCD ID by the id it ends
  with, so a link by OCD ID and a link by id give the same key
  (``key_link``).

A record whose id is derived also has an OCD ID, ``ocd-<type>/<id>``
(``record_ocdid``). The prefix marks an id that the model derived and that
any application can derive again from the same fields. A record whose id is
random has no OCD ID.
"""

import unicodedata
from datetime import UTC, date, datetime
from uuid import NAMESPACE_URL, UUID, uuid5

#: The OCD ID type of each model whose OCD ID is ``ocd-<type>/<id>``: the
#: model's name in snake case, with every contest type sharing ``contest``.
RECORD_OCDID_TYPES = frozenset(
    {
        "organization",
        "post",
        "person",
        "membership",
        "legislative_session",
        "election",
        "contest",
        "candidacy",
        "contest_result",
        "event",
        "motion",
        "vote_event",
        "vote",
        "speech",
    }
)

_UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def record_ocdid(ocdid_type: str, record_id: UUID) -> str:
    """The OCD ID of a record whose id was derived: ``ocd-<type>/<id>``."""
    if ocdid_type not in RECORD_OCDID_TYPES:
        raise ValueError(f"{ocdid_type!r} is not a record OCD ID type")
    return f"ocd-{ocdid_type}/{record_id}"


def record_ocdid_pattern(ocdid_type: str) -> str:
    """The pattern an OCD ID of the given record type matches."""
    return rf"^ocd-{ocdid_type}/{_UUID_PATTERN}$"


def parse_record_ocdid(value: str) -> tuple[str, UUID] | None:
    """The type and id of a record OCD ID, or None when ``value`` is not one."""
    prefix, separator, rest = value.partition("/")
    ocdid_type = prefix.removeprefix("ocd-")
    if not separator or ocdid_type == prefix or ocdid_type not in RECORD_OCDID_TYPES:
        return None
    try:
        record_id = UUID(rest)
    except ValueError:
        return None
    if str(record_id) != rest:
        return None
    return ocdid_type, record_id


def linked_id(value: str | UUID | None) -> UUID | None:
    """The id of the record a link names, whether the link is an OCD ID or an id."""
    if value is None:
        return None
    return UUID(key_link(value))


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

    A record OCD ID (``ocd-<type>/<id>``) is replaced by the id it ends
    with; a Division or Jurisdiction OCD ID by the id it gives
    (``generate_id(ocdid)``). A link written either way gives the same key.
    """
    if value is None:
        return ""
    if isinstance(value, UUID):
        return str(value)
    parsed = parse_record_ocdid(value)
    if parsed is not None:
        return str(parsed[1])
    if value.startswith("ocd-"):
        return str(generate_id(value))
    return str(UUID(value))
