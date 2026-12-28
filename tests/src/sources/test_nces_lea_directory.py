import io
import zipfile
from datetime import UTC, datetime

from src.sources.nces_lea_directory import (
    LEA_DIRECTORY_SOURCE,
    lea_directory_spec,
    parse_lea_directory,
    parse_snapshot,
)
from src.sources.snapshot import SnapshotStore

HEADER = "SCHOOL_YEAR,FIPST,ST,LEA_NAME,ST_LEAID,LEAID,WEBSITE,SY_STATUS_TEXT\n"
ROWS = (
    "2024-2025,48,TX,AUSTIN ISD,TX-227901,4808940,http://www.austinisd.org,Open\n"
    "2024-2025,53,WA,Tacoma School District,,5308700,,Open\n"
    "2024-2025,48,TX,BROKEN,TX-000000,48089,http://example.org,Open\n"
)


def test_the_directory_gives_each_district_its_website_by_leaid() -> None:
    directory = parse_lea_directory(HEADER + ROWS, "excerpt.csv")

    austin = directory.entry_for("4808940")
    assert austin is not None
    assert austin.name == "AUSTIN ISD"
    assert austin.website == "http://www.austinisd.org"


def test_a_district_without_a_website_has_none() -> None:
    directory = parse_lea_directory(HEADER + ROWS, "excerpt.csv")

    tacoma = directory.entry_for("5308700")
    assert tacoma is not None
    assert tacoma.website is None


def test_the_directory_gives_each_district_its_state_id_as_published() -> None:
    directory = parse_lea_directory(HEADER + ROWS, "excerpt.csv")

    assert directory.entry_for("4808940").st_leaid == "TX-227901"


def test_a_district_without_a_state_id_has_none() -> None:
    directory = parse_lea_directory(HEADER + ROWS, "excerpt.csv")

    assert directory.entry_for("5308700").st_leaid is None


def test_a_malformed_leaid_is_reported_not_read() -> None:
    directory = parse_lea_directory(HEADER + ROWS, "excerpt.csv")

    assert directory.entry_for("48089") is None
    [error] = directory.errors
    assert (error.line, error.key) == (4, "48089")


def test_the_spec_names_the_2024_25_directory() -> None:
    spec = lea_directory_spec()

    assert spec.source == LEA_DIRECTORY_SOURCE
    assert spec.release == "2024-2025"
    assert spec.url == "https://nces.ed.gov/ccd/Data/zip/ccd_lea_029_2425_w_1a_073025.zip"


def test_a_zip_snapshot_is_read_from_its_csv_member(tmp_path) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("ccd_lea_029_2425_w_1a_073025.csv", HEADER + ROWS)
        archive.writestr("ccd_lea_029_2425_w_1a_073025.sas7bdat", b"not csv")
    snapshot = SnapshotStore(tmp_path).put(
        lea_directory_spec(),
        buffer.getvalue(),
        retrieved_at=datetime(2026, 12, 27, tzinfo=UTC),
    )

    directory = parse_snapshot(snapshot)

    assert directory.entry_for("4808940").website == "http://www.austinisd.org"
    assert directory.source is not None
    assert directory.source.slug == "nces_ccd_lea_2024_2025"
    assert directory.source.source_name == "NCES Common Core of Data"
    assert directory.source.license == "public-domain"
