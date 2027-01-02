"""External identifiers as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict, Field

from civic_schemas.shared import identifiers


class Identifier(identifiers.Identifier):
    model_config = ConfigDict(extra="forbid")


class Identifiers(identifiers.Identifiers):
    root: list[Identifier] = Field(default_factory=list)
