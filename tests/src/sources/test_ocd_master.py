"""Tests for the OCD master adapter: offline index, exact lookup, suggestions."""

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from civic_schemas.shared.source import SourceType
from src.sources.downloader import AsyncDownloader
from src.sources.ocd_aliases import OCDAlias
from src.sources.ocd_master import (
    OCDCorrection,
    OCDMasterIndex,
    OCDRowError,
    corrections_spec,
    fetch_local,
    fetch_master,
    local_spec,
    local_url,
    master_spec,
    master_url,
    parse_corrections_csv,
    parse_local_csv,
    parse_master_csv,
)
from src.sources.ocd_master_overrides import OCDMasterOverride
from src.sources.snapshot import SnapshotStore, load_snapshot

FIXTURE = Path("tests/fixtures/ocd_master/country-us.csv")
RETRIEVED_AT = datetime(2026, 9, 18, tzinfo=UTC)

SAUSALITO = "ocd-division/country:us/state:ca/place:sausalito"
MARIN_CITY = "ocd-division/country:us/state:ca/cdp:marin_city"
ANC_1A_1 = "ocd-division/country:us/district:dc/anc:1a/council_district:1"
AUSTIN_CD8 = "ocd-division/country:us/state:tx/place:austin/council_district:8"
SEATTLE_CD1 = "ocd-division/country:us/state:wa/place:seattle/council_district:1"
TACOMA = "ocd-division/country:us/state:wa/place:tacoma"
GOLDEN = [SAUSALITO, MARIN_CITY, ANC_1A_1, AUSTIN_CD8, SEATTLE_CD1, TACOMA]


@pytest.fixture
def fixture_index() -> OCDMasterIndex:
    return OCDMasterIndex.from_snapshots(load_snapshot(FIXTURE))


class TestFixtureIndex:
    def test_loads_all_six_golden_ids(self, fixture_index):
        assert len(fixture_index) == 6
        assert sorted(entry.ocdid for entry in fixture_index) == sorted(GOLDEN)
        assert fixture_index.errors == []

    @pytest.mark.parametrize("ocdid", GOLDEN)
    def test_exact_positive(self, fixture_index, ocdid):
        assert fixture_index.contains(ocdid)
        assert ocdid in fixture_index
        assert fixture_index.get(ocdid).ocdid == ocdid

    @pytest.mark.parametrize(
        "ocdid",
        [
            "ocd-division/country:us/state:wa/place:seattle",
            "ocd-division/country:us/state:ca/place:Sausalito",
            SAUSALITO + "/",
            " " + SAUSALITO,
            "ocd-division/country:us/state:tx/place:austin",
            "ocd-division/country:us/state:ca",
            "",
            "not-an-ocdid",
        ],
    )
    def test_exact_negative(self, fixture_index, ocdid):
        assert not fixture_index.contains(ocdid)
        assert fixture_index.get(ocdid) is None

    def test_entry_carries_name_parsed_and_attributes(self, fixture_index):
        entry = fixture_index.get(SAUSALITO)
        assert entry.name == "Sausalito city"
        assert entry.parsed.state == "ca"
        assert entry.parsed.place == "sausalito"
        assert "census_geoid" in entry.attributes
        assert entry.attributes["census_geoid"] == ""
        assert "id" not in entry.attributes and "name" not in entry.attributes

    def test_district_id_is_indexed(self, fixture_index):
        entry = fixture_index.get(ANC_1A_1)
        assert entry.parsed.state is None
        assert entry.parsed.model_extra["district"] == "dc"

    def test_place_names_by_state(self, fixture_index):
        assert fixture_index.place_names_by_state() == {
            "ca": {"sausalito city"},
            "tx": {"austin tx city council district 8 (effective jan 2015)"},
            "wa": {"seattle wa city council district 1", "tacoma city"},
        }

    def test_source_from_fixture_metadata(self, fixture_index):
        source = fixture_index.source()
        assert source.slug == "ocd_division_ids"
        assert source.source_name == "Open Civic Data"
        assert source.source_type == SourceType.SCRAPED
        assert source.dataset == "ocd-division-ids/identifiers/country-us.csv"
        assert source.release == "master"
        assert source.publication_date is None
        assert source.retrieval_date == datetime(
            2026, 9, 15, 23, 23, 56, tzinfo=UTC
        )
        assert str(source.source_url) == master_url()


