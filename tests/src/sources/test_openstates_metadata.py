"""Tests for the Open States legislature metadata adapter."""

from datetime import UTC, datetime

import pytest

from civic_schemas.shared.source import SourceType
from src.sources.openstates_metadata import (
    OpenStatesChamber,
    OpenStatesDistrict,
    load_legislature,
    source,
)

RETRIEVED_AT = datetime(2026, 12, 25, tzinfo=UTC)


def _chamber(legislature, chamber_type: str) -> OpenStatesChamber:
    (chamber,) = [c for c in legislature.chambers if c.chamber_type == chamber_type]
    return chamber


def test_a_bicameral_legislature_has_an_upper_and_a_lower_chamber():
    washington = load_legislature("wa")

    assert washington.state == "wa"
    assert washington.name == "Washington State Legislature"
    assert washington.division_id == "ocd-division/country:us/state:wa"
    assert washington.jurisdiction_id == "ocd-jurisdiction/country:us/state:wa/government"
    assert washington.unicameral is False
    assert [c.chamber_type for c in washington.chambers] == ["upper", "lower"]


def test_each_chamber_carries_its_title_seats_and_districts():
    washington = load_legislature("WA")
    house = _chamber(washington, "lower")
    senate = _chamber(washington, "upper")

    assert (house.name, house.title, house.seats) == ("House", "Representative", 98)
    assert (senate.name, senate.title, senate.seats) == ("Senate", "Senator", 49)
    assert len(house.districts) == 49
    assert house.districts[0] == OpenStatesDistrict(
        name="1",
        division_id="ocd-division/country:us/state:wa/sldl:1",
        seats=2,
        title="Representative",
        voting=True,
    )
    assert house.organization_id == "ocd-organization/7417a716-eba8-4437-a6e9-df14694bcb79"


def test_a_unicameral_legislature_has_one_chamber_of_senate_districts():
    nebraska = load_legislature("ne")
    (chamber,) = nebraska.chambers

    assert nebraska.unicameral is True
    assert chamber.chamber_type == "unicameral"
    assert chamber.title == "Senator"
    assert len(chamber.districts) == 49
    assert chamber.districts[0].division_id == "ocd-division/country:us/state:ne/sldu:1"


def test_district_names_are_kept_as_published():
    maryland = _chamber(load_legislature("md"), "lower")
    names = {d.name: d for d in maryland.districts}

    assert names["1A"].division_id == "ocd-division/country:us/state:md/sldl:1a"
    assert names["1A"].seats == 1
    assert names["3"].seats == 3


def test_a_seat_that_cannot_vote_on_the_floor_is_marked():
    maine = _chamber(load_legislature("me"), "lower")
    non_voting = [d.name for d in maine.districts if not d.voting]

    assert non_voting == [
        "Passamaquoddy Tribe",
        "Houlton Band of Maliseet Indians",
        "Penobscot Nation",
        "Mi'kmaq Nation",
    ]
    assert all(d.title == "Representative" for d in maine.districts)


def test_an_unknown_state_is_an_error():
    with pytest.raises(KeyError, match="no Open States legislature"):
        load_legislature("zz")


def test_the_source_names_the_package_release():
    provenance = source(retrieved_at=RETRIEVED_AT)

    assert provenance.slug == "openstates_metadata"
    assert provenance.source_name == "Open States"
    assert provenance.source_type == SourceType.SCRAPED
    assert provenance.dataset == "openstates-metadata"
    assert provenance.release == "2026.12.22"
    assert str(provenance.source_url) == "https://pypi.org/project/openstates-metadata/2026.12.22/"
    assert provenance.retrieval_date == RETRIEVED_AT


def test_the_source_carries_the_package_license():
    provenance = source(retrieved_at=RETRIEVED_AT)

    assert provenance.license == "MIT"
    assert str(provenance.license_url) == "https://opensource.org/license/mit"
