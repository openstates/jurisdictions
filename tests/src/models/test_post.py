import pytest
from pydantic import ValidationError

from civic_schemas import post
from src.models.post import Post, Term
from src.models.shared.contact import ContactDetail
from src.models.shared.identifiers import Identifier

VALUES = {"label": "Mayor", "classification": "at_large"}


def test_pipeline_district_post_requires_a_division() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post(label="District 1", classification="district")


def test_pipeline_post_names_its_division_by_ocd_id() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post(
            label="District 1",
            classification="district",
            division_id="6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60",
        )


def test_pipeline_post_rejects_unknown_fields() -> None:
    assert issubclass(Post, post.Post)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Post.model_validate({**VALUES, "unexpected": "value"})


def test_pipeline_term_rejects_unknown_fields() -> None:
    assert issubclass(Term, post.Term)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Term.model_validate({"length_years": 4, "rules": "four-year terms"})


def test_pipeline_post_holds_pipeline_nested_models() -> None:
    seat = Post.model_validate(
        {
            **VALUES,
            "term": {"length_years": 4},
            "contact_details": [{"type": "email", "value": "mayor@example.gov"}],
            "identifiers": [
                {"authority": "example", "id_type": "office", "value": "001"}
            ],
        }
    )

    assert type(seat.term) is Term
    assert type(seat.contact_details[0]) is ContactDetail
    assert type(seat.identifiers.get("office", authority="example")) is Identifier


def test_pipeline_post_requires_a_classification() -> None:
    with pytest.raises(ValidationError, match="classification"):
        Post(label="Mayor")
