"""Tests for the administrative level definitions."""

import pytest
import yaml
from pydantic import BaseModel, ValidationError

from src.admin_levels import segment_level
from src.models.shared.administrative_level import (
    ADMINISTRATIVE_LEVELS,
    UNIT_SEGMENTS,
    US_SEGMENT_LEVELS,
    AdministrativeLevel,
    AdministrativeLevelName,
    DivisionClassificationEnum,
)


def test_levels_follow_the_civic_api_vocabulary():
    """The members and their tokens come from the Google Civic API."""
    assert [level.civic_name for level in AdministrativeLevel] == [
        "international",
        "country",
        "administrativeArea1",
        "regional",
        "administrativeArea2",
        "locality",
        "subLocality1",
        "subLocality2",
        "special",
    ]


def test_levels_are_ordered_by_depth():
    """Country is level 1, state 2, and deeper levels compare as greater."""
    assert AdministrativeLevel.COUNTRY == 1
    assert AdministrativeLevel.ADMINISTRATIVE_AREA_1 == 2
    assert (
        AdministrativeLevel.COUNTRY
        < AdministrativeLevel.ADMINISTRATIVE_AREA_1
        < AdministrativeLevel.ADMINISTRATIVE_AREA_2
        < AdministrativeLevel.LOCALITY
        < AdministrativeLevel.SUB_LOCALITY_1
    )


def test_every_level_has_exactly_one_definition():
    assert set(ADMINISTRATIVE_LEVELS) == set(AdministrativeLevel)
    for level, definition in ADMINISTRATIVE_LEVELS.items():
        assert definition.level is level
        assert level.definition is definition


def test_governing_units_span_country_through_locality():
    governing = {level for level in AdministrativeLevel if level.is_governing_unit}
    assert governing == {
        AdministrativeLevel.COUNTRY,
        AdministrativeLevel.ADMINISTRATIVE_AREA_1,
        AdministrativeLevel.REGIONAL,
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        AdministrativeLevel.LOCALITY,
    }


def test_unit_segments_exclude_subdivisions():
    assert {"state", "county", "place", "cdp", "anc", "regional"} <= UNIT_SEGMENTS
    assert not {"ward", "council_district", "board_of_education"} & UNIT_SEGMENTS


def test_definition_is_frozen():
    definition = AdministrativeLevel.LOCALITY.definition
    with pytest.raises(ValidationError):
        definition.civic_name = "city"


def test_level_validates_as_a_pydantic_field():
    """A model field typed as AdministrativeLevel accepts the int or the member."""

    class Record(BaseModel):
        level: AdministrativeLevel

    assert Record(level=5).level is AdministrativeLevel.LOCALITY
    assert Record.model_validate_json('{"level": 2}').level is (
        AdministrativeLevel.ADMINISTRATIVE_AREA_1
    )
    with pytest.raises(ValidationError):
        Record(level=42)


class _LevelRecord(BaseModel):
    level: AdministrativeLevelName | None = None


def test_level_serializes_as_its_civic_name():
    record = _LevelRecord(level=AdministrativeLevel.ADMINISTRATIVE_AREA_1)
    assert record.model_dump(mode="json") == {"level": "administrativeArea1"}
    assert record.model_dump() == {"level": "administrativeArea1"}


def test_level_validates_from_its_civic_name():
    assert _LevelRecord(level="locality").level is AdministrativeLevel.LOCALITY
    assert _LevelRecord.model_validate_json('{"level": "subLocality1"}').level is (
        AdministrativeLevel.SUB_LOCALITY_1
    )
    with pytest.raises(ValidationError):
        _LevelRecord(level="city")


def test_level_round_trips_through_yaml():
    record = _LevelRecord(level=AdministrativeLevel.REGIONAL)
    text = yaml.safe_dump(record.model_dump(mode="json"))
    assert text == "level: regional\n"
    assert _LevelRecord(**yaml.safe_load(text)) == record


def test_unset_level_serializes_as_null():
    assert _LevelRecord().model_dump(mode="json") == {"level": None}


# --- OCD segment types ---

# Every leaf segment type in the national OCD master file
# (ocd-division-ids/identifiers/country-us.csv).
_OCD_MASTER_TYPES = {
    "anc", "board_of_education", "board_of_elections", "board_of_equalization",
    "board_of_regents", "borough", "cd", "census_area", "chancery_court",
    "circuit_court", "commissioner_district", "constable_district",
    "council_district", "country", "county", "court_of_appeals", "district",
    "district_court", "executive_district", "governors_council", "health_care",
    "la_metro_sector", "municipality", "municipio", "parish", "park_district",
    "place", "precinct", "public_service_commission", "region", "sanitation",
    "school_board_district", "school_district", "sewer", "sldl", "sldu", "state",
    "superior_court", "supreme_court", "territory", "transit", "ward", "water",
}


def test_every_ocd_master_segment_type_is_a_classification() -> None:
    values = {member.value for member in DivisionClassificationEnum}
    assert _OCD_MASTER_TYPES <= values


def test_every_classification_has_a_level() -> None:
    assert set(US_SEGMENT_LEVELS) == set(DivisionClassificationEnum)


@pytest.mark.parametrize(
    ("segment", "level"),
    [
        ("parish", AdministrativeLevel.ADMINISTRATIVE_AREA_2),
        ("borough", AdministrativeLevel.ADMINISTRATIVE_AREA_2),
        ("census_area", AdministrativeLevel.ADMINISTRATIVE_AREA_2),
        ("municipio", AdministrativeLevel.ADMINISTRATIVE_AREA_2),
        ("municipality", AdministrativeLevel.LOCALITY),
        ("commissioner_district", AdministrativeLevel.SUB_LOCALITY_1),
        ("precinct", AdministrativeLevel.SUB_LOCALITY_2),
        ("school_district", AdministrativeLevel.SPECIAL),
        ("cd", AdministrativeLevel.SPECIAL),
        ("district_court", AdministrativeLevel.SPECIAL),
    ],
)
def test_segment_levels(segment, level) -> None:
    assert US_SEGMENT_LEVELS[segment] is level


def test_district_is_state_level_only_directly_under_a_country() -> None:
    assert segment_level("district", parent="country") is (
        AdministrativeLevel.ADMINISTRATIVE_AREA_1
    )
    assert segment_level("district", parent="transit") is AdministrativeLevel.SPECIAL
    assert segment_level("ward", parent="place") is AdministrativeLevel.SUB_LOCALITY_1
    assert segment_level("not_a_type", parent="place") is None
