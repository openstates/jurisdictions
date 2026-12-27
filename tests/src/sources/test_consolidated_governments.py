from pathlib import Path

import pytest
from pydantic import ValidationError

from src.sources.consolidated_governments import (
    Consolidations,
    load_consolidations,
)


def _entry(**overrides) -> dict:
    values = {
        "county_geoid": "12031",
        "census_government_id": "101942",
        "name": "CITY OF JACKSONVILLE",
        "reason": "Duval County and the city of Jacksonville are one government.",
        "source": {
            "slug": "census_cog_2022_isd_florida",
            "source_name": "U.S. Census Bureau",
            "source_type": "human_researched",
            "license": "public-domain",
            "source_url": "https://www.census.gov/content/dam/Census/library/publications/2024/econ/2022ISD.pdf",
            "dataset": "Individual State Descriptions: 2022 Census of Governments",
            "release": "2022",
            "retrieval_date": "2026-12-17",
        },
    }
    values.update(overrides)
    return values


def test_the_config_names_jacksonville_for_duval_county() -> None:
    consolidations = load_consolidations()

    jacksonville = consolidations.government_for("12031")

    assert jacksonville is not None
    assert jacksonville.census_government_id == "101942"
    assert jacksonville.source.dataset == (
        "Individual State Descriptions: 2022 Census of Governments"
    )


def test_the_config_holds_indianapolis_on_its_consolidated_city() -> None:
    consolidations = load_consolidations()

    indianapolis = consolidations.government_for("18097")

    assert indianapolis is not None
    assert indianapolis.census_government_id == "207957"
    assert indianapolis.consolidated_city_geoid == "1836000"
    assert consolidations.consolidated_city_of("207957") == indianapolis


def test_jacksonville_is_held_on_its_own_place() -> None:
    consolidations = load_consolidations()

    assert consolidations.consolidated_city_of("101942") is None


def test_a_consolidated_city_lies_in_its_county_state() -> None:
    with pytest.raises(ValidationError, match="1836000"):
        Consolidations.model_validate(
            {"consolidations": [_entry(consolidated_city_geoid="1836000")]}
        )


def test_a_consolidated_city_geoid_is_a_place_geoid() -> None:
    with pytest.raises(ValidationError):
        Consolidations.model_validate(
            {"consolidations": [_entry(consolidated_city_geoid="1235000X")]}
        )


def test_a_government_names_one_consolidated_city() -> None:
    with pytest.raises(ValidationError, match="101942"):
        Consolidations.model_validate(
            {
                "consolidations": [
                    _entry(consolidated_city_geoid="1235000"),
                    _entry(county_geoid="12089", consolidated_city_geoid="1235001"),
                ]
            }
        )


def test_a_county_without_an_entry_has_no_government() -> None:
    assert load_consolidations().government_for("06075") is None


def test_a_county_appears_once() -> None:
    with pytest.raises(ValidationError, match="12031"):
        Consolidations.model_validate({"consolidations": [_entry(), _entry()]})


def test_an_entry_cites_a_source_with_a_retrieval_date() -> None:
    entry = _entry()
    del entry["source"]["retrieval_date"]

    with pytest.raises(ValidationError):
        Consolidations.model_validate({"consolidations": [entry]})


@pytest.mark.parametrize(
    ("field", "value"),
    [("county_geoid", "1231"), ("census_government_id", "10194")],
)
def test_codes_are_census_codes(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        Consolidations.model_validate({"consolidations": [_entry(**{field: value})]})


def test_an_empty_file_has_no_consolidations(tmp_path: Path) -> None:
    path = tmp_path / "consolidated_governments.yaml"
    path.write_text("")

    assert load_consolidations(path).consolidations == []
