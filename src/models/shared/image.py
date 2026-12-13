"""Images as this pipeline writes them: unknown keys are rejected and a license is required."""

from pydantic import ConfigDict

from civic_schemas.shared import image
from civic_schemas.shared.base import NonEmptyStr
from src.models.shared.fields import narrowed


class Image(image.Image):
    model_config = ConfigDict(extra="forbid")

    license: NonEmptyStr = narrowed(image.Image, "license")
