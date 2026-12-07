"""Fields every top-level business record carries."""

from datetime import UTC, datetime
from typing import Any

from pydantic import (
    BaseModel,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from src.models.shared.metadata import Metadata
from src.models.shared.review import Review
from src.models.shared.source import Sourcing

#: Timestamps this base adds, written after ``TIMESTAMP_ANCHOR`` when the
#: record has it, otherwise before ``SHARED_FIELDS``.
TIMESTAMP_FIELDS = ("created_at", "updated_at", "deleted_at")
TIMESTAMP_ANCHOR = "accurate_asof"

#: Fields this base adds, written after a record's own fields.
SHARED_FIELDS = ("sourcing", "reviews", "metadata")


class Record(BaseModel):
    """Base for top-level business records: timestamps, provenance, reviews, and metadata.

    Pydantic places inherited fields first; serialization moves
    ``TIMESTAMP_FIELDS`` after ``accurate_asof`` and ``SHARED_FIELDS`` after
    the record's own fields, so every record ends with its provenance,
    reviews, and metadata.
    """

    created_at: datetime = Field(
        description="When the record was first written in this repository. Set once and carried forward on every regeneration.",
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="When the record's content last changed. Regenerating an unchanged record keeps its value.",
    )
    deleted_at: datetime | None = Field(
        default=None,
        description="When the record was soft-deleted; None while it is current. Lets applications that keep deleted records mark them instead of removing them.",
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

    @model_validator(mode="after")
    def check_sourcing_paths(self) -> "Record":
        self.sourcing.check_paths(type(self))
        return self

    @model_serializer(mode="wrap")
    def shared_fields_last(self, handler: SerializerFunctionWrapHandler) -> Any:
        data = handler(self)
        if not isinstance(data, dict):
            return data
        order = _serialized_order(list(data))
        return {name: data[name] for name in order}

    @classmethod
    def field_order(cls) -> list[str]:
        """Field names in the order a serialized record lists them."""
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
