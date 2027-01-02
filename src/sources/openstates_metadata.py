"""
Open States legislature metadata: each state's chambers, seats and districts.

The ``openstates-metadata`` package, published by Open States, describes every
state legislature: its name, whether it is unicameral, and for each chamber its
name, member title, seat count and districts. Each district carries its OCD
division ID, its seat count, and whether its seats vote on the floor (Maine's
tribal representatives do not). This module reads the package into frozen
records and gives the provenance for values taken from it.

District names are kept exactly as published (``1A``, ``19th Suffolk``,
``Belknap 1``); they are strings, never numbers.
"""

from __future__ import annotations

from datetime import datetime
from importlib.metadata import version

import openstates_metadata
from pydantic import BaseModel, ConfigDict

from civic_schemas.shared.source import SourceType
from src.models.shared.source import Source
from src.sources.licenses import MIT

SOURCE_NAME = "Open States"
PACKAGE = "openstates-metadata"


class OpenStatesDistrict(BaseModel):
    """One district of a chamber: its name, OCD division ID, seats and title."""

    model_config = ConfigDict(frozen=True)

    name: str
    division_id: str | None
    seats: int
    title: str
    voting: bool


class OpenStatesChamber(BaseModel):
    """One chamber: ``upper``, ``lower``, or ``unicameral``."""

    model_config = ConfigDict(frozen=True)

    chamber_type: str
    name: str
    title: str
    seats: int
    organization_id: str
    districts: tuple[OpenStatesDistrict, ...]


class OpenStatesLegislature(BaseModel):
    """A state's legislature, its government's OCD IDs, and its chambers."""

    model_config = ConfigDict(frozen=True)

    state: str
    name: str
    organization_id: str
    division_id: str
    jurisdiction_id: str
    unicameral: bool
    chambers: tuple[OpenStatesChamber, ...]


def _chamber(chamber: openstates_metadata.Chamber) -> OpenStatesChamber:
    return OpenStatesChamber(
        chamber_type=chamber.chamber_type,
        name=chamber.name,
        title=chamber.title,
        seats=chamber.num_seats,
        organization_id=chamber.organization_id,
        districts=tuple(
            OpenStatesDistrict(
                name=district.name,
                division_id=district.division_id,
                seats=district.num_seats,
                title=district.title_override or chamber.title,
                voting=district.voting,
            )
            for district in chamber.districts
        ),
    )


def load_legislature(state: str) -> OpenStatesLegislature:
    """The legislature of ``state`` (a postal abbreviation, any case).

    A bicameral legislature lists its upper chamber, then its lower one.
    """
    try:
        metadata = openstates_metadata.lookup(abbr=state)
    except KeyError:
        raise KeyError(f"no Open States legislature for state {state!r}") from None
    chambers = (
        [metadata.legislature]
        if metadata.unicameral
        else [metadata.upper, metadata.lower]
    )
    return OpenStatesLegislature(
        state=metadata.abbr.lower(),
        name=metadata.legislature_name,
        organization_id=metadata.legislature_organization_id,
        division_id=metadata.division_id,
        jurisdiction_id=metadata.jurisdiction_id,
        unicameral=metadata.unicameral,
        chambers=tuple(_chamber(chamber) for chamber in chambers if chamber is not None),
    )


def source(*, retrieved_at: datetime) -> Source:
    """Provenance for values taken from the installed package release."""
    release = version(PACKAGE)
    return Source(
        slug="openstates_metadata",
        source_name=SOURCE_NAME,
        source_type=SourceType.SCRAPED,
        source_url=f"https://pypi.org/project/{PACKAGE}/{release}/",
        dataset=PACKAGE,
        release=release,
        retrieval_date=retrieved_at,
        **MIT.source_fields(),
    )
