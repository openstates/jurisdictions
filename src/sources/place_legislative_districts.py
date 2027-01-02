"""
The state legislative districts each Census place lies in.

The Census Bureau's 2020 Congressional District and State Legislative
District relationship files link each 2024 state legislative district plan to
the 2020 places it overlaps. There is one file per state and chamber
(``tab20_sldu202420_place20_st<SS>.txt`` for the upper chamber,
``tab20_sldl202420_place20_st<SS>.txt`` for the lower one): pipe-delimited,
UTF-8 with a byte order mark, one row per district-place pair. Census
designated places are included.

Every listed pair is a link, however small the shared area. The district code
is the last three characters of the five-character district GEOID, kept as
text because some states use letters (Vermont's ``A-1``). Rows for area where
no district is defined (code ``ZZZ``) and rows outside every place (a blank
place GEOID) link nothing. A chamber a state does not have, such as
Nebraska's lower chamber, has a file with a header and no rows. A place
created after 2020 is not in the files.

Record layout:
https://www.census.gov/programs-surveys/geography/technical-documentation/records-layout/2020-CD-SLD-record-layout.html
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable
from enum import Enum
from logging import getLogger

from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.sources.snapshot import Snapshot, SnapshotSpec, source_from_snapshot

logger = getLogger(__name__)

SOURCE = "census_rel2020"
SOURCE_NAME = "Census Bureau Relationship Files"
DEFAULT_PLAN_YEAR = "2024"
BASE_URL = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/cd-sld/"
SOURCE_DESCRIPTION = "State legislative districts each Census place lies in"
PLACE_GEOID_COLUMN = "GEOID_PLACE_20"
# The district code Census gives area where no district is defined.
UNDEFINED_DISTRICT_CODE = "ZZZ"
BYTE_ORDER_MARK = "﻿"

_STATEFP = re.compile(r"^\d{2}$")
_DISTRICT_GEOID = re.compile(r"^\d{2}[0-9A-Z-]{3}$")
_PLACE_GEOID = re.compile(r"^\d{7}$")


class Chamber(str, Enum):
    """A chamber of a state legislature, as the relationship files name it."""

    UPPER = "upper"
    LOWER = "lower"


# The letter after ``sld`` in a chamber's file and column names.
CHAMBER_CODES: dict[Chamber, str] = {Chamber.UPPER: "u", Chamber.LOWER: "l"}
# The Census identifier type a chamber's district codes are written under.
LEGISLATIVE_DISTRICT_ID_TYPES: dict[Chamber, str] = {
    Chamber.UPPER: "sldust",
    Chamber.LOWER: "sldlst",
}


def _dataset(chamber: Chamber, plan_year: str) -> str:
    return (
        f"2020 Census State Legislative District ({plan_year}) to Place "
        f"Relationship File, {chamber.value} chamber"
    )


def _district_geoid_column(chamber: Chamber, plan_year: str) -> str:
    return f"GEOID_SLD{CHAMBER_CODES[chamber].upper()}{plan_year}_20"


def place_districts_spec(
    chamber: Chamber, state_fips: str, plan_year: str = DEFAULT_PLAN_YEAR
) -> SnapshotSpec:
    """Snapshot spec for one state's relationship file of one chamber."""
    if not _STATEFP.match(state_fips):
        raise ValueError(f"state_fips must be two digits, got {state_fips!r}")
    filename = (
        f"tab20_sld{CHAMBER_CODES[chamber]}{plan_year}20_place20_st{state_fips}.txt"
    )
    return SnapshotSpec(
        source=SOURCE,
        source_name=SOURCE_NAME,
        dataset=_dataset(chamber, plan_year),
        release=plan_year,
        filename=filename,
        url=BASE_URL + filename,
    )


def place_districts_slug(chamber: Chamber, plan_year: str = DEFAULT_PLAN_YEAR) -> str:
    """The slug of a chamber's relationship files, e.g. ``census_sldu_place_2024``.

    A place lies in one state, so one record cites one file of a chamber.
    """
    return f"census_sld{CHAMBER_CODES[chamber]}_place_{plan_year}"


class PlaceDistrictsRowError(BaseModel):
    """A row that could not be read as a link between a district and a place."""

    model_config = ConfigDict(frozen=True)

    file: str
    line: int
    key: str
    reason: str


class ChamberDistricts(BaseModel):
    """One relationship file: district codes, sorted, keyed by place GEOID."""

    model_config = ConfigDict(frozen=True)

    chamber: Chamber
    districts: dict[str, list[str]] = {}
    errors: list[PlaceDistrictsRowError] = []
    source: Source | None = None


class PlaceDistricts(BaseModel):
    """The districts of one chamber a place lies in, with the files that list them."""

    model_config = ConfigDict(frozen=True)

    codes: list[str]
    sources: list[Source]


