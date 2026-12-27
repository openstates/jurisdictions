import re
from pathlib import Path

import pytest

from civic_schemas.shared.source import SourceType
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_rule_engine import OCDIDCandidate
from src.ocdid_validation import (
    OCDIDQuarantineRecord,
    OCDIDValidationStatus,
    build_quarantine_record,
    validate_candidate,
)
from src.resolve_government import CensusDivisionRecord
from src.sources.ocd_aliases import OCDAlias
from src.sources.ocd_master import (
    OCDMasterIndex,
    parse_corrections_csv,
    parse_master_csv,
)
from src.sources.snapshot import load_snapshot

FIXTURE = Path("tests/fixtures/ocd_master/country-us.csv")

SAUSALITO = "ocd-division/country:us/state:ca/place:sausalito"
TACOMA = "ocd-division/country:us/state:wa/place:tacoma"


@pytest.fixture
def canonical_index() -> OCDMasterIndex:
    return OCDMasterIndex.from_snapshots(load_snapshot(FIXTURE))


def _candidate(value: str, hierarchy: tuple[str, ...]) -> OCDIDCandidate:
    return OCDIDCandidate(
        value=value,
        rule="test.fixture",
        rule_version="1",
        transformations=(),
        hierarchy=hierarchy,
    )


@pytest.mark.parametrize(
    ("value", "hierarchy"),
    [
        (
            SAUSALITO,
            ("country:us", "state:ca", "place:sausalito"),
        ),
        (
            TACOMA,
            ("country:us", "state:wa", "place:tacoma"),
        ),
    ],
)
def test_exact_canonical_candidate_is_verified(
    canonical_index,
    value,
    hierarchy,
):
    candidate = _candidate(value, hierarchy)

    result = validate_candidate(candidate, canonical_index)

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.candidate == candidate
    assert result.canonical_ocdid == value


def test_verified_result_preserves_master_name(canonical_index):
    candidate = _candidate(
        SAUSALITO,
        ("country:us", "state:ca", "place:sausalito"),
    )

    result = validate_candidate(candidate, canonical_index)

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.canonical_ocdid == SAUSALITO
    assert result.canonical_name == "Sausalito city"


UNKNOWN_TACOMA = "ocd-division/country:us/state:wa/place:tacomma"


def test_unknown_candidate_is_quarantined(canonical_index):
    candidate = _candidate(
        UNKNOWN_TACOMA,
        ("country:us", "state:wa", "place:tacomma"),
    )

    result = validate_candidate(candidate, canonical_index)

    assert result.status is OCDIDValidationStatus.QUARANTINED
    assert result.candidate == candidate
    assert result.canonical_ocdid is None
    assert result.canonical_name is None
    assert result.reason == "not_in_canonical_corpus"


def test_unknown_candidate_is_not_silently_replaced_by_nearest_match(
    canonical_index,
):
    candidate = _candidate(
        UNKNOWN_TACOMA,
        ("country:us", "state:wa", "place:tacomma"),
    )

    result = validate_candidate(candidate, canonical_index)

    assert result.status is OCDIDValidationStatus.QUARANTINED
    assert result.candidate.value == UNKNOWN_TACOMA
    assert result.canonical_ocdid is None


def test_quarantined_candidate_includes_review_suggestions(canonical_index):
    candidate = _candidate(
        UNKNOWN_TACOMA,
        ("country:us", "state:wa", "place:tacomma"),
    )

    result = validate_candidate(candidate, canonical_index)

    assert result.status is OCDIDValidationStatus.QUARANTINED
    assert result.review_suggestions
    assert result.review_suggestions[0].ocdid == TACOMA
    assert result.review_suggestions[0].name == "Tacoma city"
    assert 0 < result.review_suggestions[0].score < 100


def test_review_suggestion_never_becomes_canonical_identity(canonical_index):
    candidate = _candidate(
        UNKNOWN_TACOMA,
        ("country:us", "state:wa", "place:tacomma"),
    )

    result = validate_candidate(candidate, canonical_index)

    assert result.review_suggestions[0].ocdid == TACOMA
    assert result.candidate.value == UNKNOWN_TACOMA
    assert result.canonical_ocdid is None


