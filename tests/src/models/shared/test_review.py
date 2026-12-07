from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from src.models.organization import Organization
from src.models.person import Person
from src.models.shared.record import SHARED_FIELDS
from src.models.shared.review import Review, ReviewKind
from src.models.shared.source import SourceType

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def _review(**overrides) -> Review:
    values = {
        "kind": "issue",
        "code": "geoid_mismatch",
        "text": "Census GEOID differs from the OCD master list.",
        "reviewer": "civicpatch",
        "reviewer_type": "programmatically_generated",
        "created_at": CREATED_AT,
    }
    values.update(overrides)
    return Review.model_validate(values)


def test_review_records_who_gave_it_and_how() -> None:
    review = _review()

    assert review.kind is ReviewKind.ISSUE
    assert review.reviewer == "civicpatch"
    assert review.reviewer_type is SourceType.SCRAPED
    assert review.resolved_at is None


@pytest.mark.parametrize("kind", ["issue", "warning", "comment"])
def test_review_kinds(kind: str) -> None:
    assert _review(kind=kind).kind.value == kind


def test_ai_generated_comment() -> None:
    review = _review(
        kind="comment",
        code=None,
        text="Two Wikipedia pages match this name.",
        reviewer="claude",
        reviewer_type="ai_generated",
    )

    assert review.reviewer_type is SourceType.AI


def test_review_needs_a_code_or_text() -> None:
    with pytest.raises(ValidationError, match="code or text"):
        _review(code=None, text=None)


def test_reviewer_is_required() -> None:
    with pytest.raises(ValidationError, match="reviewer"):
        Review.model_validate(
            {
                "kind": "comment",
                "text": "Looks right.",
                "reviewer_type": "human_researched",
                "created_at": CREATED_AT,
            }
        )


def test_resolved_at_cannot_precede_created_at() -> None:
    with pytest.raises(ValidationError, match="resolved_at"):
        _review(resolved_at=datetime(2025, 1, 1, tzinfo=UTC))


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        _review(severity="high")


def test_records_carry_reviews_before_metadata() -> None:
    assert SHARED_FIELDS == ("sourcing", "reviews", "metadata")
    person = Person(
        created_at=CREATED_AT,
        legal_name="Jane Marie Doe",
        id_state="wa",
        name="Jane Doe",
        reviews=[
            _review(
                kind="comment", code=None, text="Checked against the clerk's roster."
            )
        ],
    )

    keys = list(person.model_dump())
    assert keys[-3:] == ["sourcing", "reviews", "metadata"]
    assert person.reviews[0].kind is ReviewKind.COMMENT


def test_reviews_default_to_empty_and_round_trip() -> None:
    organization = Organization(created_at=CREATED_AT, name="Seattle City Council")
    assert organization.reviews == []

    reviewed = organization.model_copy(update={"reviews": [_review()]})
    restored = Organization.model_validate(reviewed.model_dump(mode="json"))
    assert restored.reviews == reviewed.reviews
