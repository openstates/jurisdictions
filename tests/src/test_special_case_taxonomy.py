import importlib
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.special_case_taxonomy import Handling, load_special_cases

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC = REPO_ROOT / "docs" / "special_cases.md"
TAXONOMY = load_special_cases()
RULE_EXCEPTION_NAME = re.compile(r'OCDIDException\(\s*name="([^"]+)"')


def _doc_lines() -> list[str]:
    return DOC.read_text(encoding="utf-8").splitlines()


def _doc_table_cases() -> list[str]:
    lines = _doc_lines()
    start = next(i for i, line in enumerate(lines) if line.startswith("| Case |"))
    cases = []
    for line in lines[start + 2 :]:
        if not line.startswith("|"):
            break
        cases.append(line.split("|")[1].strip())
    return cases


def _doc_headings() -> set[str]:
    return {line[3:].strip() for line in _doc_lines() if line.startswith("## ")}


def _resolve(target: str) -> tuple[Path, Any]:
    """The file a ``handled_by`` entry names, and its symbol (None for a file)."""
    path, _, symbol = target.partition(":")
    file = REPO_ROOT / path
    if not symbol:
        return file, None
    module = importlib.import_module(path.removesuffix(".py").replace("/", "."))
    return file, getattr(module, symbol)


def _code_values(value: Any) -> frozenset[str] | None:
    """The codes a constant holds, or None when it is not a code constant."""
    if isinstance(value, str):
        return frozenset({value})
    if isinstance(value, dict):
        return frozenset(value)
    if isinstance(value, (set, frozenset, tuple, list)):
        return frozenset(value)
    return None


def test_kinds_match_the_rows_of_the_special_cases_doc_in_order() -> None:
    assert [kind.name for kind in TAXONOMY.kinds] == _doc_table_cases()


def test_every_section_is_a_heading_of_the_special_cases_doc() -> None:
    headings = _doc_headings()
    missing = {k.id: k.section for k in TAXONOMY.kinds if k.section and k.section not in headings}

    assert not missing


def test_every_handled_by_entry_names_an_existing_file_and_symbol() -> None:
    for kind in TAXONOMY.kinds:
        for target in kind.handled_by:
            file, _ = _resolve(target)
            assert file.is_file(), f"{kind.id}: {target}"


def test_every_recognizing_config_file_exists() -> None:
    for kind in TAXONOMY.kinds:
        config = kind.recognized_by.config
        if config:
            assert (REPO_ROOT / config).is_file(), f"{kind.id}: {config}"


def test_census_codes_are_the_codes_the_named_constants_hold() -> None:
    for kind in TAXONOMY.kinds:
        codes = kind.recognized_by.census_codes()
        if not codes:
            continue
        held = [_code_values(_resolve(t)[1]) for t in kind.handled_by]
        held_codes = frozenset().union(*(values for values in held if values))

        assert held_codes, f"{kind.id} names no code constant"
        assert codes <= held_codes, f"{kind.id}: {sorted(codes - held_codes)}"


def test_every_code_a_named_constant_holds_belongs_to_a_kind() -> None:
    constants: dict[str, frozenset[str]] = {}
    for kind in TAXONOMY.kinds:
        for target in kind.handled_by:
            values = _code_values(_resolve(target)[1])
            if values is not None:
                constants[target] = values

    for target, values in constants.items():
        claimed = frozenset().union(
            *(k.recognized_by.census_codes() for k in TAXONOMY.kinds if target in k.handled_by)
        )
        assert values <= claimed, f"{target}: {sorted(values - claimed)}"


def test_rule_exception_names_match_the_ones_the_pipeline_records() -> None:
    recorded = {
        name
        for path in (REPO_ROOT / "src").rglob("*.py")
        for name in RULE_EXCEPTION_NAME.findall(path.read_text(encoding="utf-8"))
    }
    listed = {name for kind in TAXONOMY.kinds for name in kind.rule_exceptions}

    assert recorded
    assert listed == recorded


def test_handling_matches_what_recognizes_the_kind() -> None:
    for kind in TAXONOMY.kinds:
        recognition = kind.recognized_by
        if kind.handling is Handling.CENSUS_CODE:
            assert recognition.census_codes(), kind.id
        if kind.handling is Handling.CONFIG_LIST:
            assert recognition.config, kind.id
        if kind.handling is Handling.UPSTREAM:
            assert recognition.ocd_roster, kind.id


def test_kind_is_found_by_rule_exception_name() -> None:
    assert TAXONOMY.for_rule_exception("louisiana.parish_segment") == TAXONOMY.by_id(
        "louisiana_parish"
    )
    assert TAXONOMY.for_rule_exception("unknown.rule") is None


def test_unknown_kind_id_raises() -> None:
    with pytest.raises(KeyError):
        TAXONOMY.by_id("not_a_kind")


def test_duplicate_kind_ids_are_rejected(tmp_path: Path) -> None:
    kind = TAXONOMY.kinds[0].model_dump(mode="json")
    renamed = {**kind, "name": "Another name"}
    path = tmp_path / "special_cases.yaml"
    path.write_text(yaml.safe_dump({"kinds": [kind, renamed]}), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate special case ids"):
        load_special_cases(path)


def test_unknown_fields_are_rejected(tmp_path: Path) -> None:
    kind = {**TAXONOMY.kinds[0].model_dump(mode="json"), "owner": "someone"}
    path = tmp_path / "special_cases.yaml"
    path.write_text(yaml.safe_dump({"kinds": [kind]}), encoding="utf-8")

    with pytest.raises(ValueError):
        load_special_cases(path)
