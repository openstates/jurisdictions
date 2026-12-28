from pathlib import Path

import pytest
from pydantic import ValidationError

from src.sources.division_names import (
    DivisionNames,
    ListedDivisionName,
    load_division_names,
)

SAUSALITO_SD = (
    "ocd-division/country:us/state:ca/county:marin/school_district:sausalito_marin_city"
)
SAUSALITO = "ocd-division/country:us/state:ca/place:sausalito"


def _source(**overrides) -> dict:
    return {
        "slug": "sausalito_marin_city_school_district_site",
        "source_name": "Sausalito Marin City School District",
        "source_type": "human_researched",
        "license": "unknown",
        "source_url": "https://www.smcsd.org/",
        "retrieval_date": "2026-12-28",
        **overrides,
    }


def _entry(**overrides) -> dict:
    return {
        "division": SAUSALITO_SD,
        "name": "Sausalito Marin City School District",
        "source": _source(),
        **overrides,
    }


def test_an_entry_validates() -> None:
    entry = ListedDivisionName.model_validate(_entry())

    assert entry.division == SAUSALITO_SD
    assert entry.name == "Sausalito Marin City School District"
    assert entry.source.slug == "sausalito_marin_city_school_district_site"


def test_the_source_requires_a_retrieval_date() -> None:
    with pytest.raises(ValidationError, match="retrieval_date"):
        ListedDivisionName.model_validate(_entry(source=_source(retrieval_date=None)))


def test_the_source_is_human_researched() -> None:
    with pytest.raises(ValidationError, match="human_researched"):
        ListedDivisionName.model_validate(
            _entry(source=_source(source_type="programmatically_generated"))
        )


def test_the_division_must_be_a_division_ocdid() -> None:
    with pytest.raises(ValidationError, match="division"):
        ListedDivisionName.model_validate(
            _entry(division="ocd-jurisdiction/country:us/state:ca/place:sausalito/government")
        )


def test_the_name_must_not_be_empty() -> None:
    with pytest.raises(ValidationError, match="name"):
        ListedDivisionName.model_validate(_entry(name=""))


def test_unknown_keys_are_rejected() -> None:
    with pytest.raises(ValidationError, match="note"):
        ListedDivisionName.model_validate(_entry(note="x"))


def test_a_name_appears_once_per_division() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        DivisionNames.model_validate({"division_names": [_entry(), _entry()]})


def test_a_division_can_list_several_names() -> None:
    listing = DivisionNames.model_validate(
        {"division_names": [_entry(), _entry(name="Sausalito Marin City")]}
    )

    assert [entry.name for entry in listing.for_division(SAUSALITO_SD)] == [
        "Sausalito Marin City School District",
        "Sausalito Marin City",
    ]


def test_names_are_listed_by_division() -> None:
    listing = DivisionNames.model_validate({"division_names": [_entry()]})

    assert len(listing.for_division(SAUSALITO_SD)) == 1
    assert listing.for_division(SAUSALITO) == []


def test_load_reads_a_file(tmp_path: Path) -> None:
    path = tmp_path / "division_names.yaml"
    path.write_text(
        "division_names:\n"
        f"  - division: {SAUSALITO_SD}\n"
        "    name: Sausalito Marin City School District\n"
        "    source:\n"
        "      slug: sausalito_marin_city_school_district_site\n"
        "      source_name: Sausalito Marin City School District\n"
        "      source_type: human_researched\n"
        "      license: unknown\n"
        "      source_url: https://www.smcsd.org/\n"
        "      retrieval_date: 2026-12-28\n"
    )

    [entry] = load_division_names(path).division_names

    assert entry.division == SAUSALITO_SD


def test_an_empty_file_lists_nothing(tmp_path: Path) -> None:
    path = tmp_path / "division_names.yaml"
    path.write_text("")

    assert load_division_names(path).division_names == []


def test_the_repository_file_names_the_sausalito_school_district_as_it_names_itself() -> None:
    [entry] = load_division_names().for_division(SAUSALITO_SD)

    assert entry.name == "Sausalito Marin City School District"
    assert str(entry.source.source_url) == "https://www.smcsd.org/"
    assert entry.source.retrieval_date is not None
    assert entry.source.retrieval_date.date().isoformat() == "2026-12-28"
