from uuid import uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.ids import generate_id
from civic_schemas.shared import relationship
from src.models.shared.relationship import Relationship

MARIN = "ocd-division/country:us/state:ca/county:marin"


def test_pipeline_relationship_targets_a_division_by_its_ocd_id() -> None:
    target = Relationship(relationship_type="within", target_model="Division", target_id=MARIN)
    assert target.target_id == MARIN


def test_pipeline_relationship_rejects_a_bare_id_target() -> None:
    with pytest.raises(ValidationError, match="target_id"):
        Relationship(
            relationship_type="within", target_model="Division", target_id=generate_id(MARIN)
        )


def test_pipeline_relationship_rejects_unknown_fields() -> None:
    values = {
        "relationship_type": "speaker",
        "target_model": "Person",
        "target_id": f"ocd-person/{uuid4()}",
    }
    assert issubclass(Relationship, relationship.Relationship)
    Relationship.model_validate(values)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Relationship.model_validate({**values, "unexpected": "value"})
