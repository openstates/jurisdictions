import pytest
from pydantic import ValidationError

from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.source import SourceType
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_rule_engine import (
    ExceptionCategory,
    OCDIDCandidate,
    derive_jurisdiction_candidate,
    generate_candidate,
    generate_governed_county_candidate,
    slug_segment,
)
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import TigerRecord


def _source() -> Source:
    return Source(
        slug="census_test_2026",
        source_name="U.S. Census Bureau",
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://www.census.gov/",
        source_description="Controlled test source",
        dataset="test",
        release="2026",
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
        "website": None,
        "is_active": True,
        "source": _source(),
    }
    values.update(overrides)
    return GovernmentRecord(**values)


def _division(**overrides) -> CensusDivisionRecord:
    values = {
        "layer": "place",
        "geography_type": "place",
        "geoid": "0670364",
        "geoidfq": "1600000US0670364",
        "name": "Sausalito",
        "namelsad": "Sausalito city",
        "state_fips": "06",
        "county_fips": None,
        "place_fips": "70364",
        "cousub_fips": None,
        "lea": None,
        "geometry_source": _source(),
        "geometry_url": (
            "https://tigerweb.geo.census.gov/example?"
            "where=GEOID%3D'0670364'&f=geojson"
        ),
    }
    values.update(overrides)
    return CensusDivisionRecord(**values)


def test_slug_segment_preserves_existing_simple_slug_behavior():
    assert slug_segment("Sausalito") == "sausalito"
    assert slug_segment("Marin City") == "marin_city"
    assert slug_segment("  New   York  ") == "new_york"


def test_candidate_structure_is_frozen_and_carries_provenance():
    candidate = OCDIDCandidate(
        value="ocd-division/country:us/state:ca/place:sausalito",
        rule="municipality.default",
        rule_version="1",
        transformations=("state_code.lower", "division_name.slug"),
        hierarchy=("country:us", "state:ca", "place:sausalito"),
        exception=None,
    )

    assert candidate.rule == "municipality.default"
    assert candidate.rule_version == "1"
    assert candidate.exception is None

    with pytest.raises(ValidationError):
        candidate.rule = "changed"


def test_state_candidate():
    candidate = generate_candidate(
        _government(
            government_type=GovernmentType.STATE,
            government_subtype="0 - STATE",
            state="CA",
            county_fips=None,
            place_fips=None,
        ),
        _division(
            layer="state",
            geography_type="state",
            geoid="06",
            geoidfq="0400000US06",
            name="California",
            namelsad=None,
            place_fips=None,
        ),
    )

    assert candidate.value == "ocd-division/country:us/state:ca"
    assert candidate.rule == "state.default"
    assert candidate.rule_version == "1"
    assert candidate.hierarchy == ("country:us", "state:ca")
    assert candidate.exception is None


def test_county_candidate():
    candidate = generate_candidate(
        _government(
            government_type=GovernmentType.COUNTY,
            government_subtype="1 - COUNTY",
            county_fips="041",
            place_fips=None,
        ),
        _division(
            layer="county",
            geography_type="county",
            geoid="06041",
            geoidfq="0500000US06041",
            name="Marin",
            namelsad="Marin County",
            county_fips="041",
            place_fips=None,
        ),
    )

    assert candidate.value == (
        "ocd-division/country:us/state:ca/county:marin"
    )
    assert candidate.rule == "county.default"
    assert candidate.hierarchy == (
        "country:us",
        "state:ca",
        "county:marin",
    )


def _county_division(geoid: str, name: str, namelsad: str, classfp: str) -> CensusDivisionRecord:
    return _division(
        layer="county",
        geography_type="county",
        geoid=geoid,
        geoidfq=f"0500000US{geoid}",
        name=name,
        namelsad=namelsad,
        state_fips=geoid[:2],
        place_fips=None,
        classfp=classfp,
    )


