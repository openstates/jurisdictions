"""The golden gaps registry and the helpers that apply it."""

from __future__ import annotations

import pytest
import yaml
from pydantic import ValidationError

from tests.integration.golden.gaps import (
    GAPS,
    GoldenGap,
    fills,
    gaps_for,
    present_in,
    record_gap,
    without_gaps,
)
from tests.integration.golden.harness import GOLDEN_ROOT

RECORD = {
    "ocdid": "ocd-division/country:us/state:ca/county:marin/school_district:x",
    "identifiers": [
        {"authority": "census", "id_type": "geoid", "value": "0636000"},
        {"authority": "cde", "id_type": "cds_code", "value": "2165474"},
    ],
    "relationships": [{"relationship_type": "contains", "target_id": "a"}],
    "sourcing": {
        "sources": {
            "tiger": {"source_name": "TIGER"},
            "roster": {"source_name": "OCD"},
            "edge": {"source_name": "EDGE"},
        },
        "fields": {
            "identifiers.census.geoid": ["tiger"],
            "identifiers.cde.cds_code": ["roster"],
            "relationships": ["edge", "tiger"],
        },
    },
}


def _gap(field: str | None) -> GoldenGap:
    return GoldenGap(file="divisions/x.yaml", field=field, ticket=1, reason="r")


@pytest.mark.integration
@pytest.mark.golden
def test_identifier_gap_removes_the_identifier_its_citation_and_unused_source() -> None:
    result = without_gaps(RECORD, [_gap("identifiers.cde.cds_code")])

    assert result["identifiers"] == [
        {"authority": "census", "id_type": "geoid", "value": "0636000"}
    ]
    assert "identifiers.cde.cds_code" not in result["sourcing"]["fields"]
    assert set(result["sourcing"]["sources"]) == {"tiger", "edge"}


@pytest.mark.integration
@pytest.mark.golden
def test_field_gap_keeps_sources_other_fields_still_cite() -> None:
    result = without_gaps(RECORD, [_gap("relationships")])

    assert "relationships" not in result
    assert set(result["sourcing"]["fields"]) == {
        "identifiers.census.geoid",
        "identifiers.cde.cds_code",
    }
    assert set(result["sourcing"]["sources"]) == {"tiger", "roster"}


@pytest.mark.integration
@pytest.mark.golden
def test_removing_gaps_leaves_the_record_unchanged() -> None:
    before = yaml.safe_dump(RECORD)
    without_gaps(RECORD, [_gap("relationships"), _gap("identifiers.cde.cds_code")])

    assert yaml.safe_dump(RECORD) == before


@pytest.mark.integration
@pytest.mark.golden
def test_present_in_reports_whether_the_field_has_data() -> None:
    assert present_in(RECORD, _gap("identifiers.cde.cds_code"))
    assert not present_in(RECORD, _gap("identifiers.census.countyfp"))
    assert present_in(RECORD, _gap("relationships"))
    assert not present_in({**RECORD, "relationships": []}, _gap("relationships"))


@pytest.mark.integration
@pytest.mark.golden
def test_a_gap_is_filled_only_by_the_golden_value() -> None:
    other_name = {**RECORD, "display_name": "Sausalito Marin City School Dist"}
    golden = {**RECORD, "display_name": "Sausalito Marin City School District"}
    other_code = {
        **RECORD,
        "identifiers": [{"authority": "cde", "id_type": "cds_code", "value": "1"}],
    }

    assert not fills(golden, other_name, _gap("display_name"))
    assert fills(golden, golden, _gap("display_name"))
    assert not fills(golden, RECORD, _gap("display_name"))
    assert fills(RECORD, RECORD, _gap("identifiers.cde.cds_code"))
    assert not fills(RECORD, other_code, _gap("identifiers.cde.cds_code"))


@pytest.mark.integration
@pytest.mark.golden
def test_record_gap_is_found_only_for_whole_record_entries() -> None:
    gaps = (_gap(None), _gap("relationships"))

    assert record_gap("divisions/x.yaml", gaps) == gaps[0]
    assert record_gap("divisions/y.yaml", gaps) is None
    assert gaps_for("divisions/x.yaml", gaps) == list(gaps)


@pytest.mark.integration
@pytest.mark.golden
def test_a_gap_names_its_ticket() -> None:
    with pytest.raises(ValidationError):
        GoldenGap(file="divisions/x.yaml", ticket=0, reason="r")


@pytest.mark.integration
@pytest.mark.golden
@pytest.mark.parametrize("gap", GAPS, ids=lambda gap: f"{gap.ticket}-{gap.field}")
def test_every_registered_gap_names_golden_data(gap: GoldenGap) -> None:
    path = GOLDEN_ROOT / gap.file
    assert path.is_file(), f"{gap.file}: no such golden file"
    if gap.field is not None:
        assert present_in(yaml.safe_load(path.read_text()), gap), (
            f"{gap.file}: the golden record has no {gap.field}"
        )


@pytest.mark.integration
@pytest.mark.golden
def test_a_file_has_at_most_one_entry_per_field() -> None:
    keys = [(gap.file, gap.field) for gap in GAPS]

    assert len(keys) == len(set(keys))
