"""A record whose id is derived has the OCD ID ``ocd-<type>/<id>``; links may use it."""

import datetime as dt
from uuid import uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.election import (
    Candidacy,
    CandidateContest,
    ContestResult,
    Election,
    PartyContest,
)
from civic_schemas.ids import (
    RECORD_OCDID_TYPES,
    key_link,
    linked_id,
    parse_record_ocdid,
    record_ocdid,
)
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.proceedings import Event, Motion, Speech, Vote, VoteEvent

SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
WASHINGTON = "ocd-division/country:us/state:wa"


def _council() -> Organization:
    return Organization(
        name="Seattle City Council",
        jurisdiction_id=SEATTLE,
        legislative_sessions=[{"identifier": "2026"}],
    )


def _person() -> Person:
    return Person(name="Jane Doe", legal_name="Jane Marie Doe", id_state="wa")


def _election() -> Election:
    return Election(name="2026 General", date=dt.date(2026, 11, 3), division_id=WASHINGTON)


def _contest() -> CandidateContest:
    return CandidateContest(name="Mayor", election_id=_election().ocdid)


def _event() -> Event:
    return Event(
        name="Council meeting",
        start_date="2026-01-05",
        organizer={"organization_id": _council().ocdid},
    )


def _motion() -> Motion:
    return Motion(organization_id=_council().ocdid, identifier="M-1")


def _vote_event() -> VoteEvent:
    return VoteEvent(motion_id=_motion().ocdid, identifier="1")


DERIVED = {
    "organization": _council,
    "legislative_session": lambda: _council().legislative_sessions[0],
    "post": lambda: Post(organization_id=_council().ocdid, label="District 1"),
    "person": _person,
    "membership": lambda: Membership(
        person_id=_person().ocdid, organization_id=_council().ocdid
    ),
    "election": _election,
    "contest": _contest,
    "candidacy": lambda: Candidacy(
        person_id=_person().ocdid, ballot_name="Jane Doe", contest_id=_contest().ocdid
    ),
    "contest_result": lambda: ContestResult(
        contest_id=_contest().ocdid, division_id=WASHINGTON
    ),
    "event": _event,
    "motion": _motion,
    "vote_event": _vote_event,
    "vote": lambda: Vote(vote_event_id=_vote_event().ocdid, voter_id=_person().ocdid),
    "speech": lambda: Speech(event_id=_event().ocdid, position=1),
}


def test_every_record_ocdid_type_is_covered() -> None:
    assert set(DERIVED) == RECORD_OCDID_TYPES


@pytest.mark.parametrize("ocdid_type", sorted(DERIVED))
def test_a_derived_id_gives_the_record_its_ocdid(ocdid_type: str) -> None:
    record = DERIVED[ocdid_type]()
    assert record.ocdid == f"ocd-{ocdid_type}/{record.id}"
    assert record.ocdid == record_ocdid(ocdid_type, record.id)


@pytest.mark.parametrize("ocdid_type", sorted(DERIVED))
def test_an_ocdid_follows_the_id_field(ocdid_type: str) -> None:
    fields = list(type(DERIVED[ocdid_type]()).model_fields)
    assert fields.index("ocdid") == fields.index("id") + 1


@pytest.mark.parametrize("ocdid_type", sorted(DERIVED))
def test_a_record_round_trips_with_its_ocdid(ocdid_type: str) -> None:
    record = DERIVED[ocdid_type]()
    restored = type(record).model_validate(record.model_dump(mode="json"))
    assert restored.ocdid == record.ocdid


@pytest.mark.parametrize("ocdid_type", sorted(DERIVED))
def test_an_ocdid_that_does_not_match_the_id_is_rejected(ocdid_type: str) -> None:
    record = DERIVED[ocdid_type]()
    data = {**record.model_dump(mode="json"), "ocdid": f"ocd-{ocdid_type}/{uuid4()}"}
    with pytest.raises(ValidationError, match="ocdid"):
        type(record).model_validate(data)


@pytest.mark.parametrize(
    "build",
    [
        lambda: Event(organizer={"jurisdiction_id": SEATTLE}),
        lambda: Motion(organization_id=_council().ocdid),
        lambda: VoteEvent(organization_id=_council().ocdid),
        lambda: Speech(attribution_text="A resident"),
        lambda: Vote(vote_event_id=_vote_event().ocdid),
    ],
    ids=["event", "motion", "vote_event", "speech", "vote"],
)
def test_a_random_id_gives_no_ocdid(build) -> None:
    record = build()
    assert record.id is not None
    assert record.ocdid is None


def test_a_body_outside_any_government_has_no_ocdid_unless_given() -> None:
    party_id = uuid4()
    party = Organization(id=party_id, name="Green Party", classification="party")
    assert party.ocdid is None
    given = record_ocdid("organization", party_id)
    assert Organization(id=party_id, ocdid=given, name="Green Party").ocdid == given


def test_a_person_keeps_their_ocdid_after_a_change_of_name() -> None:
    person = _person()
    renamed = Person(
        id=person.id,
        ocdid=person.ocdid,
        name="Jane Roe",
        legal_name="Jane Marie Roe",
        id_state="wa",
    )
    assert renamed.ocdid == person.ocdid


def test_a_person_with_a_given_id_their_fields_do_not_give_has_no_ocdid() -> None:
    assert Person(id=uuid4(), name="Jane Doe").ocdid is None


def test_a_link_by_ocdid_or_by_id_gives_the_same_record_id() -> None:
    person, council = _person(), _council()
    by_ocdid = Membership(person_id=person.ocdid, organization_id=council.ocdid)
    by_id = Membership(person_id=person.id, organization_id=council.id)
    assert by_ocdid.id == by_id.id
    assert by_ocdid.ocdid == by_id.ocdid


def test_a_link_must_name_a_record_of_its_type() -> None:
    with pytest.raises(ValidationError, match="person_id"):
        Membership(person_id=_council().ocdid, organization_id=_council().ocdid)
    with pytest.raises(ValidationError, match="election_id"):
        PartyContest(name="Party list", election_id=_contest().ocdid)


def test_a_link_by_ocdid_is_written_in_lowercase() -> None:
    council = _council()
    post = Post(organization_id=council.ocdid.upper().replace("OCD-ORGANIZATION", "ocd-organization"), label="At-Large")
    assert post.organization_id == council.ocdid


def test_a_vote_names_a_person_or_an_organization() -> None:
    vote_event = _vote_event()
    assert Vote(vote_event_id=vote_event.ocdid, voter_id=_council().ocdid).ocdid
    with pytest.raises(ValidationError, match="voter_id"):
        Vote(vote_event_id=vote_event.ocdid, voter_id=_motion().ocdid)


def test_record_ocdids_parse_to_their_type_and_id() -> None:
    record_id = uuid4()
    assert parse_record_ocdid(f"ocd-post/{record_id}") == ("post", record_id)
    assert parse_record_ocdid("ocd-division/country:us") is None
    assert parse_record_ocdid(f"ocd-bill/{record_id}") is None
    assert parse_record_ocdid("ocd-post/not-a-uuid") is None


def test_a_record_ocdid_links_to_the_id_it_ends_with() -> None:
    record_id = uuid4()
    assert key_link(f"ocd-organization/{record_id}") == str(record_id)
    assert linked_id(f"ocd-organization/{record_id}") == record_id
    assert linked_id(record_id) == record_id
    assert linked_id(None) is None


def test_an_unknown_record_ocdid_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="bill"):
        record_ocdid("bill", uuid4())
