from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.models.division import Division
from src.models.election import Election
from src.models.jurisdiction import Jurisdiction
from src.models.membership import Membership
from src.models.organization import LegislativeSession, Organization
from src.models.person import Person
from src.models.post import Post
from src.models.proceedings import Event, Vote
from src.models.shared.metadata import Metadata
from src.models.shared.record import SHARED_FIELDS, Record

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
    assert keys == type(record).field_order()


@pytest.mark.parametrize("record", _records(), ids=lambda record: type(record).__name__)
def test_records_round_trip_with_shared_fields_last(record) -> None:
    restored = type(record).model_validate(record.model_dump(mode="json"))

    assert restored == record


@pytest.mark.parametrize("model", TOP_LEVEL, ids=lambda cls: cls.__name__)
def test_created_at_is_required(model) -> None:
    assert model.model_fields["created_at"].is_required()


@pytest.mark.parametrize("record", _records(), ids=lambda record: type(record).__name__)
def test_records_are_not_deleted_by_default(record) -> None:
    assert record.deleted_at is None


@pytest.mark.parametrize(
    "model",
    [Division, Jurisdiction, Person, Membership, Election, Event],
    ids=lambda cls: cls.__name__,
)
def test_timestamps_follow_accurate_asof(model) -> None:
    order = model.field_order()
    at = order.index("accurate_asof")

    assert order[at : at + 4] == [
        "accurate_asof",
        "created_at",
        "updated_at",
        "deleted_at",
    ]


def test_timestamps_precede_shared_fields_without_accurate_asof() -> None:
    order = Organization.field_order()

    assert order[-(3 + len(SHARED_FIELDS)) :] == [
        "created_at",
        "updated_at",
        "deleted_at",
        *SHARED_FIELDS,
    ]


def test_organization_metadata_is_the_shared_class() -> None:
    organization = Organization(created_at=CREATED_AT, 
        name="Seattle City Council", metadata={"meeting_schedule": "Tuesdays"}
    )

    assert type(organization.metadata) is Metadata
    assert organization.metadata.model_extra == {"meeting_schedule": "Tuesdays"}


def test_unknown_sourcing_paths_are_rejected_on_every_record() -> None:
    with pytest.raises(ValidationError, match="Sourcing paths not on Person"):
        Person.model_validate(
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
                    "fields": {"no_such_field": ["census"]},
                },
            }
        )
