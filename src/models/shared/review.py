"""Review notes as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict

from civic_schemas.shared import review


class Review(review.Review):
    model_config = ConfigDict(extra="forbid")
