import typing
from datetime import UTC, datetime

import pytest
from pydantic import BaseModel, RootModel, ValidationError

from civic_schemas import division, jurisdiction, organization
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.record import Record
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization


def _reachable_models(model: type[BaseModel]) -> set[type[BaseModel]]:
    found: set[type[BaseModel]] = set()

    def walk(annotation: object) -> None:
        for arg in typing.get_args(annotation):
            walk(arg)
        if (
            isinstance(annotation, type)
            and issubclass(annotation, BaseModel)
            and annotation not in found
        ):
            found.add(annotation)
            for field in annotation.model_fields.values():
                walk(field.annotation)

    walk(model)
    return found


@pytest.mark.parametrize(
    "record", [Division, Jurisdiction, Organization], ids=lambda cls: cls.__name__
)
def test_every_typed_model_in_a_pipeline_record_rejects_unknown_keys(record) -> None:
    """Metadata is the one open model: any keys are allowed there by design."""
    lenient = sorted(
        model.__qualname__
        for model in _reachable_models(record)
        if not issubclass(model, (RootModel, Metadata))
        and model.model_config.get("extra") != "forbid"
    )

    assert lenient == []


@pytest.mark.parametrize(
    "record", [Division, Jurisdiction, Organization], ids=lambda cls: cls.__name__
)
def test_pipeline_record_sets_forbid_in_its_own_body(record) -> None:
    assert record.__dict__["model_config"]["extra"] == "forbid"


AS_OF = datetime(2026, 1, 1, tzinfo=UTC)
MINIMAL = {
    Division: {
        "ocdid": "ocd-division/country:us/state:ca/place:sausalito",
        "country": "us",
        "display_name": "Sausalito",
        "accurate_asof": AS_OF,
        "created_at": AS_OF,
    },
    Jurisdiction: {
        "ocdid": "ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        "name": "City of Sausalito",
        "classification": "government",
        "accurate_asof": AS_OF,
        "created_at": AS_OF,
    },
    Organization: {
        "jurisdiction_id": "ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        "name": "Sausalito City Council",
        "created_at": AS_OF,
    },
}
REVIEW = {
    "kind": "issue",
    "description": "Check this value.",
    "reviewer": "civicpatch",
    "reviewer_type": "programmatically_generated",
    "created_at": AS_OF,
}


@pytest.mark.parametrize("record", list(MINIMAL), ids=lambda cls: cls.__name__)
def test_pipeline_record_accepts_review_paths_it_has(record) -> None:
    reviews = [{**REVIEW, "field": "identifiers.census.geoid"}, REVIEW]

    record(**MINIMAL[record], reviews=reviews)


@pytest.mark.parametrize("record", list(MINIMAL), ids=lambda cls: cls.__name__)
def test_pipeline_record_rejects_review_paths_it_does_not_have(record) -> None:
    reviews = [{**REVIEW, "field": "my_app_color"}]

    with pytest.raises(ValidationError, match="my_app_color"):
        record(**MINIMAL[record], reviews=reviews)


@pytest.mark.parametrize(
    "record", [Division, Jurisdiction, Organization], ids=lambda cls: cls.__name__
)
def test_pipeline_record_defaults_updated_at_to_now(record) -> None:
    field = record.model_fields["updated_at"]
    before = datetime.now(UTC)

    value = field.get_default(call_default_factory=True)

    assert field.annotation is datetime
    assert value.tzinfo is UTC
    assert before <= value <= datetime.now(UTC)
    assert field.description == Record.model_fields["updated_at"].description


@pytest.mark.parametrize(
    ("record", "published"),
    [
        (Division, division.Division),
        (Jurisdiction, jurisdiction.Jurisdiction),
        (Organization, organization.Organization),
    ],
    ids=lambda cls: cls.__name__,
)
def test_pipeline_record_keeps_the_published_field_order(record, published) -> None:
    assert record.list_fields() == published.list_fields()