class TestSuggestions:
    def test_near_miss_is_not_member_but_is_suggested(self, fixture_index):
        query = "ocd-division/country:us/state:wa/place:tacomma"
        assert not fixture_index.contains(query)
        suggestions = fixture_index.suggest(query)
        assert suggestions
        assert suggestions[0].ocdid == TACOMA
        assert suggestions[0].name == "Tacoma city"
        assert 0 < suggestions[0].score < 100
        assert fixture_index.contains(suggestions[0].ocdid)
        assert fixture_index.get(query) is None

    def test_suggestions_stay_within_query_state(self, fixture_index):
        query = "ocd-division/country:us/state:tx/place:tacoma"
        assert all(
            s.ocdid.startswith("ocd-division/country:us/state:tx/")
            for s in fixture_index.suggest(query, min_score=0)
        )

    def test_exact_member_scores_100(self, fixture_index):
        suggestions = fixture_index.suggest(TACOMA)
        assert suggestions[0].ocdid == TACOMA
        assert suggestions[0].score == 100.0

    def test_unparseable_query_scores_everything(self, fixture_index):
        suggestions = fixture_index.suggest("tacoma", min_score=0, limit=10)
        assert len(suggestions) == 6

    def test_limit_and_threshold(self, fixture_index):
        assert (
            fixture_index.suggest(
                "ocd-division/country:us/state:wa/place:x", min_score=99
            )
            == []
        )
        assert len(fixture_index.suggest(TACOMA, min_score=0, limit=1)) == 1

    def test_ordering_is_deterministic(self, fixture_index):
        first = fixture_index.suggest(
            "ocd-division/country:us/state:wa/place:s", min_score=0
        )
        second = fixture_index.suggest(
            "ocd-division/country:us/state:wa/place:s", min_score=0
        )
        assert first == second
        assert [s.score for s in first] == sorted(
            (s.score for s in first), reverse=True
        )


class TestParsing:
    def test_master_row_errors_are_structured(self):
        text = (
            "id,name,sameAs\n"
            f"{TACOMA},Tacoma city,\n"
            "not-an-ocdid,Broken,\n"
            ",Blank id,\n"
            "ocd-division/,Too short,\n"
        )
        entries, errors = parse_master_csv(text, "country-us.csv")
        assert [e.ocdid for e in entries] == [TACOMA]
        assert [(e.line, e.raw_id) for e in errors] == [
            (3, "not-an-ocdid"),
            (4, ""),
            (5, "ocd-division/"),
        ]
        assert all(
            isinstance(e, OCDRowError) and e.file == "country-us.csv" for e in errors
        )
        assert "ocd-division/" in errors[0].reason

    def test_master_without_id_column(self):
        entries, errors = parse_master_csv("name,sameAs\nTacoma,\n", "x.csv")
        assert entries == []
        assert errors[0].reason == "missing id column"

    def test_duplicate_master_ids_keep_first(self):
        text = f"id,name\n{TACOMA},First\n{TACOMA},Second\n"
        entries, _ = parse_master_csv(text)
        index = OCDMasterIndex(entries, metadata=load_snapshot(FIXTURE).metadata)
        assert len(index) == 1
        assert index.get(TACOMA).name == "First"

    def test_local_csv_is_headerless(self):
        text = f"{TACOMA},Tacoma\n\n{SEATTLE_CD1}\nbad,Nope\n"
        rows, errors = parse_local_csv(text, "state-wa-local_gov.csv")
        assert rows == [(TACOMA, "Tacoma"), (SEATTLE_CD1, "")]
        assert [(e.line, e.raw_id) for e in errors] == [(4, "bad")]


