import io
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from openpyxl import Workbook
from pydantic import ValidationError

from src.sources.census_tiger import TigerRecord
from src.sources.county_links import (
    CountyLinks,
    county_names_from_tiger,
    lea_county_spec,
    parse_lea_county_rows,
    parse_lea_county_snapshot,
    parse_place_by_county,
    parse_place_by_county_snapshot,
    place_by_county_spec,
)
from src.sources.snapshot import SnapshotStore, load_snapshot

PLACE_FIXTURE = Path("tests/fixtures/census_codes/national_place_by_county2020.txt")
PLACE_URL = (
    "https://www2.census.gov/geo/docs/reference/codes2020/"
    "national_place_by_county2020.txt"
)
HEADER = "STATE|STATEFP|COUNTYFP|COUNTYNAME|PLACEFP|PLACENS|PLACENAME|TYPE|CLASSFP|FUNCSTAT"
LEA_HEADER = (
    "LEAID",
    "NAME_LEA25",
    "STCOUNTY",
    "NAME_COUNTY25",
    "COUNT",
    "LANDAREA",
    "WATERAREA",
)


def test_a_single_county_place_lists_its_county() -> None:
    links = parse_place_by_county_snapshot(load_snapshot(PLACE_FIXTURE))

    assert links.counties_for("0670364") == ["041"]


def test_a_place_in_several_counties_lists_each_county_sorted() -> None:
    links = parse_place_by_county_snapshot(load_snapshot(PLACE_FIXTURE))

    assert links.counties_for("4805000") == ["021", "209", "453", "491"]


def test_a_cdp_lists_its_county() -> None:
    links = parse_place_by_county_snapshot(load_snapshot(PLACE_FIXTURE))

    assert links.counties_for("0645820") == ["041"]


def test_a_place_missing_from_the_file_lists_no_county() -> None:
    links = parse_place_by_county_snapshot(load_snapshot(PLACE_FIXTURE))

    assert links.counties_for("0699999") == []


def test_place_links_cite_the_reference_file() -> None:
    links = parse_place_by_county_snapshot(load_snapshot(PLACE_FIXTURE))

    assert links.errors == []
    assert links.source is not None
    assert str(links.source.source_url) == PLACE_URL
    assert links.source.release == "2020"


def test_malformed_place_rows_are_reported_not_linked() -> None:
    rows = [
        HEADER,
        "CA|06|41|Marin County|70364|02411834|Sausalito city|INCORPORATED PLACE|C1|A",
        "CA|06|041|Marin County|7036|02411834|Sausalito city|INCORPORATED PLACE|C1|A",
        "CA|06|041|Marin County|45820|02628816|Marin City CDP|CENSUS DESIGNATED PLACE|U1|S",
    ]

    links = parse_place_by_county("\n".join(rows), "national_place_by_county2020.txt")

    assert links.counties == {"0645820": ["041"]}
    assert [(error.line, error.key) for error in links.errors] == [
        (2, "0670364"),
        (3, "067036"),
    ]


def test_a_repeated_place_county_row_is_listed_once() -> None:
    row = "CA|06|041|Marin County|70364|02411834|Sausalito city|INCORPORATED PLACE|C1|A"

    links = parse_place_by_county(f"{HEADER}\n{row}\n{row}", "file.txt")

    assert links.counties_for("0670364") == ["041"]


def _lea_row(leaid: str, stcounty: str) -> dict[str, str]:
    return dict(zip(LEA_HEADER, (leaid, "District", stcounty, "County", "1", "1", "0")))


def test_a_school_district_in_several_counties_lists_each_county_sorted() -> None:
    links = parse_lea_county_rows(
        [_lea_row("0100001", "01045"), _lea_row("0100001", "01031")],
        "grf25_lea_county.xlsx",
    )

    assert links.counties_for("0100001") == ["031", "045"]
    assert links.errors == []


def test_a_school_district_county_in_another_state_is_reported() -> None:
    links = parse_lea_county_rows(
        [_lea_row("4808940", "48453"), _lea_row("4808940", "40001")],
        "grf25_lea_county.xlsx",
    )

    assert links.counties_for("4808940") == ["453"]
    assert [(error.line, error.key) for error in links.errors] == [(3, "4808940")]


def test_malformed_school_district_rows_are_reported() -> None:
    links = parse_lea_county_rows(
        [_lea_row("480894", "48453"), _lea_row("4808940", "4845")],
        "grf25_lea_county.xlsx",
    )

    assert links.counties == {}
    assert len(links.errors) == 2


def _grf_zip(rows: list[tuple[str, ...]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(LEA_HEADER)
    for row in rows:
        sheet.append(row)
    table = io.BytesIO()
    workbook.save(table)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("GRF25/grf25_lea_county.xlsx", table.getvalue())
        handle.writestr("GRF25/grf25_lea_place.xlsx", b"not read")
    return archive.getvalue()


def test_school_district_links_are_read_from_the_relationship_zip(tmp_path) -> None:
    store = SnapshotStore(tmp_path)
    snapshot = store.put(
        lea_county_spec(2025),
        _grf_zip(
            [
                ("4808940", "Austin Independent School District", "48453",
                 "Travis County", "1", "228.7", "1.3"),
                ("0636000", "Sausalito Elementary School District", "06041",
                 "Marin County", "1", "12.7", "8.6"),
            ]
        ),
        retrieved_at=datetime(2026, 12, 13, tzinfo=UTC),
    )

    links = parse_lea_county_snapshot(snapshot)

    assert links.counties == {"0636000": ["041"], "4808940": ["453"]}
    assert links.errors == []
    assert links.source is not None
    assert str(links.source.source_url) == "https://nces.ed.gov/programs/edge/data/GRF25.zip"
    assert links.source.release == "2025"


def test_a_relationship_zip_without_the_county_table_is_rejected(tmp_path) -> None:
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("GRF25/grf25_lea_place.xlsx", b"not read")
    snapshot = SnapshotStore(tmp_path).put(
        lea_county_spec(2025),
        archive.getvalue(),
        retrieved_at=datetime(2026, 12, 13, tzinfo=UTC),
    )

    with pytest.raises(ValueError, match="lea_county"):
        parse_lea_county_snapshot(snapshot)


def test_snapshot_specs_name_the_published_files() -> None:
    place = place_by_county_spec("2020")
    lea = lea_county_spec(2025)

    assert place.filename == "national_place_by_county2020.txt"
    assert place.url == PLACE_URL
    assert lea.filename == "GRF25.zip"
    assert lea.url == "https://nces.ed.gov/programs/edge/data/GRF25.zip"
    assert lea.release == "2025"


def _county(statefp: str, countyfp: str, name: str) -> TigerRecord:
    return TigerRecord(
        layer="county",
        geography="county",
        geoid=f"{statefp}{countyfp}",
        name=name,
        statefp=statefp,
        countyfp=countyfp,
    )


def test_county_names_come_from_the_tiger_county_name() -> None:
    place = TigerRecord(
        layer="place", geography="place", geoid="0670364", name="Sausalito", statefp="06"
    )

    names = county_names_from_tiger(
        [_county("48", "453", "Travis"), _county("06", "041", "Marin"), place]
    )

    assert names.names == {"06041": "Marin", "48453": "Travis"}
    assert names.name_for("48", "453") == "Travis"
    assert names.name_for("48", "999") is None


def test_county_links_are_frozen() -> None:
    links = CountyLinks(counties={"0670364": ["041"]})

    with pytest.raises(ValidationError):
        links.counties = {}
