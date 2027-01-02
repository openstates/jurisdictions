import csv
from pathlib import Path

from civic_schemas.shared.source import SourceType
from src.models.shared.source import Source
from src.normalize_government import (
    GovernmentRecord,
    GovernmentType,
    normalize_records,
)
from src.resolve_government import (
    ResolutionStatus,
    resolve_governed_counties,
    resolve_government,
)
from src.sources import census_gus
from src.sources.census_tiger import (
    TigerRecord,
    load_tiger_config,
    parse_csv_snapshot,
    tiger_slug,
)
from src.sources.consolidated_governments import Consolidations
from src.sources.county_links import (
    CountyLinks,
    CountyLookup,
    county_names_from_tiger,
    parse_place_by_county_snapshot,
)
from src.sources.government_units import GovernmentKind
from src.sources.snapshot import load_snapshot, source_from_snapshot


def _source() -> Source:
    return Source(
        slug="census_tiger_2025",
        source_name="Census TIGER/Line",
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://www2.census.gov/geo/tiger/TIGER2025/",
        source_description="TIGER/Line geography fixture",
        dataset="TIGER/Line Shapefiles",
        release="2025",
    )


def _government(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "161205",
        "name": "CITY OF SAUSALITO",
        "normalized_name": "city of sausalito",
        "government_type": GovernmentType.MUNICIPAL,
        "government_subtype": "2 - MUNICIPAL",
        "state_fips": "06",
        "county_fips": "041",
        "place_fips": "70364",
        "state": "CA",
        "county_name": "MARIN",
        "website": "http://www.ci.sausalito.ca.us",
        "is_active": True,
        "source": _source(),
    }
    values.update(overrides)
    return GovernmentRecord(**values)


def _tiger(**overrides) -> TigerRecord:
    values = {
        "layer": "place",
        "geography": "place",
        "geoid": "0670364",
        "geoidfq": "1600000US0670364",
        "name": "Sausalito",
        "namelsad": "Sausalito city",
        "statefp": "06",
        "countyfp": None,
        "placefp": "70364",
        "cousubfp": None,
        "lea": None,
        "lsad": "25",
        "classfp": "C1",
        "funcstat": "A",
        "mtfcc": "G4110",
    }
    values.update(overrides)
    return TigerRecord(**values)