def _county_record(geoid: str, name: str, classfp: str) -> TigerRecord:
    return TigerRecord(
        layer="county",
        geography="county",
        geoid=geoid,
        name=name,
        statefp=geoid[:2],
        countyfp=geoid[2:],
        classfp=classfp,
    )


def _baltimore() -> GovernmentRecord:
    return _government(
        census_government_id="208246",
        name="CITY OF BALTIMORE",
        normalized_name="city of baltimore",
        state_fips="24",
        state="MD",
        county_fips="510",
        place_fips="04000",
        county_name="BALTIMORE CITY",
    )


def test_an_independent_city_named_like_a_county_is_county_name_city():
    candidate = generate_governed_county_candidate(
        _baltimore(),
        _county_division("24510", "Baltimore", "Baltimore city", "C7"),
        state_counties=[
            _county_record("24005", "Baltimore", "H1"),
            _county_record("24510", "Baltimore", "C7"),
        ],
    )

    assert candidate.value == "ocd-division/country:us/state:md/county:baltimore_city"
    assert candidate.rule == "county.independent_city"
    assert candidate.exception is not None
    assert candidate.exception.category is ExceptionCategory.SLUG_NAME_OVERRIDE


def test_an_independent_city_with_its_own_name_is_county_name():
    candidate = generate_governed_county_candidate(
        _government(
            census_government_id="208291",
            name="CITY OF ALEXANDRIA",
            normalized_name="city of alexandria",
            state_fips="51",
            state="VA",
            county_fips="510",
            place_fips="01000",
        ),
        _county_division("51510", "Alexandria", "Alexandria city", "C7"),
        state_counties=[
            _county_record("51013", "Arlington", "H1"),
            _county_record("51510", "Alexandria", "C7"),
        ],
    )

    assert candidate.value == "ocd-division/country:us/state:va/county:alexandria"
    assert candidate.rule == "county.default"
    assert candidate.exception is None


def test_a_same_named_county_in_another_state_does_not_rename_an_independent_city():
    candidate = generate_governed_county_candidate(
        _baltimore(),
        _county_division("24510", "Baltimore", "Baltimore city", "C7"),
        state_counties=[
            _county_record("99005", "Baltimore", "H1"),
            _county_record("24510", "Baltimore", "C7"),
        ],
    )

    assert candidate.value == "ocd-division/country:us/state:md/county:baltimore"


def test_a_consolidated_county_keeps_its_county_name():
    candidate = generate_governed_county_candidate(
        _government(
            census_government_id="161258",
            name="CITY AND COUNTY OF SAN FRANCISCO",
            normalized_name="city and county of san francisco",
            county_fips="075",
            place_fips="67000",
        ),
        _county_division("06075", "San Francisco", "San Francisco County", "H6"),
        state_counties=[_county_record("06075", "San Francisco", "H6")],
    )

    assert candidate.value == "ocd-division/country:us/state:ca/county:san_francisco"
    assert candidate.rule == "county.default"


def test_a_consolidated_government_held_on_its_county_takes_the_county_id():
    candidate = generate_candidate(
        _government(
            census_government_id="175728",
            name="METROPOLITAN GOVERNMENT OF NASHVILLE-DAVIDSON COUNTY",
            normalized_name="metropolitan government of nashville-davidson county",
            state_fips="47",
            state="TN",
            county_fips="037",
            place_fips="52004",
        ),
        _county_division("47037", "Davidson", "Davidson County", "H6"),
    )

    assert candidate.value == "ocd-division/country:us/state:tn/county:davidson"
    assert candidate.rule == "municipality.consolidated_county"


def test_a_government_held_on_its_consolidated_city_takes_a_place_id():
    candidate = generate_candidate(
        _government(
            census_government_id="207957",
            name="CITY OF INDIANAPOLIS",
            normalized_name="city of indianapolis",
            state_fips="18",
            state="IN",
            county_fips="097",
            place_fips="36003",
        ),
        _division(
            layer="consolidated_city",
            geography_type="consolidated_city",
            geoid="1836000",
            geoidfq="1700000US1836000",
            name="Indianapolis",
            namelsad="Indianapolis city",
            state_fips="18",
            place_fips=None,
            concity_fips="36000",
        ),
    )

    assert candidate.value == "ocd-division/country:us/state:in/place:indianapolis"
    assert candidate.rule == "municipality.default"


