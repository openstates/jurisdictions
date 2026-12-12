"""Relationships as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict

from civic_schemas.shared import relationship


class Relationship(relationship.Relationship):
    model_config = ConfigDict(extra="forbid")
