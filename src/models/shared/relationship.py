"""Relationships as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict

from civic_schemas.shared import relationship


class Relationship(relationship.Relationship):
    """A Relationship as this pipeline writes it: unknown keys are rejected."""

    model_config = ConfigDict(extra="forbid")