class PlaceLegislativeDistricts(BaseModel):
    """Each place's districts in each chamber, keyed by seven-digit place GEOID."""

    model_config = ConfigDict(frozen=True)

    upper: dict[str, PlaceDistricts] = {}
    lower: dict[str, PlaceDistricts] = {}

    def for_place(self, geoid: str, chamber: Chamber) -> PlaceDistricts | None:
        return (self.upper if chamber is Chamber.UPPER else self.lower).get(geoid)

    def codes_for(self, geoid: str, chamber: Chamber) -> list[str]:
        entry = self.for_place(geoid, chamber)
        return list(entry.codes) if entry is not None else []

    @classmethod
    def from_files(cls, files: Iterable[ChamberDistricts]) -> PlaceLegislativeDistricts:
        """Combine parsed files; a place listed by several files cites each one."""
        codes: dict[Chamber, dict[str, set[str]]] = {chamber: {} for chamber in Chamber}
        sources: dict[Chamber, dict[str, list[Source]]] = {
            chamber: {} for chamber in Chamber
        }
        for parsed in files:
            if parsed.source is None:
                raise ValueError("a relationship file is combined only with its source")
            for geoid, district_codes in parsed.districts.items():
                codes[parsed.chamber].setdefault(geoid, set()).update(district_codes)
                cited = sources[parsed.chamber].setdefault(geoid, [])
                if parsed.source not in cited:
                    cited.append(parsed.source)

        def chamber_entries(chamber: Chamber) -> dict[str, PlaceDistricts]:
            return {
                geoid: PlaceDistricts(
                    codes=sorted(place_codes), sources=sources[chamber][geoid]
                )
                for geoid, place_codes in sorted(codes[chamber].items())
            }

        return cls(upper=chamber_entries(Chamber.UPPER), lower=chamber_entries(Chamber.LOWER))


def parse_place_districts(
    text: str, file: str, chamber: Chamber, plan_year: str = DEFAULT_PLAN_YEAR
) -> ChamberDistricts:
    """Read one pipe-delimited relationship file (header row included)."""
    district_column = _district_geoid_column(chamber, plan_year)
    reader = csv.DictReader(
        io.StringIO(text.removeprefix(BYTE_ORDER_MARK), newline=""), delimiter="|"
    )
    columns = reader.fieldnames or []
    missing = [c for c in (district_column, PLACE_GEOID_COLUMN) if c not in columns]
    if missing:
        raise ValueError(f"{file}: missing column {', '.join(missing)}")

    districts: dict[str, set[str]] = {}
    errors: list[PlaceDistrictsRowError] = []
    for line, row in enumerate(reader, start=2):
        district_geoid = (row.get(district_column) or "").strip()
        place_geoid = (row.get(PLACE_GEOID_COLUMN) or "").strip()
        if not place_geoid or district_geoid.endswith(UNDEFINED_DISTRICT_CODE):
            continue
        problems = []
        if not _DISTRICT_GEOID.match(district_geoid):
            problems.append(f"{district_column} is malformed: {district_geoid!r}")
        if not _PLACE_GEOID.match(place_geoid):
            problems.append(f"{PLACE_GEOID_COLUMN} is malformed: {place_geoid!r}")
        elif place_geoid[:2] != district_geoid[:2]:
            problems.append(
                f"place {place_geoid!r} is not in the state of district {district_geoid!r}"
            )
        if problems:
            errors.append(
                PlaceDistrictsRowError(
                    file=file, line=line, key=place_geoid, reason="; ".join(problems)
                )
            )
            continue
        districts.setdefault(place_geoid, set()).add(district_geoid[2:])
    return ChamberDistricts(
        chamber=chamber,
        districts={geoid: sorted(codes) for geoid, codes in sorted(districts.items())},
        errors=errors,
    )


def parse_place_districts_snapshot(
    snapshot: Snapshot, chamber: Chamber, plan_year: str = DEFAULT_PLAN_YEAR
) -> ChamberDistricts:
    """Read a relationship file snapshot, cited to its source."""
    parsed = parse_place_districts(
        snapshot.read_text(encoding="utf-8-sig"), snapshot.path.name, chamber, plan_year
    )
    parsed = parsed.model_copy(
        update={
            "source": source_from_snapshot(
                snapshot.metadata,
                slug=place_districts_slug(chamber, plan_year),
                source_description=SOURCE_DESCRIPTION,
            )
        }
    )
    logger.info(
        "place legislative districts parsed",
        extra={
            "snapshot_file": snapshot.path.name,
            "chamber": chamber.value,
            "places": len(parsed.districts),
            "row_errors": len(parsed.errors),
        },
    )
    return parsed
