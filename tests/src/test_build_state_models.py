"""Tests for building a state's government, legislature and legislative districts."""

import pytest

from src.build_canonical_models import validate_canonical_models
from src.build_state_models import build_state_models
from src.jurisdiction_names import StateGovernmentName, StateGovernmentNames
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_rule_engine import OCDIDCandidate
from src.ocdid_validation import OCDIDValidationResult, OCDIDValidationStatus
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import load_tiger_config
from src.sources.division_names import DivisionNames
from src.sources.usagov_state_governments import StateWebsite, StateWebsites
from tests.fixtures.legislatures import (
    LOWER,
    UPPER,
    census,
    chamber,
    district,
    legislature,
    roster,
    source,
)

AZ = "ocd-division/country:us/state:az"
AZ_GOVERNMENT = "ocd-jurisdiction/country:us/state:az/government"
GOVERNMENT_UNITS = source("U.S. Census Bureau", "Government Units Survey")
TIGER = {
    "state": source("U.S. Census Bureau", "STATE"),
    UPPER: source("U.S. Census Bureau", "SLDU"),
    LOWER: source("U.S. Census Bureau", "SLDL"),
}
OPEN_STATES = source("Open States", "openstates-metadata")


def _government(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "030000000000000",
        "name": "STATE OF ARIZONA",
        "normalized_name": "state of arizona",
        "government_type": GovernmentType.STATE,
        "government_subtype": "0 - STATE",
        "unit_type_code": "0",
        "state_fips": "04",
        "county_fips": None,
        "place_fips": None,
        "state": "AZ",
        "county_name": None,
        "website": "https://az.gov/",
        "is_active": True,
        "source": GOVERNMENT_UNITS,
    }
    values.update(overrides)
    return GovernmentRecord(**values)


def _state_division() -> CensusDivisionRecord:
    return CensusDivisionRecord(
        layer="state",
        geography_type="state",
        geoid="04",
        geoidfq="0400000US04",
        name="Arizona",
        namelsad="Arizona",
        state_fips="04",
        mtfcc="G4000",
        geometry_source=TIGER["state"],
        geometry_url="https://tigerweb.geo.census.gov/example?where=GEOID%3D'04'&f=geojson",
    )


def _verified_state() -> OCDIDValidationResult:
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=OCDIDCandidate(
            value=AZ,
            rule="state.default",
            rule_version="1",
            transformations=("state_code.lower",),
            hierarchy=("country:us", "state:az"),
        ),
        canonical_ocdid=AZ,
        canonical_name="Arizona",
    )


def _arizona_legislature(state: str = "az"):
    division = f"ocd-division/country:us/state:{state}"
    return legislature(
        state,
        chamber("upper", district("1", f"{division}/sldu:1", title="Senator"), name="Senate"),
        chamber(
            "lower",
            district("1", f"{division}/sldl:1", seats=2, title="Representative"),
            name="House",
        ),
        name="Arizona State Legislature",
    )


ARIZONA_NAME_SOURCE = source("State of Arizona", "az.gov")
STATE_NAMES = StateGovernmentNames(
    states=[
        StateGovernmentName(
            state_fips="04", name="State of Arizona", source=ARIZONA_NAME_SOURCE
        )
    ]
)


USAGOV = source("USA.gov", "State government websites")
STATE_WEBSITES = StateWebsites(
    entries={
        "AZ": StateWebsite(
            usps="AZ",
            name="Arizona",
            page_url="https://www.usa.gov/states/arizona",
            website="https://az.gov/",
        )
    },
    source=USAGOV,
)


def _build(government=None, az=None, **overrides):
    return build_state_models(
        **overrides,
        state_names=STATE_NAMES,
        government=government or _government(),
        resolved_division=_state_division(),
        validation=_verified_state(),
        legislature=az or _arizona_legislature(),
        legislative_districts=[
            census(UPPER, "04", "001", "1"),
            census(LOWER, "04", "001", "1"),
        ],
        index=roster((f"{AZ}/sldl:1", f"{AZ}/sldu:1"), (f"{AZ}/sldu:1", "")),
        tiger_config=load_tiger_config(),
        geometry_sources=TIGER,
        openstates_source=OPEN_STATES,
    )


def test_the_state_jurisdiction_has_its_legislature():
    models = _build()

    jurisdiction = models.canonical.jurisdiction
    assert jurisdiction.ocdid == AZ_GOVERNMENT
    assert jurisdiction.name == "State of Arizona"
    assert jurisdiction.sourcing.sources_for("name") == [ARIZONA_NAME_SOURCE]
    assert [o.name for o in models.canonical.organizations] == [
        "Arizona State Legislature",
        "Senate",
        "House",
    ]
    assert all(
        o.jurisdiction_id == AZ_GOVERNMENT for o in models.canonical.organizations
    )
    assert validate_canonical_models(models.canonical) == models.canonical


def test_each_paired_district_is_a_division_of_the_state_jurisdiction():
    models = _build()

    assert [d.ocdid for d in models.districts] == [f"{AZ}/sldu:1", f"{AZ}/sldl:1"]
    assert all(
        d.jurisdiction_id == models.canonical.jurisdiction.ocdid for d in models.districts
    )
    house = models.canonical.organizations[2]
    assert [
        p.division_id for p in models.canonical.posts if p.organization_id == house.ocdid
    ] == [models.districts[1].ocdid]
    assert len(models.matches.matched) == 2


def _listed_names(*entries: tuple[str, str]) -> DivisionNames:
    return DivisionNames.model_validate(
        {
            "division_names": [
                {
                    "division": ocdid,
                    "name": name,
                    "source": {
                        "slug": "arizona_legislature_site",
                        "source_name": "Arizona State Legislature",
                        "source_type": "human_researched",
                        "license": "unknown",
                        "source_url": "https://www.azleg.gov/",
                        "retrieval_date": "2026-12-28",
                    },
                }
                for ocdid, name in entries
            ]
        }
    )


def test_listed_names_reach_the_state_and_its_districts():
    models = _build(
        division_names=_listed_names(
            (AZ, "State of Arizona"), (f"{AZ}/sldu:1", "Legislative District 1")
        )
    )

    assert models.canonical.division.other_names == ["State of Arizona"]
    upper = next(d for d in models.districts if d.ocdid == f"{AZ}/sldu:1")
    assert "Legislative District 1" in upper.other_names


def test_the_state_jurisdiction_takes_its_url_from_the_usagov_directory():
    models = _build(state_websites=STATE_WEBSITES)

    jurisdiction = models.canonical.jurisdiction
    assert str(jurisdiction.url) == "https://az.gov/"
    [cited] = jurisdiction.sourcing.sources_for("url")
    assert str(cited.source_url) == "https://www.usa.gov/states/arizona"
    assert cited.source_name == "USA.gov"


def test_without_the_usagov_directory_a_state_jurisdiction_has_no_url():
    assert _build().canonical.jurisdiction.url is None


def test_only_a_state_government_has_a_legislature():
    with pytest.raises(ValueError, match="state government"):
        _build(government=_government(government_type=GovernmentType.COUNTY))


def test_the_legislature_must_belong_to_the_state_jurisdiction():
    with pytest.raises(ValueError, match="ocd-jurisdiction/country:us/state:nm/government"):
        _build(az=_arizona_legislature("nm"))
