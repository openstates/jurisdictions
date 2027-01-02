"""Tests for running the canonical path over every Government Units Survey record."""

import csv
from pathlib import Path

import pytest
import yaml

from src.sources.division_names import DivisionNames
from src.sources.government_units import (
    CensusGovernmentRecord,
    CensusRowError,
    GovernmentKind,
)
from src.sources.jurisdiction_websites import JurisdictionWebsites
from src.survey_inputs import SurveySheet, load_survey_inputs
from src.survey_run import (
    MISSING_URLS_FILENAME,
    OUTCOMES_FILENAME,
    SUMMARY_FILENAME,
    SurveyRunSummary,
    TerminalState,
    main,
    run_survey,
    write_run_report,
)
from tests.fixtures.survey_run import (
    CONTROLLED_SURVEY_PATHS,
    OPENSTATES_RETRIEVED_AT,
    SURVEY_RECORDS,
)

WRITTEN = {
    "124214",  # District of Columbia
    "161205",  # Sausalito
    "176394",  # Austin
    "176868",  # Tacoma
    "184255",  # Seattle
    "100630",  # Marin County
    "115874",  # Sausalito Marin City School District
    "191593",  # Travis County
    "193555",  # Austin, Minnesota
    "168165",  # Austin township, Minnesota
    "213227",  # Austin ISD
    "227541",  # State of Texas
}
QUARANTINED = {
    "209716",  # King County
    "209717",  # Pierce County
    "183396",  # Seattle School District
    "203851",  # Tacoma School District
}
OUT_OF_SCOPE_BY_SHEET = {
    GovernmentKind.SPECIAL_DISTRICT.value: 2,
    GovernmentKind.DEPENDENT_SCHOOL_SYSTEM.value: 2,
    GovernmentKind.PUBLIC_PENSION_SYSTEM.value: 11,
}


@pytest.fixture(scope="module")
def inputs():
    return load_survey_inputs(
        CONTROLLED_SURVEY_PATHS, openstates_retrieved_at=OPENSTATES_RETRIEVED_AT
    )


@pytest.fixture(scope="module")
def run(inputs, tmp_path_factory) -> tuple[Path, SurveyRunSummary]:
    root = tmp_path_factory.mktemp("survey_run")
    return root, run_survey(inputs, root)


def _by_id(summary: SurveyRunSummary) -> dict[str, TerminalState]:
    return {o.census_government_id: o.terminal_state for o in summary.outcomes}


def _survey_keys(inputs) -> list[tuple[str, str]]:
    keys = [
        (record.kind.value, record.census_id)
        for sheet in inputs.survey
        for record in sheet.records
    ]
    return keys + [("parent_reference", "227541")]


def test_every_survey_record_ends_in_exactly_one_terminal_state(inputs, run) -> None:
    _, summary = run

    keys = [(o.source_sheet, o.census_government_id) for o in summary.outcomes]
    assert len(keys) == len(set(keys)) == SURVEY_RECORDS
    assert sorted(keys) == sorted(_survey_keys(inputs))
    assert all(isinstance(o.terminal_state, TerminalState) for o in summary.outcomes)


def test_counts_add_up_to_the_input_count(run) -> None:
    _, summary = run

    assert summary.total.input == SURVEY_RECORDS
    assert summary.total.accounted == SURVEY_RECORDS
    for government_type, counts in summary.by_type.items():
        assert counts.input == counts.accounted, government_type
    assert summary.balanced


def test_controlled_fixtures_reach_their_expected_states(run) -> None:
    _, summary = run
    states = _by_id(summary)

    assert {i for i, s in states.items() if s is TerminalState.WRITTEN} == WRITTEN
    assert {i for i, s in states.items() if s is TerminalState.QUARANTINED} == QUARANTINED
    assert not [i for i, s in states.items() if s is TerminalState.UNRESOLVED]
    assert summary.total.written == len(WRITTEN)
    assert summary.total.quarantined == len(QUARANTINED)


def test_out_of_scope_sheets_are_counted_with_a_reason(run) -> None:
    _, summary = run

    out_of_scope = [
        o for o in summary.outcomes if o.terminal_state is TerminalState.OUT_OF_SCOPE
    ]
    by_sheet: dict[str, int] = {}
    for outcome in out_of_scope:
        assert outcome.reason == outcome.source_sheet
        assert outcome.detail
        by_sheet[outcome.source_sheet] = by_sheet.get(outcome.source_sheet, 0) + 1
    assert by_sheet == OUT_OF_SCOPE_BY_SHEET
    assert summary.by_type["public_pension_system"].out_of_scope == 11
    assert summary.by_type["special_district"].out_of_scope == 2


