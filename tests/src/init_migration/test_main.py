"""Tests for Phase 3 setup in main.run_pipeline."""

import argparse
import csv
from collections import Counter
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import polars as pl
import pytest

from src.init_migration import generate_recursive, main
from src.init_migration.ocdid_matcher import MatchResults
from src.init_migration.pipeline_models import OCDidIngestResp
from src.models.ocdid import OCDIdParsed

FIELDS = ["GEOID_Census", "STATEFP", "NAMELSAD", "LSAD", "PLACEFP", "layer"]

PLACE_ROWS = [
    ["5363000", "53", "Seattle city", "25", "63000", "tl_2025_53_place"],
    ["5370000", "53", "Tacoma city", "25", "70000", "tl_2025_53_place"],
    ["5350360", "53", "Oak Harbor city", "25", "50360", "tl_2025_53_place"],
]
STATE_ROWS = [["53", "53", "Washington", "00", "", "tl_2025_us_state"]]
COUNTY_ROWS = [["53033", "53", "King County", "06", "", "tl_2025_53_county"]]

RECORD_OCDIDS = [
    "ocd-division/country:us/state:wa/place:seattle",
    "ocd-division/country:us/state:wa/place:tacoma",
    "ocd-division/country:us/state:wa/place:oak_harbor",
]


def _write_csv(path: Path, rows: list[list[str]]) -> Path:
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    return path


def _ingest_resp(ocdid: str) -> OCDidIngestResp:
    return OCDidIngestResp(
        uuid=uuid5(NAMESPACE_URL, ocdid),
        ocdid=OCDIdParsed.parse_ocdid(ocdid),
        raw_record={},
    )


@pytest.mark.asyncio
async def test_run_pipeline_loads_validation_once_per_run(tmp_path, monkeypatch):
    """A multi-record run reads each validation CSV and ancestor stub once."""
    csv_paths = [
        _write_csv(tmp_path / "divisions.csv", PLACE_ROWS),
        _write_csv(tmp_path / "states.csv", STATE_ROWS),
        _write_csv(tmp_path / "counties.csv", COUNTY_ROWS),
    ]
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    monkeypatch.chdir(output_dir)

    async def fake_run_downloads(self, force=False):
        return {}

    tracking_rows: list[tuple] = []
    monkeypatch.setattr(main.DownloadManager, "run_downloads", fake_run_downloads)
    monkeypatch.setattr(
        main.OCDidMatcher,
        "run_matching",
        lambda self, show_progress=True: MatchResults(
            matched=[_ingest_resp(ocdid) for ocdid in RECORD_OCDIDS]
        ),
    )
    monkeypatch.setattr(main, "_cache_validation_csv", lambda: csv_paths)
    monkeypatch.setattr(main, "store_generation_tracking", tracking_rows.extend)
    monkeypatch.setattr(main, "export_to_parquet", lambda **kwargs: None)

    csv_reads: list[str] = []
    real_read_csv = pl.read_csv

    def counting_read_csv(source, *args, **kwargs):
        csv_reads.append(str(source))
        return real_read_csv(source, *args, **kwargs)

    monkeypatch.setattr(pl, "read_csv", counting_read_csv)

    ancestor_lookups: Counter[str] = Counter()
    real_find_ocdid_paths = generate_recursive.find_ocdid_paths

    def counting_find_ocdid_paths(ocdid, root):
        ancestor_lookups[ocdid] += 1
        return real_find_ocdid_paths(ocdid, root)

    monkeypatch.setattr(
        generate_recursive, "find_ocdid_paths", counting_find_ocdid_paths
    )

    await main.run_pipeline(
        argparse.Namespace(state="wa", force=False, log_dir=str(tmp_path / "logs"))
    )

    assert sorted(csv_reads) == sorted(str(path) for path in csv_paths)
    assert [row[1] for row in tracking_rows] == ["success"] * len(RECORD_OCDIDS)
    assert ancestor_lookups == {
        "ocd-division/country:us/state:wa": 1,
        "ocd-jurisdiction/country:us/state:wa/government": 1,
    }
