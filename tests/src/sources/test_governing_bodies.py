from pathlib import Path

import pytest
from pydantic import ValidationError

from src.sources.governing_bodies import (
    GoverningBodies,
    GoverningBody,
    load_governing_bodies,
)

SAUSALITO_GOV = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
TACOMA_GOV = "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"


def _source(**overrides) -> dict:
    return {
        "slug": "sausalito_city_council",
        "source_name": "Sausalito City Council",
        "source_type": "human_researched",
        "license": "unknown",
        "source_url": "https://www.sausalito.gov/government/city_council/index.php",
        "retrieval_date": "2026-12-27",
        **overrides,
    }


def _entry(**overrides) -> dict:
    return {
        "jurisdiction": SAUSALITO_GOV,
        "name": "Sausalito City Council",
        "classification": "legislature",
        "total_seats": 5,
        "term_rules": "Five councilmembers.",
        "sources": [_source()],
        **overrides,
    }


def test_an_entry_validates() -> None:
    body = GoverningBody.model_validate(_entry())

    assert body.jurisdiction == SAUSALITO_GOV
    assert body.classification == "legislature"
    assert body.total_seats == 5


def test_an_entry_requires_a_source() -> None:
    with pytest.raises(ValidationError, match="sources"):
        GoverningBody.model_validate(_entry(sources=[]))


def test_every_source_requires_a_retrieval_date() -> None:
    with pytest.raises(ValidationError, match="retrieval_date"):
        GoverningBody.model_validate(_entry(sources=[_source(retrieval_date=None)]))


def test_every_source_requires_a_slug() -> None:
    source = {key: value for key, value in _source().items() if key != "slug"}
    with pytest.raises(ValidationError, match="slug"):
        GoverningBody.model_validate(_entry(sources=[source]))


def test_the_jurisdiction_must_be_a_jurisdiction_ocdid() -> None:
    with pytest.raises(ValidationError, match="jurisdiction"):
        GoverningBody.model_validate(
            _entry(jurisdiction="ocd-division/country:us/state:ca/place:sausalito")
        )


def test_total_seats_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="total_seats"):
        GoverningBody.model_validate(_entry(total_seats=0))


def test_unknown_keys_are_rejected() -> None:
    with pytest.raises(ValidationError, match="seats"):
        GoverningBody.model_validate(_entry(seats=5))


def test_a_body_appears_once_per_jurisdiction() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        GoverningBodies.model_validate({"governing_bodies": [_entry(), _entry()]})


def test_bodies_are_listed_by_jurisdiction() -> None:
    bodies = GoverningBodies.model_validate(
        {
            "governing_bodies": [
                _entry(),
                _entry(jurisdiction=TACOMA_GOV, name="Tacoma City Council"),
            ]
        }
    )

    assert [b.name for b in bodies.for_jurisdiction(TACOMA_GOV)] == ["Tacoma City Council"]
    assert bodies.for_jurisdiction("ocd-jurisdiction/country:us/state:wa/place:seattle/government") == []


def test_load_reads_a_file(tmp_path: Path) -> None:
    path = tmp_path / "governing_bodies.yaml"
    path.write_text(
        "governing_bodies:\n"
        f"  - jurisdiction: {SAUSALITO_GOV}\n"
        "    name: Sausalito City Council\n"
        "    classification: legislature\n"
        "    sources:\n"
        "      - slug: sausalito_city_council\n"
        "        source_name: Sausalito City Council\n"
        "        source_type: human_researched\n"
        "        license: unknown\n"
        "        source_url: https://www.sausalito.gov/government/city_council/index.php\n"
        "        retrieval_date: 2026-12-27\n"
    )

    [body] = load_governing_bodies(path).governing_bodies

    assert body.name == "Sausalito City Council"
    assert body.total_seats is None


def test_the_repository_file_lists_sausalito_and_tacoma() -> None:
    bodies = load_governing_bodies()

    [sausalito] = bodies.for_jurisdiction(SAUSALITO_GOV)
    [tacoma] = bodies.for_jurisdiction(TACOMA_GOV)
    assert (sausalito.name, sausalito.total_seats) == ("Sausalito City Council", 5)
    assert (tacoma.name, tacoma.total_seats) == ("Tacoma City Council", 9)