def test_state_government_is_counted_from_its_parent_reference(run) -> None:
    root, summary = run

    [texas] = [o for o in summary.outcomes if o.census_government_id == "227541"]
    assert texas.source_sheet == "parent_reference"
    assert texas.government_type == "state"
    assert texas.terminal_state is TerminalState.WRITTEN
    assert texas.ocdid == "ocd-division/country:us/state:tx"
    assert summary.by_type["state"].input == 1
    assert {str(Path(p).parent) for p in texas.paths} <= {
        "divisions/tx",
        "divisions/tx/sldu",
        "divisions/tx/sldl",
        "jurisdictions/tx",
        "organizations/tx",
        "posts/tx",
    }
    assert any(Path(p).parent == Path("divisions/tx") for p in texas.paths)
    assert any(Path(p).parent == Path("jurisdictions/tx") for p in texas.paths)
    assert all((root / p).is_file() for p in texas.paths)


def test_record_whose_ocdid_is_not_in_the_roster_is_quarantined(run) -> None:
    root, summary = run

    [king] = [o for o in summary.outcomes if o.census_government_id == "209716"]
    assert king.terminal_state is TerminalState.QUARANTINED
    assert king.reason == "not_in_canonical_corpus"
    assert king.ocdid == "ocd-division/country:us/state:wa/county:king"
    [path] = king.paths
    record = yaml.safe_load((root / path).read_text())
    assert Path(path).parts[:3] == ("quarantine", "wa", "local")
    assert record["reason"] == "not_in_canonical_corpus"
    assert record["government"]["census_government_id"] == "209716"
    assert record["candidate"]["value"] == king.ocdid
    assert list((root / "jurisdictions" / "wa").rglob("*king*")) == []


def _outcome(summary: SurveyRunSummary, census_id: str):
    [outcome] = [o for o in summary.outcomes if o.census_government_id == census_id]
    return outcome


def _written(root: Path, outcome, kind: str) -> dict:
    [path] = [p for p in outcome.paths if Path(p).parts[0] == kind]
    return yaml.safe_load((root / path).read_text())


def _identifiers(division: dict) -> dict[str, list[str]]:
    values: dict[str, list[str]] = {}
    for identifier in division["identifiers"]:
        values.setdefault(identifier["id_type"], []).append(identifier["value"])
    return values