ALIASES_FIXTURE = Path("tests/fixtures/ocd_master/country-us-aliases.csv")
SF_COUNTY = "ocd-division/country:us/state:ca/county:san_francisco"
SF_PLACE = "ocd-division/country:us/state:ca/place:san_francisco"
NEW_YORK_COUNTY = "ocd-division/country:us/state:ny/county:new_york"


@pytest.fixture
def alias_index() -> OCDMasterIndex:
    return OCDMasterIndex.from_snapshots(load_snapshot(ALIASES_FIXTURE))


class TestAliases:
    def test_an_alias_names_its_canonical_id(self, alias_index):
        assert alias_index.same_as(SF_PLACE) == SF_COUNTY

    def test_a_canonical_id_names_none(self, alias_index):
        assert alias_index.same_as(SF_COUNTY) is None
        assert alias_index.same_as("ocd-division/country:us/state:ca/place:nowhere") is None

    def test_a_canonical_id_lists_its_aliases_sorted(self, alias_index):
        assert alias_index.aliases_of(NEW_YORK_COUNTY) == [
            "ocd-division/country:us/state:ny/borough:manhattan",
            "ocd-division/country:us/state:ny/place:new_york/county:new_york",
        ]
        assert alias_index.aliases_of("ocd-division/country:us/state:md/place:baltimore") == [
            "ocd-division/country:us/state:md/county:baltimore_city"
        ]

    def test_an_id_without_aliases_lists_none(self, alias_index):
        assert alias_index.aliases_of(SF_PLACE) == []
        assert alias_index.aliases_of("ocd-division/country:us/state:tn/county:davidson") == []
        assert alias_index.alias_sources(SF_PLACE) == []

    def test_upstream_aliases_cite_the_roster(self, alias_index):
        assert alias_index.alias_sources(SF_COUNTY) == [alias_index.source()]


NASHVILLE = "ocd-division/country:us/state:tn/place:nashville"
DAVIDSON = "ocd-division/country:us/state:tn/county:davidson"


def _local_alias(alias: str = NASHVILLE, canonical: str = DAVIDSON) -> OCDAlias:
    return OCDAlias.model_validate(
        {
            "alias": alias,
            "canonical": canonical,
            "reason": "Open Civic Data advises the county ID for the government.",
            "source": {
                "slug": "ocd_census_whitelist",
                "source_name": "Open Civic Data",
                "source_type": "human_researched",
                "license": "CC0-1.0",
                "source_url": "https://github.com/opencivicdata/ocd-division-ids/blob/master/identifiers/country-us/census_whitelist.csv",
                "retrieval_date": "2026-12-17",
            },
        }
    )


class TestLocalAliases:
    def test_a_local_alias_names_its_canonical_id(self):
        alias = _local_alias()
        index = OCDMasterIndex.from_snapshots(
            load_snapshot(ALIASES_FIXTURE), aliases=[alias]
        )

        assert index.same_as(NASHVILLE) == DAVIDSON
        assert index.aliases_of(DAVIDSON) == [NASHVILLE]
        assert index.alias_sources(DAVIDSON) == [alias.source]

    def test_a_local_alias_missing_from_the_roster_is_skipped(self, caplog):
        memphis = "ocd-division/country:us/state:tn/place:memphis"
        with caplog.at_level("WARNING"):
            index = OCDMasterIndex.from_snapshots(
                load_snapshot(ALIASES_FIXTURE), aliases=[_local_alias(alias=memphis)]
            )

        assert index.aliases_of(DAVIDSON) == []
        assert "ocd alias skipped" in caplog.text

    def test_a_local_alias_of_an_upstream_alias_is_skipped(self, caplog):
        with caplog.at_level("WARNING"):
            index = OCDMasterIndex.from_snapshots(
                load_snapshot(ALIASES_FIXTURE),
                aliases=[_local_alias(alias=SF_PLACE, canonical=SF_COUNTY)],
            )

        assert index.aliases_of(SF_COUNTY) == [SF_PLACE]
        assert index.alias_sources(SF_COUNTY) == [index.source()]
        assert "ocd alias skipped" in caplog.text


