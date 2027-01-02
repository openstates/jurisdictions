"""
Chambers whose districts each elect members to designated seats.

Idaho's House districts each elect two representatives, to Position A and
Position B. Open States lists each seat as its own district (``1A``, ``1B``);
Census and Open Civic Data publish one district (``1``). Each entry in
``config/legislative_seats.yaml`` names a chamber's seat designations and
cites the source, so the district is paired as one Division and each seat
becomes its own Post.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.models.shared.source import Source

LEGISLATIVE_SEATS_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "legislative_seats.yaml"
)
_STATE = re.compile(r"^[a-z]{2}$")


class SeatedDistricts(BaseModel):
    """One chamber whose districts each elect members to the named seats."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: str = Field(description="The state's postal abbreviation, lowercase.")
    chamber: Literal["upper", "lower", "unicameral"]
    seats: tuple[Annotated[str, Field(min_length=1)], ...] = Field(min_length=1)
    reason: str = Field(min_length=1)
    source: Source

    @field_validator("state")
    @classmethod
    def check_state(cls, value: str) -> str:
        if not _STATE.match(value):
            raise ValueError(f"state must be a lowercase postal abbreviation, got {value!r}")
        return value

    @model_validator(mode="after")
    def check_entry(self) -> SeatedDistricts:
        if len(set(self.seats)) != len(self.seats):
            raise ValueError("a seat appears more than once")
        if self.source.retrieval_date is None:
            raise ValueError("a seated chamber's source requires retrieval_date")
        return self


class LegislativeSeats(BaseModel):
    """The legislative seats file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    seated_districts: list[SeatedDistricts] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_chambers(self) -> LegislativeSeats:
        seen: set[tuple[str, str]] = set()
        for entry in self.seated_districts:
            key = (entry.state, entry.chamber)
            if key in seen:
                raise ValueError(f"{entry.state} {entry.chamber} appears more than once")
            seen.add(key)
        return self

    def for_chamber(self, state: str, chamber: str) -> SeatedDistricts | None:
        """The seats of ``state``'s ``chamber``, or None when it lists none."""
        return next(
            (
                entry
                for entry in self.seated_districts
                if entry.state == state and entry.chamber == chamber
            ),
            None,
        )


def load_legislative_seats(path: Path = LEGISLATIVE_SEATS_PATH) -> LegislativeSeats:
    """Read and validate the legislative seats file."""
    data = yaml.safe_load(path.read_text()) or {}
    return LegislativeSeats.model_validate(data)
