import pytest
from pydantic import ValidationError

from civic_schemas.shared import contact
from src.models.shared.contact import ContactDetail, Link


@pytest.mark.parametrize(
    ("model", "values"),
    [
        (ContactDetail, {"type": "email", "value": "clerk@example.gov"}),
        (Link, {"url": "https://example.gov/"}),
    ],
    ids=lambda value: getattr(value, "__name__", ""),
)
def test_pipeline_contact_models_reject_unknown_fields(model, values) -> None:
    assert issubclass(model, getattr(contact, model.__name__))
    model.model_validate(values)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        model.model_validate({**values, "unexpected": "value"})
