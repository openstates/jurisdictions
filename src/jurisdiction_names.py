"""Readable Jurisdiction names from the Government Units Survey and TIGER.

The Government Units Survey writes government names in capitals and drops
punctuation (``CITY OF AUSTIN``, ``TOWN OF JACKSONS GAP``, ``COUNTY OF
TRAVIS``, ``AUSTIN IND SCH DIST 901``). A Jurisdiction is named:

- a state government: by its official name in
  ``config/state_government_names.yaml``, cited to the state's own
  publication (the survey names a state government only by the state's
  name, so it cannot tell ``State of`` from ``Commonwealth of``);
- the District of Columbia government, which the survey lists as the
  municipal government ``CITY OF WASHINGTON DC``: by its legal name in the
  same file, ``District of Columbia`` (D.C. Code § 1-102);
- a county: by its TIGER legal name (``NAMELSAD``, ``Travis County``);
- a school district: by its TIGER name (``Austin Independent School
  District``), or by its NCES directory name when the two differ, under the
  rule its Division's ``display_name`` follows (``Sausalito Marin City``); the
  TIGER name is then kept first in ``other_names``, cited to TIGER;
- a city, town, village, borough or township: by the survey's form of
  government and the TIGER spelling of the place (``City of Austin``,
  ``Town of Jackson's Gap``), when the rest of the survey's name is the
  TIGER name; otherwise by the survey's name in title case.

The survey's own name is kept in ``other_names`` when it differs from the
Jurisdiction name by more than capitals and punctuation. A state
government's survey name is the state's name, not the government's, and is
not kept.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.resolve_government import CensusDivisionRecord

STATE_GOVERNMENT_NAMES_PATH = (
    Path(__file__).resolve().parents[1] / "config" / "state_government_names.yaml"
)
# The District of Columbia's state FIPS code. The survey lists its government
# as a municipal government, the only general-purpose government of the
# District.
DISTRICT_OF_COLUMBIA_FIPS = "11"

_JOINING_WORDS = frozenset({"a", "an", "and", "at", "by", "for", "in", "of", "on", "the"})
_FORM_OF_RE = re.compile(r"^(?P<form>.+?) OF (?P<rest>.+)$")
_NOT_ALPHANUMERIC_RE = re.compile(r"[^0-9a-z]+")
_SAINT_RE = re.compile(r"\bsaint\b")


class StateGovernmentName(BaseModel):
    """A state government's official name, cited to the state's own publication."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state_fips: str = Field(pattern=r"^\d{2}$", description="The state's FIPS code.")
    name: str = Field(min_length=1, description="The state government's official name.")
    source: Source = Field(
        description="The state publication that gives the name, with the date it was read."
    )

    @model_validator(mode="after")
    def check_source_retrieval_date(self) -> StateGovernmentName:
        if self.source.retrieval_date is None:
            raise ValueError("a state government name's source requires retrieval_date")
        return self


class StateGovernmentNames(BaseModel):
    """The state government names file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    states: list[StateGovernmentName] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_states(self) -> StateGovernmentNames:
        seen: set[str] = set()
        for entry in self.states:
            if entry.state_fips in seen:
                raise ValueError(f"state {entry.state_fips} appears more than once")
            seen.add(entry.state_fips)
        return self

    def name_for(self, state_fips: str) -> StateGovernmentName | None:
        """The listed name of the state government of ``state_fips``, if any."""
        return next((entry for entry in self.states if entry.state_fips == state_fips), None)


def load_state_government_names(
    path: Path = STATE_GOVERNMENT_NAMES_PATH,
) -> StateGovernmentNames:
    """Read and validate the state government names file."""
    data = yaml.safe_load(path.read_text()) or {}
    return StateGovernmentNames.model_validate(data)


class JurisdictionName(BaseModel):
    """A Jurisdiction's name and other names, with the sources for each."""

    model_config = ConfigDict(frozen=True)

    name: str
    other_names: list[str] = []
    sources: list[Source]
    other_name_sources: list[Source] = []


