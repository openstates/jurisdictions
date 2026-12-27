"""
The counties each place and school district intersects.

TIGER/Line place and school district rows carry no county, and a place or
district can lie in several counties. Two reference files supply the link:

- the Census Bureau national place-by-county FIPS code file: pipe-delimited,
  one row per place per county it lies in, census designated places included;
- the NCES EDGE school district geographic relationship file: a zip whose
  LEA-to-county workbook has one row per school district per county.

County subdivisions need neither: their TIGER/Line row carries the county.
County names come from the TIGER/Line county layer's ``NAME``.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections.abc import Iterable, Mapping
from logging import getLogger

from openpyxl import load_workbook
from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.sources.census_tiger import TigerRecord
from src.sources.snapshot import Snapshot, SnapshotSpec, source_from_snapshot

logger = getLogger(__name__)

PLACE_BY_COUNTY_SOURCE = "census_codes"
PLACE_BY_COUNTY_SOURCE_NAME = "Census Bureau FIPS Codes"
PLACE_BY_COUNTY_URL = (
    "https://www2.census.gov/geo/docs/reference/codes{release}/"
    "national_place_by_county{release}.txt"
)

LEA_COUNTY_SOURCE = "nces_edge"
LEA_COUNTY_SOURCE_NAME = "NCES EDGE"
LEA_COUNTY_DATASET = "School District Geographic Relationship Files, LEA to county"
LEA_COUNTY_URL = "https://nces.ed.gov/programs/edge/data/GRF{yy}.zip"
LEA_COUNTY_MEMBER_SUFFIX = "_lea_county.xlsx"

_STATEFP = re.compile(r"^\d{2}$")
_COUNTYFP = re.compile(r"^\d{3}$")
_PLACEFP = re.compile(r"^\d{5}$")
_LEAID = re.compile(r"^\d{7}$")
_STCOUNTY = re.compile(r"^\d{5}$")


class CountyLinkRowError(BaseModel):
    """A row that could not be read as a link to a county."""

    model_config = ConfigDict(frozen=True)

    file: str
    line: int
    key: str
    reason: str


class CountyLinks(BaseModel):
    """County FIPS codes, sorted, keyed by the seven-digit GEOID of a place or district."""

    model_config = ConfigDict(frozen=True)

    counties: dict[str, list[str]] = {}
    errors: list[CountyLinkRowError] = []
    source: Source | None = None

    def counties_for(self, geoid: str) -> list[str]:
        return list(self.counties.get(geoid, []))


class CountyNames(BaseModel):
    """County names keyed by five-digit county GEOID (state + county FIPS)."""

    model_config = ConfigDict(frozen=True)

    names: dict[str, str] = {}
    source: Source | None = None

    def name_for(self, statefp: str, countyfp: str) -> str | None:
        return self.names.get(f"{statefp}{countyfp}")


class CountyLookup(BaseModel):
    """Everything the resolver needs to list a Division's counties."""

    model_config = ConfigDict(frozen=True)

    places: CountyLinks | None = None
    school_districts: CountyLinks | None = None
    names: CountyNames | None = None


def _links(
    pairs: Iterable[tuple[str, str]],
    errors: list[CountyLinkRowError],
    source: Source | None = None,
) -> CountyLinks:
    counties: dict[str, set[str]] = {}
    for geoid, countyfp in pairs:
        counties.setdefault(geoid, set()).add(countyfp)
    return CountyLinks(
        counties={geoid: sorted(codes) for geoid, codes in sorted(counties.items())},
        errors=errors,
        source=source,
    )


def place_by_county_spec(release: str = "2020") -> SnapshotSpec:
    """Snapshot spec for the national place-by-county file of one vintage."""
    url = PLACE_BY_COUNTY_URL.format(release=release)
    return SnapshotSpec(
        source=PLACE_BY_COUNTY_SOURCE,
        source_name=PLACE_BY_COUNTY_SOURCE_NAME,
        dataset=f"{release} FIPS Codes, National Place by County",
        release=release,
        filename=url.rsplit("/", 1)[-1],
        url=url,
    )


def parse_place_by_county(text: str, file: str) -> CountyLinks:
    """Read the pipe-delimited place-by-county file (header row included)."""
    pairs: list[tuple[str, str]] = []
    errors: list[CountyLinkRowError] = []
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter="|")
    for line, row in enumerate(reader, start=2):
        statefp = (row.get("STATEFP") or "").strip()
        countyfp = (row.get("COUNTYFP") or "").strip()
        placefp = (row.get("PLACEFP") or "").strip()
        key = f"{statefp}{placefp}"
        problems = [
            f"{column} is malformed: {value!r}"
            for column, value, pattern in (
                ("STATEFP", statefp, _STATEFP),
                ("COUNTYFP", countyfp, _COUNTYFP),
                ("PLACEFP", placefp, _PLACEFP),
            )
            if not pattern.match(value)
        ]
        if problems:
            errors.append(
                CountyLinkRowError(
                    file=file, line=line, key=key, reason="; ".join(problems)
                )
            )
            continue
        pairs.append((key, countyfp))
    return _links(pairs, errors)


