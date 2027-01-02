"""
Open Civic Data ids recorded as aliases that the master roster does not mark.

The master roster marks an alias with ``sameAs``. Some ids name a government
that the pipeline holds under another id without that mark: Open Civic Data
keeps ``place:nashville`` as its own id but advises ``county:davidson`` for
the Metropolitan Government of Nashville-Davidson County. Each entry in
``config/ocd_aliases.yaml`` names such an alias and its canonical id, and
cites the source that links them. ``OCDMasterIndex`` treats an entry as it
treats a ``sameAs``.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic_schemas.shared.ocdid import OCDIdParsed
from src.models.shared.source import Source

OCD_ALIASES_PATH = Path(__file__).resolve().parents[2] / "config" / "ocd_aliases.yaml"


class OCDAlias(BaseModel):
    """One Open Civic Data division id recorded as an alias of another."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    alias: str = Field(description="The division id recorded as an alias.")
    canonical: str = Field(description="The division id the pipeline writes.")
    reason: str = Field(min_length=1)
    source: Source = Field(description="The source that links the two ids, with the date it was read.")

    @field_validator("alias", "canonical")
    @classmethod
    def check_division_id(cls, value: str) -> str:
        if OCDIdParsed.parse_ocdid(value).type != "ocd-division":
            raise ValueError(f"{value} is not an OCD division id")
        return value

    @model_validator(mode="after")
    def check_entry(self) -> OCDAlias:
        if self.alias == self.canonical:
            raise ValueError(f"{self.alias} is its own canonical id")
        if self.source.retrieval_date is None:
            raise ValueError("an alias's source requires retrieval_date")
        return self


class OCDAliases(BaseModel):
    """The aliases file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    aliases: list[OCDAlias] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_aliases(self) -> OCDAliases:
        seen: set[str] = set()
        for entry in self.aliases:
            if entry.alias in seen:
                raise ValueError(f"{entry.alias} appears more than once")
            seen.add(entry.alias)
        return self


def load_ocd_aliases(path: Path = OCD_ALIASES_PATH) -> OCDAliases:
    """Read and validate the aliases file."""
    data = yaml.safe_load(path.read_text()) or {}
    return OCDAliases.model_validate(data)