def test_municipal_candidate_uses_resolved_division_name():
    government = _government(
        name="CITY OF SAUSALITO",
        normalized_name="city of sausalito",
    )

    candidate = generate_candidate(government, _division(name="Sausalito"))

    assert candidate.value == (
        "ocd-division/country:us/state:ca/place:sausalito"
    )
    assert candidate.rule == "municipality.default"
    assert candidate.transformations == (
        "state_code.lower",
        "division_name.slug",
    )


def test_mcd_candidate_uses_civic_place_segment_not_census_geography_name():
    candidate = generate_candidate(
        _government(
            census_government_id="999001",
            name="TOWN OF EXAMPLE",
            normalized_name="town of example",
            government_type=GovernmentType.TOWNSHIP_MCD,
            government_subtype="3 - TOWNSHIP",
            state="NY",
            state_fips="36",
            county_fips="101",
            place_fips="18256",
            county_name="STEUBEN",
        ),
        _division(
            layer="county_subdivision",
            geography_type="county_subdivision",
            geoid="3610118256",
            geoidfq="0600000US3610118256",
            name="Example",
            namelsad="Example town",
            state_fips="36",
            county_fips="101",
            place_fips=None,
            cousub_fips="18256",
        ),
    )

    assert candidate.value == (
        "ocd-division/country:us/state:ny/"
        "county:steuben/place:example"
    )
    assert candidate.rule == "mcd.civic_place"
    assert candidate.hierarchy == (
        "country:us",
        "state:ny",
        "county:steuben",
        "place:example",
    )


def _austin_isd_government(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "213227",
        "name": "AUSTIN IND SCH DIST 901",
        "normalized_name": "austin ind sch dist 901",
        "government_type": GovernmentType.SCHOOL_DISTRICT,
        "government_subtype": "03 - ELEMENTARY AND SECONDARY",
        "state": "TX",
        "state_fips": "48",
        "county_fips": "453",
        "place_fips": None,
        "county_name": "TRAVIS",
    }
    values.update(overrides)
    return _government(**values)


def _austin_isd_division() -> CensusDivisionRecord:
    return _division(
        layer="school_district_unified",
        geography_type="school_district",
        geoid="4808940",
        geoidfq="9700000US4808940",
        name="Austin Independent School District",
        namelsad=None,
        state_fips="48",
        county_fips=None,
        place_fips=None,
        lea="08940",
    )


def test_school_candidate_is_nested_under_its_county():
    candidate = generate_candidate(_austin_isd_government(), _austin_isd_division())

    assert candidate.value == (
        "ocd-division/country:us/state:tx/county:travis/"
        "school_district:austin_independent_school_district"
    )
    assert candidate.rule == "school.county"
    assert candidate.hierarchy == (
        "country:us",
        "state:tx",
        "county:travis",
        "school_district:austin_independent_school_district",
    )
    assert candidate.transformations == (
        "state_code.lower",
        "county_name.slug",
        "division_name.slug",
    )


def test_school_candidate_carries_its_census_geoid():
    candidate = generate_candidate(_austin_isd_government(), _austin_isd_division())

    assert candidate.census_geoid == "4808940"


def test_a_municipal_candidate_carries_no_census_geoid():
    candidate = generate_candidate(_government(), _division(name="Sausalito"))

    assert candidate.census_geoid is None


def _terrebonne_parish() -> CensusDivisionRecord:
    return _county_division("22109", "Terrebonne", "Terrebonne Parish", "H6")


def _terrebonne_government(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "127857",
        "name": "CONSOLIDATED GOVERNMENT OF TERREBONNE",
        "normalized_name": "consolidated government of terrebonne",
        "state": "LA",
        "state_fips": "22",
        "county_fips": "109",
        "place_fips": "36255",
        "county_name": "TERREBONNE",
    }
    values.update(overrides)
    return _government(**values)


