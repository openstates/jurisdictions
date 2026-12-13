from datetime import UTC, datetime
from uuid import uuid4

import pytest

from civic_schemas.division import Division
from civic_schemas.election import Election
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.membership import Membership
from civic_schemas.organization import LegislativeSession, Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.proceedings import Event, Vote
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.record import SHARED_FIELDS, Record

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)

TOP_LEVEL = [Division, Jurisdiction, Organization, Person, Membership, Election, Event]
NESTED = [Post, LegislativeSession, Vote]


@pytest.mark.parametrize("model", TOP_LEVEL, ids=lambda cls: cls.__name__)
def test_top_level_records_inherit_the_shared_fields(model) -> None:
    assert issubclass(model, Record)
    assert set(SHARED_FIELDS) <= set(model.model_fields)


@pytest.mark.parametrize("model", NESTED, ids=lambda cls: cls.__name__)
def test_nested_records_do_not_inherit_the_shared_fields(model) -> None:
    assert not issubclass(model, Record)


def _records() -> list[Record]:
    return [
        Division(
            ocdid="ocd-division/country:us/state:wa/place:seattle",
            country="us",
            display_name="Seattle",
            accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        ),
        Jurisdiction(
            ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
            name="City of Seattle",
            classification="government",
            accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        ),
        Organization(created_at=CREATED_AT, name="Seattle City Council"),
        Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe"),
        Membership(created_at=CREATED_AT, person_id=uuid4(), organization_id=uuid4()),
    ]


@pytest.mark.parametrize("record", _records(), ids=lambda record: type(record).__name__)
def test_shared_fields_are_written_last(record) -> None:
    keys = list(record.model_dump())

    assert keys[-len(SHARED_FIELDS) :] == list(SHARED_FIELDS)
    assert keys == type(record).list_fields()


@pytest.mark.parametrize("record", _records(), ids=lambda record: type(record).__name__)
def test_records_round_trip_with_shared_fields_last(record) -> None:
    restored = type(record).model_validate(record.model_dump(mode="json"))

    assert restored == record


@pytest.mark.parametrize("model", TOP_LEVEL, ids=lambda cls: cls.__name__)
def test_created_at_is_optional(model) -> None:
    assert not model.model_fields["created_at"].is_required()


@pytest.mark.parametrize("record", _records(), ids=lambda record: type(record).__name__)
def test_records_are_not_deleted_by_default(record) -> None:
    assert record.deleted_at is None


@pytest.mark.parametrize("record", _records(), ids=lambda record: type(record).__name__)
def test_updated_at_defaults_to_none(record) -> None:
    assert record.updated_at is None


def test_two_builds_of_the_same_record_are_equal() -> None:
    """Membership is left out: its fixture draws fresh person and organization ids."""
    first, second = _records()[:4], _records()[:4]

    assert first == second


def test_record_docstring_suggests_defaulting_timestamps_to_now() -> None:
    doc = Record.__doc__

    assert "default_factory=lambda: datetime.now(UTC)" in doc
    assert all(name in doc for name in ("created_at", "updated_at", "deleted_at"))


TIMESTAMPS = ["accurate_asof", "created_at", "updated_at", "deleted_at"]


def test_accurate_asof_is_declared_once_on_record() -> None:
    assert "accurate_asof" in Record.model_fields
    description = Record.model_fields["accurate_asof"].description
    assert "last checked and found correct" in description
    assert "updated_at" in description


@pytest.mark.parametrize(
    "model",
    [Division, Jurisdiction, Organization, Membership],
    ids=lambda cls: cls.__name__,
)
def test_timestamps_follow_the_validity_window(model) -> None:
    order = model.list_fields()
    at = order.index("valid_to") + 1

    assert order[at : at + 4] == TIMESTAMPS


@pytest.mark.parametrize(
    "model",
    [Person, Election, Event],
    ids=lambda cls: cls.__name__,
)
def test_timestamps_precede_shared_fields_without_a_validity_window(model) -> None:
    order = model.list_fields()

    assert order[-(4 + len(SHARED_FIELDS)) :] == [*TIMESTAMPS, *SHARED_FIELDS]


def test_organization_records_when_its_facts_were_checked() -> None:
    organization = Organization(name="Seattle City Council", accurate_asof="2026-01-01")
    assert organization.model_dump(mode="json")["accurate_asof"] == (
        "2026-01-01T00:00:00Z"
    )


def test_organization_metadata_is_the_shared_class() -> None:
    organization = Organization(created_at=CREATED_AT, 
        name="Seattle City Council", metadata={"meeting_schedule": "Tuesdays"}
    )

    assert type(organization.metadata) is Metadata
    assert organization.metadata.model_extra == {"meeting_schedule": "Tuesdays"}


@pytest.mark.parametrize("model", TOP_LEVEL + NESTED, ids=lambda cls: cls.__name__)
def test_every_record_carries_optional_identifiers(model) -> None:
    field = model.model_fields["identifiers"]

    assert not field.is_required()


@pytest.mark.parametrize("record", _records(), ids=lambda record: type(record).__name__)
def test_records_round_trip_identifiers(record) -> None:
    data = record.model_dump(mode="json")
    data["identifiers"] = [
        {"authority": "example", "id_type": "record", "value": "0042"}
    ]

    restored = type(record).model_validate(data)

    assert restored.identifiers.get("record", authority="example").value == "0042"
    assert restored.model_dump(mode="json")["identifiers"] == data["identifiers"]


def test_sourcing_paths_are_checked_on_request_not_on_load() -> None:
    person = Person.model_validate(
        {
            "created_at": CREATED_AT,
            "legal_name": "Jane Marie Doe",
            "id_state": "wa",
            "name": "Jane Doe",
            "sourcing": {
                "sources": {
                    "census": {
                        "source_name": "census",
                        "source_type": "human_researched",
                        "source_url": "https://www.census.gov/",
                    }
                },
                "fields": {"name.first": ["census"]},
            },
        }
    )

    with pytest.raises(ValueError, match="Sourcing paths not on Person"):
        person.sourcing.check_paths(Person)