def parse_place_by_county_snapshot(snapshot: Snapshot) -> CountyLinks:
    links = parse_place_by_county(snapshot.read_text(), snapshot.path.name)
    links = links.model_copy(
        update={
            "source": source_from_snapshot(
                snapshot.metadata,
                slug=f"census_fips_place_by_county_{snapshot.metadata.release}",
                source_description="Counties each Census place lies in",
            )
        }
    )
    _log(links, snapshot.path.name)
    return links


def lea_county_spec(year: int | str) -> SnapshotSpec:
    """Snapshot spec for the NCES EDGE relationship zip of one TIGER vintage."""
    url = LEA_COUNTY_URL.format(yy=f"{int(year) % 100:02d}")
    return SnapshotSpec(
        source=LEA_COUNTY_SOURCE,
        source_name=LEA_COUNTY_SOURCE_NAME,
        dataset=LEA_COUNTY_DATASET,
        release=str(int(year)),
        filename=url.rsplit("/", 1)[-1],
        url=url,
    )


def parse_lea_county_rows(
    rows: Iterable[Mapping[str, str]], file: str, *, first_line: int = 2
) -> CountyLinks:
    """Read LEA-to-county rows keyed by ``LEAID`` and ``STCOUNTY``."""
    pairs: list[tuple[str, str]] = []
    errors: list[CountyLinkRowError] = []
    for line, row in enumerate(rows, start=first_line):
        leaid = str(row.get("LEAID") or "").strip()
        stcounty = str(row.get("STCOUNTY") or "").strip()
        problems = []
        if not _LEAID.match(leaid):
            problems.append(f"LEAID is malformed: {leaid!r}")
        if not _STCOUNTY.match(stcounty):
            problems.append(f"STCOUNTY is malformed: {stcounty!r}")
        elif leaid[:2] != stcounty[:2]:
            problems.append(f"STCOUNTY {stcounty!r} is not in the state of {leaid!r}")
        if problems:
            errors.append(
                CountyLinkRowError(
                    file=file, line=line, key=leaid, reason="; ".join(problems)
                )
            )
            continue
        pairs.append((leaid, stcounty[2:]))
    return _links(pairs, errors)


def _workbook_rows(content: bytes) -> list[dict[str, str]]:
    workbook = load_workbook(io.BytesIO(content), read_only=True)
    try:
        rows = workbook.worksheets[0].iter_rows(values_only=True)
        header = [str(cell) if cell is not None else "" for cell in next(rows, ())]
        return [
            {
                column: "" if cell is None else str(cell)
                for column, cell in zip(header, row)
            }
            for row in rows
        ]
    finally:
        workbook.close()


def parse_lea_county_snapshot(snapshot: Snapshot) -> CountyLinks:
    """Read the LEA-to-county workbook inside a fetched relationship zip."""
    with zipfile.ZipFile(snapshot.path) as archive:
        members = [
            name
            for name in archive.namelist()
            if name.lower().endswith(LEA_COUNTY_MEMBER_SUFFIX)
        ]
        if len(members) != 1:
            raise ValueError(
                f"expected one *{LEA_COUNTY_MEMBER_SUFFIX} in {snapshot.path.name}, "
                f"found {len(members)}"
            )
        content = archive.read(members[0])
    member = members[0].rsplit("/", 1)[-1]
    links = parse_lea_county_rows(_workbook_rows(content), member)
    links = links.model_copy(
        update={
            "source": source_from_snapshot(
                snapshot.metadata,
                slug=f"nces_edge_lea_county_{snapshot.metadata.release}",
                source_description="Counties each school district lies in",
            )
        }
    )
    _log(links, snapshot.path.name)
    return links


def county_names_from_tiger(
    records: Iterable[TigerRecord], source: Source | None = None
) -> CountyNames:
    """County names from TIGER/Line county rows; other rows are ignored."""
    return CountyNames(
        names={
            record.geoid: record.name
            for record in records
            if record.geography == "county"
        },
        source=source,
    )


def _log(links: CountyLinks, name: str) -> None:
    logger.info(
        "county links parsed",
        extra={
            "snapshot_file": name,
            "geographies": len(links.counties),
            "row_errors": len(links.errors),
        },
    )
