"""Tests for the harness helpers themselves.

The pure comparison helpers run with the unit suite. The tests that run the
canonical path or regenerate fixtures are marked ``integration``.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from src.normalize_government import GovernmentType
from src.render_yaml import record_relative_paths
from src.resolve_government import ResolutionStatus
from tests.integration.golden.harness import (
    ABSENT,
    FILE_PATH_FIELD,
    GOLDEN_ROOT,
    RECORD_KINDS,
    compare_records,
    compare_trees,
    diff_structures,
    dump_golden_record,
    golden_relative_path,
    load_division_fixtures,
    load_jurisdiction_fixtures,
    load_normalized_government_fixtures,
    load_organization_fixtures,
    load_post_fixtures,
    load_record_fixtures,
    regenerate_from_fixtures,
    render_canonical_golden_fixtures,
    render_other_golden_fixtures,
    render_texas_golden_fixtures,
    resolve_golden_government_fixtures,
    validate_golden_government_fixtures,
)

ASOF = datetime(2025, 10, 27, 1, 29, 51, tzinfo=UTC)


def _write(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data))
    return path


def _tree_digest(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


# ----------------------------------------------------------------- diff helpers


def test_diff_null_value_differs_from_absent_key():
    assert diff_structures({"a": None}, {}) == [("a", None, ABSENT)]
    assert diff_structures({}, {"a": None}) == [("a", ABSENT, None)]
    assert diff_structures({"a": None}, {"a": None}) == []


def test_diff_reports_dotted_paths_and_list_indexes():
    expected = {"sourcing": [{"source_url": {"url": "https://x/"}}], "id": "1"}
    actual = {"sourcing": [{"source_url": "https://x/"}], "id": "2"}
    assert diff_structures(expected, actual) == [
        ("id", "1", "2"),
        ("sourcing[0].source_url", {"url": "https://x/"}, "https://x/"),
    ]


def test_diff_reports_extra_list_items():
    assert diff_structures({"k": [1]}, {"k": [1, 2]}) == [("k[1]", ABSENT, 2)]
    assert diff_structures({"k": [1, 2]}, {"k": [1]}) == [("k[1]", 2, ABSENT)]


def test_diff_treats_type_change_as_difference():
    assert diff_structures({"sldlst": [48]}, {"sldlst": ["048"]}) == [
        ("sldlst[0]", 48, "048")
    ]
    assert diff_structures({"n": 1}, {"n": True}) == [("n", 1, True)]


def test_compare_records_ignores_only_named_top_level_keys(tmp_path):
    exp = _write(
        tmp_path / "e.yaml",
        {"ocdid": "x", "updated_at": "a", "m": {"updated_at": 1}},
    )
    act = _write(
        tmp_path / "a.yaml",
        {"ocdid": "x", "updated_at": "b", "m": {"updated_at": 2}},
    )
    diffs = compare_records(exp, act, label="e.yaml", ignore_fields=("updated_at",))
    assert [(d.field_path, d.expected, d.actual) for d in diffs] == [
        ("m.updated_at", 1, 2)
    ]


def test_compare_trees_pairs_by_ocdid_and_reports_renamed_path(tmp_path):
    ocdid = "ocd-division/country:us/state:wa/place:tacoma"
    _write(
        tmp_path / "exp/divisions/test/wa/local/tacoma_old.yaml",
        {"ocdid": ocdid, "id": "old"},
    )
    _write(
        tmp_path / "act/divisions/test/wa/local/tacoma_new.yaml",
        {"ocdid": ocdid, "id": "new"},
    )

    diffs = compare_trees(tmp_path / "exp", tmp_path / "act")

    assert [(d.file, d.field_path, d.expected, d.actual) for d in diffs] == [
        (
            "divisions/test/wa/local/tacoma_old.yaml",
            FILE_PATH_FIELD,
            "divisions/test/wa/local/tacoma_old.yaml",
            "divisions/test/wa/local/tacoma_new.yaml",
        ),
        ("divisions/test/wa/local/tacoma_old.yaml", "id", "old", "new"),
    ]


def test_compare_trees_reports_missing_and_unexpected_files(tmp_path):
    _write(
        tmp_path / "exp/divisions/a.yaml", {"ocdid": "ocd-division/country:us/state:a"}
    )
    _write(
        tmp_path / "act/divisions/b.yaml", {"ocdid": "ocd-division/country:us/state:b"}
    )

    diffs = compare_trees(tmp_path / "exp", tmp_path / "act")

    assert [(d.field_path, d.expected, d.actual) for d in diffs] == [
        (FILE_PATH_FIELD, "divisions/a.yaml", ABSENT),
        (FILE_PATH_FIELD, ABSENT, "divisions/b.yaml"),
    ]


def test_compare_trees_reports_duplicate_files_for_one_ocdid(tmp_path):
    ocdid = "ocd-division/country:us/state:tx/place:austin"
    _write(tmp_path / "exp/divisions/austin.yaml", {"ocdid": ocdid})
    _write(tmp_path / "act/divisions/tx/austin.yaml", {"ocdid": ocdid})
    _write(tmp_path / "act/divisions/tx/local/austin.yaml", {"ocdid": ocdid})

    diffs = compare_trees(tmp_path / "exp", tmp_path / "act")

    assert len(diffs) == 1
    assert diffs[0].field_path == FILE_PATH_FIELD
    assert diffs[0].actual == [
        "divisions/tx/austin.yaml",
        "divisions/tx/local/austin.yaml",
    ]


# --------------------------------------------------------------- golden layout


def test_golden_relative_path_reproduces_checked_in_layout():
    by_ocdid = {d.ocdid: d for d in load_division_fixtures()}
    by_ocdid.update({j.ocdid: j for j in load_jurisdiction_fixtures()})

    sausalito = by_ocdid["ocd-division/country:us/state:ca/place:sausalito"]
    assert golden_relative_path(sausalito) == Path(
        f"divisions/test/ca/place/sausalito_{sausalito.id}.yaml"
    )

    anc = by_ocdid["ocd-division/country:us/district:dc/anc:1a/council_district:1"]
    assert golden_relative_path(anc).parent == Path("divisions/test/dc/council_district")

    texas = by_ocdid["ocd-division/country:us/state:tx"]
    assert golden_relative_path(texas).parent == Path("divisions/test/tx")

    austin = by_ocdid["ocd-jurisdiction/country:us/state:tx/place:austin/government"]
    assert golden_relative_path(austin) == Path(
        f"jurisdictions/test/tx/municipal/city_of_austin_{austin.id}.yaml"
    )


def test_every_golden_record_sits_where_the_renderer_puts_it():
    records = load_record_fixtures()

    computed = {str(p) for p in record_relative_paths(records, namespace="test")}
    checked_in = {
        str(path.relative_to(GOLDEN_ROOT))
        for kind in RECORD_KINDS
        for path in (GOLDEN_ROOT / kind).rglob("*.yaml")
    }

    assert sorted(checked_in - computed) == []
    assert sorted(computed - checked_in) == []


def test_every_post_of_the_golden_output_is_its_own_file():
    posts = load_post_fixtures()
    organizations = {o.ocdid for o in load_organization_fixtures()}

    assert posts
    assert all(p.organization_id in organizations for p in posts)


def test_dump_golden_record_refuses_sample_output_root(tmp_path):
    record = load_division_fixtures()[0]
    with pytest.raises(ValueError, match="refusing to write"):
        dump_golden_record(record, GOLDEN_ROOT)
    with pytest.raises(ValueError, match="refusing to write"):
        dump_golden_record(record, GOLDEN_ROOT / "divisions")
    assert dump_golden_record(record, tmp_path).exists()


def test_dump_golden_record_round_trips_the_model_dump(tmp_path):
    record = load_division_fixtures()[0]
    path = dump_golden_record(record, tmp_path)
    assert yaml.safe_load(path.read_text()) == record.model_dump(
        mode="json", exclude_none=False
    )


def test_jurisdiction_fixtures_recover_every_constructible_object():
    names = sorted(j.name for j in load_jurisdiction_fixtures())
    assert names == [
        "ANC 1A Government",
        "Austin Independent School District",
        "City of Austin",
        "City of Austin",
        "City of Sausalito",
        "City of Seattle",
        "City of Tacoma",
        "District of Columbia",
        "Marin City Community Services District",
        "Marin County",
        "Sausalito Elementary School District",
        "State of Texas",
        "Township of Austin",
        "Travis County",
    ]


# --------------------------------------------------------------------- runner


@pytest.mark.integration
def test_regenerate_from_fixtures_writes_every_golden_file_and_nothing_under_golden(
    tmp_path,
):
    before = _tree_digest(GOLDEN_ROOT)
    golden_files = [
        path
        for kind in RECORD_KINDS
        for path in (GOLDEN_ROOT / kind).rglob("*.yaml")
    ]

    written = regenerate_from_fixtures(tmp_path)

    assert golden_files
    assert len(written) == len(golden_files)
    assert all(tmp_path in p.parents for p in written)
    assert _tree_digest(GOLDEN_ROOT) == before


@pytest.mark.integration
def test_canonical_path_renders_only_under_the_given_root(tmp_path):
    before = _tree_digest(GOLDEN_ROOT)

    written = render_canonical_golden_fixtures(tmp_path)[3]
    written += render_texas_golden_fixtures(tmp_path)[2]
    written += render_other_golden_fixtures(tmp_path)[1]

    assert written, "the canonical path wrote nothing"
    assert all(tmp_path in path.parents for path in written)
    assert _tree_digest(GOLDEN_ROOT) == before
    for render in (
        render_canonical_golden_fixtures,
        render_texas_golden_fixtures,
        render_other_golden_fixtures,
    ):
        with pytest.raises(ValueError, match="refusing to write"):
            render(GOLDEN_ROOT)


@pytest.mark.integration
def test_normalized_government_layer_reaches_golden_cities():
    result = load_normalized_government_fixtures()

    assert result.source_errors == []

    by_census_id = {record.census_government_id: record for record in result.records}
    expected = {
        "161205": ("CITY OF SAUSALITO", "city of sausalito"),
        "176394": ("CITY OF AUSTIN", "city of austin"),
        "184255": ("CITY OF SEATTLE", "city of seattle"),
        "176868": ("CITY OF TACOMA", "city of tacoma"),
        "193555": ("CITY OF AUSTIN", "city of austin"),
    }

    for census_id, (name, normalized_name) in expected.items():
        record = by_census_id[census_id]
        assert record.name == name
        assert record.normalized_name == normalized_name
        assert record.government_type is GovernmentType.MUNICIPAL
        assert record.source.source_name == "U.S. Census Bureau"
        assert record.source.release == "2026"


@pytest.mark.integration
def test_resolver_layer_reaches_golden_cities():
    results = resolve_golden_government_fixtures()

    expected = {
        "161205": "0670364",
        "176394": "4805000",
        "184255": "5363000",
        "176868": "5370000",
        "193555": "2702908",
    }

    assert set(results) == {*expected, "124214"}

    for census_id, geoid in expected.items():
        result = results[census_id]

        assert result.status is ResolutionStatus.RESOLVED
        assert result.division is not None
        assert result.division.geoid == geoid
        assert result.division.geography_type == "place"
        assert result.division.geometry_url.endswith("f=geojson")

    dc = results["124214"]
    assert dc.status is ResolutionStatus.RESOLVED
    assert dc.division is not None
    assert dc.division.geoid == "11001"
    assert dc.division.geography_type == "county"


def _golden_county_identifiers(geoid: str) -> tuple[list[str], list[str]]:
    division = next(
        division
        for division in load_division_fixtures()
        if any(
            identifier.id_type == "geoid" and identifier.value == geoid
            for identifier in division.identifiers or []
        )
    )
    values = [
        (identifier.id_type, identifier.value)
        for identifier in division.identifiers or []
        if identifier.authority == "census"
    ]
    return (
        [value for id_type, value in values if id_type == "countyfp"],
        [value for id_type, value in values if id_type == "county_names"],
    )


@pytest.mark.integration
@pytest.mark.parametrize("census_id, geoid", [
    ("161205", "0670364"),
    ("176394", "4805000"),
    ("184255", "5363000"),
    ("176868", "5370000"),
])
def test_resolver_lists_the_golden_counties_of_each_city(census_id, geoid):
    division = resolve_golden_government_fixtures()[census_id].division

    assert division is not None
    assert division.counties is not None
    assert (
        division.counties.countyfp,
        division.counties.names,
    ) == _golden_county_identifiers(geoid)


@pytest.mark.integration
def test_ocdid_validation_verifies_every_golden_candidate():
    results, quarantines = validate_golden_government_fixtures()

    assert results["161205"].status.value == "VERIFIED"
    assert results["176868"].status.value == "VERIFIED"

    dc = results["124214"]
    assert dc.status.value == "VERIFIED"
    assert dc.canonical_ocdid == "ocd-division/country:us/district:dc"
    assert dc.aliases == ("ocd-division/country:us/state:dc",)

    austin = results["176394"]
    assert austin.status.value == "VERIFIED"
    assert austin.canonical_ocdid == "ocd-division/country:us/state:tx/place:austin"

    seattle = results["184255"]
    assert seattle.status.value == "VERIFIED"
    assert seattle.canonical_ocdid == "ocd-division/country:us/state:wa/place:seattle"

    austin_mn = results["193555"]
    assert austin_mn.status.value == "VERIFIED"
    assert austin_mn.canonical_ocdid == "ocd-division/country:us/state:mn/place:austin"

    assert set(results) == {"124214", "161205", "176394", "176868", "184255", "193555"}
    assert quarantines == []