AZ_HOUSE_1 = "ocd-division/country:us/state:az/sldl:1"
AZ_SENATE_1 = "ocd-division/country:us/state:az/sldu:1"


@pytest.fixture
def arizona_index() -> OCDMasterIndex:
    entries, _ = parse_master_csv(
        "id,name,sameAs,sameAsNote\n"
        f"{AZ_HOUSE_1},Arizona State House district 1,{AZ_SENATE_1},"
        "Same as Arizona State Senate District\n"
        f"{AZ_SENATE_1},Arizona State Senate district 1,,\n"
    )
    return OCDMasterIndex(entries, metadata=load_snapshot(FIXTURE).metadata)


AUSTIN_ISD = "ocd-division/country:us/state:tx/county:travis/school_district:austin_isd"
AUSTIN_PLACE = "ocd-division/country:us/state:tx/place:austin"


class TestByCensusGeoid:
    @pytest.fixture
    def index(self) -> OCDMasterIndex:
        entries, _ = parse_master_csv(
            "id,name,census_geoid\n"
            f"{AUSTIN_ISD},austin isd,4808940\n"
            f"{AUSTIN_PLACE},Austin city,place-4805000\n"
            "ocd-division/country:us/state:tx/county:travis,Travis County,\n"
        )
        return OCDMasterIndex(entries, metadata=load_snapshot(FIXTURE).metadata)

    def test_finds_the_entry_with_a_bare_geoid(self, index):
        assert [e.ocdid for e in index.by_census_geoid("4808940")] == [AUSTIN_ISD]

    def test_matches_the_value_as_the_roster_writes_it(self, index):
        assert [e.ocdid for e in index.by_census_geoid("place-4805000")] == [AUSTIN_PLACE]
        assert index.by_census_geoid("4805000") == []

    def test_an_empty_census_geoid_is_not_indexed(self, index):
        assert index.by_census_geoid("") == []


class TestCoterminousDistricts:
    def test_a_house_district_is_not_an_alias_of_its_senate_district(self, arizona_index):
        assert arizona_index.same_as(AZ_HOUSE_1) is None
        assert arizona_index.aliases_of(AZ_SENATE_1) == []
        assert arizona_index.alias_sources(AZ_SENATE_1) == []

    def test_house_and_senate_districts_are_coterminous_both_ways(self, arizona_index):
        assert arizona_index.coterminous_of(AZ_HOUSE_1) == [AZ_SENATE_1]
        assert arizona_index.coterminous_of(AZ_SENATE_1) == [AZ_HOUSE_1]

    def test_an_alias_is_not_coterminous(self, alias_index):
        assert alias_index.coterminous_of(SF_COUNTY) == []
        assert alias_index.coterminous_of(SF_PLACE) == []


ST_HELENS = "ocd-division/country:us/state:or/place:st_helens"
ST_HELENS_MISSPELLED = "ocd-division/country:us/state:or/place:st._helens"


def _corrections_snapshot(tmp_path: Path, rows: str):
    return SnapshotStore(tmp_path).put(
        corrections_spec(),
        f"incorrectId,id,note\n{rows}".encode(),
        retrieved_at=RETRIEVED_AT,
    )


def _st_helens_master():
    entries, _ = parse_master_csv(f"id,name\n{ST_HELENS},St. Helens city\n")
    return entries


