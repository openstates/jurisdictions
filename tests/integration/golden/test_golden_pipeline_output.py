"""Every golden Division, Jurisdiction and Organization compared with the survey run's output.

The survey run builds every record of the controlled fixtures. Each golden
file is compared field by field with the record of the same OCD id (an
Organization: the same id). A golden
record or field that no pipeline produces yet is registered in
``tests/integration/golden/gaps.py`` with the ticket that builds its
producer: the comparison leaves it out and reports it, and fails once the
pipeline writes the golden value there, so that its entry is removed.
"""

from __future__ import annotations

import shutil
import warnings
from pathlib import Path

import pytest
import yaml

from src.survey_inputs import load_survey_inputs
from src.survey_run import run_survey
from tests.fixtures.survey_run import CONTROLLED_SURVEY_PATHS, OPENSTATES_RETRIEVED_AT
from tests.integration.golden.gaps import (
    fills,
    gaps_for,
    record_gap,
    without_gaps,
)
from tests.integration.golden.harness import (
    FILE_PATH_FIELD,
    GOLDEN_ROOT,
    RECORD_KINDS,
    Difference,
    diff_structures,
    format_differences,
    load_yaml_tree,
    record_key,
)


class GoldenGapWarning(UserWarning):
    """A golden field left out of the comparison because no pipeline produces it yet."""


GOLDEN_FILES = sorted(
    str(path.relative_to(GOLDEN_ROOT))
    for kind in RECORD_KINDS
    for path in (GOLDEN_ROOT / kind).rglob("*.yaml")
)


def _file_id(relative: str) -> str:
    """``<kind>/<state>/<name>``: the golden path without namespace, level, or uuid."""
    path = Path(relative)
    return f"{path.parts[0]}/{path.parts[2]}/{path.stem.rsplit('_', 1)[0]}"


@pytest.fixture(scope="module")
def survey_records(tmp_path_factory) -> dict[tuple[str, str], list[tuple[Path, dict]]]:
    out = tmp_path_factory.mktemp("survey")
    inputs = load_survey_inputs(
        CONTROLLED_SURVEY_PATHS, openstates_retrieved_at=OPENSTATES_RETRIEVED_AT
    )
    run_survey(inputs, out, namespace="test")
    records = tmp_path_factory.mktemp("records")
    for kind in RECORD_KINDS:
        shutil.copytree(out / kind, records / kind)
    return load_yaml_tree(records)


@pytest.mark.integration
@pytest.mark.golden
@pytest.mark.parametrize("relative", GOLDEN_FILES, ids=_file_id)
def test_golden_file_matches_survey_record(relative: str, survey_records) -> None:
    relative_path = Path(relative)
    expected = yaml.safe_load((GOLDEN_ROOT / relative_path).read_text())
    counterparts = survey_records.get(
        (relative_path.parts[0], record_key(expected)), []
    )

    gap = record_gap(relative)
    if gap is not None:
        assert not counterparts, (
            f"{relative}: the survey run now writes this record ({gap.label}); "
            "remove its entry from tests/integration/golden/gaps.py"
        )
        pytest.xfail(gap.label)

    assert counterparts, f"{relative}: no survey record for {record_key(expected)}"
    assert len(counterparts) == 1, f"{relative}: more than one survey record"
    actual_relative, actual = counterparts[0]

    field_gaps = [gap for gap in gaps_for(relative) if gap.field is not None]
    filled = [gap.label for gap in field_gaps if fills(expected, actual, gap)]
    assert not filled, (
        f"{relative}: the survey run now fills {filled}; "
        "remove these entries from tests/integration/golden/gaps.py"
    )
    for gap in field_gaps:
        warnings.warn(f"{relative}: {gap.label}", GoldenGapWarning, stacklevel=1)

    differences: list[Difference] = []
    if actual_relative != relative_path:
        differences.append(
            Difference(relative, FILE_PATH_FIELD, relative, str(actual_relative))
        )
    differences += [
        Difference(relative, path, exp, act)
        for path, exp, act in diff_structures(
            without_gaps(expected, field_gaps), without_gaps(actual, field_gaps)
        )
    ]
    assert not differences, "\n" + format_differences(differences)
