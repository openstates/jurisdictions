import inspect
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError

from civic_schemas import (
    division,
    election,
    jurisdiction,
    membership,
    organization,
    person,
    post,
    proceedings,
)
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.record import SHARED_FIELDS, TIMESTAMP_FIELDS, Record
from civic_schemas.shared.relationship import Relationship
from civic_schemas.shared.validity import ValidityWindow

MODULES = (division, election, jurisdiction, membership, organization, person, post, proceedings)
WINDOW = ["valid_from", "valid_to"]
NON_RECORDS = [
    division.Geometry,
    Relationship,
    post.Post,
    proceedings.Offer,
    ContactDetail,
]


def _subclasses(model: type) -> list[type]:
    found: list[type] = []
    for sub in model.__subclasses__():
        if sub.__module__.startswith("civic_schemas."):
            found.append(sub)
            found.extend(_subclasses(sub))
    return found


def _models() -> list[type[BaseModel]]:
    return [
        value
        for module in MODULES
        for value in vars(module).values()
        if isinstance(value, type) and issubclass(value, BaseModel)
    ]


def test_a_window_may_be_open_at_either_end() -> None:
    window = ValidityWindow()
    assert (window.valid_from, window.valid_to) == (None, None)


def test_a_partial_date_is_the_first_moment_of_its_period() -> None:
    window = ValidityWindow(valid_from="2021", valid_to="2021-05")
    assert window.valid_from == datetime(2021, 1, 1, tzinfo=UTC)
    assert window.valid_to == datetime(2021, 5, 1, tzinfo=UTC)


def test_a_window_may_begin_and_end_on_the_same_moment() -> None:
    assert ValidityWindow(valid_from="2021-05-01", valid_to="2021-05-01")


def test_a_window_cannot_end_before_it_begins() -> None:
    with pytest.raises(ValidationError, match="valid_to cannot be before valid_from"):
        ValidityWindow(valid_from="2021-05-01", valid_to="2021-04-30")


@pytest.mark.parametrize(
    "model",
    [*sorted({*_subclasses(Record)}, key=lambda cls: cls.__name__), *NON_RECORDS],
    ids=lambda cls: cls.__name__,
)
def test_every_record_and_dated_part_takes_its_window_from_the_shared_model(model) -> None:
    assert issubclass(model, ValidityWindow)
    for name in WINDOW:
        assert model.model_fields[name].description == (
            ValidityWindow.model_fields[name].description
        )


def test_no_model_declares_its_own_validity_window() -> None:
    declaring = sorted(
        model.__name__
        for model in _models()
        if model is not ValidityWindow
        and any(name in inspect.get_annotations(model) for name in WINDOW)
    )
    assert declaring == []


PERSON, SEAT, TARGET = uuid4(), uuid4(), uuid4()
SEATTLE = "ocd-division/country:us/state:wa/place:seattle"

FACTORIES = {
    "Division": lambda **window: division.Division(
        ocdid=SEATTLE, display_name="Seattle", **window
    ),
    "Jurisdiction": lambda **window: jurisdiction.Jurisdiction(
        ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        name="City of Seattle",
        **window,
    ),
    "Organization": lambda **window: organization.Organization(
        name="Seattle City Council", **window
    ),
    "Person": lambda **window: person.Person(
        legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe", **window
    ),
    "Membership": lambda **window: membership.Membership(
        person_id=PERSON, post_id=SEAT, **window
    ),
    "Election": lambda **window: election.Election(
        name="General Election", date="2025-11-04", division_id=SEATTLE, **window
    ),
    "Geometry": lambda **window: division.Geometry(boundary={}, **window),
    "Relationship": lambda **window: Relationship(
        relationship_type="member_of",
        target_model="Organization",
        target_id=TARGET,
        **window,
    ),
    "Post": lambda **window: post.Post(label="Seat 1", **window),
    "Offer": lambda **window: proceedings.Offer(**window),
    "ContactDetail": lambda **window: ContactDetail(
        type="voice", value="206-555-0100", **window
    ),
}


@pytest.mark.parametrize("name", FACTORIES)
def test_a_reversed_window_is_rejected(name) -> None:
    make = FACTORIES[name]
    assert make(valid_from="2020", valid_to="2024").valid_to == datetime(
        2024, 1, 1, tzinfo=UTC
    )
    with pytest.raises(ValidationError, match="valid_to cannot be before valid_from"):
        make(valid_from="2024", valid_to="2020")


@pytest.mark.parametrize(
    "model",
    [
        division.Division,
        jurisdiction.Jurisdiction,
        organization.Organization,
        membership.Membership,
        person.Person,
        election.Election,
        proceedings.Event,
    ],
    ids=lambda cls: cls.__name__,
)
def test_a_record_writes_its_window_after_its_own_fields(model) -> None:
    tail = [*WINDOW, *TIMESTAMP_FIELDS, *SHARED_FIELDS]
    assert model.list_fields()[-len(tail) :] == tail


@pytest.mark.parametrize("name", ["Geometry", "Relationship", "Post", "Offer", "ContactDetail"])
def test_a_dated_part_writes_its_window_last(name) -> None:
    item = FACTORIES[name](valid_from="2020", valid_to="2024")
    assert type(item).list_fields()[-2:] == WINDOW
    assert list(item.model_dump())[-2:] == WINDOW
