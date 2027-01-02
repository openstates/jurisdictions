import pytest
from pydantic import ValidationError

from civic_schemas.shared import image
from src.models.shared.image import Image

VALUES = {"url": "https://example.gov/photo.jpg", "license": "CC-BY-SA-4.0"}


def test_pipeline_image_rejects_unknown_fields() -> None:
    assert issubclass(Image, image.Image)
    Image.model_validate(VALUES)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        Image.model_validate({**VALUES, "unexpected": "value"})


@pytest.mark.parametrize("license", [None, ""])
def test_pipeline_image_requires_a_license(license) -> None:
    with pytest.raises(ValidationError, match="license"):
        Image.model_validate({**VALUES, "license": license})
