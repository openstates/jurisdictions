"""One comparison per checked-in golden file.

Each file under ``tests/sample_output/`` is regenerated from its fixture
object into a temporary directory and compared field by field, including
its relative path.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests.integration.golden.harness import (
    DIVISIONS,
    FILE_PATH_FIELD,
    GOLDEN_ROOT,
    JURISDICTIONS,
    ORGANIZATIONS,
    Difference,
    diff_structures,
    format_differences,
    load_yaml_tree,
    record_key,
    regenerate_from_fixtures,
)

# Division, Jurisdiction and Organization records regenerate from fixture objects; quarantine
# records are produced by the pipeline and have their own test.
GOLDEN_FILES = sorted(
    p.relative_to(GOLDEN_ROOT)
    for kind in (DIVISIONS, JURISDICTIONS, ORGANIZATIONS)
    for p in (GOLDEN_ROOT / kind).rglob("*.yaml")
)


@pytest.fixture(scope="module")
def regenerated(tmp_path_factory):
    root = tmp_path_factory.mktemp("golden_regen")
    regenerate_from_fixtures(root)
    return load_yaml_tree(root)


@pytest.mark.integration
@pytest.mark.golden
@pytest.mark.parametrize("relative", GOLDEN_FILES, ids=str)
def test_golden_file_matches_regenerated_record(relative: Path, regenerated):
    expected = yaml.safe_load((GOLDEN_ROOT / relative).read_text())
    key = (relative.parts[0], record_key(expected))
    counterparts = regenerated.get(key, [])
    assert counterparts, f"{relative}: no regenerated counterpart for {key[1]}"
    assert len(counterparts) == 1, f"{relative}: more than one regenerated file"

    actual_relative, actual = counterparts[0]
    differences: list[Difference] = []
    if actual_relative != relative:
        differences.append(
            Difference(
                str(relative), FILE_PATH_FIELD, str(relative), str(actual_relative)
            )
        )
    differences += [
        Difference(str(relative), path, exp, act)
        for path, exp, act in diff_structures(expected, actual)
    ]
    assert not differences, "\n" + format_differences(differences)
