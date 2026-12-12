from uuid import uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.shared import relationship
from src.models.shared.relationship import Relationship


def test_pipeline_relationship_targets_a_jurisdiction_by_ocd_id() -> None:
    with pytest.raises(ValidationError, match="target_jurisdiction_id"):
        Relationship(relationship_type="funder", target_jurisdiction_id=str(uuid4()))


def test_pipeline_relationship_targets_a_division_by_ocd_id() -> None:
    with pytest.raises(ValidationError, match="target_division_id"):
        Relationship(relationship_type="within", target_division_id=str(uuid4()))


def test_pipeline_relationship_accepts_ocd_id_targets() -> None:
    relationship = Relationship(
        relationship_type="within",
        target_division_id="ocd-division/country:us/state:ca/county:marin",
    )
    assert relationship.target_division_id == "ocd-division/country:us/state:ca/county:marin"


def test_pipeline_relationship_rejects_unknown_fields() -> None:
    values = {"relationship_type": "speaker", "target_person_id": uuid4()}
    assert issubclass(Relationship, relationship.Relationship)
    Relationship.model_validate(values)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Relationship.model_validate({**values, "unexpected": "value"})