def test_a_louisiana_county_government_takes_a_parish_id():
    candidate = generate_candidate(
        _terrebonne_government(
            government_type=GovernmentType.COUNTY,
            government_subtype="1 - COUNTY",
            place_fips=None,
        ),
        _terrebonne_parish(),
    )

    assert candidate.value == "ocd-division/country:us/state:la/parish:terrebonne"
    assert candidate.rule == "county.default"
    assert "county_segment.to_parish" in candidate.transformations
    assert candidate.exception is not None
    assert candidate.exception.name == "louisiana.parish_segment"
    assert candidate.exception.category is ExceptionCategory.GEOGRAPHY_MAPPING_OVERRIDE


@pytest.mark.parametrize(
    ("geoid", "name", "namelsad", "lsad", "expected"),
    [
        (
            "02090", "Fairbanks North Star", "Fairbanks North Star Borough", "04",
            "ocd-division/country:us/state:ak/borough:fairbanks_north_star",
        ),
        (
            "02110", "Juneau", "Juneau City and Borough", "03",
            "ocd-division/country:us/state:ak/borough:juneau",
        ),
        (
            "02020", "Anchorage", "Anchorage Municipality", "12",
            "ocd-division/country:us/state:ak/borough:anchorage",
        ),
        (
            "02050", "Bethel", "Bethel Census Area", "05",
            "ocd-division/country:us/state:ak/census_area:bethel",
        ),
    ],
)
def test_an_alaska_county_equivalent_takes_its_borough_or_census_area_id(
    geoid, name, namelsad, lsad, expected
):
    candidate = generate_candidate(
        _government(
            census_government_id="102345",
            name=namelsad.upper(),
            normalized_name=namelsad.lower(),
            government_type=GovernmentType.COUNTY,
            government_subtype="1 - COUNTY",
            state="AK",
            state_fips="02",
            county_fips=geoid[2:],
            place_fips=None,
            county_name=name.upper(),
        ),
        _county_division(geoid, name, namelsad, "H1").model_copy(update={"lsad": lsad}),
    )

    assert candidate.value == expected
    assert candidate.rule == "county.default"
    assert candidate.exception is not None
    assert candidate.exception.name == "alaska.county_equivalent_segment"
    assert candidate.exception.category is ExceptionCategory.GEOGRAPHY_MAPPING_OVERRIDE


def test_a_louisiana_consolidated_government_held_on_its_parish_takes_the_parish_id():
    candidate = generate_candidate(_terrebonne_government(), _terrebonne_parish())

    assert candidate.value == "ocd-division/country:us/state:la/parish:terrebonne"
    assert candidate.rule == "municipality.consolidated_county"


def test_a_louisiana_parish_a_city_governs_takes_a_parish_id():
    candidate = generate_governed_county_candidate(
        _government(
            census_government_id="166094",
            name="CITY OF NEW ORLEANS",
            normalized_name="city of new orleans",
            state="LA",
            state_fips="22",
            county_fips="071",
            place_fips="55000",
            county_name="ORLEANS",
        ),
        _county_division("22071", "Orleans", "Orleans Parish", "H6"),
        state_counties=[_county_record("22071", "Orleans", "H6")],
    )

    assert candidate.value == "ocd-division/country:us/state:la/parish:orleans"


def test_a_louisiana_school_district_is_nested_under_its_parish():
    candidate = generate_candidate(
        _austin_isd_government(
            census_government_id="219005",
            name="TERREBONNE PARISH SCHOOL BOARD",
            normalized_name="terrebonne parish school board",
            state="LA",
            state_fips="22",
            county_fips="109",
            county_name="TERREBONNE",
        ),
        _division(
            layer="school_district_unified",
            geography_type="school_district",
            geoid="2201740",
            geoidfq="9700000US2201740",
            name="Terrebonne Parish",
            namelsad=None,
            state_fips="22",
            county_fips=None,
            place_fips=None,
            lea="01740",
        ),
    )

    assert candidate.value == (
        "ocd-division/country:us/state:la/parish:terrebonne/"
        "school_district:terrebonne_parish"
    )
    assert candidate.rule == "school.county"


