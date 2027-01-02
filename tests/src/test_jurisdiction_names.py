from datetime import UTC, datetime
from pathlib import Path

import pytest

from civic_schemas.shared.source import SourceType
from src.jurisdiction_names import (
    StateGovernmentNames,
    jurisdiction_name,
    load_state_government_names,
    title_case,
)
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.resolve_government import CensusDivisionRecord


def _source(dataset: str, slug: str) -> Source:
    return Source(
        slug=slug,
        source_name="U.S. Census Bureau",
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://www.census.gov/",
        dataset=dataset,
        release="2026",
        retrieval_date=datetime(2026, 9, 23, tzinfo=UTC),
    )


SURVEY = _source("Government Units Survey", "census_gus_2026")
TIGER = _source("TIGER/Line", "census_tiger_2026")
TEXAS_GOV = Source(
    slug="texas_gov",
    source_name="Texas.gov",
    source_type=SourceType.HUMAN,
    license="unknown",
    source_url="https://www.texas.gov/",
    retrieval_date=datetime(2026, 12, 26, tzinfo=UTC),
)


def _government(name: str, government_type: GovernmentType, **overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "176394",
        "name": name,
        "normalized_name": name.casefold(),
        "government_type": government_type,
        "state_fips": "48",
        "state": "TX",
        "is_active": True,
        "source": SURVEY,
    }
    values.update(overrides)
    return GovernmentRecord(**values)


def _division(name: str, namelsad: str | None, layer: str = "place") -> CensusDivisionRecord:
    return CensusDivisionRecord(
        layer=layer,
        geography_type=layer,
        geoid="4805000",
        name=name,
        namelsad=namelsad,
        state_fips="48",
        geometry_source=TIGER,
        geometry_url="https://tigerweb.geo.census.gov/example",
    )


def _state_names(*entries: tuple[str, str]) -> StateGovernmentNames:
    return StateGovernmentNames.model_validate(
        {
            "states": [
                {"state_fips": fips, "name": name, "source": TEXAS_GOV.model_dump()}
                for fips, name in entries
            ]
        }
    )


def test_a_city_is_named_by_its_survey_form_and_its_tiger_spelling() -> None:
    named = jurisdiction_name(
        _government("CITY OF AUSTIN", GovernmentType.MUNICIPAL),
        _division("Austin", "Austin city"),
    )

    assert named.name == "City of Austin"
    assert named.other_names == []
    assert named.sources == [SURVEY, TIGER]


def test_the_tiger_spelling_keeps_punctuation_and_capitals_the_survey_drops() -> None:
    named = jurisdiction_name(
        _government("TOWN OF JACKSONS GAP", GovernmentType.MUNICIPAL),
        _division("Jackson's Gap", "Jackson's Gap town"),
    )

    assert named.name == "Town of Jackson's Gap"
    assert named.other_names == []


def test_saint_and_st_name_the_same_place() -> None:
    named = jurisdiction_name(
        _government("CITY OF SAINT PAUL", GovernmentType.MUNICIPAL),
        _division("St. Paul", "St. Paul city"),
    )

    assert named.name == "City of St. Paul"
    assert named.other_names == ["CITY OF SAINT PAUL"]


def test_a_township_keeps_a_form_of_several_words() -> None:
    named = jurisdiction_name(
        _government("CHARTER TOWNSHIP OF CANTON", GovernmentType.TOWNSHIP_MCD),
        _division("Canton", "Canton charter township", layer="county_subdivision"),
    )

    assert named.name == "Charter Township of Canton"


def test_a_city_whose_survey_name_is_not_its_tiger_name_is_title_cased() -> None:
    named = jurisdiction_name(
        _government("CITY OF WASHINGTON DC", GovernmentType.MUNICIPAL),
        _division("Washington", "Washington city"),
    )

    assert named.name == "City of Washington Dc"
    assert named.other_names == []
    assert named.sources == [SURVEY]


def test_a_county_is_named_by_its_tiger_legal_name() -> None:
    named = jurisdiction_name(
        _government("COUNTY OF TRAVIS", GovernmentType.COUNTY),
        _division("Travis", "Travis County", layer="county"),
    )

    assert named.name == "Travis County"
    assert named.other_names == ["COUNTY OF TRAVIS"]
    assert named.sources == [TIGER]


def test_a_county_without_a_tiger_legal_name_is_refused() -> None:
    with pytest.raises(ValueError, match="legal name"):
        jurisdiction_name(
            _government("COUNTY OF TRAVIS", GovernmentType.COUNTY),
            _division("Travis", None, layer="county"),
        )


def test_a_school_district_is_named_by_its_tiger_name() -> None:
    named = jurisdiction_name(
        _government("AUSTIN IND SCH DIST 901", GovernmentType.SCHOOL_DISTRICT),
        _division("Austin Independent School District", None, layer="school_district"),
    )

    assert named.name == "Austin Independent School District"
    assert named.other_names == ["AUSTIN IND SCH DIST 901"]
    assert named.sources == [TIGER]
    assert named.other_name_sources == [SURVEY]


