from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from civic_schemas.shared import review
from src.models.division import Division
from src.models.shared.review import Review

VALUES = {
    "kind": "issue",
    "code": "geoid_mismatch",
    "reviewer": "civicpatch",
    "reviewer_type": "programmatically_generated",
    "created_at": datetime(2026, 1, 1, tzinfo=UTC),
}


def test_pipeline_review_rejects_unknown_fields() -> None:
    assert issubclass(Review, review.Review)
    Review.model_validate(VALUES)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Review.model_validate({**VALUES, "unexpected": "value"})


def test_check_path_rejects_fields_a_pipeline_division_does_not_have() -> None:
    Review.model_validate({**VALUES, "field": "display_name"}).check_path(Division)

    with pytest.raises(ValueError, match="my_app_color"):
        Review.model_validate({**VALUES, "field": "my_app_color"}).check_path(Division)


@pytest.mark.parametrize("field", ["reviewer", "reviewer_type", "created_at"])
def test_pipeline_review_requires_who_how_and_when(field) -> None:
    values = dict(VALUES)
    del values[field]
    with pytest.raises(ValidationError, match=field):
        Review.model_validate(values)
