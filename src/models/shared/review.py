"""Review notes as this pipeline writes them.

Unknown keys are rejected, and every review names who gave it, how it was
produced, and when.
"""

from pydantic import ConfigDict

from civic_schemas.shared import review
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.source import SourceType
from src.models.shared.fields import narrowed


class Review(review.Review):
    model_config = ConfigDict(extra="forbid")

    reviewer: str = narrowed(review.Review, "reviewer")
    reviewer_type: SourceType = narrowed(review.Review, "reviewer_type")
    created_at: CivicDateTime = narrowed(review.Review, "created_at")