NCES = _source("LEA Universe Survey, Directory", "nces_ccd_lea_2024_2025")


def test_a_school_district_is_named_by_a_differing_nces_name() -> None:
    named = jurisdiction_name(
        _government("SAUSALITO MARIN CITY SCHOOL DIST", GovernmentType.SCHOOL_DISTRICT),
        _division("Sausalito Elementary School District", None, layer="school_district"),
        nces_name=("Sausalito Marin City", NCES),
    )

    assert named.name == "Sausalito Marin City"
    assert named.sources == [NCES]
    assert named.other_names == [
        "Sausalito Elementary School District",
        "SAUSALITO MARIN CITY SCHOOL DIST",
    ]
    assert named.other_name_sources == [TIGER, SURVEY]


def test_an_nces_name_is_used_only_for_a_school_district() -> None:
    named = jurisdiction_name(
        _government("CITY OF AUSTIN", GovernmentType.MUNICIPAL),
        _division("Austin", "Austin city"),
        nces_name=("Austin ISD", NCES),
    )

    assert named.name == "City of Austin"


def test_a_state_government_takes_its_listed_official_name() -> None:
    named = jurisdiction_name(
        _government("TEXAS", GovernmentType.STATE),
        _division("Texas", None, layer="state"),
        state_names=_state_names(("48", "State of Texas")),
    )

    assert named.name == "State of Texas"
    assert named.other_names == []
    assert named.sources == [TEXAS_GOV]


def test_a_state_government_without_a_listed_name_is_refused() -> None:
    with pytest.raises(ValueError, match="config/state_government_names.yaml"):
        jurisdiction_name(
            _government("OHIO", GovernmentType.STATE, state_fips="39", state="OH"),
            _division("Ohio", None, layer="state"),
            state_names=_state_names(("48", "State of Texas")),
        )


def test_a_government_type_without_a_naming_rule_is_refused() -> None:
    with pytest.raises(ValueError, match="special_district"):
        jurisdiction_name(
            _government("MARIN CITY COMMUNITY SERVICE DISTRICT", GovernmentType.SPECIAL_DISTRICT),
            _division("Marin City", "Marin City CDP"),
        )


@pytest.mark.parametrize(
    ("survey", "expected"),
    [
        ("CITY OF CARMEL BY THE SEA", "City of Carmel by the Sea"),
        ("CITY AND COUNTY OF BUTTE-SILVER BOW", "City and County of Butte-Silver Bow"),
        ("TOWN OF THE PINES", "Town of the Pines"),
        ("OF COURSE", "Of Course"),
    ],
)
def test_title_case_lowers_short_joining_words_after_the_first(survey, expected) -> None:
    assert title_case(survey) == expected


def test_the_state_government_names_file_lists_texas_cited_to_texas_gov() -> None:
    names = load_state_government_names()

    texas = names.name_for("48")
    assert texas is not None
    assert texas.name == "State of Texas"
    assert texas.source == TEXAS_GOV
    assert all(entry.source.retrieval_date is not None for entry in names.states)


def _district_government() -> GovernmentRecord:
    return _government(
        "CITY OF WASHINGTON DC",
        GovernmentType.MUNICIPAL,
        census_government_id="124214",
        state_fips="11",
        state="DC",
    )


def test_the_district_government_takes_its_listed_legal_name_and_keeps_the_survey_name() -> None:
    named = jurisdiction_name(
        _district_government(),
        _division("Washington", "Washington city"),
        state_names=_state_names(("11", "District of Columbia")),
    )

    assert named.name == "District of Columbia"
    assert named.other_names == ["CITY OF WASHINGTON DC"]
    assert named.sources == [TEXAS_GOV]


def test_the_district_government_without_a_listed_name_is_refused() -> None:
    with pytest.raises(ValueError, match="config/state_government_names.yaml"):
        jurisdiction_name(
            _district_government(),
            _division("Washington", "Washington city"),
            state_names=_state_names(("48", "State of Texas")),
        )


def test_a_city_in_a_state_is_not_named_from_the_state_government_names() -> None:
    named = jurisdiction_name(
        _government("CITY OF AUSTIN", GovernmentType.MUNICIPAL),
        _division("Austin", "Austin city"),
        state_names=_state_names(("48", "State of Texas")),
    )

    assert named.name == "City of Austin"


def test_the_names_file_lists_the_district_cited_to_the_dc_code() -> None:
    district = load_state_government_names().name_for("11")

    assert district is not None
    assert district.name == "District of Columbia"
    assert str(district.source.source_url) == (
        "https://code.dccouncil.gov/us/dc/council/code/sections/1-102"
    )
    assert district.source.source_type == SourceType.HUMAN
    assert district.source.license == "public-domain"
    assert '"District of Columbia,"' in district.source.source_description


def test_a_state_listed_twice_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="more than once"):
        _state_names(("48", "State of Texas"), ("48", "Texas"))
