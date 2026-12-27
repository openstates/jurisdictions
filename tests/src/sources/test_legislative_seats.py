"""Tests for the legislative seats file."""

import pytest
from pydantic import ValidationError

from src.sources.legislative_seats import (
    LegislativeSeats,
    SeatedDistricts,
    load_legislative_seats,
)

SOURCE = {
    "slug": "idaho_code_34_614a",
    "source_name": "Idaho Legislature",
    "source_type": "human_researched",
    "license": "public-domain",
    "source_url": "https://legislature.idaho.gov/statutesrules/idstat/title34/t34ch6/sect34-614a/",
    "retrieval_date": "2026-12-25",
}


def _entry(**changes) -> dict:
    return {
        "state": "id",
        "chamber": "lower",
        "seats": ["A", "B"],
        "reason": "Each district's seats are Position A and Position B.",
        "source": SOURCE,
        **changes,
    }


def test_the_repository_file_lists_idaho_house_seats():
    seats = load_legislative_seats()

    idaho = seats.for_chamber("id", "lower")
    assert idaho is not None
    assert idaho.seats == ("A", "B")
    assert "34-614A" in idaho.source.source_description
    assert seats.for_chamber("id", "upper") is None
    assert seats.for_chamber("az", "lower") is None


def test_an_entry_names_the_seats_of_each_district_of_a_chamber():
    entry = SeatedDistricts.model_validate(_entry())

    assert entry.state == "id"
    assert entry.chamber == "lower"
    assert entry.seats == ("A", "B")


@pytest.mark.parametrize(
    ("changes", "fragment"),
    [
        ({"seats": []}, "at least"),
        ({"seats": ["A", "A"]}, "more than once"),
        ({"seats": ["A", ""]}, "at least 1 character"),
        ({"chamber": "house"}, "chamber"),
        ({"state": "Idaho"}, "state"),
        ({"source": {**SOURCE, "retrieval_date": None}}, "retrieval_date"),
        ({"note": "x"}, "Extra inputs"),
    ],
)
def test_a_malformed_entry_is_rejected(changes, fragment):
    with pytest.raises(ValidationError, match=fragment):
        SeatedDistricts.model_validate(_entry(**changes))


def test_a_chamber_listed_twice_is_rejected():
    with pytest.raises(ValidationError, match="more than once"):
        LegislativeSeats.model_validate({"seated_districts": [_entry(), _entry()]})
