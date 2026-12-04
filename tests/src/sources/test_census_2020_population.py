from pathlib import Path

import pytest

from src.sources.census_2020_population import (
    CENSUS_DAY,
    parse_csv_snapshot,
)
from src.sources.snapshot import Snapshot, load_snapshot

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "census_2020"
    / "census2020_place_pop100.csv"
)


def test_census_day_is_april_first_2020() -> None:
    assert CENSUS_DAY == "2020-04-01"


def test_parses_pop100_by_geoid() -> None:
    table = parse_csv_snapshot(load_snapshot(FIXTURE))

    assert table.pop100("0645820") == 2993
    assert table.pop100("0670364") == 7269
    assert table.pop100("0600000") is None


def test_source_cites_the_decennial_snapshot() -> None:
    table = parse_csv_snapshot(load_snapshot(FIXTURE))

    assert table.source.release == "2020"
    assert table.source.dataset is not None
    assert "2020 Census" in table.source.dataset
    assert "tigerWMS_Census2020" in str(table.source.source_url)
    assert table.source.retrieval_date is not None


def test_rejects_non_integer_pop100(tmp_path) -> None:
    snapshot = load_snapshot(FIXTURE)
    bad = tmp_path / snapshot.path.name
    bad.write_text("GEOID,NAME,LSADC,POP100\n0645820,Marin City CDP,57,n/a\n")

    with pytest.raises(ValueError, match="POP100"):
        parse_csv_snapshot(Snapshot(path=bad, metadata=snapshot.metadata))


def test_rejects_duplicate_geoid(tmp_path) -> None:
    snapshot = load_snapshot(FIXTURE)
    bad = tmp_path / snapshot.path.name
    bad.write_text(
        "GEOID,NAME,LSADC,POP100\n"
        "0645820,Marin City CDP,57,2993\n"
        "0645820,Marin City CDP,57,2993\n"
    )

    with pytest.raises(ValueError, match="duplicate GEOID"):
        parse_csv_snapshot(Snapshot(path=bad, metadata=snapshot.metadata))