class TestCorrections:
    def test_corrections_spec_points_at_the_corrections_file(self):
        spec = corrections_spec()
        assert spec.source == "ocd_master"
        assert spec.dataset == "ocd-division-ids/corrections/country-us.csv"
        assert spec.url == (
            "https://raw.githubusercontent.com/opencivicdata/ocd-division-ids"
            "/master/corrections/country-us.csv"
        )

    def test_parses_each_incorrect_id_with_its_correct_id(self):
        text = (
            "incorrectId,id,note\n"
            f"{ST_HELENS_MISSPELLED},{ST_HELENS},st. -> st\n"
            "ocd-division/country:us/state:or/place:x,not-an-id,bad\n"
        )

        corrections, errors = parse_corrections_csv(text, "country-us.csv")

        assert corrections == [
            OCDCorrection(incorrect=ST_HELENS_MISSPELLED, correct=ST_HELENS, note="st. -> st")
        ]
        assert [(error.line, error.raw_id) for error in errors] == [(3, "not-an-id")]

    def test_an_incorrect_id_names_its_correct_id(self):
        corrections, _ = parse_corrections_csv(
            f"incorrectId,id,note\n{ST_HELENS_MISSPELLED},{ST_HELENS},st. -> st\n"
        )
        index = OCDMasterIndex(
            _st_helens_master(),
            metadata=load_snapshot(FIXTURE).metadata,
            corrections=corrections,
        )

        assert index.corrected(ST_HELENS_MISSPELLED) == ST_HELENS
        assert index.corrected(ST_HELENS) is None
        assert ST_HELENS_MISSPELLED not in index

    def test_a_correction_to_an_id_missing_from_the_roster_is_skipped(
        self, tmp_path, caplog
    ):
        corrections = _corrections_snapshot(
            tmp_path, f"{ST_HELENS_MISSPELLED},{ST_HELENS},st. -> st\n"
        )
        with caplog.at_level("WARNING"):
            index = OCDMasterIndex.from_snapshots(
                load_snapshot(FIXTURE), corrections=corrections
            )

        assert index.corrected(ST_HELENS_MISSPELLED) is None
        assert "ocd correction skipped" in caplog.text


class TestLocalFiles:
    def test_local_orphans_are_ids_missing_from_master(self, tmp_path):
        store = SnapshotStore(tmp_path)
        master = load_snapshot(FIXTURE)
        olympia = "ocd-division/country:us/state:wa/place:olympia"
        local = store.put(
            local_spec("WA"),
            f"{TACOMA},Tacoma\n{olympia},Olympia\n".encode(),
            retrieved_at=RETRIEVED_AT,
        )
        index = OCDMasterIndex.from_snapshots(master, {"wa": local})

        assert index.local_states() == ["wa"]
        assert index.local_ids("wa") == frozenset({TACOMA, olympia})
        assert index.local_orphans("wa") == [olympia]
        assert index.local_orphans("tx") == []
        assert not index.contains(olympia)
        assert len(index) == 6

    def test_local_row_errors_merge_into_index_errors(self, tmp_path):
        store = SnapshotStore(tmp_path)
        local = store.put(
            local_spec("wa"), b"garbage,Nope\n", retrieved_at=RETRIEVED_AT
        )
        index = OCDMasterIndex.from_snapshots(load_snapshot(FIXTURE), {"wa": local})
        assert [e.file for e in index.errors] == ["state-wa-local_gov.csv"]


def _override(**data) -> OCDMasterOverride:
    return OCDMasterOverride.model_validate(
        {
            "reason": "r",
            "sources": ["https://oanc.dc.gov/anc-profile/anc-1a"],
            "tracking_issue": "https://github.com/openstates/jurisdictions/issues/223",
        }
        | data
    )


