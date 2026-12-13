from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ConfigDict, ValidationError

from civic_schemas.division import Division
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.shared.record import SHARED_FIELDS
from civic_schemas.shared.review import Review, ReviewKind
from civic_schemas.shared.source import SourceType

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def _review(**overrides) -> Review:
    values = {
        "kind": "issue",
        "code": "geoid_mismatch",
        "description": "Census GEOID differs from the OCD master list.",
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


def test_review_field_path_is_optional() -> None:
    assert not Review.model_fields["field"].is_required()
    assert _review().field is None


@pytest.mark.parametrize("path", ["name", "identifiers.census.geoid", "metadata.population"])
def test_review_names_the_field_it_is_about(path) -> None:
    review = _review(field=path, from_value="old", to_value="new")

    assert review.field == path
    assert Review.model_validate(review.model_dump(mode="json")).field == path


@pytest.mark.parametrize(
    "path", [None, "display_name", "identifiers.census.geoid", "geometries.2024-01-01"]
)
def test_check_path_accepts_paths_the_record_has(path) -> None:
    _review(field=path).check_path(Division)


def test_check_path_rejects_a_path_through_a_plain_value() -> None:
    with pytest.raises(ValueError, match="display_name.first.*Division"):
        _review(field="display_name.first").check_path(Division)


def test_check_path_rejects_a_field_the_model_does_not_declare() -> None:
    with pytest.raises(ValueError, match="my_app_color.*Division"):
        _review(field="my_app_color").check_path(Division)


def test_check_path_accepts_any_key_under_metadata() -> None:
    _review(field="metadata.my_app_color").check_path(Division)


def test_check_path_rejects_unknown_fields_on_a_model_that_forbids_them() -> None:
    class StrictDivision(Division):
        model_config = ConfigDict(extra="forbid")

    with pytest.raises(ValueError, match="my_app_color.*StrictDivision"):
        _review(field="my_app_color").check_path(StrictDivision)


def test_review_field_path_precedes_the_values() -> None:
    names = Review.list_fields()

    assert names.index("field") < names.index("from_value") < names.index("to_value")


def test_review_declares_from_and_to_values_of_any_type() -> None:
    for name in ("from_value", "to_value"):
        assert Review.model_fields[name].annotation is Any
        assert not Review.model_fields[name].is_required()


def test_review_values_are_optional() -> None:
    review = _review()

    assert review.from_value is None
    assert review.to_value is None


@pytest.mark.parametrize(
    ("from_value", "to_value"),
    [
        ("Marin City CSD", "Marin City Community Services District"),
        (2993, 3012),
        (["at-large"], ["district 1", "district 2"]),
        ({"seats": 5}, {"seats": 7}),
        (None, "https://www.marincitycsd.org"),
    ],
)
def test_review_proposes_a_change_from_one_value_to_another(from_value, to_value) -> None:
    review = _review(kind="issue", from_value=from_value, to_value=to_value)

    restored = Review.model_validate(review.model_dump(mode="json"))

    assert (restored.from_value, restored.to_value) == (from_value, to_value)


def test_review_values_of_any_type_serialize_to_json() -> None:
    when = datetime(2026, 1, 1, tzinfo=UTC)

    dumped = _review(from_value=when, to_value=None).model_dump(mode="json")

    assert dumped["from_value"] == "2026-01-01T00:00:00Z"


def test_review_url_is_optional() -> None:
    assert _review().url is None


def test_review_links_to_where_it_is_tracked() -> None:
    link = "https://github.com/example/civic-data/issues/12"

    review = _review(url=link)

    assert str(review.url) == link
    assert review.model_dump(mode="json")["url"] == link


def test_review_url_must_be_a_url() -> None:
    with pytest.raises(ValidationError):
        _review(url="not a url")


def test_ai_generated_comment() -> None:
    review = _review(
        kind="comment",
        code=None,
        description="Two Wikipedia pages match this name.",
        reviewer="claude",
        reviewer_type="ai_generated",
    )

    assert review.reviewer_type is SourceType.AI


def test_review_needs_a_code_or_description() -> None:
    with pytest.raises(ValidationError, match="code or description"):
        _review(code=None, description=None)


def test_review_note_field_is_description() -> None:
    assert "description" in Review.model_fields
    assert "text" not in Review.model_fields


def test_reviewer_is_optional() -> None:
    review = Review.model_validate({"kind": "comment", "description": "Looks right."})
    assert review.reviewer is None
    assert review.created_at is None


def test_resolved_at_cannot_precede_created_at() -> None:
    with pytest.raises(ValidationError, match="resolved_at"):
        _review(resolved_at=datetime(2025, 1, 1, tzinfo=UTC))


def test_unknown_fields_are_kept() -> None:
    assert _review(severity="high").model_dump()["severity"] == "high"


def test_records_carry_reviews_before_metadata() -> None:
    assert SHARED_FIELDS == ("identifiers", "sourcing", "reviews", "metadata")
    person = Person(
        created_at=CREATED_AT,
        legal_name="Jane Marie Doe",
        id_state="wa",
        name="Jane Doe",
        reviews=[
            _review(
                kind="comment",
                code=None,
                description="Checked against the clerk's roster.",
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
