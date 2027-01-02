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


COUNCIL_MEMBER = {"label": "Council Member", "classification": "at_large", "maximum_memberships": 5}
MAYOR = {"label": "Mayor", "classification": "at_large", "concurrent": True}
SAUSALITO_DIVISION = "ocd-division/country:us/state:ca/place:sausalito"


def test_an_entry_lists_its_seats() -> None:
    body = GoverningBody.model_validate(_entry(posts=[COUNCIL_MEMBER, MAYOR]))

    seats, mayor = body.posts
    assert (seats.label, seats.maximum_memberships, seats.concurrent) == (
        "Council Member",
        5,
        False,
    )
    assert (mayor.maximum_memberships, mayor.concurrent) == (1, True)
    assert mayor.division_id is None


def test_an_entry_may_list_no_seats() -> None:
    assert GoverningBody.model_validate(_entry()).posts == []


def test_the_seats_must_add_up_to_total_seats() -> None:
    with pytest.raises(ValidationError, match="add up to 4, not total_seats 5"):
        GoverningBody.model_validate(
            _entry(posts=[{**COUNCIL_MEMBER, "maximum_memberships": 4}, MAYOR])
        )


def test_a_district_seat_names_a_division_ocdid() -> None:
    district = {"label": "District 1", "classification": "district", "maximum_memberships": 5}
    with pytest.raises(ValidationError, match="district seat requires a division_id"):
        GoverningBody.model_validate(_entry(posts=[district]))
    with pytest.raises(ValidationError, match="Division OCD ID"):
        GoverningBody.model_validate(
            _entry(posts=[{**district, "division_id": SAUSALITO_GOV}])
        )


def test_an_at_large_seat_names_no_division() -> None:
    with pytest.raises(ValidationError, match="at-large seat has no division_id"):
        GoverningBody.model_validate(
            _entry(posts=[{**COUNCIL_MEMBER, "division_id": SAUSALITO_DIVISION}])
        )


def test_a_seat_label_appears_once_per_body() -> None:
    with pytest.raises(ValidationError, match="'mayor' appears more than once"):
        GoverningBody.model_validate(
            _entry(posts=[COUNCIL_MEMBER, MAYOR, {**MAYOR, "label": " mayor"}])
        )


def test_a_seat_rejects_unknown_keys() -> None:
    with pytest.raises(ValidationError, match="seats"):
        GoverningBody.model_validate(_entry(posts=[{**COUNCIL_MEMBER, "seats": 5}]))


BODY_SITE = _source(slug="body_site", source_url="https://body.example.gov/")


def test_an_entry_may_cite_the_bodys_website_and_contact_details() -> None:
    body = GoverningBody.model_validate(
        _entry(
            url={"url": "https://body.example.gov/", "source": BODY_SITE},
            contact_details=[
                {"type": "address", "value": "1 Main St", "source": BODY_SITE},
                {"type": "email", "value": "clerk@body.example.gov", "source": BODY_SITE},
            ],
        )
    )

    assert str(body.url.url) == "https://body.example.gov/"
    assert [(c.type, c.value) for c in body.contact_details] == [
        ("address", "1 Main St"),
        ("email", "clerk@body.example.gov"),
    ]


def test_a_cited_website_or_contact_requires_a_dated_source() -> None:
    undated = _source(retrieval_date=None)
    with pytest.raises(ValidationError, match="retrieval_date"):
        GoverningBody.model_validate(
            _entry(url={"url": "https://body.example.gov/", "source": undated})
        )
    with pytest.raises(ValidationError, match="retrieval_date"):
        GoverningBody.model_validate(
            _entry(contact_details=[{"type": "address", "value": "1 Main St", "source": undated}])
        )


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
