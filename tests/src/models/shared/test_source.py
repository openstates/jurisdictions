import pytest
from pydantic import ValidationError

from civic_schemas.shared import source
from src.models.shared.source import Source, Sourcing

CENSUS = {
    "source_name": "census",
    "source_type": "human_researched",
    "source_url": "https://www.census.gov/",
    "license": "public-domain",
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


@pytest.mark.parametrize("field", ["source_url", "source_type"])
def test_pipeline_source_requires_a_url_and_type(field) -> None:
    values = {**CENSUS, "source_description": "Downloaded from the Census site."}
    del values[field]
    with pytest.raises(ValidationError, match=field):
        Source.model_validate(values)


def test_pipeline_source_requires_a_license() -> None:
    values = {key: value for key, value in CENSUS.items() if key != "license"}
    with pytest.raises(ValidationError, match="license"):
        Source.model_validate(values)


def test_pipeline_source_rejects_an_empty_license() -> None:
    with pytest.raises(ValidationError, match="license"):
        Source.model_validate({**CENSUS, "license": ""})


def test_pipeline_source_accepts_an_unknown_license() -> None:
    """'unknown' records that the license was looked for and not found."""
    assert Source.model_validate({**CENSUS, "license": "unknown"}).license == "unknown"


def test_pipeline_source_type_is_one_of_the_package_types() -> None:
    with pytest.raises(ValidationError, match="source_type"):
        Source.model_validate({**CENSUS, "source_type": "crowdsourced"})
