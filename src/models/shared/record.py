"""Checks every record this pipeline writes must pass."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator

from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.record import Record
from src.models.shared.fields import narrowed
from src.models.shared.review import Review
from src.models.shared.source import Sourcing

#: The config every pipeline model sets: unknown keys are rejected.
FORBID_EXTRA = ConfigDict(extra="forbid")

#: Who the pipeline names as the reviewer of the notes it adds itself.
PIPELINE_REVIEWER = "openstates/jurisdictions"


class PipelineRecord(BaseModel):
    """Pipeline rules for a civic_schemas record.

    Every sourcing path, and every review's ``field``, names a field the
    record has. An ``id`` that does not match the one the record's key
    fields give, on the record or on a nested Post, session, or
    relationship, is kept and recorded as an ``id_mismatch`` issue in
    ``reviews`` rather than rejected, so a maintainer can decide which
    records point at the old id.

    List it first, ahead of the schema record, e.g.
    ``class Division(PipelineRecord, civic_schemas.division.Division)``. It
    carries no fields, so the schema record's fields keep their types and
    order; a pipeline record re-declares ``created_at`` (required),
    ``updated_at`` (never None, stamped with the current time by default),
    and ``identifiers``, ``sourcing``, and ``reviews`` with strict types,
    using the field helpers in this module.

    A pipeline record sets ``model_config = FORBID_EXTRA`` in its own body:
    pydantic merges base configs left to right, so the schema record's
    ``extra="allow"`` would override a setting made here.
    """

    def on_id_mismatch(self, expected: UUID) -> None:
        self._review_id_mismatch("id", self.__dict__.get("id"), expected)

    def on_nested_id_mismatch(
        self, item: CivicModel, path: str, expected: UUID
    ) -> None:
        self._review_id_mismatch(f"{path}.id", item.__dict__.get("id"), expected)

    def _review_id_mismatch(
        self, field: str, given: UUID | None, expected: UUID
    ) -> None:
        reviews: list[Review] = self.reviews  # type: ignore[attr-defined]
        for review in reviews:
            if (
                review.code == "id_mismatch"
                and review.field == field
                and review.to_value == str(expected)
            ):
                return
        reviews.append(
            Review(
                kind="issue",
                code="id_mismatch",
                description=(
                    "The stored id does not match the id its key fields give. "
                    "Update the records that point at the old id, then replace it."
                ),
                field=field,
                from_value=str(given),
                to_value=str(expected),
                reviewer=PIPELINE_REVIEWER,
                reviewer_type="programmatically_generated",
                created_at=datetime.now(UTC),
            )
        )

    @model_validator(mode="after")
    def check_field_paths(self) -> "PipelineRecord":
        self.sourcing.check_paths(type(self))  # type: ignore[attr-defined]
        for review in self.reviews:  # type: ignore[attr-defined]
            review.check_path(type(self))
        return self


def created_at_field() -> Any:
    """``created_at`` re-declared as required."""
    return narrowed(Record, "created_at")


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
