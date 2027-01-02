"""Tests for loading the snapshot inputs of a Government Units Survey run."""

from pathlib import Path

import pytest

from src.sources.government_units import GovernmentKind
from src.sources.place_legislative_districts import Chamber
from src.survey_inputs import (
    LEGISLATIVE_DISTRICT_LAYERS,
    SurveySnapshot,
    load_school_crosswalk,
    load_survey_inputs,
    load_survey_sheet,
    snapshot_paths,
)
from tests.fixtures.survey_run import (
    CONTROLLED_SURVEY_PATHS,
    FIXTURES_ROOT,
    OPENSTATES_RETRIEVED_AT,
    SURVEY_ROWS,
)


@pytest.fixture(scope="module")
def inputs():
    return load_survey_inputs(
        CONTROLLED_SURVEY_PATHS, openstates_retrieved_at=OPENSTATES_RETRIEVED_AT
    )


def test_survey_sheet_cites_its_snapshot() -> None:
    sheet = load_survey_sheet(
        SurveySnapshot(
            path=FIXTURES_ROOT / "census_gus" / "gov_units_2026_special_district.csv",
            kind=GovernmentKind.SPECIAL_DISTRICT,
        )
    )

    assert [record.census_id for record in sheet.records] == ["100920", "205945"]
    assert sheet.errors == []
    assert sheet.source.dataset == "Government Units Survey"
    assert sheet.source.release == "2026"


def test_sheet_csv_requires_its_kind() -> None:
    with pytest.raises(ValueError, match="kind"):
        load_survey_sheet(
            SurveySnapshot(
                path=FIXTURES_ROOT / "census_gus" / "gov_units_2026_special_district.csv"
            )
        )


def test_inputs_hold_every_survey_row(inputs) -> None:
    rows = sum(len(sheet.records) + len(sheet.errors) for sheet in inputs.survey)
    assert rows == SURVEY_ROWS


def test_inputs_split_legislative_districts_from_geographies(inputs) -> None:
    assert inputs.legislative_districts
    assert all(r.layer in LEGISLATIVE_DISTRICT_LAYERS for r in inputs.legislative_districts)
    assert not any(r.layer in LEGISLATIVE_DISTRICT_LAYERS for r in inputs.geographies)
    assert {"place", "county", "state"} <= set(inputs.layer_sources)


def test_inputs_link_places_to_named_counties(inputs) -> None:
    lookup = inputs.county_lookup
    assert lookup.places is not None
    assert lookup.places.counties_for("4805000") == ["021", "209", "453", "491"]
    assert lookup.names is not None
    assert lookup.names.name_for("48", "453") == "Travis"


def test_inputs_link_places_to_their_state_legislative_districts(inputs) -> None:
    districts = inputs.place_legislative_districts
    assert districts.codes_for("0670364", Chamber.UPPER) == ["002"]
    assert districts.codes_for("0670364", Chamber.LOWER) == ["012"]
    assert districts.codes_for("5370000", Chamber.LOWER) == ["027", "028", "029"]
    [source] = districts.for_place("4805000", Chamber.UPPER).sources
    assert str(source.source_url).endswith("tab20_sldu202420_place20_st48.txt")


def test_inputs_without_relationship_files_link_no_districts() -> None:
    paths = CONTROLLED_SURVEY_PATHS.model_copy(update={"place_legislative_districts": []})

    inputs = load_survey_inputs(paths, openstates_retrieved_at=OPENSTATES_RETRIEVED_AT)

    assert inputs.place_legislative_districts.codes_for("0670364", Chamber.UPPER) == []


def test_inputs_read_recorded_website_checks(inputs) -> None:
    check = inputs.website_checks.check_for("http://www.cityoftacoma.org/")
    assert check is not None
    assert check.final_url == "https://tacoma.gov/"


def test_inputs_read_the_usagov_state_government_websites(inputs) -> None:
    assert inputs.state_websites is not None
    assert inputs.state_websites.for_state("TX").website == "https://www.texas.gov/"
    assert inputs.state_websites.for_state("DC").website == "https://dc.gov/"


def test_inputs_read_the_researched_websites(inputs) -> None:
    assert inputs.jurisdiction_websites is not None
    assert inputs.jurisdiction_websites.for_jurisdiction(
        "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
    ) is not None


