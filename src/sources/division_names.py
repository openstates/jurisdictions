"""
Other names of Divisions, researched and reviewed by a person.

A Division is named by its Census or Open Civic Data name, which can differ
from the name its government uses: the Census names Sausalito's school
district "Sausalito Elementary School District", and the district calls
itself "Sausalito Marin City School District". Each entry in
``config/division_names.yaml`` gives one such name for a Division, cited to
the page that uses it with the date it was read. A listed name is added to
the Division's ``other_names`` after the Census names, and cited to its
entry's source. For a school district whose NCES directory name differs
from its TIGER/Line name, the listed name that begins with the NCES name is
its ``display_name`` instead.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic_schemas.shared.base import NonEmptyStr
from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.source import SourceType
from src.models.shared.source import Source

DIVISION_NAMES_PATH = Path(__file__).resolve().parents[2] / "config" / "division_names.yaml"
_DIVISION = "ocd-division"


class ListedDivisionName(BaseModel):
    """One other name of a Division, cited to the person-researched source."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    division: str = Field(description="The OCD ID of the Division.")
    name: NonEmptyStr
    source: Source

    @field_validator("division")
    @classmethod
    def check_division(cls, value: str) -> str:
        if OCDIdParsed.parse_ocdid(value).type != _DIVISION:
            raise ValueError(f"division must be a Division OCD ID, got {value!r}")
        return value

    @model_validator(mode="after")
    def check_source(self) -> ListedDivisionName:
        if self.source.retrieval_date is None:
            raise ValueError("a listed name's source requires retrieval_date")
        if self.source.source_type != SourceType.HUMAN:
            raise ValueError(
                f"a listed name's source must be {SourceType.HUMAN.value}, "
                f"got {self.source.source_type!r}"
            )
        return self


class DivisionNames(BaseModel):
    """The division names file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    division_names: list[ListedDivisionName] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_names(self) -> DivisionNames:
        seen: set[tuple[str, str]] = set()
        for entry in self.division_names:
            key = (entry.division, entry.name)
            if key in seen:
                raise ValueError(
                    f"{entry.name!r} appears more than once for {entry.division}"
                )
            seen.add(key)
        return self

    def for_division(self, division_ocdid: str) -> list[ListedDivisionName]:
        """The names listed for ``division_ocdid``, in file order."""
        return [entry for entry in self.division_names if entry.division == division_ocdid]


def load_division_names(path: Path = DIVISION_NAMES_PATH) -> DivisionNames:
    """Read and validate the division names file."""
    data = yaml.safe_load(path.read_text()) or {}
    return DivisionNames.model_validate(data)
