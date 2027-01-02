"""Rules a Post must pass to be written by this pipeline."""

from datetime import UTC, datetime

import pytest
import yaml
from pydantic import ValidationError

from civic_schemas import post
from civic_schemas.organization import organization_id, organization_ocdid
from civic_schemas.post import post_id
from src.models.post import Post, Term
from src.models.shared.contact import ContactDetail
from src.models.shared.identifiers import Identifier

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
SAUSALITO = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
COUNCIL = organization_id(SAUSALITO, "Sausalito City Council")
VALUES = {
    "created_at": CREATED_AT,
    "organization_id": organization_ocdid(COUNCIL),
    "label": "Mayor",
    "classification": "at_large",
}
CITY_SITE = {
    "slug": "city_of_sausalito",
    "source_name": "City of Sausalito",
    "source_type": "human_researched",
    "license": "unknown",
    "source_url": "https://www.sausalito.gov/",
}


def _cites(path: str) -> dict:
    return {"sources": {"city_of_sausalito": CITY_SITE}, "fields": {path: ["city_of_sausalito"]}}


def test_pipeline_post_is_a_schema_post() -> None:
    assert isinstance(Post.model_validate(VALUES), post.Post)


def test_pipeline_district_post_requires_a_division() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post.model_validate({**VALUES, "label": "District 1", "classification": "district"})


def test_pipeline_post_names_its_division_by_ocd_id() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post.model_validate(
            {
                **VALUES,
                "label": "District 1",
                "classification": "district",
                "division_id": "6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60",
            }
        )


def test_pipeline_post_rejects_unknown_fields() -> None:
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
        Post.model_validate({**VALUES, "classification": None})


def test_pipeline_post_requires_created_at_and_its_organization() -> None:
    assert Post.model_fields["created_at"].is_required()
    assert Post.model_fields["organization_id"].is_required()
    with pytest.raises(ValidationError, match="organization_id"):
        Post.model_validate({key: value for key, value in VALUES.items() if key != "organization_id"})


def test_pipeline_post_derives_its_id_and_ocdid() -> None:
    seat = Post.model_validate(VALUES)
    assert seat.id == post_id(COUNCIL, "Mayor")
    assert seat.ocdid == f"ocd-post/{seat.id}"


def test_pipeline_post_names_its_organization_by_ocd_id() -> None:
    with pytest.raises(ValidationError, match="organization_id"):
        Post.model_validate({**VALUES, "organization_id": str(COUNCIL)})


def test_a_stale_post_id_is_recorded_on_the_post() -> None:
    seat = Post.model_validate({**VALUES, "id": "6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60"})
    [review] = seat.reviews
    assert review.field == "id"


def test_pipeline_post_sourcing_rejects_unknown_paths() -> None:
    with pytest.raises(ValidationError, match="not_a_field"):
        Post.model_validate({**VALUES, "sourcing": _cites("not_a_field")})


def test_pipeline_post_sourcing_rejects_a_missing_identifier() -> None:
    with pytest.raises(ValidationError, match="identifiers.example.office"):
        Post.model_validate({**VALUES, "sourcing": _cites("identifiers.example.office")})


def test_strict_post_keeps_the_schema_field_order() -> None:
    assert list(Post.model_fields) == list(post.Post.model_fields)


def test_post_loads_from_its_own_yaml_file(tmp_path) -> None:
    seat = Post.model_validate({**VALUES, "sourcing": _cites("label")})
    path = tmp_path / "sausalito_city_council_mayor.yaml"
    path.write_text(yaml.safe_dump(seat.model_dump(mode="json")))

    assert Post.load_post(path) == seat