def test_inputs_read_the_researched_division_names(inputs) -> None:
    assert inputs.division_names is not None
    [entry] = inputs.division_names.for_division(
        "ocd-division/country:us/state:ca/county:marin/school_district:sausalito_marin_city"
    )
    assert entry.name == "Sausalito Marin City School District"


def test_inputs_read_the_dotgov_registry(inputs) -> None:
    assert inputs.dotgov is not None
    assert inputs.dotgov.candidates("CA", ["City of Sausalito"]) == ["sausalito.gov"]


def test_school_crosswalk_maps_census_ids_to_nces_ids() -> None:
    crosswalk = load_school_crosswalk(CONTROLLED_SURVEY_PATHS.school_crosswalk)
    assert crosswalk["213227"] == "4808940"


def test_snapshot_paths_follow_the_snapshot_store_layout(tmp_path: Path) -> None:
    paths = snapshot_paths(tmp_path, states=["TX"], gus_year=2026, tiger_year=2025)

    assert [s.path for s in paths.survey] == [
        tmp_path / "census_gus" / "2026" / "gov_units_2026.zip"
    ]
    assert paths.survey[0].kind is None
    tiger = {s.layer: s.path for s in paths.tiger}
    assert tiger["state"] == tmp_path / "tiger" / "2025" / "tl_2025_us_state.zip"
    assert tiger["county"] == tmp_path / "tiger" / "2025" / "tl_2025_us_county.zip"
    assert tiger["place"] == tmp_path / "tiger" / "2025" / "tl_2025_48_place.zip"
    assert paths.ocd_master == tmp_path / "ocd_master" / "master" / "country-us.csv"


def test_snapshot_paths_skip_optional_layers_not_on_disk(tmp_path: Path) -> None:
    concity = tmp_path / "tiger" / "2025" / "tl_2025_18_concity.zip"
    concity.parent.mkdir(parents=True)
    concity.write_bytes(b"")

    paths = snapshot_paths(tmp_path, states=["TX", "IN"], gus_year=2026, tiger_year=2025)

    concity_paths = [s.path for s in paths.tiger if s.layer == "consolidated_city"]
    assert concity_paths == [concity]
    assert paths.place_by_county is None
    assert paths.state_websites is None
    assert paths.dotgov is None


def test_snapshot_paths_name_the_usagov_and_dotgov_snapshots_on_disk(tmp_path: Path) -> None:
    usagov = tmp_path / "usagov" / "current" / "state_government_websites.csv"
    dotgov = tmp_path / "cisa_dotgov" / "main" / "current-full.csv"
    for path in (usagov, dotgov):
        path.parent.mkdir(parents=True)
        path.write_text("")

    paths = snapshot_paths(tmp_path, states=["TX"], gus_year=2026, tiger_year=2025)

    assert paths.state_websites == usagov
    assert paths.dotgov == dotgov


def test_snapshot_paths_name_the_relationship_files_on_disk(tmp_path: Path) -> None:
    upper = tmp_path / "census_rel2020" / "2024" / "tab20_sldu202420_place20_st48.txt"
    upper.parent.mkdir(parents=True)
    upper.write_bytes(b"")

    paths = snapshot_paths(tmp_path, states=["TX", "WA"], gus_year=2026, tiger_year=2025)

    assert [
        (snapshot.chamber, snapshot.path) for snapshot in paths.place_legislative_districts
    ] == [(Chamber.UPPER, upper)]


def test_snapshot_paths_report_missing_required_files(tmp_path: Path) -> None:
    paths = snapshot_paths(tmp_path, states=["TX"], gus_year=2026, tiger_year=2025)

    missing = paths.missing()
    assert tmp_path / "census_gus" / "2026" / "gov_units_2026.zip" in missing
    assert tmp_path / "tiger" / "2025" / "tl_2025_48_place.zip" in missing


def test_snapshot_paths_reject_an_unknown_state(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="ZZ"):
        snapshot_paths(tmp_path, states=["ZZ"], gus_year=2026, tiger_year=2025)


def test_snapshot_paths_cover_every_state_when_none_is_named(tmp_path: Path) -> None:
    paths = snapshot_paths(tmp_path, states=None, gus_year=2026, tiger_year=2025)
    places = [s for s in paths.tiger if s.layer == "place"]
    assert len(places) > 50
