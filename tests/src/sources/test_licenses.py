"""Tests for the licenses of the sources the pipeline reads."""

import pytest
from pydantic import ValidationError

from src.errors import SourceLicenseError
from src.sources import (
    census_governments,
    census_gus,
    census_tiger,
    county_links,
    government_units_merge,
    nces_lea_directory,
    ocd_master,
    place_legislative_districts,
    usagov_state_governments,
)
from src.sources.licenses import (
    CC0,
    FEDERAL_WORK,
    MIT,
    SNAPSHOT_LICENSES,
    SourceLicense,
    license_for,
)

FEDERAL_SOURCES = [
    census_governments.SOURCE,
    census_gus.SOURCE,
    census_tiger.SOURCE,
    county_links.PLACE_BY_COUNTY_SOURCE,
    county_links.LEA_COUNTY_SOURCE,
    government_units_merge.SOURCE,
    nces_lea_directory.LEA_DIRECTORY_SOURCE,
    place_legislative_districts.SOURCE,
    usagov_state_governments.SOURCE,
    "census_2020",
    "census_school_finance",
]


@pytest.mark.parametrize("source", FEDERAL_SOURCES)
def test_federal_sources_are_in_the_public_domain(source):
    assert license_for(source) == FEDERAL_WORK
    assert FEDERAL_WORK.license == "public-domain"
    assert str(FEDERAL_WORK.license_url) == (
        "https://www.copyright.gov/title17/92chap1.html#105"
    )


def test_open_civic_data_identifiers_are_cc0():
    assert license_for(ocd_master.SOURCE) == CC0
    assert CC0.license == "CC0-1.0"


def test_open_states_metadata_is_mit():
    assert MIT.license == "MIT"


def test_every_snapshot_source_has_a_license():
    assert set(SNAPSHOT_LICENSES) == {*FEDERAL_SOURCES, ocd_master.SOURCE}


def test_a_source_without_a_license_is_an_error():
    with pytest.raises(SourceLicenseError, match="no license recorded") as raised:
        license_for("unlisted_source")

    assert raised.value.source == "unlisted_source"


def test_a_license_needs_a_value():
    with pytest.raises(ValidationError, match="license"):
        SourceLicense(license="")


def test_a_license_is_immutable():
    with pytest.raises(ValidationError, match="frozen"):
        FEDERAL_WORK.license = "MIT"


def test_a_license_supplies_the_source_fields():
    assert CC0.source_fields() == {
        "license": "CC0-1.0",
        "license_url": CC0.license_url,
        "credit": None,
    }