class TestOverrides:
    def test_retire_sets_valid_through_and_keeps_the_id(self):
        override = _override(action="retire", ocdid=ANC_1A_1, valid_through="2022-12-31")
        index = OCDMasterIndex.from_snapshots(
            load_snapshot(FIXTURE), overrides=[override]
        )
        entry = index.get(ANC_1A_1)
        assert entry.attributes["validThrough"] == "2022-12-31"
        assert entry.name.startswith("Washington DC Advisory Neighborhood Commission")
        assert len(index) == 6

    def test_add_indexes_a_new_id(self):
        smd = "ocd-division/country:us/district:dc/anc:1a/smd:1a01"
        override = _override(
            action="add", ocdid=smd, name="ANC 1A SMD 01", valid_from="2023-01-01"
        )
        index = OCDMasterIndex.from_snapshots(
            load_snapshot(FIXTURE), overrides=[override]
        )
        entry = index.get(smd)
        assert entry.name == "ANC 1A SMD 01"
        assert entry.attributes["validFrom"] == "2023-01-01"
        assert entry.attributes["census_geoid"] == ""
        assert entry.parsed.model_extra["district"] == "dc"
        assert len(index) == 7

    def test_add_carries_the_census_geoid(self):
        cdp = "ocd-division/country:us/state:ca/cdp:example"
        override = _override(
            action="add", ocdid=cdp, name="Example CDP", census_geoid="place-0600000"
        )
        index = OCDMasterIndex.from_snapshots(
            load_snapshot(FIXTURE), overrides=[override]
        )
        assert index.get(cdp).attributes["census_geoid"] == "place-0600000"

    def test_redundant_override_is_logged_and_skipped(self, caplog):
        override = _override(action="add", ocdid=TACOMA, name="Tacoma")
        with caplog.at_level("WARNING"):
            index = OCDMasterIndex.from_snapshots(
                load_snapshot(FIXTURE), overrides=[override]
            )
        assert index.get(TACOMA).name == "Tacoma city"
        record = next(r for r in caplog.records if r.msg == "ocd master override redundant")
        assert record.ocdid == TACOMA
        assert record.redundancy == "already_upstream"

    def test_no_overrides_by_default(self, fixture_index):
        assert "validThrough" in fixture_index.get(ANC_1A_1).attributes
        assert fixture_index.get(ANC_1A_1).attributes["validThrough"] == ""


class TestSpecsAndFetch:
    def test_urls_point_at_the_upstream_identifiers(self):
        base = "https://raw.githubusercontent.com/opencivicdata/ocd-division-ids/master/identifiers"
        assert master_url() == f"{base}/country-us.csv"
        assert local_url("wa") == f"{base}/country-us/state-wa-local_gov.csv"
        assert local_url("TX") == f"{base}/country-us/state-tx-local_gov.csv"

    def test_specs(self):
        spec = master_spec()
        assert (spec.source, spec.release, spec.filename) == (
            "ocd_master",
            "master",
            "country-us.csv",
        )
        pinned = master_spec("abc1234")
        assert pinned.release == "abc1234" and pinned.url == master_url()
        local = local_spec("WA", "abc1234")
        assert local.filename == "state-wa-local_gov.csv"
        assert local.dataset.endswith("state-wa-local_gov.csv")
        assert local.release == "abc1234"

    @pytest.mark.asyncio
    async def test_fetch_master_and_local_then_index(self, respx_mock, tmp_path):
        master_route = respx_mock.get(master_url()).mock(
            return_value=httpx.Response(200, content=FIXTURE.read_bytes())
        )
        local_route = respx_mock.get(local_url("wa")).mock(
            return_value=httpx.Response(200, content=f"{TACOMA},Tacoma\n".encode())
        )
        store = SnapshotStore(tmp_path)
        async with AsyncDownloader() as downloader:
            master = await fetch_master(store, downloader, retrieved_at=RETRIEVED_AT)
            local = await fetch_local(
                store, downloader, "wa", retrieved_at=RETRIEVED_AT
            )
            again = await fetch_master(store, downloader, retrieved_at=RETRIEVED_AT)

        assert master_route.call_count == 1 and local_route.call_count == 1
        assert again == master
        assert master.path == tmp_path / "ocd_master" / "master" / "country-us.csv"
        assert (
            local.path == tmp_path / "ocd_master" / "master" / "state-wa-local_gov.csv"
        )
        index = OCDMasterIndex.from_snapshots(master, {"wa": local})
        assert index.contains(TACOMA)
        assert index.local_orphans("wa") == []
        assert index.metadata.retrieved_at == RETRIEVED_AT
