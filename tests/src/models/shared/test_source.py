import pytest
from pydantic import ValidationError

from civic_schemas.shared import source
from src.models.shared.source import Source, Sourcing

CENSUS = {
    "source_name": "census",
    "source_type": "human_researched",
    "source_url": "https://www.census.gov/",
}


def test_pipeline_source_rejects_unknown_fields() -> None:
    assert issubclass(Source, source.Source)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Source.model_validate({**CENSUS, "unexpected": "value"})


def test_pipeline_sourcing_holds_pipeline_sources() -> None:
    sourcing = Sourcing.model_validate(
        {"sources": {"census": CENSUS}, "fields": {"name": ["census"]}}
    )

    assert type(sourcing.sources["census"]) is Source


def test_pipeline_sourcing_rejects_unknown_fields_on_a_source() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Sourcing.model_validate(
            {
                "sources": {"census": {**CENSUS, "unexpected": "value"}},
                "fields": {"name": ["census"]},
            }
        )


def test_pipeline_sourcing_rejects_a_source_no_field_cites() -> None:
    with pytest.raises(ValidationError, match="are not cited by any field"):
        Sourcing.model_validate({"sources": {"census": CENSUS}, "fields": {}})
