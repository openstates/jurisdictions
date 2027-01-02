"""
Consolidated city-county governments that Census codes do not identify.

A county with Census class code ``H6`` has its government functions in a
municipal government. When several municipal governments in the Government
Units listing name such a county, the one that governs it is usually marked
by its political code (``UNIFIED GOVERNMENT``, ``CITY-PARISH``, ...) or by a
consolidated city's balance place (class ``C8``). Each entry in
``config/consolidated_governments.yaml`` names the governing government of a
county, and cites the government publication that records the
consolidation. An entry is needed where neither code identifies the
government, or where the government is held on its TIGER consolidated city:
the listing gives the government the balance's place code, and no Census
file links that code to the consolidated city.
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
    consolidated_city_geoid: str | None = Field(
        default=None,
        pattern=r"^\d{7}$",
        description=(
            "The TIGER consolidated city (state FIPS code and CONCTYFP) the "
            "government is held on, when it is held on one."
        ),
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

    @model_validator(mode="after")
    def check_consolidated_city_state(self) -> Consolidation:
        city = self.consolidated_city_geoid
        if city is not None and city[:2] != self.county_geoid[:2]:
            raise ValueError(
                f"consolidated city {city} is not in the state of county {self.county_geoid}"
            )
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

    @model_validator(mode="after")
    def check_one_consolidated_city_per_government(self) -> Consolidations:
        seen: set[str] = set()
        for consolidation in self.consolidations:
            if consolidation.consolidated_city_geoid is None:
                continue
            if consolidation.census_government_id in seen:
                raise ValueError(
                    f"{consolidation.census_government_id} names more than one "
                    "consolidated city"
                )
            seen.add(consolidation.census_government_id)
        return self

    def consolidated_city_of(self, census_government_id: str) -> Consolidation | None:
        """The consolidation that holds a government on its consolidated city, if any."""
        return next(
            (
                consolidation
                for consolidation in self.consolidations
                if consolidation.census_government_id == census_government_id
                and consolidation.consolidated_city_geoid is not None
            ),
            None,
        )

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
