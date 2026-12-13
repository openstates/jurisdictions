"""
Local corrections to the Open Civic Data division-id roster.

The upstream ``country-us.csv`` can lag behind official changes, such as a
redistricting that ends some ids and creates others. Each entry in
``config/ocd_master_overrides.yaml`` corrects one id until the upstream
roster carries the same change, and names the issue that tracks that change.
Added ids carry the columns an upstream pull request needs (id, name,
``census_geoid``, ``validFrom``).

An override is applied only while the upstream roster still needs it. Once
upstream carries the change, the override is skipped and logged as
redundant so the entry can be removed.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from civic_schemas.shared.ocdid import OCDIdParsed, OCDIdStr

OVERRIDES_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "ocd_master_overrides.yaml"
)

VALID_FROM = "validFrom"
VALID_THROUGH = "validThrough"
CENSUS_GEOID = "census_geoid"

Redundancy = Literal["already_upstream", "not_upstream", "already_retired_upstream"]


class OverrideAction(StrEnum):
    ADD = "add"
    RETIRE = "retire"


class OCDMasterOverride(BaseModel):
    """One correction to the upstream roster.

    ``add`` puts an id upstream lacks into the roster. ``retire`` sets the
    ``validThrough`` date of an id upstream still lists as current.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    action: OverrideAction
    ocdid: OCDIdStr
    name: str | None = Field(default=None, description="Roster name; required to add.")
    census_geoid: str | None = Field(
        default=None,
        pattern=r"^[a-z_]+-\d+$",
        description="Upstream census_geoid column, such as place-0645820.",
    )
    valid_from: date | None = None
    valid_through: date | None = Field(
        default=None, description="Last day the id is valid; required to retire."
    )
    reason: str = Field(min_length=1)
    sources: list[HttpUrl] = Field(min_length=1)
    tracking_issue: HttpUrl = Field(
        description="Issue or pull request that tracks the same change upstream."
    )

    @model_validator(mode="after")
    def check_action_fields(self) -> OCDMasterOverride:
        if OCDIdParsed.parse_ocdid(self.ocdid).type != "ocd-division":
            raise ValueError("ocdid must be an ocd-division id")
        if self.action is OverrideAction.ADD and not self.name:
            raise ValueError("an add override requires name")
        if self.action is OverrideAction.RETIRE and self.valid_through is None:
            raise ValueError("a retire override requires valid_through")
        return self

    @property
    def state(self) -> str | None:
        """The state code, or the district code for ids such as ``district:dc``."""
        parsed = OCDIdParsed.parse_ocdid(self.ocdid)
        return parsed.state or (parsed.model_extra or {}).get("district")


class OCDMasterOverrides(BaseModel):
    """The overrides file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    overrides: list[OCDMasterOverride] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_ids(self) -> OCDMasterOverrides:
        seen: set[str] = set()
        for override in self.overrides:
            if override.ocdid in seen:
                raise ValueError(f"{override.ocdid} appears more than once")
            seen.add(override.ocdid)
        return self


def load_overrides(path: Path = OVERRIDES_PATH) -> tuple[OCDMasterOverride, ...]:
    """Read and validate the overrides file, in file order."""
    data = yaml.safe_load(path.read_text()) or {}
    return tuple(OCDMasterOverrides.model_validate(data).overrides)


def redundancy(
    override: OCDMasterOverride, upstream: Mapping[str, str] | None
) -> Redundancy | None:
    """Why upstream no longer needs ``override``, or None while it does.

    ``upstream`` is the upstream row's columns other than the id, or None
    when upstream does not list the id.
    """
    if override.action is OverrideAction.ADD:
        return "already_upstream" if upstream is not None else None
    if upstream is None:
        return "not_upstream"
    if (upstream.get(VALID_THROUGH) or "").strip():
        return "already_retired_upstream"
    return None