def test_verified_candidate_needs_no_review_suggestions(canonical_index):
    candidate = _candidate(
        TACOMA,
        ("country:us", "state:wa", "place:tacoma"),
    )

    result = validate_candidate(candidate, canonical_index)

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.review_suggestions == ()


ALIASES_FIXTURE = Path("tests/fixtures/ocd_master/country-us-aliases.csv")
SF_COUNTY = "ocd-division/country:us/state:ca/county:san_francisco"
SF_PLACE = "ocd-division/country:us/state:ca/place:san_francisco"


@pytest.fixture
def alias_index() -> OCDMasterIndex:
    return OCDMasterIndex.from_snapshots(load_snapshot(ALIASES_FIXTURE))


def test_an_alias_is_verified_as_its_canonical_id(alias_index):
    candidate = _candidate(SF_PLACE, ("country:us", "state:ca", "place:san_francisco"))

    result = validate_candidate(candidate, alias_index)

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.candidate == candidate
    assert result.canonical_ocdid == SF_COUNTY
    assert result.canonical_name == "San Francisco County"
    assert result.canonical_geoid == "06075"
    assert result.aliases == (SF_PLACE,)


def test_an_id_without_a_census_geoid_has_no_canonical_geoid(alias_index):
    nashville = "ocd-division/country:us/state:tn/place:nashville"
    result = validate_candidate(
        _candidate(nashville, ("country:us", "state:tn", "place:nashville")), alias_index
    )

    assert result.canonical_geoid is None


def test_a_canonical_id_carries_its_aliases(alias_index):
    new_york = "ocd-division/country:us/state:ny/county:new_york"
    candidate = _candidate(new_york, ("country:us", "state:ny", "county:new_york"))

    result = validate_candidate(candidate, alias_index)

    assert result.canonical_ocdid == new_york
    assert result.aliases == (
        "ocd-division/country:us/state:ny/borough:manhattan",
        "ocd-division/country:us/state:ny/place:new_york/county:new_york",
    )
    assert [source.source_name for source in result.aliases_sources] == ["Open Civic Data"]


def test_the_dc_district_id_is_verified_with_its_state_alias(alias_index):
    district = "ocd-division/country:us/district:dc"

    result = validate_candidate(
        _candidate(district, ("country:us", "district:dc")), alias_index
    )

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.canonical_ocdid == district
    assert result.canonical_name == "District of Columbia"
    assert result.canonical_geoid is None
    assert result.aliases == ("ocd-division/country:us/state:dc",)