def title_case(name: str) -> str:
    """``name`` with each word capitalized, and short joining words after the first lowered."""
    words = name.split()
    cased = []
    for position, word in enumerate(words):
        lowered = word.lower()
        if position and lowered in _JOINING_WORDS:
            cased.append(lowered)
        else:
            cased.append("-".join(part.capitalize() for part in lowered.split("-")))
    return " ".join(cased)


def _comparable(name: str) -> str:
    """``name`` without capitals, punctuation or spaces."""
    return _NOT_ALPHANUMERIC_RE.sub("", name.casefold())


def _same_place(survey: str, tiger: str) -> bool:
    """Whether the survey and TIGER write the same place name, ``Saint`` matching ``St``."""
    return _comparable(_SAINT_RE.sub("st", survey.casefold())) == _comparable(
        _SAINT_RE.sub("st", tiger.casefold())
    )


def _named(
    name: str,
    government: GovernmentRecord,
    sources: list[Source],
    *,
    keep_survey_name: bool = True,
) -> JurisdictionName:
    kept = keep_survey_name and _comparable(government.name) != _comparable(name)
    return JurisdictionName(
        name=name,
        other_names=[government.name] if kept else [],
        sources=sources,
        other_name_sources=[government.source] if kept else [],
    )


def _nces_named(
    name: str,
    source: Source,
    government: GovernmentRecord,
    division: CensusDivisionRecord,
) -> JurisdictionName:
    survey = _named(name, government, [source])
    return JurisdictionName(
        name=name,
        other_names=[division.name, *survey.other_names],
        sources=[source],
        other_name_sources=[division.geometry_source, *survey.other_name_sources],
    )


def _place_name(government: GovernmentRecord, division: CensusDivisionRecord) -> JurisdictionName:
    match = _FORM_OF_RE.match(government.name.strip())
    if match and _same_place(match.group("rest"), division.name):
        name = f"{title_case(match.group('form'))} of {division.name}"
        return _named(name, government, [government.source, division.geometry_source])
    return _named(title_case(government.name), government, [government.source])


def jurisdiction_name(
    government: GovernmentRecord,
    division: CensusDivisionRecord,
    *,
    state_names: StateGovernmentNames | None = None,
    nces_name: tuple[str, Source] | None = None,
) -> JurisdictionName:
    """The name of the Jurisdiction of ``government``, which governs ``division``.

    ``nces_name`` is a school district's NCES directory name and its source,
    given when it differs from the TIGER name; other government types ignore
    it. ``state_names`` defaults to ``config/state_government_names.yaml``. A
    state government, or the District of Columbia government, that file does
    not list, a county with no TIGER legal name, and a government type with
    no naming rule raise ``ValueError``.
    """
    kind = government.government_type
    district = (
        kind is GovernmentType.MUNICIPAL
        and government.state_fips == DISTRICT_OF_COLUMBIA_FIPS
    )
    if kind is GovernmentType.STATE or district:
        names = state_names if state_names is not None else load_state_government_names()
        entry = names.name_for(government.state_fips)
        if entry is None:
            raise ValueError(
                f"no official name for the state government of {government.state} "
                "in config/state_government_names.yaml"
            )
        return _named(entry.name, government, [entry.source], keep_survey_name=district)
    if kind is GovernmentType.COUNTY:
        if not division.namelsad:
            raise ValueError(f"county {division.geoid} has no TIGER legal name (NAMELSAD)")
        return _named(division.namelsad, government, [division.geometry_source])
    if kind is GovernmentType.SCHOOL_DISTRICT:
        if nces_name is not None:
            return _nces_named(*nces_name, government, division)
        return _named(division.name, government, [division.geometry_source])
    if kind in (GovernmentType.MUNICIPAL, GovernmentType.TOWNSHIP_MCD):
        return _place_name(government, division)
    raise ValueError(f"no Jurisdiction naming rule for government type {kind.value!r}")
