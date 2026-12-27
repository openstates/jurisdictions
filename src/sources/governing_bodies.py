"""
Governing bodies of local governments, researched from their own publications.

The Government Units Survey lists governments but not their councils or
boards. Each entry in ``config/governing_bodies.yaml`` names one body of a
Jurisdiction (its name, classification, seat count and term rules) and cites
the charter, code or official page that states them, with the date each was
read. ``src.organizations`` writes each entry as an Organization.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic_schemas.organization import OrganizationClassificationEnum
from civic_schemas.shared.ocdid import OCDIdParsed
from src.models.shared.source import Source

GOVERNING_BODIES_PATH = Path(__file__).resolve().parents[2] / "config" / "governing_bodies.yaml"
_JURISDICTION = "ocd-jurisdiction"


class GoverningBody(BaseModel):
    """One body of a Jurisdiction, cited to the publications that establish it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    jurisdiction: str = Field(description="The OCD ID of the Jurisdiction the body belongs to.")
    name: str = Field(min_length=1, description="The body's name.")
    classification: OrganizationClassificationEnum
    total_seats: int | None = Field(default=None, ge=1)
    term_rules: str | None = Field(default=None, min_length=1)
    sources: list[Source] = Field(
        min_length=1,
        description="The publications that state the body's facts, each with the date it was read.",
    )

    @field_validator("jurisdiction")
    @classmethod
    def check_jurisdiction(cls, value: str) -> str:
        if OCDIdParsed.parse_ocdid(value).type != _JURISDICTION:
            raise ValueError(f"jurisdiction must be a Jurisdiction OCD ID, got {value!r}")
        return value

    @model_validator(mode="after")
    def check_source_retrieval_dates(self) -> GoverningBody:
        if any(source.retrieval_date is None for source in self.sources):
            raise ValueError("every governing body source requires retrieval_date")
        return self


class GoverningBodies(BaseModel):
    """The governing bodies file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    governing_bodies: list[GoverningBody] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_bodies(self) -> GoverningBodies:
        seen: set[tuple[str, str]] = set()
        for body in self.governing_bodies:
            key = (body.jurisdiction, body.name)
            if key in seen:
                raise ValueError(f"{body.name} of {body.jurisdiction} appears more than once")
            seen.add(key)
        return self

    def for_jurisdiction(self, jurisdiction_ocdid: str) -> list[GoverningBody]:
        """The bodies listed for ``jurisdiction_ocdid``, in file order."""
        return [body for body in self.governing_bodies if body.jurisdiction == jurisdiction_ocdid]


def load_governing_bodies(path: Path = GOVERNING_BODIES_PATH) -> GoverningBodies:
    """Read and validate the governing bodies file."""
    data = yaml.safe_load(path.read_text()) or {}
    return GoverningBodies.model_validate(data)