def test_school_candidate_requires_a_county_name():
    with pytest.raises(ValueError, match="county name is required"):
        generate_candidate(
            _austin_isd_government(county_name=None), _austin_isd_division()
        )


@pytest.mark.parametrize(
    "government_type",
    [
        GovernmentType.STATE,
        GovernmentType.COUNTY,
        GovernmentType.MUNICIPAL,
        GovernmentType.TOWNSHIP_MCD,
        GovernmentType.SCHOOL_DISTRICT,
    ],
)
def test_every_ordinary_candidate_round_trips_through_authorized_parser(
    government_type,
):
    if government_type is GovernmentType.STATE:
        government = _government(
            government_type=government_type,
            state="CA",
            county_fips=None,
            place_fips=None,
        )
        division = _division(
            geography_type="state",
            name="California",
            geoid="06",
            place_fips=None,
        )
    elif government_type is GovernmentType.COUNTY:
        government = _government(
            government_type=government_type,
            county_fips="041",
            place_fips=None,
        )
        division = _division(
            geography_type="county",
            name="Marin",
            geoid="06041",
            county_fips="041",
            place_fips=None,
        )
    elif government_type is GovernmentType.TOWNSHIP_MCD:
        government = _government(
            government_type=government_type,
            state="NY",
            state_fips="36",
            county_fips="101",
            county_name="STEUBEN",
            place_fips="18256",
        )
        division = _division(
            geography_type="county_subdivision",
            name="Example",
            geoid="3610118256",
            state_fips="36",
            county_fips="101",
            place_fips=None,
            cousub_fips="18256",
        )
    elif government_type is GovernmentType.SCHOOL_DISTRICT:
        government = _government(
            government_type=government_type,
            state="TX",
            state_fips="48",
            place_fips=None,
        )
        division = _division(
            geography_type="school_district",
            name="Austin Independent School District",
            geoid="4808940",
            state_fips="48",
            place_fips=None,
            lea="08940",
        )
    else:
        government = _government()
        division = _division()

    candidate = generate_candidate(government, division)
    parsed = OCDIdParsed.parse_ocdid(candidate.value)

    assert parsed.raw_ocdid == candidate.value
    assert parsed.type == "ocd-division"


def test_exception_categories_are_explicit():
    assert {category.value for category in ExceptionCategory} == {
        "identifier_override",
        "hierarchy_override",
        "slug_name_override",
        "geography_mapping_override",
    }


def test_dc_state_exception_beats_general_state_rule():
    candidate = generate_candidate(
        _government(
            census_government_id="000011",
            name="DISTRICT OF COLUMBIA",
            normalized_name="district of columbia",
            government_type=GovernmentType.STATE,
            government_subtype="0 - STATE",
            state="DC",
            state_fips="11",
            county_fips=None,
            place_fips=None,
            county_name=None,
        ),
        _division(
            layer="state",
            geography_type="state",
            geoid="11",
            geoidfq="0400000US11",
            name="District of Columbia",
            namelsad=None,
            state_fips="11",
            county_fips=None,
            place_fips=None,
        ),
    )

    assert candidate.value == "ocd-division/country:us/district:dc"
    assert candidate.rule == "state.dc"
    assert candidate.rule_version == "1"
    assert candidate.exception is not None
    assert candidate.exception.name == "dc.district_segment"
    assert candidate.exception.category is ExceptionCategory.HIERARCHY_OVERRIDE


def _washington_dc() -> GovernmentRecord:
    return _government(
        census_government_id="124214",
        name="CITY OF WASHINGTON DC",
        normalized_name="city of washington dc",
        state="DC",
        state_fips="11",
        county_fips="001",
        place_fips="50000",
        county_name="WASHINGTON DC",
    )


