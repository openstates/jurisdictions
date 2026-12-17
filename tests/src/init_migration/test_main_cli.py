"""Tests for main.py CLI argument parsing and run orchestration."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from civic_schemas.ids import generate_id
from civic_schemas.shared.ocdid import OCDIdParsed
from src.init_migration import main as main_module
from src.init_migration.main import parse_args
from src.init_migration.pipeline_models import (
    GeneratorReq,
    GeneratorResp,
    GeneratorStatus,
    OCDidIngestResp,
    Status,
)


def _ingest(ocdid: str) -> OCDidIngestResp:
    return OCDidIngestResp(
        uuid=generate_id(ocdid),
        ocdid=OCDIdParsed.parse_ocdid(ocdid),
        raw_record={},
    )


def test_every_record_in_a_run_shares_one_asof(monkeypatch, tmp_path):
    matched = [
        _ingest("ocd-division/country:us/state:wa/place:seattle"),
        _ingest("ocd-division/country:us/state:wa/place:tacoma"),
    ]
    requests: list[GeneratorReq] = []

    class FakeDownloads:
        def __init__(self, **_):
            pass

        async def run_downloads(self, force):
            return {}

    class FakeMatcher:
        def __init__(self, **_):
            pass

        def run_matching(self, show_progress):
            return SimpleNamespace(matched=matched)

    class FakePipeline:
        def __init__(self, req):
            requests.append(req)
            self.req = req

        async def run(self):
            return GeneratorResp(
                data=self.req.data,
                status=GeneratorStatus(status=Status.SUCCESS),
                division_path=None,
                jurisdiction_path=None,
            )

    csv = tmp_path / "validation.csv"
    monkeypatch.setattr(main_module, "resolve_states", lambda _: ["wa"])
    monkeypatch.setattr(main_module, "load_overrides", lambda: None)
    monkeypatch.setattr(main_module, "DownloadManager", FakeDownloads)
    monkeypatch.setattr(main_module, "OCDidMatcher", FakeMatcher)
    monkeypatch.setattr(main_module, "GeneratePipeline", FakePipeline)
    monkeypatch.setattr(main_module, "_cache_validation_csv", lambda: (csv, csv, csv))
    monkeypatch.setattr(main_module, "store_generation_tracking", lambda _: None)
    monkeypatch.setattr(main_module, "export_to_parquet", lambda **_: None)
    monkeypatch.setattr(main_module, "print_summary", lambda *_: None)

    asyncio.run(main_module.run_pipeline(parse_args(["--state", "wa"])))

    assert len(requests) == 2
    assert requests[0].asof_datetime == requests[1].asof_datetime
    assert all(isinstance(req.validation_data_division_filepath, str) for req in requests)
    assert Path(requests[0].validation_data_division_filepath) == csv


def test_parse_args_defaults():
    """Default args should process all states with no force."""
    args = parse_args([])
    assert args.state is None
    assert args.force is False
    assert args.log_dir == "logs"


def test_parse_args_single_state():
    """--state wa should parse a single state."""
    args = parse_args(["--state", "wa"])
    assert args.state == "wa"


def test_parse_args_multiple_states():
    """--state wa,tx,oh should parse comma-separated states."""
    args = parse_args(["--state", "wa,tx,oh"])
    assert args.state == "wa,tx,oh"


def test_parse_args_force():
    """--force should set force=True."""
    args = parse_args(["--force"])
    assert args.force is True


def test_parse_args_log_dir():
    """--log-dir should override default."""
    args = parse_args(["--log-dir", "/tmp/my_logs"])
    assert args.log_dir == "/tmp/my_logs"
