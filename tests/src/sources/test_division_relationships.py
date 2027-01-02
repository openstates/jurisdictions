import pytest
from pydantic import ValidationError

from civic_schemas.shared.relationship import RelationshipType
from src.sources.division_relationships import (
    DivisionRelationships,
    load_division_relationships,
)

PHILADELPHIA_CITY = "1600000US4260000"
PHILADELPHIA_COUNTY = "0500000US42101"
NEW_YORK_CITY = "1600000US3651000"
NEW_YORK_COUNTIES = [
    "0500000US36005",
    "0500000US36047",
    "0500000US36061",
    "0500000US36081",
    "0500000US36085",
]


def _entry(**overrides) -> dict:
    values = {
        "holder": PHILADELPHIA_CITY,
        "relationship_type": "equals",
        "target": PHILADELPHIA_COUNTY,
        "reason": "The city and county have been one area since 1854.",
        "source": {
            "slug": "phmc_philadelphia_incorporation_dates",
            "source_name": "Pennsylvania Historical and Museum Commission",
            "source_type": "human_researched",
            "license": "unknown",
            "source_url": "https://www.phmc.state.pa.us/bah/dam/rg/di/IncorporationDatesForMunicipalities/pdfs/philadelphia.pdf",
            "retrieval_date": "2026-12-17",
        },
    }
    values.update(overrides)
    return values


def _listed() -> dict[tuple[str, str], RelationshipType]:
    return {
        (entry.holder, entry.target): entry.relationship_type
        for entry in load_division_relationships().relationships
    }


def test_the_config_records_philadelphia_city_and_county_as_one_area() -> None:
    assert _listed()[(PHILADELPHIA_CITY, PHILADELPHIA_COUNTY)] is RelationshipType.EQUALS


def test_the_config_records_each_new_york_county_within_the_city() -> None:
    listed = _listed()

    assert [listed[(county, NEW_YORK_CITY)] for county in NEW_YORK_COUNTIES] == [
        RelationshipType.WITHIN
    ] * 5


def test_the_config_holds_only_these_relationships() -> None:
    assert len(_listed()) == 6


def test_between_finds_an_entry_from_either_division() -> None:
    relationships = DivisionRelationships.model_validate({"relationships": [_entry()]})

    assert relationships.between(PHILADELPHIA_COUNTY, PHILADELPHIA_CITY) is not None
    assert relationships.between(PHILADELPHIA_CITY, PHILADELPHIA_COUNTY) is not None
    assert relationships.between(PHILADELPHIA_CITY, NEW_YORK_CITY) is None


def test_held_by_lists_the_entries_a_division_holds() -> None:
    relationships = DivisionRelationships.model_validate({"relationships": [_entry()]})

    assert [entry.target for entry in relationships.held_by(PHILADELPHIA_CITY)] == [
        PHILADELPHIA_COUNTY
    ]
    assert relationships.held_by(PHILADELPHIA_COUNTY) == []


@pytest.mark.parametrize("field", ["holder", "target"])
def test_divisions_are_named_by_census_geoidfq(field: str) -> None:
    with pytest.raises(ValidationError):
        DivisionRelationships.model_validate({"relationships": [_entry(**{field: "4260000"})]})


def test_a_division_does_not_relate_to_itself() -> None:
    with pytest.raises(ValidationError):
        DivisionRelationships.model_validate(
            {"relationships": [_entry(target=PHILADELPHIA_CITY)]}
        )


def test_only_spatial_relationships_are_listed() -> None:
    with pytest.raises(ValidationError):
        DivisionRelationships.model_validate(
            {"relationships": [_entry(relationship_type="funder")]}
        )


def test_a_pair_appears_once_in_either_order() -> None:
    reversed_pair = _entry(holder=PHILADELPHIA_COUNTY, target=PHILADELPHIA_CITY)

    with pytest.raises(ValidationError, match="more than once"):
        DivisionRelationships.model_validate({"relationships": [_entry(), reversed_pair]})


def test_an_entry_cites_a_source_with_a_retrieval_date() -> None:
    entry = _entry()
    del entry["source"]["retrieval_date"]

    with pytest.raises(ValidationError):
        DivisionRelationships.model_validate({"relationships": [entry]})
