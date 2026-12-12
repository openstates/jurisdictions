from uuid import uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.shared import relationship
from src.models.shared.relationship import Relationship


def test_pipeline_relationship_rejects_unknown_fields() -> None:
    values = {"relationship_type": "speaker", "target_person_id": uuid4()}
    assert issubclass(Relationship, relationship.Relationship)
    Relationship.model_validate(values)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Relationship.model_validate({**values, "unexpected": "value"})