def test_city_verifies_against_its_roster_row(run) -> None:
    root, summary = run

    seattle = _outcome(summary, "184255")
    assert seattle.terminal_state is TerminalState.WRITTEN
    assert seattle.ocdid == "ocd-division/country:us/state:wa/place:seattle"
    division = _written(root, seattle, "divisions")
    jurisdiction = _written(root, seattle, "jurisdictions")
    assert division["jurisdiction_id"] == jurisdiction["ocdid"] == (
        "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    )
    assert jurisdiction["name"] == "City of Seattle"
    assert _identifiers(division)["county_names"] == ["King"]


def test_county_government_writes_its_county_division(run) -> None:
    root, summary = run

    marin = _outcome(summary, "100630")
    assert marin.terminal_state is TerminalState.WRITTEN
    assert marin.ocdid == "ocd-division/country:us/state:ca/county:marin"
    division = _written(root, marin, "divisions")
    jurisdiction = _written(root, marin, "jurisdictions")
    assert jurisdiction["ocdid"] == "ocd-jurisdiction/country:us/state:ca/county:marin/government"
    assert jurisdiction["name"] == "Marin County"
    assert _identifiers(division)["geoid"] == ["06041"]


def test_school_district_verifies_by_the_roster_census_geoid(run) -> None:
    root, summary = run

    district = _outcome(summary, "115874")
    assert district.terminal_state is TerminalState.WRITTEN
    assert district.ocdid == (
        "ocd-division/country:us/state:ca/county:marin/school_district:sausalito_marin_city"
    )
    division = _written(root, district, "divisions")
    assert division["display_name"] == "Sausalito Marin City"
    assert division["other_names"] == [
        "Sausalito Elementary School District",
        "Sausalito Marin City School District",
    ]
    assert _identifiers(division)["geoid"] == ["0636000"]
    assert _identifiers(division)["lea"] == ["0636000"]


def test_school_district_lists_its_nces_and_state_district_ids(run) -> None:
    root, summary = run

    division = _written(root, _outcome(summary, "213227"), "divisions")
    identifiers = _identifiers(division)
    assert identifiers["lea"] == ["4808940"]
    assert identifiers["st_leaid"] == ["TX-227901"]
    assert division["sourcing"]["fields"]["identifiers.nces.st_leaid"] == [
        "nces_ccd_lea_2024_2025"
    ]


def test_listed_division_names_come_from_the_inputs(inputs, tmp_path) -> None:
    empty = inputs.model_copy(update={"division_names": DivisionNames()})
    summary = run_survey(empty, tmp_path)

    division = _written(tmp_path, _outcome(summary, "115874"), "divisions")
    assert division["other_names"] == ["Sausalito Elementary School District"]


def test_township_resolves_to_its_county_subdivision(run) -> None:
    root, summary = run

    township = _outcome(summary, "168165")
    assert township.government_type == "township_mcd"
    assert township.terminal_state is TerminalState.WRITTEN
    assert township.ocdid == "ocd-division/country:us/state:mn/county:mower/place:austin"
    division = _written(root, township, "divisions")
    identifiers = _identifiers(division)
    assert identifiers["geoid"] == ["2709902926"]
    assert identifiers["cousubfp"] == ["02926"]
    assert identifiers["countyfp"] == ["099"]
    assert identifiers["county_names"] == ["Mower"]
    assert "Places_CouSub_ConCity_SubMCD/MapServer/1/" in division["geometries"][0]["url"]
    jurisdiction = _written(root, township, "jurisdictions")
    assert division["jurisdiction_id"] == jurisdiction["ocdid"] == (
        "ocd-jurisdiction/country:us/state:mn/county:mower/place:austin/government"
    )
    assert jurisdiction["name"] == "Township of Austin"
    assert jurisdiction["classification"] == "government"
    assert jurisdiction["administrative_levels"] == ["locality"]
    assert sorted(str(Path(p).parent) for p in township.paths) == [
        "divisions/mn/county_subdivision",
        "jurisdictions/mn/township",
    ]


def test_city_and_township_of_one_name_are_separate_divisions(run) -> None:
    root, summary = run

    city = _outcome(summary, "193555")
    township = _outcome(summary, "168165")
    assert city.ocdid == "ocd-division/country:us/state:mn/place:austin"
    assert city.ocdid != township.ocdid
    division = _written(root, city, "divisions")
    assert _identifiers(division)["countyfp"] == ["099"]
    assert _identifiers(division)["county_names"] == ["Mower"]
    assert not set(city.paths) & set(township.paths)


def test_special_district_stays_out_of_scope_without_a_census_geography(run) -> None:
    _, summary = run

    district = _outcome(summary, "205945")
    assert district.terminal_state is TerminalState.OUT_OF_SCOPE
    assert district.reason == "special_district"
    assert "no Census geography" in district.detail
    assert district.ocdid is None
    assert district.paths == []


def _municipal(census_id: str, name: str, place_fips: str) -> CensusGovernmentRecord:
    return CensusGovernmentRecord(
        census_id=census_id,
        name=name,
        kind=GovernmentKind.GENERAL_PURPOSE,
        state="WA",
        fips_state="53",
        is_active=True,
        unit_type="2 - MUNICIPAL",
        political_code="CITY",
        fips_county="033",
        fips_place=place_fips,
        county_area_name="KING",
    )


def test_record_without_census_geography_is_unresolved_with_reason(
    inputs, tmp_path
) -> None:
    sheet = inputs.survey[0]
    extra = SurveySheet(
        records=[_municipal("999901", "CITY OF NOWHERE", "99999")],
        errors=[],
        source=sheet.source,
    )
    summary = run_survey(
        inputs.model_copy(update={"survey": [*inputs.survey, extra]}),
        tmp_path,
        states={"WA"},
    )

    [nowhere] = [o for o in summary.outcomes if o.census_government_id == "999901"]
    assert nowhere.terminal_state is TerminalState.UNRESOLVED
    assert nowhere.reason == "division_not_found"
    [path] = nowhere.paths
    record = yaml.safe_load((tmp_path / path).read_text())
    assert Path(path).parts[:3] == ("unresolved", "wa", "local")
    assert record["reason"] == "division_not_found"
    assert record["census_government_id"] == "999901"
    assert summary.balanced


def test_source_row_error_is_unresolved_not_dropped(inputs, tmp_path) -> None:
    sheet = inputs.survey[0]
    broken = SurveySheet(
        records=[],
        errors=[
            CensusRowError(
                sheet="gov_units_2026_general_purpose.csv",
                line=7,
                census_id="12345",
                reason="CENSUS_ID_PID6 is malformed: '12345'",
            )
        ],
        source=sheet.source,
    )
    summary = run_survey(
        inputs.model_copy(update={"survey": [*inputs.survey, broken]}), tmp_path
    )

    [error] = [o for o in summary.outcomes if o.reason == "source_row_error"]
    assert error.terminal_state is TerminalState.UNRESOLVED
    assert error.line == 7
    assert "malformed" in error.detail
    assert summary.total.input == SURVEY_RECORDS + 1
    assert summary.balanced
    [path] = error.paths
    assert yaml.safe_load((tmp_path / path).read_text())["reason"] == "source_row_error"


def test_build_failure_is_unresolved_not_dropped(inputs, tmp_path, monkeypatch) -> None:
    def fail(**_):
        raise ValueError("no Jurisdiction naming rule")

    monkeypatch.setattr("src.survey_run.build_canonical_models", fail)
    summary = run_survey(inputs, tmp_path, states={"WA"})

    [tacoma] = [o for o in summary.outcomes if o.census_government_id == "176868"]
    assert tacoma.terminal_state is TerminalState.UNRESOLVED
    assert tacoma.reason == "build_failed"
    assert tacoma.detail == "no Jurisdiction naming rule"
    assert summary.balanced


def test_written_records_use_the_recorded_website_checks(run) -> None:
    root, summary = run

    [tacoma] = [o for o in summary.outcomes if o.census_government_id == "176868"]
    kinds = sorted({Path(path).parts[0] for path in tacoma.paths})
    assert kinds == ["divisions", "jurisdictions", "organizations", "posts"]
    assert sum(Path(path).parts[0] == "posts" for path in tacoma.paths) == 9
    [jurisdiction_path] = [p for p in tacoma.paths if p.startswith("jurisdictions/")]
    jurisdiction = yaml.safe_load((root / jurisdiction_path).read_text())
    assert jurisdiction["ocdid"] == (
        "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"
    )
    assert jurisdiction["url"] == "https://tacoma.gov/"


def test_each_organization_is_written_in_its_own_file(run) -> None:
    root, summary = run

    [tacoma] = [o for o in summary.outcomes if o.census_government_id == "176868"]
    [organization_path] = [p for p in tacoma.paths if p.startswith("organizations/")]
    [jurisdiction_path] = [p for p in tacoma.paths if p.startswith("jurisdictions/")]
    assert Path(organization_path).parent == Path("organizations/wa/municipal")
    assert Path(jurisdiction_path).parent == Path("jurisdictions/wa/municipal")
    council = yaml.safe_load((root / organization_path).read_text())
    assert council["name"] == "Tacoma City Council"
    assert council["jurisdiction_id"] == (
        "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"
    )
    [jurisdiction_path] = [p for p in tacoma.paths if p.startswith("jurisdictions/")]
    assert "organizations" not in yaml.safe_load((root / jurisdiction_path).read_text())


def _division_yaml(root: Path, summary: SurveyRunSummary, census_id: str) -> dict:
    [outcome] = [o for o in summary.outcomes if o.census_government_id == census_id]
    [path] = [p for p in outcome.paths if p.startswith("divisions/")]
    return yaml.safe_load((root / path).read_text())


def _census(division: dict, id_type: str) -> list[str]:
    return [
        identifier["value"]
        for identifier in division["identifiers"]
        if (identifier["authority"], identifier["id_type"]) == ("census", id_type)
    ]


def test_written_places_list_their_state_legislative_districts(run) -> None:
    root, summary = run

    sausalito = _division_yaml(root, summary, "161205")
    tacoma = _division_yaml(root, summary, "176868")
    austin = _division_yaml(root, summary, "176394")
    assert (_census(sausalito, "sldust"), _census(sausalito, "sldlst")) == (
        ["002"],
        ["012"],
    )
    assert _census(tacoma, "sldust") == _census(tacoma, "sldlst") == ["027", "028", "029"]
    assert _census(austin, "sldust") == ["005", "014", "021", "024", "025"]
    assert _census(austin, "sldlst") == [
        "017", "019", "020", "045", "046", "047", "048", "049", "050", "051", "136",
    ]


def test_written_places_are_named_by_their_tiger_name(run) -> None:
    root, summary = run

    sausalito = _division_yaml(root, summary, "161205")
    assert sausalito["display_name"] == "Sausalito"
    assert sausalito["other_names"] == ["Sausalito city"]
    assert _census(sausalito, "namelsad") == ["Sausalito city"]


def _jurisdiction(root: Path, summary: SurveyRunSummary, census_id: str) -> dict:
    [outcome] = [o for o in summary.outcomes if o.census_government_id == census_id]
    [path] = [p for p in outcome.paths if p.startswith("jurisdictions/")]
    return yaml.safe_load((root / path).read_text())


def _url_sources(record: dict) -> list[dict]:
    sourcing = record["sourcing"]
    return [sourcing["sources"][key] for key in sourcing["fields"].get("url", [])]


def test_a_researched_website_is_written_before_the_survey_address(run) -> None:
    root, summary = run

    sausalito = _jurisdiction(root, summary, "161205")
    assert sausalito["url"] == "https://www.sausalito.gov/"
    [source] = _url_sources(sausalito)
    assert source["source_type"] == "human_researched"
    assert source["source_url"] == "https://www.sausalito.gov/"


def test_state_and_district_governments_take_the_usagov_website(run) -> None:
    root, summary = run

    texas = _jurisdiction(root, summary, "227541")
    assert texas["url"] == "https://www.texas.gov/"
    assert [s["source_url"] for s in _url_sources(texas)] == [
        "https://www.usa.gov/states/texas"
    ]
    district = _jurisdiction(root, summary, "124214")
    assert district["url"] == "https://dc.gov/"
    assert [s["source_url"] for s in _url_sources(district)] == [
        "https://www.usa.gov/states/district-of-columbia"
    ]
    assert district["name"] == "District of Columbia"
    assert district["other_names"] == ["CITY OF WASHINGTON DC"]


@pytest.fixture(scope="module")
def unlisted_run(inputs, tmp_path_factory) -> tuple[Path, SurveyRunSummary]:
    root = tmp_path_factory.mktemp("survey_run_unlisted")
    unlisted = inputs.model_copy(
        update={"jurisdiction_websites": JurisdictionWebsites(), "state_websites": None}
    )
    return root, run_survey(unlisted, root)


def test_every_written_jurisdiction_without_a_url_is_reported(unlisted_run) -> None:
    _, summary = unlisted_run

    missing = {row.census_government_id: row for row in summary.missing_urls}
    assert set(missing) == {
        "161205",  # Sausalito
        "176394",  # Austin TX
        "227541",  # Texas
        "184255",  # Seattle
        "100630",  # Marin County
        "115874",  # Sausalito Marin City school district
        "193555",  # Austin MN
        "168165",  # Austin township MN
    }

    sausalito = missing["161205"]
    assert sausalito.state == "CA"
    assert sausalito.classification == "government"
    assert sausalito.name == "City of Sausalito"
    assert sausalito.ocdid == "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
    assert sausalito.survey_website == "http://www.ci.sausalito.ca.us"
    assert "IIS" in sausalito.reason
    assert sausalito.dotgov_name_candidates == ["sausalito.gov"]

    austin = missing["176394"]
    assert austin.survey_website == "http://www.w.austintexas.gov"
    assert austin.reason == "ConnectError"
    assert austin.dotgov_name_candidates == ["austin.gov", "austintexas.gov", "austintx.gov"]

    texas = missing["227541"]
    assert texas.survey_website is None
    assert texas.reason == "no website listed"


def test_the_summary_counts_missing_urls_by_state_and_classification(unlisted_run) -> None:
    _, summary = unlisted_run

    assert summary.missing_url_counts == {
        "CA": {"government": 2, "school_system": 1},
        "MN": {"government": 2},
        "TX": {"government": 2},
        "WA": {"government": 1},
    }


def test_researched_and_usagov_websites_fill_the_urls_checks_do_not(run) -> None:
    _, summary = run

    # Sausalito, Austin TX, Seattle, Texas and DC get their url from the
    # researched file or USA.gov; these have neither and no address that loads.
    assert {row.census_government_id for row in summary.missing_urls} == {
        "100630",  # Marin County
        "115874",  # Sausalito Marin City school district
        "193555",  # Austin MN
        "168165",  # Austin township MN
    }


def test_the_run_report_writes_the_missing_urls(unlisted_run, tmp_path) -> None:
    _, summary = unlisted_run

    written = write_run_report(summary, tmp_path)

    assert tmp_path / MISSING_URLS_FILENAME in written
    with (tmp_path / MISSING_URLS_FILENAME).open(newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    assert reader.fieldnames == [
        "state",
        "classification",
        "name",
        "ocdid",
        "census_government_id",
        "survey_website",
        "reason",
        "dotgov_name_candidates",
    ]
    by_id = {row["census_government_id"]: row for row in rows}
    assert by_id["176394"]["dotgov_name_candidates"] == "austin.gov austintexas.gov austintx.gov"
    assert by_id["227541"]["survey_website"] == ""
    report = yaml.safe_load((tmp_path / SUMMARY_FILENAME).read_text())
    assert report["missing_url_counts"] == {
        "CA": {"government": 2, "school_system": 1},
        "MN": {"government": 2},
        "TX": {"government": 2},
        "WA": {"government": 1},
    }
    assert "missing_urls" not in report


def test_state_filter_runs_only_that_state(inputs, tmp_path) -> None:
    summary = run_survey(inputs, tmp_path, states={"TX"})

    assert {o.state for o in summary.outcomes} == {"TX"}
    assert summary.states == ["TX"]
    assert summary.total.input == 8
    assert summary.total.written == 4
    assert summary.total.out_of_scope == 4
    assert summary.balanced


def test_state_filter_runs_minnesota_on_its_own_records(inputs, tmp_path) -> None:
    summary = run_survey(inputs, tmp_path, states={"MN"})

    assert {o.census_government_id for o in summary.outcomes} == {"193555", "168165"}
    assert summary.by_type["municipal"].written == 1
    assert summary.by_type["township_mcd"].written == 1
    assert summary.total.written == summary.total.input == 2
    assert summary.balanced


def test_namespace_is_inserted_after_the_collection(inputs, tmp_path) -> None:
    summary = run_survey(inputs, tmp_path, states={"WA"}, namespace="test")

    [tacoma] = [o for o in summary.outcomes if o.census_government_id == "176868"]
    assert all(Path(p).parts[1:3] == ("test", "wa") for p in tacoma.paths)


def _tree(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_run_is_deterministic(inputs, tmp_path) -> None:
    first = run_survey(inputs, tmp_path / "first")
    second = run_survey(inputs, tmp_path / "second")

    assert first == second
    assert _tree(tmp_path / "first") == _tree(tmp_path / "second")


def test_main_runs_the_configured_snapshots(monkeypatch, tmp_path) -> None:
    calls = {}

    def fake_snapshot_paths(root, **kwargs):
        calls["root"] = root
        calls.update(kwargs)
        return CONTROLLED_SURVEY_PATHS

    monkeypatch.setattr("src.survey_run.snapshot_paths", fake_snapshot_paths)
    out = tmp_path / "out"

    status = main(
        [
            "--state",
            "tx",
            "--out",
            str(out),
            "--snapshot-root",
            str(tmp_path / "raw"),
            "--openstates-retrieved-at",
            "2026-12-27",
        ]
    )

    assert status == 0
    assert calls["root"] == tmp_path / "raw"
    assert calls["states"] == ["TX"]
    summary = yaml.safe_load((out / SUMMARY_FILENAME).read_text())
    assert summary["total"]["input"] == 8
    assert summary["balanced"] is True
    with (out / OUTCOMES_FILENAME).open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 8
    assert {row["terminal_state"] for row in rows} == {"written", "out_of_scope"}


def test_main_reports_missing_snapshots(tmp_path, capsys) -> None:
    status = main(
        ["--state", "TX", "--out", str(tmp_path / "out"), "--snapshot-root", str(tmp_path)]
    )

    assert status == 2
    assert "gov_units_2026.zip" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