def test_state_resolves_by_state_fips():
    government = _government(
        government_type=GovernmentType.STATE,
        government_subtype="0 - STATE",
        state_fips="06",
        county_fips=None,
        place_fips=None,
    )
    tiger = _tiger(
        layer="state",
        geography="state",
        geoid="06",
        geoidfq="0400000US06",
        name="California",
        namelsad=None,
        statefp="06",
        placefp=None,
        lsad="00",
        classfp=None,
        funcstat="A",
        mtfcc="G4000",
    )

    result = resolve_government(
        government,
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geography_type == "state"
    assert result.division.geoid == "06"
    assert result.division.state_fips == "06"


def test_county_resolves_by_state_and_county_fips():
    government = _government(
        government_type=GovernmentType.COUNTY,
        government_subtype="1 - COUNTY",
        county_fips="041",
        place_fips=None,
    )
    tiger = _tiger(
        layer="county",
        geography="county",
        geoid="06041",
        geoidfq="0500000US06041",
        name="Marin",
        namelsad="Marin County",
        countyfp="041",
        placefp=None,
        lsad="06",
        classfp="H1",
        funcstat="A",
        mtfcc="G4020",
    )

    result = resolve_government(
        government,
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geography_type == "county"
    assert result.division.geoid == "06041"
    assert result.division.counties is not None
    assert result.division.counties.countyfp == ["041"]
    assert result.division.counties.names == []
    assert result.division.counties.countyfp_source == _source()


def test_municipality_resolves_by_state_and_place_fips():
    result = resolve_government(
        _government(),
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.layer == "place"
    assert result.division.geography_type == "place"
    assert result.division.geoid == "0670364"
    assert result.division.place_fips == "70364"


def test_municipal_identifier_join_does_not_depend_on_name_similarity():
    tiger = _tiger(
        name="A deliberately different display name",
        namelsad="A deliberately different display name city",
    )

    result = resolve_government(
        _government(),
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geoid == "0670364"


def test_municipality_never_matches_same_place_code_in_wrong_state():
    wrong_state = _tiger(
        geoid="4870364",
        geoidfq="1600000US4870364",
        statefp="48",
    )

    result = resolve_government(
        _government(),
        [wrong_state],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_municipality_does_not_resolve_to_statistical_cdp():
    cdp = _tiger(
        geoid="0670364",
        geoidfq="1600000US0670364",
        name="Sausalito",
        namelsad="Sausalito CDP",
        lsad="57",
        classfp="U1",
        funcstat="S",
    )

    result = resolve_government(
        _government(),
        [cdp],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_multiple_identifier_matches_are_ambiguous_not_arbitrarily_selected():
    first = _tiger()
    second = _tiger(
        geoid="0670365",
        geoidfq="1600000US0670365",
        name="Duplicate candidate",
    )

    result = resolve_government(
        _government(),
        [first, second],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.AMBIGUOUS
    assert result.division is None
    assert len(result.candidates) == 2


def test_missing_required_identifier_is_division_not_found():
    government = _government(place_fips=None)

    result = resolve_government(
        government,
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_special_district_returns_no_geography_without_fabricating_geoid():
    government = _government(
        census_government_id="100920",
        name="SAUSALITO-MARIN CITY SANITARY DISTRICT",
        normalized_name="sausalito-marin city sanitary district",
        government_type=GovernmentType.SPECIAL_DISTRICT,
        government_subtype="80 - SEWERAGE",
        place_fips=None,
    )

    result = resolve_government(
        government,
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.NO_GEOGRAPHY
    assert result.division is None
    assert result.candidates == []


def test_resolved_division_carries_tigerweb_geojson_url():
    result = resolve_government(
        _government(),
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.division is not None
    assert result.division.geometry_url == (
        "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
        "Places_CouSub_ConCity_SubMCD/MapServer/4/query?"
        "where=GEOID%3D'0670364'&outFields=*&outSR=4326&f=geojson"
    )


def test_resolved_division_carries_tiger_source_provenance():
    source = _source()

    result = resolve_government(
        _government(),
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=source,
    )

    assert result.division is not None
    assert result.division.geometry_source == source


def test_resolved_division_carries_the_tiger_land_and_water_area():
    result = resolve_government(
        _government(),
        [_tiger(aland=4568670, awater=1279706)],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.division is not None
    assert (result.division.land_area_m2, result.division.water_area_m2) == (
        4568670,
        1279706,
    )


def test_resolved_division_carries_the_gnis_id():
    result = resolve_government(
        _government(),
        [_tiger(gnis="02411834")],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.division is not None
    assert result.division.gnis == "02411834"


def test_wrong_geography_type_is_not_considered_a_match():
    county_shaped_record = _tiger(
        layer="county",
        geography="county",
        geoid="0670364",
        name="Not a place",
    )

    result = resolve_government(
        _government(),
        [county_shaped_record],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None



FIXTURES = Path("tests/fixtures")


def _fixture_governments() -> list[GovernmentRecord]:
    snapshot = load_snapshot(
        FIXTURES / "census_gus" / "gov_units_2026_general_purpose.csv"
    )
    parsed = census_gus.parse_sheet_snapshot(
        snapshot,
        GovernmentKind.GENERAL_PURPOSE,
    )
    assert parsed.metadata is not None

    source = source_from_snapshot(
        parsed.metadata,
        slug="census_gus_2026_general_purpose",
        source_description="Census government resolver input",
    )
    normalized = normalize_records(
        parsed.records,
        source=source,
        source_errors=parsed.errors,
    )

    assert normalized.source_errors == []
    return normalized.records


def _fixture_tiger(layer_key: str, filename: str):
    config = load_tiger_config()
    snapshot = load_snapshot(FIXTURES / "tiger" / filename)
    parsed = parse_csv_snapshot(snapshot, config, layer_key)

    assert parsed.metadata is not None
    assert parsed.errors == []

    source = source_from_snapshot(
        parsed.metadata,
        slug=tiger_slug(config, layer_key, parsed.metadata.release),
        source_description="TIGER geography resolver input",
    )
    return config, parsed.records, source


def test_fixture_counties_resolve_by_published_fips_identifiers():
    governments = [
        record
        for record in _fixture_governments()
        if record.government_type is GovernmentType.COUNTY
    ]
    config, tiger_records, source = _fixture_tiger(
        "county",
        "tl_2025_us_county.csv",
    )

    assert len(governments) == 4

    for government in governments:
        result = resolve_government(
            government,
            tiger_records,
            config=config,
            tiger_source=source,
        )

        assert result.status is ResolutionStatus.RESOLVED
        assert result.division is not None
        assert result.division.geoid == (
            f"{government.state_fips}{government.county_fips}"
        )


def test_fixture_active_municipalities_resolve_by_place_fips():
    expected = {
        "161205": "0670364",
        "176394": "4805000",
        "184255": "5363000",
        "176868": "5370000",
    }
    governments = {
        record.census_government_id: record
        for record in _fixture_governments()
        if record.census_government_id in expected
    }
    config, tiger_records, source = _fixture_tiger(
        "place",
        "tl_2025_place.csv",
    )

    assert governments.keys() == expected.keys()

    for census_id, geoid in expected.items():
        result = resolve_government(
            governments[census_id],
            tiger_records,
            config=config,
            tiger_source=source,
        )

        assert result.status is ResolutionStatus.RESOLVED
        assert result.division is not None
        assert result.division.geoid == geoid


def test_fixture_nonfunctioning_dc_place_is_not_resolved_as_municipality():
    government = next(
        record
        for record in _fixture_governments()
        if record.census_government_id == "124214"
    )
    config, tiger_records, source = _fixture_tiger(
        "place",
        "tl_2025_place.csv",
    )

    result = resolve_government(
        government,
        tiger_records,
        config=config,
        tiger_source=source,
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_mcd_resolves_functioning_county_subdivision_by_identifiers():
    government = _government(
        census_government_id="999001",
        name="TOWN OF EXAMPLE",
        normalized_name="town of example",
        government_type=GovernmentType.TOWNSHIP_MCD,
        government_subtype="3 - TOWNSHIP",
        state_fips="36",
        county_fips="101",
        place_fips="18256",
    )
    tiger = _tiger(
        layer="county_subdivision",
        geography="county_subdivision",
        geoid="3610118256",
        geoidfq="0600000US3610118256",
        name="Example",
        namelsad="Example town",
        statefp="36",
        countyfp="101",
        placefp=None,
        cousubfp="18256",
        lsad="43",
        classfp="T1",
        funcstat="A",
        mtfcc="G4040",
    )

    result = resolve_government(
        government,
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geography_type == "county_subdivision"
    assert result.division.geoid == "3610118256"
    assert result.division.cousub_fips == "18256"


def test_mcd_does_not_resolve_statistical_county_subdivision():
    government = _government(
        government_type=GovernmentType.TOWNSHIP_MCD,
        government_subtype="3 - TOWNSHIP",
        state_fips="48",
        county_fips="453",
        place_fips="90165",
    )
    statistical = _tiger(
        layer="county_subdivision",
        geography="county_subdivision",
        geoid="4845390165",
        geoidfq="0600000US4845390165",
        name="Austin",
        namelsad="Austin CCD",
        statefp="48",
        countyfp="453",
        placefp=None,
        cousubfp="90165",
        lsad="22",
        classfp="Z5",
        funcstat="S",
        mtfcc="G4040",
    )

    result = resolve_government(
        government,
        [statistical],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_mcd_does_not_cross_county_boundary_on_same_cousub_code():
    government = _government(
        government_type=GovernmentType.TOWNSHIP_MCD,
        government_subtype="3 - TOWNSHIP",
        state_fips="36",
        county_fips="101",
        place_fips="18256",
    )
    wrong_county = _tiger(
        layer="county_subdivision",
        geography="county_subdivision",
        geoid="3609918256",
        geoidfq="0600000US3609918256",
        name="Example",
        namelsad="Example town",
        statefp="36",
        countyfp="099",
        placefp=None,
        cousubfp="18256",
        lsad="43",
        classfp="T1",
        funcstat="A",
        mtfcc="G4040",
    )

    result = resolve_government(
        government,
        [wrong_county],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def _school_crosswalk() -> dict[str, str]:
    snapshot = load_snapshot(
        FIXTURES / "census_school_finance" / "elsec24t_2024.csv"
    )

    rows = csv.DictReader(snapshot.read_text().splitlines())
    return {
        row["PID6"]: row["NCESID"]
        for row in rows
    }


def _fixture_school_governments() -> list[GovernmentRecord]:
    snapshot = load_snapshot(
        FIXTURES / "census_gus" / "gov_units_2026_school_district.csv"
    )
    parsed = census_gus.parse_sheet_snapshot(
        snapshot,
        GovernmentKind.SCHOOL_DISTRICT,
    )
    assert parsed.metadata is not None

    source = source_from_snapshot(
        parsed.metadata,
        slug="census_gus_2026_school_district",
        source_description="Census school-government resolver input",
    )
    normalized = normalize_records(
        parsed.records,
        source=source,
        source_errors=parsed.errors,
    )

    assert normalized.source_errors == []
    return normalized.records


def _fixture_school_tiger_records() -> list[TigerRecord]:
    config = load_tiger_config()
    records: list[TigerRecord] = []

    for layer, filename in (
        ("school_district_elementary", "tl_2025_elsd.csv"),
        ("school_district_secondary", "tl_2025_scsd.csv"),
        ("school_district_unified", "tl_2025_unsd.csv"),
    ):
        snapshot = load_snapshot(FIXTURES / "tiger" / filename)
        parsed = parse_csv_snapshot(snapshot, config, layer)

        assert parsed.errors == []
        records.extend(parsed.records)

    return records


def test_school_resolves_by_pid6_to_ncesid_exact_geoid():
    government = _government(
        census_government_id="213227",
        name="AUSTIN IND SCH DIST 901",
        normalized_name="austin ind sch dist 901",
        government_type=GovernmentType.SCHOOL_DISTRICT,
        government_subtype="03 - ELEMENTARY AND SECONDARY",
        state_fips="48",
        county_fips="453",
        place_fips=None,
    )
    tiger = _tiger(
        layer="school_district_unified",
        geography="school_district",
        geoid="4808940",
        geoidfq="9700000US4808940",
        name="Austin Independent School District",
        namelsad=None,
        statefp="48",
        countyfp=None,
        placefp=None,
        cousubfp=None,
        lea="08940",
        lsad="00",
        classfp=None,
        funcstat="E",
        mtfcc="G5420",
    )

    result = resolve_government(
        government,
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
        school_nces_ids={"213227": "4808940"},
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geography_type == "school_district"
    assert result.division.geoid == "4808940"
    assert result.division.lea == "08940"


def test_school_name_match_cannot_override_wrong_ncesid():
    government = _government(
        census_government_id="213227",
        name="AUSTIN IND SCH DIST 901",
        normalized_name="austin ind sch dist 901",
        government_type=GovernmentType.SCHOOL_DISTRICT,
        government_subtype="03 - ELEMENTARY AND SECONDARY",
        state_fips="48",
        county_fips="453",
        place_fips=None,
    )
    wrong = _tiger(
        layer="school_district_unified",
        geography="school_district",
        geoid="4800001",
        geoidfq="9700000US4800001",
        name="AUSTIN IND SCH DIST 901",
        statefp="48",
        placefp=None,
        lea="00001",
    )

    result = resolve_government(
        government,
        [wrong],
        config=load_tiger_config(),
        tiger_source=_source(),
        school_nces_ids={"213227": "4808940"},
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_school_does_not_resolve_cross_state_geography():
    government = _government(
        census_government_id="213227",
        government_type=GovernmentType.SCHOOL_DISTRICT,
        government_subtype="03 - ELEMENTARY AND SECONDARY",
        state_fips="48",
        county_fips="453",
        place_fips=None,
    )
    wrong_state = _tiger(
        layer="school_district_unified",
        geography="school_district",
        geoid="4808940",
        geoidfq="9700000US4808940",
        name="Wrong state district",
        statefp="53",
        placefp=None,
        lea="08940",
    )

    result = resolve_government(
        government,
        [wrong_state],
        config=load_tiger_config(),
        tiger_source=_source(),
        school_nces_ids={"213227": "4808940"},
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_school_without_pid6_crosswalk_fails_closed():
    government = _government(
        census_government_id="213227",
        government_type=GovernmentType.SCHOOL_DISTRICT,
        government_subtype="03 - ELEMENTARY AND SECONDARY",
        place_fips=None,
    )

    result = resolve_government(
        government,
        _fixture_school_tiger_records(),
        config=load_tiger_config(),
        tiger_source=_source(),
        school_nces_ids={},
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND
    assert result.division is None


def test_all_school_fixtures_resolve_through_official_pid6_ncesid_crosswalk():
    governments = _fixture_school_governments()
    tiger_records = _fixture_school_tiger_records()
    crosswalk = _school_crosswalk()

    expected = {
        "115874": "0636000",
        "213227": "4808940",
        "183396": "5307710",
        "203851": "5308700",
    }

    assert crosswalk == expected
    assert len(governments) == 4

    for government in governments:
        result = resolve_government(
            government,
            tiger_records,
            config=load_tiger_config(),
            tiger_source=_source(),
            school_nces_ids=crosswalk,
        )

        assert result.status is ResolutionStatus.RESOLVED
        assert result.division is not None
        assert result.division.geoid == expected[
            government.census_government_id
        ]
        assert result.division.state_fips == government.state_fips



def test_all_state_fixtures_resolve_by_state_fips():
    config, tiger_records, source = _fixture_tiger(
        "state",
        "tl_2025_us_state.csv",
    )

    expected = {
        "06": "CA",
        "11": "DC",
        "48": "TX",
        "53": "WA",
    }

    assert {record.statefp for record in tiger_records} == set(expected)

    for state_fips, state in expected.items():
        government = _government(
            census_government_id=f"state-{state_fips}",
            name=f"STATE {state}",
            normalized_name=f"state {state.lower()}",
            government_type=GovernmentType.STATE,
            government_subtype="0 - STATE",
            state_fips=state_fips,
            county_fips=None,
            place_fips=None,
            state=state,
            county_name=None,
        )

        result = resolve_government(
            government,
            tiger_records,
            config=config,
            tiger_source=source,
        )

        assert result.status is ResolutionStatus.RESOLVED
        assert result.division is not None
        assert result.division.geoid == state_fips
        assert result.division.state_fips == state_fips
        assert result.division.geography_type == "state"


def test_resolved_division_carries_census_classification_codes():
    """LSAD, CLASSFP, MTFCC and FUNCSTAT pass through so they can become identifiers."""
    result = resolve_government(
        _government(),
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.division is not None
    assert result.division.lsad == "25"
    assert result.division.classfp == "C1"
    assert result.division.mtfcc == "G4110"
    assert result.division.funcstat == "A"


def _county_source(dataset: str) -> Source:
    return _source().model_copy(update={"dataset": dataset})


def _county_lookup() -> CountyLookup:
    return CountyLookup(
        places=parse_place_by_county_snapshot(
            load_snapshot(FIXTURES / "census_codes" / "national_place_by_county2020.txt")
        ),
        school_districts=CountyLinks(
            counties={"4808940": ["453"]},
            source=_county_source("School District Geographic Relationship Files"),
        ),
        names=county_names_from_tiger(
            _fixture_tiger("county", "tl_2025_us_county.csv")[1]
            + [
                _tiger(layer="county", geography="county", geoid="36101",
                       name="Steuben", statefp="36", countyfp="101"),
            ],
            source=_county_source("TIGER/Line Shapefiles, COUNTY"),
        ),
    )


def test_place_lists_every_county_it_lies_in_with_names() -> None:
    lookup = _county_lookup()
    austin = next(
        record
        for record in _fixture_governments()
        if record.census_government_id == "176394"
    )
    config, tiger_records, source = _fixture_tiger("place", "tl_2025_place.csv")

    result = resolve_government(
        austin,
        tiger_records,
        config=config,
        tiger_source=source,
        county_lookup=lookup,
    )

    assert result.division is not None
    counties = result.division.counties
    assert counties is not None
    assert counties.countyfp == ["021", "209", "453", "491"]
    assert counties.names == ["Bastrop", "Hays", "Travis", "Williamson"]
    assert counties.countyfp_source == lookup.places.source
    assert counties.names_source == lookup.names.source


def test_county_subdivision_lists_its_own_county_with_its_name() -> None:
    government = _government(
        government_type=GovernmentType.TOWNSHIP_MCD,
        government_subtype="3 - TOWNSHIP",
        state_fips="36",
        county_fips="101",
        place_fips="18256",
    )
    tiger = _tiger(
        layer="county_subdivision",
        geography="county_subdivision",
        geoid="3610118256",
        statefp="36",
        countyfp="101",
        placefp=None,
        cousubfp="18256",
        classfp="T1",
        funcstat="A",
    )

    result = resolve_government(
        government,
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
        county_lookup=_county_lookup(),
    )

    assert result.division is not None
    assert result.division.counties is not None
    assert result.division.counties.countyfp == ["101"]
    assert result.division.counties.names == ["Steuben"]
    assert result.division.counties.countyfp_source == _source()


def test_school_district_lists_its_counties_from_the_relationship_file() -> None:
    lookup = _county_lookup()
    government = _government(
        census_government_id="213227",
        government_type=GovernmentType.SCHOOL_DISTRICT,
        government_subtype="03 - ELEMENTARY AND SECONDARY",
        state_fips="48",
        county_fips="453",
        place_fips=None,
    )
    tiger = _tiger(
        layer="school_district_unified",
        geography="school_district",
        geoid="4808940",
        statefp="48",
        placefp=None,
        lea="08940",
    )

    result = resolve_government(
        government,
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
        school_nces_ids={"213227": "4808940"},
        county_lookup=lookup,
    )

    assert result.division is not None
    assert result.division.counties is not None
    assert result.division.counties.countyfp == ["453"]
    assert result.division.counties.names == ["Travis"]
    assert result.division.counties.countyfp_source == lookup.school_districts.source


def test_place_missing_from_the_county_file_lists_no_county() -> None:
    tiger = _tiger(geoid="0699999", placefp="99999")

    result = resolve_government(
        _government(place_fips="99999"),
        [tiger],
        config=load_tiger_config(),
        tiger_source=_source(),
        county_lookup=_county_lookup(),
    )

    assert result.division is not None
    assert result.division.counties is None


def test_place_without_a_county_lookup_lists_no_county() -> None:
    result = resolve_government(
        _government(),
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.division is not None
    assert result.division.counties is None


def test_a_county_without_a_known_name_keeps_its_code() -> None:
    lookup = _county_lookup().model_copy(update={"names": None})

    result = resolve_government(
        _government(),
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
        county_lookup=lookup,
    )

    assert result.division is not None
    assert result.division.counties is not None
    assert result.division.counties.countyfp == ["041"]
    assert result.division.counties.names == []
    assert result.division.counties.names_source is None


def _san_francisco(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "161258",
        "name": "CITY AND COUNTY OF SAN FRANCISCO",
        "normalized_name": "city and county of san francisco",
        "county_fips": "075",
        "place_fips": "67000",
        "county_name": "SAN FRANCISCO",
    }
    values.update(overrides)
    return _government(**values)


def _county_tiger(**overrides) -> TigerRecord:
    values = {
        "layer": "county",
        "geography": "county",
        "geoid": "06075",
        "geoidfq": "0500000US06075",
        "name": "San Francisco",
        "namelsad": "San Francisco County",
        "countyfp": "075",
        "placefp": None,
        "lsad": "06",
        "classfp": "H6",
        "funcstat": "C",
        "mtfcc": "G4020",
    }
    values.update(overrides)
    return _tiger(**values)


def _governed_counties(government, records, governments, county_lookup=None):
    return resolve_governed_counties(
        government,
        records,
        governments=governments,
        config=load_tiger_config(),
        tiger_source=_source(),
        county_lookup=county_lookup,
    )


def _geoids(counties) -> list[str]:
    return [county.geoid for county in counties]


def test_a_city_governs_the_consolidated_county_it_alone_names() -> None:
    san_francisco = _san_francisco()

    [county] = _governed_counties(san_francisco, [_county_tiger()], [san_francisco])

    assert county.geography_type == "county"
    assert county.geoid == "06075"
    assert county.classfp == "H6"
    assert county.counties is not None
    assert county.counties.countyfp == ["075"]


def test_a_city_governs_no_county_that_has_its_own_government() -> None:
    echols = _government(
        census_government_id="161747",
        name="COUNTY OF ECHOLS",
        normalized_name="county of echols",
        government_type=GovernmentType.COUNTY,
        government_subtype="1 - COUNTY",
        state_fips="13",
        county_fips="101",
        place_fips="99101",
    )
    statenville = _government(
        census_government_id="999101",
        name="CITY OF STATENVILLE",
        normalized_name="city of statenville",
        state_fips="13",
        county_fips="101",
        place_fips="73256",
    )
    county = _county_tiger(
        geoid="13101", geoidfq="0500000US13101", name="Echols",
        namelsad="Echols County", statefp="13", countyfp="101",
    )

    assert _governed_counties(statenville, [county], [echols, statenville]) == []


def test_a_city_governs_no_ordinary_county() -> None:
    sausalito = _government()
    marin = _county_tiger(
        geoid="06041", geoidfq="0500000US06041", name="Marin",
        namelsad="Marin County", countyfp="041", classfp="H1", funcstat="A",
    )

    assert _governed_counties(sausalito, [marin], [sausalito]) == []


def test_no_city_governs_a_consolidated_county_that_several_cities_name() -> None:
    jacksonville = _government(
        census_government_id="101942",
        name="CITY OF JACKSONVILLE",
        normalized_name="city of jacksonville",
        state_fips="12",
        county_fips="031",
        place_fips="35000",
    )
    neptune_beach = jacksonville.model_copy(
        update={
            "census_government_id": "124247",
            "name": "CITY OF NEPTUNE BEACH",
            "place_fips": "48100",
        }
    )
    duval = _county_tiger(
        geoid="12031", geoidfq="0500000US12031", name="Duval",
        namelsad="Duval County", statefp="12", countyfp="031",
    )

    assert _governed_counties(jacksonville, [duval], [jacksonville, neptune_beach]) == []


def _duval_governments() -> list[GovernmentRecord]:
    jacksonville = _government(
        census_government_id="101942",
        name="CITY OF JACKSONVILLE",
        normalized_name="city of jacksonville",
        political_code="CITY",
        state_fips="12",
        county_fips="031",
        place_fips="35000",
    )
    neptune_beach = jacksonville.model_copy(
        update={
            "census_government_id": "124247",
            "name": "CITY OF NEPTUNE BEACH",
            "place_fips": "48100",
        }
    )
    return [jacksonville, neptune_beach]


def _duval() -> TigerRecord:
    return _county_tiger(
        geoid="12031", geoidfq="0500000US12031", name="Duval",
        namelsad="Duval County", statefp="12", countyfp="031",
    )


def _jacksonville_consolidation(census_government_id: str = "101942") -> Consolidations:
    return Consolidations.model_validate(
        {
            "consolidations": [
                {
                    "county_geoid": "12031",
                    "census_government_id": census_government_id,
                    "name": "CITY OF JACKSONVILLE",
                    "reason": "Duval County and the city of Jacksonville are one government.",
                    "source": {
                        "slug": "census_cog_2022_isd_florida",
                        "source_name": "U.S. Census Bureau",
                        "source_type": "human_researched",
                        "license": "public-domain",
                        "source_url": "https://www.census.gov/",
                        "retrieval_date": "2026-12-17",
                    },
                }
            ]
        }
    )


def test_a_listed_consolidation_names_the_government_of_its_county() -> None:
    governments = _duval_governments()

    result = resolve_governed_counties(
        governments[0],
        [_duval()],
        governments=governments,
        config=load_tiger_config(),
        tiger_source=_source(),
        consolidations=_jacksonville_consolidation(),
    )

    assert _geoids(result) == ["12031"]


def test_a_listed_consolidation_rules_out_the_other_cities() -> None:
    governments = _duval_governments()

    result = resolve_governed_counties(
        governments[1],
        [_duval()],
        governments=governments,
        config=load_tiger_config(),
        tiger_source=_source(),
        consolidations=_jacksonville_consolidation(),
    )

    assert result == []


def test_a_listed_consolidation_names_a_government_by_its_id() -> None:
    governments = _duval_governments()

    result = resolve_governed_counties(
        governments[0],
        [_duval()],
        governments=governments,
        config=load_tiger_config(),
        tiger_source=_source(),
        consolidations=_jacksonville_consolidation("999999"),
    )

    assert result == []


def _indianapolis_governments() -> list[GovernmentRecord]:
    indianapolis = _government(
        census_government_id="207957",
        name="CITY OF INDIANAPOLIS",
        normalized_name="city of indianapolis",
        political_code="CITY",
        state_fips="18",
        county_fips="097",
        place_fips="36003",
    )
    beech_grove = indianapolis.model_copy(
        update={
            "census_government_id": "207958",
            "name": "CITY OF BEECH GROVE",
            "place_fips": "04204",
        }
    )
    return [indianapolis, beech_grove]


def _marion_records() -> list[TigerRecord]:
    return [
        _county_tiger(
            geoid="18097", geoidfq="0500000US18097", name="Marion",
            namelsad="Marion County", statefp="18", countyfp="097",
        ),
        _tiger(
            geoid="1836003", geoidfq="1600000US1836003",
            name="Indianapolis city (balance)",
            namelsad="Indianapolis city (balance)", statefp="18",
            placefp="36003", classfp="C8", funcstat="F",
        ),
        _tiger(
            geoid="1804204", geoidfq="1600000US1804204", name="Beech Grove",
            namelsad="Beech Grove city", statefp="18", placefp="04204",
        ),
    ]


def test_a_consolidated_city_balance_marks_the_government_of_its_county() -> None:
    governments = _indianapolis_governments()

    result = resolve_governed_counties(
        governments[0],
        _marion_records(),
        governments=governments,
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert _geoids(result) == ["18097"]


def test_a_consolidated_city_balance_holds_its_government_on_the_county() -> None:
    governments = _indianapolis_governments()

    result = resolve_government(
        governments[0],
        _marion_records(),
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=governments,
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geoid == "18097"


def _indianapolis_city() -> TigerRecord:
    return _tiger(
        layer="consolidated_city", geography="consolidated_city",
        geoid="1836000", geoidfq="1700000US1836000", name="Indianapolis",
        namelsad="Indianapolis city", statefp="18", placefp=None,
        concityfp="36000", classfp="C3", mtfcc="G4120",
    )


def _indianapolis_consolidation(**overrides) -> Consolidations:
    values = {
        "county_geoid": "18097",
        "census_government_id": "207957",
        "consolidated_city_geoid": "1836000",
        "name": "CITY OF INDIANAPOLIS",
        "reason": "Marion County and the city of Indianapolis are one government.",
        "source": {
            "slug": "census_cog_2022_isd_indiana",
            "source_name": "U.S. Census Bureau",
            "source_type": "human_researched",
            "license": "public-domain",
            "source_url": "https://www.census.gov/",
            "dataset": "Individual State Descriptions: 2022 Census of Governments",
            "retrieval_date": "2026-12-17",
        },
    }
    values.update(overrides)
    return Consolidations.model_validate({"consolidations": [values]})


def _resolve_indianapolis(records, consolidations, county_lookup=None):
    governments = _indianapolis_governments()
    return resolve_government(
        governments[0],
        records,
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=governments,
        consolidations=consolidations,
        county_lookup=county_lookup,
    )


def test_a_listed_consolidated_city_holds_its_government() -> None:
    consolidations = _indianapolis_consolidation()

    result = _resolve_indianapolis(
        [*_marion_records(), _indianapolis_city()], consolidations
    )

    assert result.status is ResolutionStatus.RESOLVED
    division = result.division
    assert division is not None
    assert (division.geography_type, division.geoid) == ("consolidated_city", "1836000")
    assert (division.concity_fips, division.place_fips) == ("36000", None)
    assert division.classfp == "C3"
    assert "Places_CouSub_ConCity_SubMCD/MapServer/3/" in division.geometry_url


def test_a_listed_consolidated_city_lies_in_the_county_its_listing_names() -> None:
    consolidations = _indianapolis_consolidation()
    lookup = CountyLookup(
        names=county_names_from_tiger(
            _marion_records()[:1], source=_county_source("TIGER/Line Shapefiles, COUNTY")
        )
    )

    result = _resolve_indianapolis(
        [*_marion_records(), _indianapolis_city()], consolidations, lookup
    )

    assert result.division is not None
    counties = result.division.counties
    assert counties is not None
    assert (counties.countyfp, counties.names) == (["097"], ["Marion"])
    assert counties.countyfp_source == consolidations.consolidations[0].source


def test_an_unlisted_consolidated_city_holds_no_government() -> None:
    result = _resolve_indianapolis(
        [*_marion_records(), _indianapolis_city()], Consolidations()
    )

    assert result.division is not None
    assert result.division.geoid == "18097"


def test_a_listed_consolidated_city_missing_from_tiger_is_not_found() -> None:
    result = _resolve_indianapolis(_marion_records(), _indianapolis_consolidation())

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND


def test_a_consolidated_city_listed_for_another_government_is_not_its_division() -> None:
    governments = _indianapolis_governments()

    result = resolve_government(
        governments[1],
        [*_marion_records(), _indianapolis_city()],
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=governments,
        consolidations=_indianapolis_consolidation(),
    )

    assert result.division is not None
    assert result.division.geoid == "1804204"


def test_a_government_on_its_consolidated_city_governs_its_county() -> None:
    governments = _indianapolis_governments()

    result = resolve_governed_counties(
        governments[0],
        [*_marion_records(), _indianapolis_city()],
        governments=governments,
        config=load_tiger_config(),
        tiger_source=_source(),
        consolidations=_indianapolis_consolidation(),
    )

    assert _geoids(result) == ["18097"]


def _wyandotte_governments(
    *, edwardsville_code: str = "CITY"
) -> tuple[GovernmentRecord, GovernmentRecord, GovernmentRecord]:
    kansas_city = _government(
        census_government_id="164911",
        name="UNIFIED GOVERNMENT OF WYANDOTTE COUNTY AND KANSAS CITY",
        normalized_name="unified government of wyandotte county and kansas city",
        political_code="UNIFIED GOVERNMENT",
        state_fips="20",
        county_fips="209",
        place_fips="36000",
    )
    bonner_springs = kansas_city.model_copy(
        update={
            "census_government_id": "164910",
            "name": "CITY OF BONNER SPRINGS",
            "political_code": "CITY",
            "place_fips": "07975",
        }
    )
    edwardsville = kansas_city.model_copy(
        update={
            "census_government_id": "190251",
            "name": "CITY OF EDWARDSVILLE",
            "political_code": edwardsville_code,
            "place_fips": "20000",
        }
    )
    return kansas_city, bonner_springs, edwardsville


def _wyandotte() -> TigerRecord:
    return _county_tiger(
        geoid="20209", geoidfq="0500000US20209", name="Wyandotte",
        namelsad="Wyandotte County", statefp="20", countyfp="209",
    )


def test_the_consolidated_government_governs_a_county_that_several_cities_name() -> None:
    governments = _wyandotte_governments()

    result = _governed_counties(governments[0], [_wyandotte()], list(governments))

    assert _geoids(result) == ["20209"]


def test_an_ordinary_city_does_not_govern_a_county_a_consolidated_government_names() -> None:
    governments = _wyandotte_governments()

    assert _governed_counties(governments[2], [_wyandotte()], list(governments)) == []


def test_no_city_governs_a_county_that_two_consolidated_governments_name() -> None:
    governments = _wyandotte_governments(edwardsville_code="CONSOLIDATED GOVERNMENT")

    assert _governed_counties(governments[0], [_wyandotte()], list(governments)) == []


def _nashville_governments() -> list[GovernmentRecord]:
    nashville = _government(
        census_government_id="175728",
        name="METROPOLITAN GOVERNMENT OF NASHVILLE-DAVIDSON COUNTY",
        normalized_name="metropolitan government of nashville-davidson county",
        political_code="METROPOLITAN GOVERNMENT",
        state_fips="47",
        county_fips="037",
        place_fips="52004",
    )
    belle_meade = nashville.model_copy(
        update={
            "census_government_id": "209503",
            "name": "CITY OF BELLE MEADE",
            "political_code": "CITY",
            "place_fips": "04620",
        }
    )
    return [nashville, belle_meade]


def _davidson() -> TigerRecord:
    return _county_tiger(
        geoid="47037", geoidfq="0500000US47037", name="Davidson",
        namelsad="Davidson County", statefp="47", countyfp="037",
    )


def _belle_meade_place() -> TigerRecord:
    return _tiger(
        geoid="4704620", geoidfq="1600000US4704620", name="Belle Meade",
        namelsad="Belle Meade city", statefp="47", placefp="04620",
    )


def test_a_consolidated_government_without_a_place_is_held_on_its_county() -> None:
    governments = _nashville_governments()

    result = resolve_government(
        governments[0],
        [_davidson(), _belle_meade_place()],
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=governments,
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geography_type == "county"
    assert result.division.geoid == "47037"


def test_a_consolidated_government_without_a_place_needs_the_listing() -> None:
    governments = _nashville_governments()

    result = resolve_government(
        governments[0],
        [_davidson(), _belle_meade_place()],
        config=load_tiger_config(),
        tiger_source=_source(),
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND


def test_a_city_in_a_consolidated_county_keeps_its_own_place() -> None:
    governments = _nashville_governments()

    result = resolve_government(
        governments[1],
        [_davidson(), _belle_meade_place()],
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=governments,
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geoid == "4704620"


def test_a_consolidated_city_with_a_place_is_held_on_its_place() -> None:
    san_francisco = _san_francisco()
    place = _tiger(
        geoid="0667000", geoidfq="1600000US0667000", name="San Francisco",
        namelsad="San Francisco city", placefp="67000",
    )

    result = resolve_government(
        san_francisco,
        [_county_tiger(), place],
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=[san_francisco],
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geoid == "0667000"


def test_a_consolidated_government_on_a_nonfunctioning_place_is_held_on_its_parish() -> None:
    terrebonne = _government(
        census_government_id="127857",
        name="CONSOLIDATED GOVERNMENT OF TERREBONNE",
        normalized_name="consolidated government of terrebonne",
        political_code="CONSOLIDATED GOVERNMENT",
        state="LA",
        state_fips="22",
        county_fips="109",
        place_fips="36255",
        county_name="TERREBONNE",
    )
    houma = _tiger(
        geoid="2236255", geoidfq="1600000US2236255", name="Houma",
        namelsad="Houma city", statefp="22", placefp="36255",
        classfp="C9", funcstat="N",
    )
    parish = _county_tiger(
        geoid="22109", geoidfq="0500000US22109", name="Terrebonne",
        namelsad="Terrebonne Parish", statefp="22", countyfp="109",
        lsad="15", funcstat="A",
    )

    result = resolve_government(
        terrebonne,
        [houma, parish],
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=[terrebonne],
    )

    assert result.status is ResolutionStatus.RESOLVED
    assert result.division is not None
    assert result.division.geoid == "22109"
    assert result.division.geography_type == "county"


def test_a_city_without_a_place_in_an_ordinary_county_is_not_found() -> None:
    governments = _nashville_governments()
    ordinary = _davidson()
    ordinary = _county_tiger(
        geoid=ordinary.geoid, geoidfq=ordinary.geoidfq, name=ordinary.name,
        namelsad=ordinary.namelsad, statefp="47", countyfp="037",
        classfp="H1", funcstat="A",
    )

    result = resolve_government(
        governments[0],
        [ordinary],
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=governments,
    )

    assert result.status is ResolutionStatus.DIVISION_NOT_FOUND


def test_a_city_governs_no_consolidated_county_in_another_state() -> None:
    san_francisco = _san_francisco(state_fips="08")

    assert _governed_counties(san_francisco, [_county_tiger()], [san_francisco]) == []


def _baltimore() -> GovernmentRecord:
    return _government(
        census_government_id="208246",
        name="CITY OF BALTIMORE",
        normalized_name="city of baltimore",
        state_fips="24",
        county_fips="510",
        place_fips="04000",
    )


def _baltimore_city_county(**overrides) -> TigerRecord:
    values = {
        "geoid": "24510", "geoidfq": "0500000US24510", "name": "Baltimore",
        "namelsad": "Baltimore city", "statefp": "24", "countyfp": "510",
        "lsad": "25", "classfp": "C7", "funcstat": "F",
    }
    values.update(overrides)
    return _county_tiger(**values)


def test_an_independent_city_governs_the_county_it_alone_names() -> None:
    baltimore = _baltimore()
    baltimore_county = _county_tiger(
        geoid="24005", geoidfq="0500000US24005", name="Baltimore",
        namelsad="Baltimore County", statefp="24", countyfp="005",
        classfp="H1", funcstat="A",
    )

    [county] = _governed_counties(
        baltimore, [baltimore_county, _baltimore_city_county()], [baltimore]
    )

    assert county.geoid == "24510"
    assert county.classfp == "C7"
    assert county.counties is not None
    assert county.counties.countyfp == ["510"]


def test_an_independent_city_with_a_county_government_governs_no_county() -> None:
    baltimore = _baltimore()
    county_government = _government(
        census_government_id="900510",
        name="COUNTY OF BALTIMORE CITY",
        normalized_name="county of baltimore city",
        government_type=GovernmentType.COUNTY,
        government_subtype="1 - COUNTY",
        state_fips="24",
        county_fips="510",
        place_fips=None,
    )

    assert _governed_counties(
        baltimore, [_baltimore_city_county()], [baltimore, county_government]
    ) == []


def test_only_a_municipal_government_governs_a_consolidated_county() -> None:
    district = _san_francisco(
        census_government_id="900001",
        name="SAN FRANCISCO BAY AREA RAPID TRANSIT DISTRICT",
        government_type=GovernmentType.SPECIAL_DISTRICT,
        government_subtype="4 - SPECIAL DISTRICT",
    )

    assert _governed_counties(district, [_county_tiger()], [district]) == []


NYC_COUNTIES = {
    "005": "Bronx", "047": "Kings", "061": "New York", "081": "Queens", "085": "Richmond",
}


def _new_york_city() -> GovernmentRecord:
    return _government(
        census_government_id="166289",
        name="CITY OF NEW YORK",
        normalized_name="city of new york",
        state_fips="36",
        county_fips="061",
        place_fips="51000",
    )


def _nyc_records(*, staten_island_class: str = "H6") -> list[TigerRecord]:
    counties = [
        _county_tiger(
            geoid=f"36{code}", geoidfq=f"0500000US36{code}", name=name,
            namelsad=f"{name} County", statefp="36", countyfp=code,
            classfp=staten_island_class if code == "085" else "H6",
        )
        for code, name in NYC_COUNTIES.items()
    ]
    place = _tiger(
        geoid="3651000", geoidfq="1600000US3651000", name="New York",
        namelsad="New York city", statefp="36", placefp="51000",
    )
    return [*counties, place]


def _nyc_lookup(**places: list[str]) -> CountyLookup:
    links = {"3651000": sorted(NYC_COUNTIES)}
    links.update(places)
    return CountyLookup(
        places=CountyLinks(
            counties=links,
            source=_county_source("Place by County Relationship File"),
        )
    )


def test_a_city_governs_the_consolidated_counties_its_place_alone_lies_in() -> None:
    new_york = _new_york_city()

    result = _governed_counties(
        new_york, _nyc_records(), [new_york], county_lookup=_nyc_lookup()
    )

    assert _geoids(result) == ["36005", "36047", "36061", "36081", "36085"]


def test_a_city_governs_no_unlisted_county_without_the_place_links() -> None:
    new_york = _new_york_city()

    result = _governed_counties(new_york, _nyc_records(), [new_york])

    assert _geoids(result) == ["36061"]


def test_a_city_governs_no_unlisted_county_another_place_lies_in() -> None:
    new_york = _new_york_city()
    records = [
        *_nyc_records(),
        _tiger(
            geoid="3699999", geoidfq="1600000US3699999", name="Elsewhere",
            namelsad="Elsewhere village", statefp="36", placefp="99999",
        ),
    ]

    result = _governed_counties(
        new_york, records, [new_york], county_lookup=_nyc_lookup(**{"3699999": ["085"]})
    )

    assert _geoids(result) == ["36005", "36047", "36061", "36081"]


def test_a_city_governs_no_ordinary_county_its_place_lies_in() -> None:
    new_york = _new_york_city()

    result = _governed_counties(
        new_york,
        _nyc_records(staten_island_class="H1"),
        [new_york],
        county_lookup=_nyc_lookup(),
    )

    assert _geoids(result) == ["36005", "36047", "36061", "36081"]


def test_a_city_governs_no_county_another_government_names() -> None:
    new_york = _new_york_city()
    other = new_york.model_copy(
        update={
            "census_government_id": "999085",
            "name": "VILLAGE OF ELSEWHERE",
            "county_fips": "085",
            "place_fips": "99999",
        }
    )

    result = _governed_counties(
        new_york, _nyc_records(), [new_york, other], county_lookup=_nyc_lookup()
    )

    assert "36085" not in _geoids(result)


def _layer_source(dataset: str) -> Source:
    return _source().model_copy(update={"dataset": dataset})


def test_a_governed_county_cites_its_own_layer_source() -> None:
    san_francisco = _san_francisco()
    county_source = _layer_source("TIGER/Line Shapefiles, COUNTY")

    [county] = resolve_governed_counties(
        san_francisco,
        [_county_tiger()],
        governments=[san_francisco],
        config=load_tiger_config(),
        tiger_source=_source(),
        layer_sources={"county": county_source},
    )

    assert county.geometry_source == county_source
    assert county.counties.countyfp_source == county_source


def test_a_consolidated_city_cites_its_own_layer_source() -> None:
    concity_source = _layer_source("TIGER/Line Shapefiles, CONCITY")
    governments = _indianapolis_governments()

    result = resolve_government(
        governments[0],
        [*_marion_records(), _indianapolis_city()],
        config=load_tiger_config(),
        tiger_source=_source(),
        governments=governments,
        consolidations=_indianapolis_consolidation(),
        layer_sources={"consolidated_city": concity_source},
    )

    assert result.division.geometry_source == concity_source


def test_a_layer_without_its_own_source_cites_the_tiger_source() -> None:
    result = resolve_government(
        _government(),
        [_tiger()],
        config=load_tiger_config(),
        tiger_source=_source(),
        layer_sources={"county": _layer_source("TIGER/Line Shapefiles, COUNTY")},
    )

    assert result.division.geometry_source == _source()