def test_a_canonical_id_carries_its_local_aliases():
    alias = OCDAlias.model_validate(
        {
            "alias": "ocd-division/country:us/state:tn/place:nashville",
            "canonical": "ocd-division/country:us/state:tn/county:davidson",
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
    index = OCDMasterIndex.from_snapshots(load_snapshot(ALIASES_FIXTURE), aliases=[alias])
    davidson = "ocd-division/country:us/state:tn/county:davidson"

    result = validate_candidate(
        _candidate(davidson, ("country:us", "state:tn", "county:davidson")), index
    )

    assert result.aliases == ("ocd-division/country:us/state:tn/place:nashville",)
    assert result.aliases_sources == (alias.source,)


def test_an_id_without_aliases_cites_no_alias_source(canonical_index):
    result = validate_candidate(
        _candidate(TACOMA, ("country:us", "state:wa", "place:tacoma")), canonical_index
    )

    assert result.aliases == ()
    assert result.aliases_sources == ()


MASTER_HEADER = (
    "id,name,sameAs,sameAsNote,validThrough,census_geoid,census_geoid_12,"
    "census_geoid_14,openstates_district,placeholder_id,sch_dist_stateid,state_id,validFrom\n"
)
ANCHORAGE_BOROUGH = "ocd-division/country:us/state:ak/borough:anchorage"
ANCHORAGE_PLACE = "ocd-division/country:us/state:ak/place:anchorage"
BOAZ = "ocd-division/country:us/state:al/place:boaz"
MOUNTAINBORO = "ocd-division/country:us/state:al/place:mountainboro"
ST_HELENS = "ocd-division/country:us/state:or/place:st_helens"
ST_HELENS_MISSPELLED = "ocd-division/country:us/state:or/place:st._helens"
UPSTREAM_ROWS = (
    f"{ANCHORAGE_BOROUGH},Anchorage Municipality,,,,place-02020,,,,,,,\n"
    f"{ANCHORAGE_PLACE},Anchorage municipality,{ANCHORAGE_BOROUGH},"
    "City-borough of Anchorage AK -- coterminous and colosidated gov,,place-0203000,,,,,,,\n"
    f"{BOAZ},Boaz city,,,,place-0107912,,,,,,,\n"
    f"{MOUNTAINBORO},Boaz city,{BOAZ},Mountainboro AL is a neighborhood only -- "
    "used to be separate -- now consolidated with Boaz,,,,,,,,,\n"
    f"{ST_HELENS},St. Helens city,,,,place-4164600,,,,,,,\n"
)


@pytest.fixture
def upstream_index() -> OCDMasterIndex:
    entries, _ = parse_master_csv(MASTER_HEADER + UPSTREAM_ROWS)
    corrections, _ = parse_corrections_csv(
        f"incorrectId,id,note\n{ST_HELENS_MISSPELLED},{ST_HELENS},st. -> st\n"
    )
    return OCDMasterIndex(
        entries, metadata=load_snapshot(FIXTURE).metadata, corrections=corrections
    )


@pytest.mark.parametrize(
    ("anchorage", "level"),
    [(ANCHORAGE_PLACE, "place:anchorage"), (ANCHORAGE_BOROUGH, "borough:anchorage")],
)
def test_both_anchorage_ids_verify_as_the_borough(upstream_index, anchorage, level):
    result = validate_candidate(
        _candidate(anchorage, ("country:us", "state:ak", level)), upstream_index
    )

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.canonical_ocdid == ANCHORAGE_BOROUGH
    assert result.canonical_geoid == "02020"
    assert result.aliases == (ANCHORAGE_PLACE,)


def test_a_merged_place_verifies_as_the_place_it_merged_into(upstream_index):
    result = validate_candidate(
        _candidate(MOUNTAINBORO, ("country:us", "state:al", "place:mountainboro")),
        upstream_index,
    )

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.canonical_ocdid == BOAZ
    assert result.canonical_name == "Boaz city"
    assert result.aliases == (MOUNTAINBORO,)


def test_a_corrected_id_verifies_as_its_correct_id(upstream_index):
    candidate = _candidate(
        ST_HELENS_MISSPELLED, ("country:us", "state:or", "place:st._helens")
    )

    result = validate_candidate(candidate, upstream_index)

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.candidate == candidate
    assert result.canonical_ocdid == ST_HELENS
    assert result.canonical_name == "St. Helens city"
    assert result.canonical_geoid == "4164600"
    assert result.aliases == ()


AZ_HOUSE_1 = "ocd-division/country:us/state:az/sldl:1"
AZ_SENATE_1 = "ocd-division/country:us/state:az/sldu:1"
ARIZONA_ROWS = (
    f"{AZ_HOUSE_1},Arizona State House district 1,{AZ_SENATE_1},"
    "Same as Arizona State Senate District,,,sldl-04001,sldl-04001,az-lower-1,,,,\n"
    f"{AZ_SENATE_1},Arizona State Senate district 1,,,,,sldu-04001,sldu-04001,az-upper-1,,,,\n"
)


@pytest.mark.parametrize(
    ("district", "level", "name", "other"),
    [
        (AZ_HOUSE_1, "sldl:1", "Arizona State House district 1", AZ_SENATE_1),
        (AZ_SENATE_1, "sldu:1", "Arizona State Senate district 1", AZ_HOUSE_1),
    ],
)
def test_house_and_senate_districts_verify_as_themselves_and_share_boundaries(
    district, level, name, other
):
    entries, _ = parse_master_csv(MASTER_HEADER + ARIZONA_ROWS)
    index = OCDMasterIndex(entries, metadata=load_snapshot(FIXTURE).metadata)

    result = validate_candidate(
        _candidate(district, ("country:us", "state:az", level)), index
    )

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.canonical_ocdid == district
    assert result.canonical_name == name
    assert result.aliases == ()
    assert result.coterminous == (other,)
    assert result.coterminous_sources == (index.source(),)


def test_an_id_with_no_coterminous_district_cites_no_coterminous_source(
    upstream_index,
):
    result = validate_candidate(
        _candidate(BOAZ, ("country:us", "state:al", "place:boaz")), upstream_index
    )

    assert result.coterminous == ()
    assert result.coterminous_sources == ()


def test_an_alias_of_an_unknown_id_is_quarantined():
    text = (
        "id,name,sameAs\n"
        f"{SF_PLACE},San Francisco city,{SF_COUNTY}\n"
    )
    entries, _ = parse_master_csv(text)
    index = OCDMasterIndex(entries, metadata=load_snapshot(FIXTURE).metadata)

    result = validate_candidate(
        _candidate(SF_PLACE, ("country:us", "state:ca", "place:san_francisco")), index
    )

    assert result.status is OCDIDValidationStatus.QUARANTINED
    assert result.canonical_ocdid is None
    assert result.reason == "alias_of_unknown_id"


def _source(
    *,
    dataset: str,
    release: str,
) -> Source:
    return Source(
        slug="_".join(re.findall(r"[a-z0-9]+", f"census {dataset} {release}".lower())),
        source_name="U.S. Census Bureau",
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://www.census.gov/",
        source_description="Controlled Phase 8 fixture",
        dataset=dataset,
        release=release,
    )


def _government() -> GovernmentRecord:
    return GovernmentRecord(
        census_government_id="999999",
        name="CITY OF TACOMMA",
        normalized_name="city of tacomma",
        government_type=GovernmentType.MUNICIPAL,
        government_subtype="2 - Municipal",
        state_fips="53",
        county_fips="053",
        place_fips="99999",
        state="WA",
        county_name="Pierce County",
        website=None,
        is_active=True,
        source=_source(
            dataset="Government Units Survey",
            release="2026",
        ),
    )


def _division() -> CensusDivisionRecord:
    return CensusDivisionRecord(
        layer="place",
        geography_type="place",
        geoid="5399999",
        name="Tacomma",
        state_fips="53",
        county_fips="053",
        place_fips="99999",
        geometry_source=_source(
            dataset="TIGERweb",
            release="2026",
        ),
        geometry_url="https://tigerweb.geo.census.gov/example?f=geojson",
    )


def test_quarantine_record_serializes_complete_review_context(canonical_index):
    candidate = _candidate(
        UNKNOWN_TACOMA,
        ("country:us", "state:wa", "place:tacomma"),
    )
    validation = validate_candidate(candidate, canonical_index)

    record = build_quarantine_record(
        government=_government(),
        division=_division(),
        validation=validation,
    )

    assert isinstance(record, OCDIDQuarantineRecord)

    payload = record.model_dump(mode="json")

    assert payload["government"]["census_government_id"] == "999999"
    assert payload["government"]["name"] == "CITY OF TACOMMA"
    assert payload["government"]["source"]["dataset"] == "Government Units Survey"

    assert payload["division"]["geoid"] == "5399999"
    assert payload["division"]["name"] == "Tacomma"
    assert payload["division"]["geography_type"] == "place"
    assert payload["division"]["geometry_source"]["dataset"] == "TIGERweb"

    assert payload["candidate"]["value"] == UNKNOWN_TACOMA
    assert payload["candidate"]["rule"] == "test.fixture"
    assert payload["candidate"]["transformations"] == []

    assert payload["reason"] == "not_in_canonical_corpus"

    assert payload["nearest_master_ids"]
    assert payload["nearest_master_ids"][0]["ocdid"] == TACOMA
    assert payload["nearest_master_ids"][0]["name"] == "Tacoma city"

    assert payload["review"] == {
        "status": "pending",
        "decision": None,
        "canonical_ocdid": None,
        "notes": None,
    }


def test_quarantine_record_preserves_candidate_without_canonicalizing(
    canonical_index,
):
    candidate = _candidate(
        UNKNOWN_TACOMA,
        ("country:us", "state:wa", "place:tacomma"),
    )
    validation = validate_candidate(candidate, canonical_index)

    record = build_quarantine_record(
        government=_government(),
        division=_division(),
        validation=validation,
    )

    assert record.candidate.value == UNKNOWN_TACOMA
    assert record.review.canonical_ocdid is None
    assert record.nearest_master_ids[0].ocdid == TACOMA


AUSTIN_ISD = "ocd-division/country:us/state:tx/county:travis/school_district:austin_isd"
AUSTIN_ISD_FROM_TIGER = (
    "ocd-division/country:us/state:tx/county:travis/"
    "school_district:austin_independent_school_district"
)
TACOMA_SD = "ocd-division/country:us/state:wa/county:pierce/school_district:tacoma_school_district"
TACOMA_SD_FROM_TIGER = (
    "ocd-division/country:us/state:wa/county:pierce/school_district:tacoma_public_schools"
)
SCHOOL_ROWS = (
    f"{AUSTIN_ISD},austin isd,,,,4808940,,,,,227901,,\n"
    f"{TACOMA_SD},tacoma school district,,,,5308700,,,,,27010,,\n"
)


def _school_index(rows: str = SCHOOL_ROWS) -> OCDMasterIndex:
    entries, errors = parse_master_csv(MASTER_HEADER + rows)
    assert errors == []
    return OCDMasterIndex(entries, metadata=load_snapshot(FIXTURE).metadata)


def _school_candidate(value: str, census_geoid: str | None) -> OCDIDCandidate:
    *hierarchy, school = value.removeprefix("ocd-division/").split("/")
    return OCDIDCandidate(
        value=value,
        rule="school.county",
        rule_version="1",
        transformations=(),
        hierarchy=(*hierarchy, school),
        census_geoid=census_geoid,
    )


@pytest.mark.parametrize(
    ("candidate_id", "geoid", "canonical", "name"),
    [
        (AUSTIN_ISD_FROM_TIGER, "4808940", AUSTIN_ISD, "austin isd"),
        (TACOMA_SD_FROM_TIGER, "5308700", TACOMA_SD, "tacoma school district"),
    ],
    ids=["texas-isd", "unified"],
)
def test_a_school_district_verifies_as_the_roster_row_with_its_census_geoid(
    candidate_id, geoid, canonical, name
):
    candidate = _school_candidate(candidate_id, geoid)

    result = validate_candidate(candidate, _school_index())

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.candidate == candidate
    assert result.canonical_ocdid == canonical
    assert result.canonical_name == name
    assert result.canonical_geoid == geoid


def test_a_school_district_whose_geoid_no_roster_row_carries_is_quarantined():
    result = validate_candidate(
        _school_candidate(AUSTIN_ISD_FROM_TIGER, "4899999"), _school_index()
    )

    assert result.status is OCDIDValidationStatus.QUARANTINED
    assert result.canonical_ocdid is None
    assert result.reason == "not_in_canonical_corpus"


def test_a_school_district_geoid_outranks_a_different_exact_id():
    rows = SCHOOL_ROWS + f"{AUSTIN_ISD_FROM_TIGER},austin independent,,,,,,,,,,,\n"

    result = validate_candidate(
        _school_candidate(AUSTIN_ISD_FROM_TIGER, "4808940"), _school_index(rows)
    )

    assert result.canonical_ocdid == AUSTIN_ISD


def test_a_school_district_without_a_roster_geoid_verifies_by_exact_id():
    rows = f"{AUSTIN_ISD},austin isd,,,,,,,,,227901,,\n"

    result = validate_candidate(
        _school_candidate(AUSTIN_ISD, "4808940"), _school_index(rows)
    )

    assert result.status is OCDIDValidationStatus.VERIFIED
    assert result.canonical_ocdid == AUSTIN_ISD
    assert result.canonical_geoid is None


def test_a_census_geoid_two_roster_rows_carry_is_quarantined():
    rows = SCHOOL_ROWS + (
        "ocd-division/country:us/state:tx/county:travis/school_district:austin,"
        "austin,,,,4808940,,,,,,,\n"
    )

    result = validate_candidate(
        _school_candidate(AUSTIN_ISD_FROM_TIGER, "4808940"), _school_index(rows)
    )

    assert result.status is OCDIDValidationStatus.QUARANTINED
    assert result.reason == "census_geoid_not_unique"
