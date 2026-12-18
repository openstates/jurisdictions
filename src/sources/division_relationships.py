"""
How two Divisions' areas compare, where a government source says so.

Census files link a place to each county it lies in, so a place in one county
lies within it. No Census file says that a county lies wholly inside a city,
or that a city and a county cover the same area. Each entry in
``config/division_relationships.yaml`` records one such relationship between
two Census geographies, named by GEOIDFQ, and cites the government source
that states it.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic_schemas.shared.relationship import SPATIAL_ROLES, RelationshipType
from src.models.shared.source import Source

DIVISION_RELATIONSHIPS_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "division_relationships.yaml"
)

_GEOIDFQ = r"^\d{7}US\d+$"


class ListedDivisionRelationship(BaseModel):
    """One relationship between two Census geographies, cited to its source.

    Reads holder, type, target: ``within`` means the holder lies within the
    target. The holder's Division records it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    holder: str = Field(pattern=_GEOIDFQ, description="The holder's Census GEOIDFQ.")
    relationship_type: RelationshipType
    target: str = Field(pattern=_GEOIDFQ, description="The target's Census GEOIDFQ.")
    reason: str = Field(min_length=1)
    source: Source = Field(description="The source that states it, with the date it was read.")

    @field_validator("relationship_type")
    @classmethod
    def check_spatial(cls, value: RelationshipType) -> RelationshipType:
        if value not in SPATIAL_ROLES:
            raise ValueError(f"{value.value!r} does not compare two areas")
        return value

    @model_validator(mode="after")
    def check_entry(self) -> ListedDivisionRelationship:
        if self.holder == self.target:
            raise ValueError(f"{self.holder} relates to itself")
        if self.source.retrieval_date is None:
            raise ValueError("a relationship's source requires retrieval_date")
        return self


class DivisionRelationships(BaseModel):
    """The division relationships file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    relationships: list[ListedDivisionRelationship] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_one_entry_per_pair(self) -> DivisionRelationships:
        seen: set[frozenset[str]] = set()
        for entry in self.relationships:
            pair = frozenset((entry.holder, entry.target))
            if pair in seen:
                raise ValueError(
                    f"{entry.holder} and {entry.target} are related more than once"
                )
            seen.add(pair)
        return self

    def between(self, first: str, second: str) -> ListedDivisionRelationship | None:
        """The entry relating two geographies, whichever holds it."""
        pair = {first, second}
        return next(
            (
                entry
                for entry in self.relationships
                if {entry.holder, entry.target} == pair
            ),
            None,
        )

    def held_by(self, geoidfq: str) -> list[ListedDivisionRelationship]:
        """The entries whose holder is ``geoidfq``."""
        return [entry for entry in self.relationships if entry.holder == geoidfq]


def load_division_relationships(
    path: Path = DIVISION_RELATIONSHIPS_PATH,
) -> DivisionRelationships:
    """Read and validate the division relationships file."""
    data = yaml.safe_load(path.read_text()) or {}
    return DivisionRelationships.model_validate(data)
