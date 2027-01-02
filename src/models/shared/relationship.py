"""Relationships as this pipeline writes them: unknown keys are rejected."""

from typing import Annotated

from pydantic import ConfigDict, StringConstraints

from civic_schemas.shared import relationship
from src.models.shared.fields import narrowed


class Relationship(relationship.Relationship):
    """A Relationship as this pipeline writes it: unknown keys are rejected,
    and the target is named by its OCD ID."""

    model_config = ConfigDict(extra="forbid")

    target_id: Annotated[str, StringConstraints(pattern=r"^ocd-")] = narrowed(
        relationship.Relationship, "target_id"
    )
