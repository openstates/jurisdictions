import pytest
from pydantic import ValidationError

from src.sources.ocd_aliases import OCDAliases, load_ocd_aliases

NASHVILLE = "ocd-division/country:us/state:tn/place:nashville"
DAVIDSON = "ocd-division/country:us/state:tn/county:davidson"


def _entry(**overrides) -> dict:
    values = {
        "alias": NASHVILLE,
        "canonical": DAVIDSON,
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
    values.update(overrides)
    return values


def test_the_config_names_davidson_county_for_nashville() -> None:
    aliases = {entry.alias: entry.canonical for entry in load_ocd_aliases().aliases}

    assert aliases[NASHVILLE] == DAVIDSON


def test_the_config_holds_the_places_open_civic_data_advises_against() -> None:
    aliases = {entry.alias: entry.canonical for entry in load_ocd_aliases().aliases}

    assert aliases == {
        "ocd-division/country:us/state:ga/place:athens": (
            "ocd-division/country:us/state:ga/county:clarke"
        ),
        "ocd-division/country:us/state:ga/place:augusta": (
            "ocd-division/country:us/state:ga/county:richmond"
        ),
        "ocd-division/country:us/state:ky/place:louisville": (
            "ocd-division/country:us/state:ky/county:jefferson"
        ),
        "ocd-division/country:us/state:mt/place:butte": (
            "ocd-division/country:us/state:mt/county:silver_bow"
        ),
        NASHVILLE: DAVIDSON,
    }


@pytest.mark.parametrize("field", ["alias", "canonical"])
def test_ids_are_ocd_division_ids(field: str) -> None:
    with pytest.raises(ValidationError):
        OCDAliases.model_validate(
            {"aliases": [_entry(**{field: "ocd-jurisdiction/country:us/state:tn/place:nashville/government"})]}
        )


def test_an_alias_is_not_its_own_canonical_id() -> None:
    with pytest.raises(ValidationError):
        OCDAliases.model_validate({"aliases": [_entry(canonical=NASHVILLE)]})


def test_an_alias_appears_once() -> None:
    with pytest.raises(ValidationError, match="nashville"):
        OCDAliases.model_validate({"aliases": [_entry(), _entry()]})


def test_an_alias_cites_a_source_with_a_retrieval_date() -> None:
    entry = _entry()
    del entry["source"]["retrieval_date"]

    with pytest.raises(ValidationError):
        OCDAliases.model_validate({"aliases": [entry]})
