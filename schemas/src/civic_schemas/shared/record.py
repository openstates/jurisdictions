"""Fields every top-level business record carries."""

from typing import Any, ClassVar

from pydantic import Field
from pydantic.json_schema import JsonSchemaMode

from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.mapping import AppMapping
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.review import Review
from civic_schemas.shared.source import Sourcing
from civic_schemas.shared.validity import WINDOW_FIELDS, ValidityWindow

#: Timestamps this base adds, written after the validity window.
TIMESTAMP_FIELDS = ("accurate_asof", "created_at", "updated_at", "deleted_at")

#: Fields this base adds, written last.
SHARED_FIELDS = ("identifiers", "sourcing", "reviews", "metadata")


class Record(ValidityWindow, AppMapping):
    """Base for top-level business records: validity window, timestamps, identifiers, provenance, reviews, and metadata.

    Pydantic places inherited fields first; serialization writes the
    record's own fields first, then ``valid_from`` and ``valid_to``, then
    ``TIMESTAMP_FIELDS``, then ``SHARED_FIELDS``, so every record ends with
    its external identifiers, provenance, reviews, and metadata.

    ``valid_from`` and ``valid_to`` are when the thing described existed
    (see ``ValidityWindow``). ``accurate_asof`` is when the record's facts
    were last checked and found correct; ``created_at``, ``updated_at``, and
    ``deleted_at`` describe the record itself. All four timestamps default to
    None, so building the same record twice gives equal records. An
    application that stamps records as it writes them can default
    ``created_at`` or ``updated_at`` to the current time in a subclass::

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

    @classmethod
    def model_json_schema(
        cls, *args: Any, mode: JsonSchemaMode = "validation", **kwargs: Any
    ) -> dict[str, Any]:
        """The record's JSON Schema, which describes both what it reads and what it writes.

        A record writes the fields it reads, only in a different order, so
        the validation schema is returned for either ``mode``.
        """
        return super().model_json_schema(*args, mode="validation", **kwargs)

    _trailing: ClassVar[tuple[str, ...]] = (*WINDOW_FIELDS, *TIMESTAMP_FIELDS)
    _last: ClassVar[tuple[str, ...]] = SHARED_FIELDS

    @classmethod
    def list_fields(cls) -> list[str]:
        """Field names in the order this record writes them, inherited fields included.

        A record's own fields come first, then its validity window, its
        timestamps, and the shared fields. Unknown keys a particular record
        holds are not listed; they are in its ``model_extra`` and are written
        just before the shared fields.
        """
        return cls._order(list(cls.model_fields))
