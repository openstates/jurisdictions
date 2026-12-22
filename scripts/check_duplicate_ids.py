"""Fail when two record files carry the same ``id``.

    uv run python scripts/check_duplicate_ids.py
    uv run python scripts/check_duplicate_ids.py --root path/to/checkout

Every record's ``id`` must be unique across the published files. This reads
the top-level ``id`` of each YAML file under the record directories (except
the ``examples/`` trees, which mirror ``tests/sample_output``), and lists each
id that more than one file carries, with every file that carries it. The exit
status is 1 when any id repeats.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
RECORD_DIRS = ("divisions", "jurisdictions")
SKIP = "examples"

logger = logging.getLogger(__name__)

_Loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _record_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for name in RECORD_DIRS:
        record_dir = root / name
        if not record_dir.is_dir():
            continue
        files.extend(
            path
            for path in sorted(record_dir.rglob("*.yaml"))
            if SKIP not in path.relative_to(record_dir).parts
        )
    return files


def _record_id(path: Path) -> str | None:
    with path.open(encoding="utf-8") as handle:
        data = yaml.load(handle, Loader=_Loader)
    if not isinstance(data, dict) or data.get("id") is None:
        return None
    return str(data["id"])


def find_duplicate_ids(root: Path = REPO_ROOT) -> dict[str, list[Path]]:
    """Each id more than one record file under ``root`` carries, with those files."""
    files_by_id: dict[str, list[Path]] = {}
    for path in _record_files(root):
        record_id = _record_id(path)
        if record_id is not None:
            files_by_id.setdefault(record_id, []).append(path)
    return {
        record_id: paths for record_id, paths in files_by_id.items() if len(paths) > 1
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fail when two record files carry the same id."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=REPO_ROOT,
        help="checkout to scan (default: this repository)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args(argv)
    duplicates = find_duplicate_ids(args.root)
    for record_id, paths in duplicates.items():
        print(record_id)
        for path in paths:
            print(f"  {path.relative_to(args.root)}")
    logger.info(
        "duplicate ids found" if duplicates else "every record id is unique",
        extra={"duplicate_count": len(duplicates)},
    )
    return 1 if duplicates else 0


if __name__ == "__main__":
    sys.exit(main())
