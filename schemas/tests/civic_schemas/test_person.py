from datetime import UTC, datetime
from uuid import UUID

import pytest
from pydantic import ValidationError

from civic_schemas.person import ContactDetail, Link, OtherName, Person, person_id

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)


def _person(**overrides) -> Person:
    values = {
        "created_at": CREATED_AT,
        "legal_name": "Jane Marie Doe",
        "id_state": "wa",
        "name": "Jane Doe",
    }
    values.update(overrides)
    return Person(**values)


def test_person_requires_a_legal_name_id_state_and_name() -> None:
    person = _person()
    assert isinstance(person.id, UUID)
    assert person.id_disambiguator is None
    assert person.other_names == []
    assert person.contact_details == []
    for missing in ("legal_name", "id_state", "name"):
        values = {
            "created_at": CREATED_AT,
            "legal_name": "Jane Marie Doe",
            "id_state": "wa",
            "name": "Jane Doe",
        }
        del values[missing]
        with pytest.raises(ValidationError, match=missing):
            Person(**values)


def test_person_id_is_uuid5_of_legal_name_state_and_disambiguator() -> None:
    assert _person().id == person_id("Jane Marie Doe", "wa", None)
    assert _person().id == _person().id


def test_person_id_ignores_case_and_spacing_of_the_legal_name() -> None:
    assert _person(legal_name="  jane   MARIE doe ").id == _person().id


def test_person_id_does_not_depend_on_the_common_name() -> None:
    assert _person(name="Janie Doe").id == _person().id


@pytest.mark.parametrize(
    "overrides",
    [
        {"legal_name": "Jane Ann Doe"},
        {"id_state": "or"},
        {"id_disambiguator": 2},
    ],
)
def test_person_id_changes_with_each_key_field(overrides) -> None:
    assert _person(**overrides).id != _person().id


def test_person_keeps_an_explicit_id() -> None:
    first = _person()
    renamed = _person(id=first.id, legal_name="Jane Marie Smith")
    assert renamed.id == first.id


@pytest.mark.parametrize("value", ["w", "wash", "1a"])
def test_person_id_state_is_a_two_letter_code(value) -> None:
    with pytest.raises(ValidationError, match="id_state"):
        _person(id_state=value)


@pytest.mark.parametrize("value", [0, 1])
def test_person_id_disambiguator_starts_at_two(value) -> None:
    with pytest.raises(ValidationError, match="id_disambiguator"):
        _person(id_disambiguator=value)


def test_person_rejects_an_empty_legal_name() -> None:
    with pytest.raises(ValidationError, match="legal_name"):
        _person(legal_name="")


@pytest.mark.parametrize("value", ["1970", "1970-04", "1970-04-12"])
def test_person_dates_may_be_partial(value) -> None:
    assert Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe", birth_date=value).birth_date == value


@pytest.mark.parametrize("value", ["04/12/1970", "1970-4-12", "April 1970"])
def test_person_dates_must_be_iso(value) -> None:
    with pytest.raises(ValidationError):
        Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe", birth_date=value)


def test_person_round_trips_with_popolo_sub_objects() -> None:
    person = _person(
        given_name="Jane",
        family_name="Doe",
        other_names=[OtherName(name="Janie Doe", end_date="2019")],
        contact_details=[
            ContactDetail(type="voice", value="206-555-0100", note="City Hall office"),
            ContactDetail(type="email", value="jane.doe@example.gov"),
        ],
        links=[Link(url="https://example.gov/council/doe", note="Council page")],
        identifiers=[{"authority": "openstates", "id_type": "person", "value": "ocd-person/1"}],
    )
    assert Person.model_validate(person.model_dump(mode="json")) == person


def test_a_partial_contact_detail_date_is_stored_as_the_first_day_of_its_period() -> None:
    detail = ContactDetail.model_validate(
        {"type": "address", "value": "600 4th Ave", "valid_to": "2024-01"}
    )
    assert detail.valid_to == datetime(2024, 1, 1, tzinfo=UTC)


def test_person_keeps_unknown_fields() -> None:
    assert "memberships" not in Person.model_fields
    person = Person(
        created_at=CREATED_AT,
        legal_name="Jane Marie Doe",
        id_state="wa",
        name="Jane Doe",
        memberships=[],
    )
    assert person.model_extra == {"memberships": []}


def test_person_sourcing_paths_are_checked() -> None:
    source = {
        "field": ["nmae"],
        "source_name": "City of Seattle",
        "source_url": "https://example.gov/",
        "source_description": None,
    }
    with pytest.raises(ValidationError, match="nmae"):
        Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe", sourcing=[source])
