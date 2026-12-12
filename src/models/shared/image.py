"""Images as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict

from civic_schemas.shared import image


class Image(image.Image):
    model_config = ConfigDict(extra="forbid")