def _dc_county() -> CensusDivisionRecord:
    return _county_division(
        "11001", "District of Columbia", "District of Columbia", "H6"
    )


def test_dc_government_held_on_its_county_equivalent_takes_the_district_id():
    candidate = generate_candidate(_washington_dc(), _dc_county())

    assert candidate.value == "ocd-division/country:us/district:dc"
    assert candidate.rule == "municipality.dc"
    assert candidate.exception is not None
    assert candidate.exception.name == "dc.district_segment"
    assert candidate.exception.category is ExceptionCategory.HIERARCHY_OVERRIDE


def test_dc_county_equivalent_a_city_governs_takes_the_district_id():
    candidate = generate_governed_county_candidate(
        _washington_dc(),
        _dc_county(),
        state_counties=[_county_record("11001", "District of Columbia", "H6")],
    )

    assert candidate.value == "ocd-division/country:us/district:dc"
    assert candidate.rule == "county.dc"
    assert candidate.exception is not None
    assert candidate.exception.name == "dc.district_segment"


def test_normal_state_does_not_receive_dc_exception():
    candidate = generate_candidate(
        _government(
            government_type=GovernmentType.STATE,
            state="CA",
            county_fips=None,
            place_fips=None,
        ),
        _division(
            geography_type="state",
            geoid="06",
            name="California",
            place_fips=None,
        ),
    )

    assert candidate.value == "ocd-division/country:us/state:ca"
    assert candidate.rule == "state.default"
    assert candidate.exception is None


def test_council_district_inherits_parent_jurisdiction():
    candidate = derive_jurisdiction_candidate(
        "ocd-division/country:us/state:wa/"
        "place:seattle/council_district:1"
    )

    assert candidate.value == (
        "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    )
    assert candidate.rule == "jurisdiction.parent_inheritance"
    assert candidate.exception is not None
    assert candidate.exception.name == "council_district.parent_jurisdiction"
    assert candidate.exception.category is ExceptionCategory.HIERARCHY_OVERRIDE
    assert candidate.transformations == (
        "division_ocdid.parse",
        "council_district.strip",
        "jurisdiction_namespace",
        "classification.append",
    )


def test_dc_anc_council_district_retains_canonical_parent_hierarchy():
    candidate = derive_jurisdiction_candidate(
        "ocd-division/country:us/district:dc/"
        "anc:1a/council_district:1"
    )

    assert candidate.value == (
        "ocd-jurisdiction/country:us/district:dc/anc:1a/government"
    )
    assert candidate.exception is not None
    assert candidate.exception.category is ExceptionCategory.HIERARCHY_OVERRIDE

    parsed = OCDIdParsed.parse_ocdid(candidate.value)
    assert parsed.raw_ocdid == candidate.value


def test_regular_division_derives_default_jurisdiction_without_exception():
    candidate = derive_jurisdiction_candidate(
        "ocd-division/country:us/state:ca/place:sausalito"
    )

    assert candidate.value == (
        "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
    )
    assert candidate.rule == "jurisdiction.default"
    assert candidate.exception is None
    assert candidate.transformations == (
        "division_ocdid.parse",
        "jurisdiction_namespace",
        "classification.append",
    )


def test_jurisdiction_candidate_preserves_requested_classification():
    candidate = derive_jurisdiction_candidate(
        "ocd-division/country:us/state:tx/place:austin",
        classification="legislature",
    )

    assert candidate.value == (
        "ocd-jurisdiction/country:us/state:tx/place:austin/legislature"
    )
    assert candidate.hierarchy == (
        "country:us",
        "state:tx",
        "place:austin",
        "legislature",
    )


def test_exception_provenance_is_frozen():
    candidate = derive_jurisdiction_candidate(
        "ocd-division/country:us/state:wa/"
        "place:seattle/council_district:1"
    )

    assert candidate.exception is not None

    with pytest.raises(ValidationError):
        candidate.exception.name = "changed"
