"""Review notes on a record: issues, warnings, and comments, and who gave them."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.shared.source import SourceType


class ReviewKind(str, Enum):
    """What a review note is."""

    ISSUE = (
        "issue"  # a problem with the record that needs a fix, e.g. an OCD ID collision
    )
    WARNING = "warning"  # something a user of the record should know, e.g. data left incomplete
    COMMENT = "comment"  # a note on the record, e.g. how a value was checked


class Review(BaseModel):
    """One review note on a record, with who gave it and how it was produced.

    A review is about the record's data, not its provenance: where a value
    came from belongs in ``sourcing``. A note produced by a program or an AI
    model, rather than a person, says so in ``reviewer_type``.
    """

    model_config = ConfigDict(extra="forbid")

    kind: ReviewKind = Field(description="'issue', 'warning', or 'comment'.")
    code: str | None = Field(
        default=None,
        description="Short machine-readable reason, e.g. 'ocdid_collision', 'geoid_mismatch', 'no_wiki_match'.",
    )
    text: str | None = Field(default=None, description="The note, in plain text.")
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

    @model_validator(mode="after")
    def check_review(self) -> "Review":
        if self.code is None and self.text is None:
            raise ValueError("a review needs a code or text")
        if self.resolved_at is not None and self.resolved_at < self.created_at:
            raise ValueError("resolved_at cannot be before created_at")
        return self
