"""Fields every top-level business record carries."""

from typing import Any

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
)
from pydantic.json_schema import JsonSchemaMode

from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.mapping import AppMapping
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.review import Review
from civic_schemas.shared.source import Sourcing

#: Timestamps this base adds, written after ``TIMESTAMP_ANCHOR`` when the
#: record has it, otherwise before ``SHARED_FIELDS``.
TIMESTAMP_FIELDS = ("accurate_asof", "created_at", "updated_at", "deleted_at")
TIMESTAMP_ANCHOR = "valid_to"

#: Fields this base adds, written after a record's own fields.
SHARED_FIELDS = ("identifiers", "sourcing", "reviews", "metadata")


class Record(CivicModel, AppMapping):
    """Base for top-level business records: timestamps, identifiers, provenance, reviews, and metadata.

    Pydantic places inherited fields first; serialization moves
    ``TIMESTAMP_FIELDS`` after ``valid_to`` on records that have a validity
    window, otherwise after the record's own fields, and ``SHARED_FIELDS``
    after those, so every record ends with its external identifiers,
    provenance, reviews, and metadata.

    ``accurate_asof`` is when the record's facts were last checked and found
    correct; ``created_at``, ``updated_at``, and ``deleted_at`` describe the
    record itself. When the thing described existed is the ``valid_*``
    fields on models that have them. All four default to None, so building
    the same record twice gives equal records. An application that stamps
    records as it writes them can default ``created_at`` or ``updated_at``
    to the current time in a subclass::

        class MyDivision(Division):
            updated_at: CivicDateTime = Field(default_factory=lambda: datetime.now(UTC))

    Leave ``deleted_at`` at None and set it when the record is deleted.
    """

    accurate_asof: CivicDateTime | None = Field(
        default=None,
        description="When the record's facts were last checked and found correct, as an ISO 8601 date or datetime (e.g. '2025-05-01'). A check that finds nothing to change advances it and leaves updated_at alone. None when not recorded.",
    )
    created_at: CivicDateTime | None = Field(
        default=None,
        description="When the record was first created; None when not recorded. Set once and kept on later updates.",
    )
    updated_at: CivicDateTime | None = Field(
        default=None,
        description="When the record's content last changed; None when not recorded. Rewriting an unchanged record keeps its value.",
    )
    deleted_at: CivicDateTime | None = Field(
        default=None,
        description="When the record was soft-deleted; None while it is current. Lets applications that keep deleted records mark them instead of removing them.",
    )
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="Ids for this record in other systems, each an authority, an id type, and a value (e.g. authority 'census', id_type 'geoid').",
    )
    sourcing: Sourcing = Field(
        default_factory=Sourcing,
        description="Provenance for this record, indexed by dotted field path.",
    )
    reviews: list[Review] = Field(
        default_factory=list,
        description="Issues, warnings, and comments on this record, each with who gave it.",
    )
    metadata: Metadata | None = Field(
        default=None,
        description="Any other useful information that a researcher feels should be included.",
    )

    @model_serializer(mode="wrap")
    def shared_fields_last(self, handler: SerializerFunctionWrapHandler) -> Any:
        data = handler(self)
        if not isinstance(data, dict):
            return data
        order = _serialized_order(list(data))
        return {name: data[name] for name in order}

    @classmethod
    def model_json_schema(
        cls, *args: Any, mode: JsonSchemaMode = "validation", **kwargs: Any
    ) -> dict[str, Any]:
        """The record's JSON Schema, which describes both what it reads and what it writes.

        A record writes the fields it reads, only in a different order, so
        the validation schema is returned for either ``mode``.
        """
        return super().model_json_schema(*args, mode="validation", **kwargs)

    @classmethod
    def list_fields(cls) -> list[str]:
        """Field names in the order this record writes them, inherited fields included.

        A record's own fields come first, with its timestamps after
        ``valid_to`` when it has one, then the shared fields. Unknown
        keys a particular record holds are not listed; they are in its
        ``model_extra``.
        """
        return _serialized_order(list(cls.model_fields))


def _serialized_order(names: list[str]) -> list[str]:
    timestamps = [name for name in TIMESTAMP_FIELDS if name in names]
    shared = [name for name in SHARED_FIELDS if name in names]
    own = [name for name in names if name not in timestamps and name not in shared]
    if TIMESTAMP_ANCHOR in own:
        at = own.index(TIMESTAMP_ANCHOR) + 1
        own[at:at] = timestamps
    else:
        own.extend(timestamps)
    return [*own, *shared]
