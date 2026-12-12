"""Provenance as this pipeline writes it.

Unknown keys are rejected, and every source in a record's sourcing must be
cited by at least one field.
"""

from typing import ClassVar

from pydantic import ConfigDict, model_validator

from civic_schemas.shared import source
from src.models.shared.fields import narrowed


class Source(source.Source):
    model_config = ConfigDict(extra="forbid")


class Sourcing(source.Sourcing):
    model_config = ConfigDict(extra="forbid")

    source_model: ClassVar[type[source.Source]] = Source

    sources: dict[str, Source] = narrowed(
        source.Sourcing, "sources", default_factory=dict
    )

    @model_validator(mode="after")
    def check_every_source_is_cited(self) -> "Sourcing":
        uncited = self.uncited_sources()
        if uncited:
            raise ValueError(f"Sources {uncited} are not cited by any field")
        return self
