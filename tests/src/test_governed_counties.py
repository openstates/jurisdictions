from pathlib import Path

from civic_schemas.shared.source import SourceType
from src.governed_counties import verify_governed_counties
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_validation import OCDIDValidationStatus
from src.resolve_government import CensusDivisionRecord
from src.sources.consolidated_governments import load_consolidations
from src.sources.ocd_master import OCDMasterIndex
from src.sources.snapshot import load_snapshot

ROSTER = Path("tests/fixtures/ocd_master/country-us-aliases.csv")


def _source() -> Source:
    return Source(
        slug="census_tiger_county_2025",
        source_name="U.S. Census Bureau",
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://www.census.gov/",
        dataset="TIGER/Line Shapefiles, COUNTY",
        release="2025",
    )


def _government(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "161258",
        "name": "CITY AND COUNTY OF SAN FRANCISCO",
        "normalized_name": "city and county of san francisco",
        "government_type": GovernmentType.MUNICIPAL,
        "government_subtype": "2 - MUNICIPAL",
        "state_fips": "06",
        "county_fips": "075",
        "place_fips": "67000",
        "state": "CA",
        "county_name": "SAN FRANCISCO",
        "is_active": True,
        "source": _source(),
    }
    values.update(overrides)
    return GovernmentRecord(**values)


def _county(statefp: str, countyfp: str, name: str) -> CensusDivisionRecord:
    return CensusDivisionRecord(
        layer="county",
        geography_type="county",
        geoid=f"{statefp}{countyfp}",
        geoidfq=f"0500000US{statefp}{countyfp}",
        name=name,
        namelsad=f"{name} County",
        state_fips=statefp,
        lsad="06",
        classfp="H6",
        mtfcc="G4020",
        funcstat="C",
        geometry_source=_source(),
        geometry_url="https://tigerweb.geo.census.gov/example",
    )


def _roster() -> OCDMasterIndex:
    return OCDMasterIndex.from_snapshots(load_snapshot(ROSTER))


def _indianapolis() -> GovernmentRecord:
    return _government(
        census_government_id="207957",
        name="CITY OF INDIANAPOLIS",
        normalized_name="city of indianapolis",
        state_fips="18",
        county_fips="097",
        place_fips="36003",
        state="IN",
        county_name="MARION",
    )


def test_a_governed_county_verifies_against_the_roster() -> None:
    result = verify_governed_counties(
        _government(),
        [_county("06", "075", "San Francisco")],
        state_counties=[],
        canonical=_roster(),
    )

    [county] = result.counties
    assert county.validation.status is OCDIDValidationStatus.VERIFIED
    assert county.validation.canonical_ocdid == (
        "ocd-division/country:us/state:ca/county:san_francisco"
    )
    assert county.sources == []
    assert result.quarantines == []


def test_a_listed_consolidation_cites_its_publication_for_the_county() -> None:
    consolidations = load_consolidations()

    result = verify_governed_counties(
        _indianapolis(),
        [_county("18", "097", "Marion")],
        state_counties=[],
        canonical=_roster(),
        consolidations=consolidations,
    )

    [county] = result.counties
    assert county.sources == [consolidations.government_for("18097").source]


def test_a_consolidation_listed_for_another_government_is_not_cited() -> None:
    result = verify_governed_counties(
        _indianapolis().model_copy(update={"census_government_id": "999999"}),
        [_county("18", "097", "Marion")],
        state_counties=[],
        canonical=_roster(),
        consolidations=load_consolidations(),
    )

    [county] = result.counties
    assert county.sources == []


def test_a_governed_county_missing_from_the_roster_is_quarantined() -> None:
    result = verify_governed_counties(
        _government(),
        [_county("06", "999", "Nowhere")],
        state_counties=[],
        canonical=_roster(),
    )

    assert result.counties == []
    [quarantine] = result.quarantines
    assert quarantine.division.geoid == "06999"
    assert quarantine.reason == "not_in_canonical_corpus"
