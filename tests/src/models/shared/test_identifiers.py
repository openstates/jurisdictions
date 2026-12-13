import pytest
from pydantic import ValidationError

from civic_schemas.shared import identifiers
from src.models.shared.identifiers import Identifier, Identifiers

VALUES = {"authority": "census", "id_type": "geoid", "value": "0644000"}


def test_pipeline_identifier_rejects_unknown_fields() -> None:
    assert issubclass(Identifier, identifiers.Identifier)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Identifier.model_validate({**VALUES, "unexpected": "value"})


def test_pipeline_identifiers_hold_pipeline_identifier_entries() -> None:
    indexed = Identifiers.model_validate([VALUES])

    assert type(indexed.get("geoid", "census")) is Identifier


def test_pipeline_identifiers_reject_unknown_fields_on_an_entry() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Identifiers.model_validate([{**VALUES, "unexpected": "value"}])
