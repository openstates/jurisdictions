"""
Consolidated city-county governments that Census codes do not identify.

A county with Census class code ``H6`` has its government functions in a
municipal government. When several municipal governments in the Government
Units listing name such a county, the one that governs it is usually marked
by its political code (``UNIFIED GOVERNMENT``, ``CITY-PARISH``, ...) or by a
consolidated city's balance place (class ``C8``). Each entry in
``config/consolidated_governments.yaml`` names the governing government of a
county neither code identifies, and cites the government publication that
records the consolidation.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.shared.source import Source

CONSOLIDATIONS_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "consolidated_governments.yaml"
)


class Consolidation(BaseModel):
    """The government that governs one county, by Government Units id."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    county_geoid: str = Field(
        pattern=r"^\d{5}$", description="The county's state and county FIPS code."
    )
    census_government_id: str = Field(
        pattern=r"^\d{6}$",
        description="The governing government's Government Units id (CENSUS_ID_PID6).",
    )
    name: str = Field(min_length=1, description="The government's name in the listing.")
    reason: str = Field(min_length=1)
    source: Source = Field(
        description=(
            "The government publication that records the consolidation, "
            "with the date it was read."
        )
    )

    @model_validator(mode="after")
    def check_source_retrieval_date(self) -> Consolidation:
        if self.source.retrieval_date is None:
            raise ValueError("a consolidation's source requires retrieval_date")
        return self


class Consolidations(BaseModel):
    """The consolidations file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    consolidations: list[Consolidation] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_counties(self) -> Consolidations:
        seen: set[str] = set()
        for consolidation in self.consolidations:
            if consolidation.county_geoid in seen:
                raise ValueError(f"{consolidation.county_geoid} appears more than once")
            seen.add(consolidation.county_geoid)
        return self

    def government_for(self, county_geoid: str) -> Consolidation | None:
        """The consolidation that names the government of ``county_geoid``, if any."""
        return next(
            (
                consolidation
                for consolidation in self.consolidations
                if consolidation.county_geoid == county_geoid
            ),
            None,
        )


def load_consolidations(path: Path = CONSOLIDATIONS_PATH) -> Consolidations:
    """Read and validate the consolidations file."""
    data = yaml.safe_load(path.read_text()) or {}
    return Consolidations.model_validate(data)
