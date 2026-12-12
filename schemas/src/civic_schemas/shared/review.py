"""Review notes on a record: issues, warnings, and comments, and who gave them."""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, HttpUrl, model_validator

from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.source import SourceType, _path_exists


class ReviewKind(str, Enum):
    """What a review note is."""

    ISSUE = (
        "issue"  # a problem with the record that needs a fix, e.g. an OCD ID collision
    )
    WARNING = "warning"  # something a user of the record should know, e.g. data left incomplete
    COMMENT = "comment"  # a note on the record, e.g. how a value was checked


class Review(CivicModel):
    """One review note on a record, with who gave it and how it was produced.

    A review is about the record's data, not its provenance: where a value
    came from belongs in ``sourcing``. A note produced by a program or an AI
    model, rather than a person, says so in ``reviewer_type``.
    """

    kind: ReviewKind = Field(description="'issue', 'warning', or 'comment'.")
    code: str | None = Field(
        default=None,
        description="Short machine-readable reason, e.g. 'ocdid_collision', 'geoid_mismatch', 'no_wiki_match'.",
    )
    description: str | None = Field(
        default=None, description="The note, in plain text."
    )
    field: str | None = Field(
        default=None,
        description="Dotted path of the field the note is about, in the form sourcing uses, e.g. 'name' or 'identifiers.census.geoid'; None when it is about the whole record.",
    )
    from_value: Any = Field(
        default=None,
        description="For a note proposing a change: the value as it is now. Any type, e.g. a string, number, list, or object.",
    )
    to_value: Any = Field(
        default=None,
        description="For a note proposing a change: the value it should become. Any type, e.g. a string, number, list, or object.",
    )
    url: HttpUrl | None = Field(
        default=None,
        description="Link to where the note is tracked or discussed, e.g. an issue, pull request, or discussion thread in a code repository.",
    )
    reviewer: str = Field(
        description="Who gave the review: a person's name or handle, an organization, or the program or AI model that produced it.",
    )
    reviewer_type: SourceType = Field(
        description="How the review was produced: human_researched, ai_generated, or programmatically_generated.",
    )
    created_at: datetime = Field(description="When the review was given.")
    resolved_at: datetime | None = Field(
        default=None,
        description="When the issue or warning was resolved; None while it is open.",
    )

    def check_path(self, model: type[BaseModel]) -> None:
        """Raise ValueError if ``field`` is set and ``model`` does not have it.

        Paths are checked the way ``Sourcing.check_paths`` checks them: a
        model that keeps unknown keys accepts any field name, and a path
        through a plain value (``name.first``) is rejected.
        """
        if self.field is not None and not _path_exists(model, self.field):
            raise ValueError(f"Review field {self.field!r} is not on {model.__name__}")

    @model_validator(mode="after")
    def check_review(self) -> "Review":
        if self.code is None and self.description is None:
            raise ValueError("a review needs a code or description")
        if self.resolved_at is not None and self.resolved_at < self.created_at:
            raise ValueError("resolved_at cannot be before created_at")
        return self
