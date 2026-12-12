"""Checks every record this pipeline writes must pass."""

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

from civic_schemas.shared.record import Record
from src.models.shared.fields import narrowed
from src.models.shared.source import Sourcing

#: The config every pipeline model sets: unknown keys are rejected.
FORBID_EXTRA = ConfigDict(extra="forbid")


class PipelineRecord(BaseModel):
    """Pipeline rule for a civic_schemas record: every sourcing path, and
    every review's ``field``, names a field the record has.

    List it first, ahead of the schema record, e.g.
    ``class Division(PipelineRecord, civic_schemas.division.Division)``. It
    carries no fields, so the schema record's fields keep their types and
    order; a pipeline record re-declares ``updated_at`` (never None, stamped
    with the current time by default), and ``identifiers``, ``sourcing``, and
    ``reviews`` with strict types, using the field helpers in this module.

    A pipeline record sets ``model_config = FORBID_EXTRA`` in its own body:
    pydantic merges base configs left to right, so the schema record's
    ``extra="allow"`` would override a setting made here.
    """

    @model_validator(mode="after")
    def check_field_paths(self) -> "PipelineRecord":
        self.sourcing.check_paths(type(self))  # type: ignore[attr-defined]
        for review in self.reviews:  # type: ignore[attr-defined]
            review.check_path(type(self))
        return self


def updated_at_field() -> Any:
    """``updated_at`` re-declared as never None, defaulting to the current UTC time."""
    return narrowed(Record, "updated_at", default_factory=lambda: datetime.now(UTC))


def identifiers_field(model: type[Record]) -> Any:
    """``identifiers`` re-declared with strict entries, keeping ``model``'s description."""
    return narrowed(model, "identifiers", default=None)


def sourcing_field() -> Any:
    """``sourcing`` re-declared with strict sources."""
    return narrowed(Record, "sourcing", default_factory=Sourcing)


def reviews_field() -> Any:
    """``reviews`` re-declared with strict review notes."""
    return narrowed(Record, "reviews", default_factory=list)
