"""External identifiers as this pipeline writes them: unknown keys are rejected."""

from typing import ClassVar

from pydantic import ConfigDict, Field

from civic_schemas.shared import identifiers
from civic_schemas.shared.identifiers import IdentifierKey


class Identifier(identifiers.Identifier):
    model_config = ConfigDict(extra="forbid")


class Identifiers(identifiers.Identifiers):
    item_model: ClassVar[type[identifiers.Identifier]] = Identifier

    root: dict[IdentifierKey, list[Identifier]] = Field(default_factory=dict)
