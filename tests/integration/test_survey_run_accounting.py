"""Every Government Units Survey record in the controlled fixtures is accounted for.

The survey run over the controlled fixtures (Texas, California, Washington
and the District of Columbia) must give each survey record exactly one
terminal state, and written + quarantined + unresolved + out_of_scope must
equal the number of survey records: the rows of every survey sheet, plus each
state government the listing names as the parent of a state unit.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from src.survey_inputs import load_survey_inputs
from src.survey_run import TerminalState, run_survey
from tests.fixtures.survey_run import (
    CONTROLLED_SURVEY_PATHS,
    OPENSTATES_RETRIEVED_AT,
)
from tests.integration.golden.harness import (
    render_canonical_golden_fixtures,
    render_other_golden_fixtures,
    render_texas_golden_fixtures,
)

STATE_UNIT_TYPE = "0 - STATE"


def _survey_records() -> set[tuple[str, str]]:
    """``(sheet, census id)`` for every row of every sheet, and each state parent."""
    records: set[tuple[str, str]] = set()
    parents: set[str] = set()
    for snapshot in CONTROLLED_SURVEY_PATHS.survey:
        with snapshot.path.open(newline="") as handle:
            for row in csv.DictReader(handle):
                records.add((snapshot.kind.value, row["CENSUS_ID_PID6"]))
                if row.get("UNIT_TYPE") == STATE_UNIT_TYPE and row.get(
                    "PARENT_CENSUS_ID_PID6"
                ):
                    parents.add(row["PARENT_CENSUS_ID_PID6"])
    return records | {("parent_reference", parent) for parent in parents}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("survey_run")
    inputs = load_survey_inputs(
        CONTROLLED_SURVEY_PATHS, openstates_retrieved_at=OPENSTATES_RETRIEVED_AT
    )
    return root, run_survey(inputs, root, namespace="test")


@pytest.mark.integration
def test_every_survey_record_has_exactly_one_terminal_state(run) -> None:
    _, summary = run
    survey = _survey_records()

    keys = [(o.source_sheet, o.census_government_id) for o in summary.outcomes]
    assert len(keys) == len(set(keys)), "a survey record reached two terminal states"
    assert set(keys) == survey, "a survey record has no terminal state"


@pytest.mark.integration
def test_terminal_states_add_up_to_the_survey_records(run) -> None:
    _, summary = run
    total = summary.total
    reached = {state: 0 for state in TerminalState}
    for outcome in summary.outcomes:
        reached[outcome.terminal_state] += 1

    assert (
        total.written + total.quarantined + total.unresolved + total.out_of_scope
        == len(_survey_records())
    )
    assert reached == {
        TerminalState.WRITTEN: total.written,
        TerminalState.QUARANTINED: total.quarantined,
        TerminalState.UNRESOLVED: total.unresolved,
        TerminalState.OUT_OF_SCOPE: total.out_of_scope,
    }
    assert summary.balanced


@pytest.mark.integration
def test_written_records_match_the_golden_harness(run, tmp_path) -> None:
    root, _ = run
    render_canonical_golden_fixtures(tmp_path)
    render_texas_golden_fixtures(tmp_path)
    render_other_golden_fixtures(tmp_path)

    def records(base: Path) -> dict[str, bytes]:
        return {
            path.relative_to(base).as_posix(): path.read_bytes()
            for path in sorted(base.rglob("*.yaml"))
            if path.relative_to(base).parts[0] in ("divisions", "jurisdictions")
        }

    assert records(root) == records(tmp_path)
