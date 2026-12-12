"""Relationships as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict

from civic_schemas.shared import relationship
from civic_schemas.shared.ocdid import OCDIdStr
from src.models.shared.fields import narrowed


class Relationship(relationship.Relationship):
    """A Relationship as this pipeline writes it: Jurisdiction and Division targets are OCD IDs."""

    model_config = ConfigDict(extra="forbid")

    target_jurisdiction_id: OCDIdStr | None = narrowed(
        relationship.Relationship, "target_jurisdiction_id", default=None
    )
    target_division_id: OCDIdStr | None = narrowed(
        relationship.Relationship, "target_division_id", default=None
    )
