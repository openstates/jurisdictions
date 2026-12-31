"""A record's id and filename depend on its OCDid alone.

Changing what the canonical path reads (the Census listing's release and
retrieval date) or what a fixture object carries (updated_at, website,
source release and retrieval date, geometry) must not move the id or the
filename. The id is always ``generate_id(ocdid)``.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from pydantic import HttpUrl

from src.models.division import Boundary, Geometry
from src.render_yaml import write_yaml_record
from src.survey_run import TerminalState, build_government
from src.utils.deterministic_id import generate_id
from tests.integration.golden.harness import (
    dump_golden_record,
    load_division_fixtures,
    load_jurisdiction_fixtures,
    load_normalized_government_fixtures,
    load_survey_fixture_inputs,
    record_key,
)

SAUSALITO = "ocd-division/country:us/state:ca/place:sausalito"
SAUSALITO_GOV = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
SAUSALITO_GUS = "161205"
ASOF_B = datetime(2026, 4, 11, 12, 0, 0, tzinfo=UTC)


def _render(government, governments, inputs, root: Path) -> dict[str, tuple[Path, dict]]:
    """Build one government on the canonical path; index its files by record key."""
    build = build_government(government, inputs, governments=governments)
    assert build.terminal_state is TerminalState.WRITTEN, build.reason
    out: dict[str, tuple[Path, dict]] = {}
    for record in build.records:
        path = write_yaml_record(record, root, namespace="test")
        data = yaml.safe_load(path.read_text())
        out[record_key(data)] = (path.relative_to(root), data)
    return out


@pytest.mark.integration
@pytest.mark.golden
def test_canonical_output_keeps_id_and_filename_when_inputs_change(tmp_path):
    inputs = load_survey_fixture_inputs()
    governments = load_normalized_government_fixtures().records
    sausalito = next(g for g in governments if g.census_government_id == SAUSALITO_GUS)
    later = sausalito.model_copy(
        update={
            "source": sausalito.source.model_copy(
                update={"release": "2027", "retrieval_date": ASOF_B}
            )
        }
    )
    later_governments = [later if g is sausalito else g for g in governments]

    before = _render(sausalito, governments, inputs, tmp_path / "a")
    after = _render(later, later_governments, inputs, tmp_path / "b")

    assert {SAUSALITO, SAUSALITO_GOV} <= set(before)
    assert set(before) == set(after)
    for key, (path_a, data_a) in before.items():
        path_b, data_b = after[key]
        assert path_a == path_b, key
        assert data_a["id"] == data_b["id"], key
    for ocdid in (SAUSALITO, SAUSALITO_GOV):
        assert before[ocdid][1]["id"] == str(generate_id(ocdid))

    # The changed input did reach the output; only identity stayed put.
    assert before[SAUSALITO_GOV][1] != after[SAUSALITO_GOV][1]


@pytest.mark.integration
@pytest.mark.golden
def test_fixture_dump_keeps_filename_when_mutable_facts_change(tmp_path):
    division = next(d for d in load_division_fixtures() if d.ocdid == SAUSALITO)
    jurisdiction = next(
        j for j in load_jurisdiction_fixtures() if j.ocdid == SAUSALITO_GOV
    )

    later_division_sourcing = division.sourcing.model_copy(deep=True)
    for key, source in later_division_sourcing.sources.items():
        later_division_sourcing.sources[key] = source.model_copy(
            update={"release": "2025", "retrieval_date": ASOF_B}
        )
    changed_division = division.model_copy(
        update={
            "updated_at": ASOF_B,
            "sourcing": later_division_sourcing,
            "geometries": [
                Geometry(
                    valid_from=ASOF_B,
                    valid_to=None,
                    boundary=Boundary(),
                    url="https://example.gov/boundary.geojson",
                )
            ],
        }
    )
    later_jurisdiction_sourcing = jurisdiction.sourcing.model_copy(deep=True)
    for key, source in later_jurisdiction_sourcing.sources.items():
        later_jurisdiction_sourcing.sources[key] = source.model_copy(
            update={"release": "2025"}
        )
    changed_jurisdiction = jurisdiction.model_copy(
        update={
            "updated_at": ASOF_B,
            "url": HttpUrl("https://sausalito.example.gov/"),
            "sourcing": later_jurisdiction_sourcing,
        }
    )

    for original, changed in (
        (division, changed_division),
        (jurisdiction, changed_jurisdiction),
    ):
        path_original = dump_golden_record(original, tmp_path / "before")
        path_changed = dump_golden_record(changed, tmp_path / "after")
        assert path_original.relative_to(
            tmp_path / "before"
        ) == path_changed.relative_to(tmp_path / "after")
        assert changed.id == original.id == generate_id(original.ocdid)
        assert yaml.safe_load(path_changed.read_text()) != yaml.safe_load(
            path_original.read_text()
        )
