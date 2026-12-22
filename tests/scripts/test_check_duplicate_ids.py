import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_duplicate_ids.py"
_spec = importlib.util.spec_from_file_location("check_duplicate_ids", _SCRIPT)
assert _spec is not None and _spec.loader is not None
check_duplicate_ids = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_duplicate_ids)

SHARED = "29ce5e12-d1c1-5ba6-94bd-edfb836956bd"
OTHER = "0b8c2a43-5d6e-5f70-8a91-b2c3d4e5f607"


def _write(path: Path, record_id: str | None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = f"id: {record_id}\nname: x\n" if record_id is not None else "name: x\n"
    path.write_text(body)
    return path


def test_two_files_with_one_id_are_reported_with_both_paths(tmp_path: Path) -> None:
    first = _write(tmp_path / "divisions" / "tx" / "local" / "austin.yaml", SHARED)
    second = _write(tmp_path / "jurisdictions" / "tx" / "local" / "austin.yaml", SHARED)
    _write(tmp_path / "divisions" / "wa" / "local" / "seattle.yaml", OTHER)

    duplicates = check_duplicate_ids.find_duplicate_ids(tmp_path)

    assert duplicates == {SHARED: [first, second]}


def test_unique_ids_report_nothing(tmp_path: Path) -> None:
    _write(tmp_path / "divisions" / "tx" / "local" / "austin.yaml", SHARED)
    _write(tmp_path / "divisions" / "wa" / "local" / "seattle.yaml", OTHER)

    assert check_duplicate_ids.find_duplicate_ids(tmp_path) == {}


def test_examples_mirror_the_sample_output_and_are_skipped(tmp_path: Path) -> None:
    _write(tmp_path / "divisions" / "tx" / "local" / "austin.yaml", SHARED)
    _write(tmp_path / "divisions" / "examples" / "tx" / "local" / "austin.yaml", SHARED)

    assert check_duplicate_ids.find_duplicate_ids(tmp_path) == {}


def test_files_without_an_id_are_ignored(tmp_path: Path) -> None:
    _write(tmp_path / "divisions" / "tx" / "local" / "a.yaml", None)
    _write(tmp_path / "divisions" / "tx" / "local" / "b.yaml", None)

    assert check_duplicate_ids.find_duplicate_ids(tmp_path) == {}


def test_main_fails_when_ids_repeat_and_names_both_files(tmp_path: Path, capsys) -> None:
    _write(tmp_path / "divisions" / "tx" / "local" / "austin.yaml", SHARED)
    _write(tmp_path / "jurisdictions" / "tx" / "local" / "austin.yaml", SHARED)

    assert check_duplicate_ids.main(["--root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert SHARED in out
    assert "divisions/tx/local/austin.yaml" in out
    assert "jurisdictions/tx/local/austin.yaml" in out


def test_main_passes_when_ids_are_unique(tmp_path: Path) -> None:
    _write(tmp_path / "divisions" / "tx" / "local" / "austin.yaml", SHARED)

    assert check_duplicate_ids.main(["--root", str(tmp_path)]) == 0
