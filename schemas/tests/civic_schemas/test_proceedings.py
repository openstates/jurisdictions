from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.ids import generate_id
from civic_schemas.proceedings import (
    AttendanceMode,
    Count,
    Event,
    EventStatus,
    Motion,
    MotionResult,
    Offer,
    OfferAvailability,
    Organizer,
    Speech,
    SpeechType,
    Venue,
    VirtualLocation,
    Vote,
    VoteEvent,
    VoteOption,
)

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
COUNCIL = uuid4()
PERSON = uuid4()
ORGANIZER = {"organization_id": COUNCIL}
SEATTLE_GOV = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def test_event_accepts_fuzzy_dates() -> None:
    event = Event(
        created_at=CREATED_AT,
        name="Regular Council Meeting",
        start_date="2025-03-04T14:00:00Z",
        end_date="2025-03-04",
        status="confirmed",
        organizer=ORGANIZER,
    )
    assert isinstance(event.id, UUID)
    assert event.status is EventStatus.CONFIRMED
    with pytest.raises(ValidationError):
        Event(created_at=CREATED_AT, name="x", start_date="March 4, 2025", organizer=ORGANIZER)


def test_event_status_allows_values_outside_the_code_list() -> None:
    assert (
        Event(created_at=CREATED_AT, name="x", status="moved online", organizer=ORGANIZER).status
        == "moved online"
    )


CITY_HALL = {
    "name": "Seattle City Hall",
    "room": "Council Chambers, 2nd floor",
    "street_address": "600 4th Ave",
    "locality": "Seattle",
    "region": "WA",
    "postal_code": "98104",
    "country": "us",
    "latitude": 47.6036,
    "longitude": -122.3294,
    "url": "https://www.seattle.gov/city-hall",
}


def test_event_location_is_a_venue_and_url_is_its_official_page() -> None:
    event = Event(
        created_at=CREATED_AT,
        name="Regular Council Meeting",
        organizer=ORGANIZER,
        location=CITY_HALL,
        url="https://www.seattle.gov/council/calendar/2025-03-04",
    )

    assert isinstance(event.location, Venue)
    assert event.location.street_address == "600 4th Ave"
    assert str(event.url) == "https://www.seattle.gov/council/calendar/2025-03-04"
    assert Event.model_validate(event.model_dump(mode="json")) == event


def test_event_location_and_url_are_optional() -> None:
    event = Event(created_at=CREATED_AT, name="x", organizer=ORGANIZER)
    assert event.location is None
    assert event.url is None


def test_event_location_is_not_a_plain_string() -> None:
    with pytest.raises(ValidationError):
        Event(
            created_at=CREATED_AT,
            name="x",
            organizer=ORGANIZER,
            location="Seattle City Hall",
        )


@pytest.mark.parametrize(
    "organizer",
    [
        {"person_id": PERSON},
        {"organization_id": COUNCIL},
        {"jurisdiction_id": SEATTLE_GOV},
    ],
    ids=["person", "organization", "jurisdiction"],
)
def test_event_organizer_is_a_person_organization_or_jurisdiction(organizer) -> None:
    event = Event(created_at=CREATED_AT, name="Town hall", organizer=organizer)
    assert isinstance(event.organizer, Organizer)
    assert Event.model_validate(event.model_dump(mode="json")) == event


@pytest.mark.parametrize(
    "organizer",
    [{}, {"person_id": PERSON, "organization_id": COUNCIL}],
    ids=["none", "two"],
)
def test_event_organizer_names_exactly_one(organizer) -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        Event(created_at=CREATED_AT, name="Town hall", organizer=organizer)


def test_event_organizer_is_optional() -> None:
    assert Event(name="Town hall").organizer is None


def test_event_organizer_jurisdiction_must_be_a_jurisdiction_ocdid() -> None:
    with pytest.raises(ValidationError, match="ocd-jurisdiction"):
        Event(
            created_at=CREATED_AT,
            name="Town hall",
            organizer={"jurisdiction_id": "ocd-division/country:us/state:wa"},
        )


def test_event_organizer_jurisdiction_can_be_its_id() -> None:
    city = uuid4()
    event = Event(
        created_at=CREATED_AT,
        name="Town hall",
        organizer={"jurisdiction_id": str(city)},
    )
    assert event.organizer.jurisdiction_id == city
    assert event.organizer.key == str(city)
    assert Event.model_validate(event.model_dump(mode="json")) == event


def test_event_id_depends_on_the_organizer() -> None:
    by_council = Event(created_at=CREATED_AT, name="Town hall", organizer=ORGANIZER)
    by_city = Event(
        created_at=CREATED_AT,
        name="Town hall",
        organizer={"jurisdiction_id": SEATTLE_GOV},
    )
    assert by_council.id != by_city.id


def test_event_relationships_record_every_other_role() -> None:
    sponsor = uuid4()
    event = Event(
        created_at=CREATED_AT,
        name="Budget town hall",
        organizer={"jurisdiction_id": SEATTLE_GOV},
        relationships=[
            {"relationship_type": "host", "target_model": "Organization", "target_id": COUNCIL},
            {"relationship_type": "sponsor", "target_model": "Organization", "target_id": sponsor},
            {"relationship_type": "speaker", "target_model": "Person", "target_id": PERSON},
            {"relationship_type": "attendee", "target_model": "Person", "target_id": uuid4()},
            {"relationship_type": "invited", "target_model": "Person", "target_id": uuid4()},
            {"relationship_type": "subject", "target_model": "Motion", "target_id": uuid4()},
        ],
    )

    assert [r.relationship_type.value for r in event.relationships] == [
        "host",
        "sponsor",
        "speaker",
        "attendee",
        "invited",
        "subject",
    ]
    assert all(r.id is not None for r in event.relationships)
    assert Event.model_validate(event.model_dump(mode="json")) == event


def test_event_rejects_a_government_role() -> None:
    with pytest.raises(ValidationError, match="cannot record"):
        Event(
            created_at=CREATED_AT,
            name="Town hall",
            organizer=ORGANIZER,
            relationships=[
                {
                    "relationship_type": "legislative_authority",
                    "target_model": "Organization",
                    "target_id": uuid4(),
                }
            ],
        )


def test_event_citation_of_a_missing_relationship_is_found_on_request() -> None:
    from civic_schemas.shared.source import missing_item_citations

    event = Event(
        created_at=CREATED_AT,
        name="Town hall",
        organizer=ORGANIZER,
        sourcing={
            "sources": {
                "clerk": {
                    "source_name": "City Clerk",
                    "source_type": "human_researched",
                    "source_url": "https://www.seattle.gov/cityclerk",
                }
            },
            "fields": {"relationships.not-a-link": ["clerk"]},
        },
    )
    assert missing_item_citations(event.sourcing, "relationships", set()) == [
        "relationships.not-a-link"
    ]


def test_event_virtual_locations_hold_online_links() -> None:
    event = Event(
        created_at=CREATED_AT,
        name="Regular Council Meeting",
        organizer=ORGANIZER,
        location=CITY_HALL,
        virtual_locations=[
            {
                "url": "https://zoom.us/j/123456789",
                "name": "Zoom",
                "note": "Meeting ID 123 456 789; public comment by phone",
            },
            {"url": "https://www.seattlechannel.org/live", "name": "Seattle Channel"},
        ],
        attendance_mode="mixed",
    )

    assert [v.name for v in event.virtual_locations] == ["Zoom", "Seattle Channel"]
    assert event.attendance_mode is AttendanceMode.MIXED
    assert Event.model_validate(event.model_dump(mode="json")) == event


def test_virtual_location_requires_a_url() -> None:
    with pytest.raises(ValidationError):
        VirtualLocation(name="Zoom")


def test_event_attendance_mode_values() -> None:
    assert {mode.value for mode in AttendanceMode} == {"in_person", "online", "mixed"}
    with pytest.raises(ValidationError):
        Event(
            created_at=CREATED_AT,
            name="x",
            organizer=ORGANIZER,
            attendance_mode="hybrid",
        )


def test_event_capacity_is_positive() -> None:
    event = Event(
        created_at=CREATED_AT,
        name="x",
        organizer=ORGANIZER,
        maximum_attendee_capacity=200,
    )
    assert event.maximum_attendee_capacity == 200
    with pytest.raises(ValidationError):
        Event(
            created_at=CREATED_AT,
            name="x",
            organizer=ORGANIZER,
            maximum_attendee_capacity=0,
        )


def test_event_offers_describe_tickets_and_registration() -> None:
    event = Event(
        created_at=CREATED_AT,
        name="State of the City",
        organizer={"jurisdiction_id": SEATTLE_GOV},
        offers=[
            {
                "name": "General admission",
                "price": "15.00",
                "price_currency": "USD",
                "url": "https://tickets.example.org/state-of-the-city",
                "availability": "available",
                "valid_from": "2025-01-01T00:00:00Z",
                "valid_to": "2025-02-01T00:00:00Z",
            },
            {"name": "Free registration", "price": "0"},
        ],
    )

    assert event.offers[0].price == Decimal("15.00")
    assert event.offers[0].availability is OfferAvailability.AVAILABLE
    assert event.offers[1].price_currency is None
    assert Event.model_validate(event.model_dump(mode="json")) == event


@pytest.mark.parametrize(
    "offer",
    [
        {"price": "15.00"},
        {"price": "-1", "price_currency": "USD"},
        {"price": "15", "price_currency": "usd"},
        {
            "valid_from": "2025-02-01T00:00:00Z",
            "valid_to": "2025-01-01T00:00:00Z",
        },
    ],
    ids=["no currency", "negative", "lowercase currency", "window"],
)
def test_offer_rejects_bad_values(offer) -> None:
    with pytest.raises(ValidationError):
        Offer(**offer)


def test_event_recordings_link_to_video_or_audio() -> None:
    event = Event(
        created_at=CREATED_AT,
        name="Regular Council Meeting",
        organizer=ORGANIZER,
        recordings=[
            {"url": "https://www.seattlechannel.org/video/123", "note": "Video"}
        ],
    )
    assert str(event.recordings[0].url) == "https://www.seattlechannel.org/video/123"


def test_venue_requires_only_a_name() -> None:
    venue = Venue(name="Seattle City Hall")
    assert venue.latitude is None and venue.longitude is None
    with pytest.raises(ValidationError):
        Venue(street_address="600 4th Ave")


@pytest.mark.parametrize(
    "coordinates", [{"latitude": 47.6}, {"longitude": -122.3}], ids=["lat", "lon"]
)
def test_venue_coordinates_come_in_pairs(coordinates) -> None:
    with pytest.raises(ValidationError, match="together"):
        Venue(name="Seattle City Hall", **coordinates)


@pytest.mark.parametrize(
    "coordinates",
    [{"latitude": 91, "longitude": 0}, {"latitude": 0, "longitude": -181}],
    ids=["lat", "lon"],
)
def test_venue_coordinates_are_in_range(coordinates) -> None:
    with pytest.raises(ValidationError):
        Venue(name="Seattle City Hall", **coordinates)


def test_venue_keeps_unknown_fields() -> None:
    assert "capacity" not in Venue.model_fields
    assert Venue(name="Seattle City Hall", capacity=200).model_dump()["capacity"] == 200


def test_motion_and_vote_event_link_to_their_organization() -> None:
    motion = Motion(created_at=CREATED_AT, 
        organization_id=COUNCIL,
        text="Adopt the budget",
        date=datetime(2025, 3, 4, tzinfo=UTC),
        result="pass",
    )
    vote_event = VoteEvent(created_at=CREATED_AT, 
        motion_id=motion.id,
        organization_id=COUNCIL,
        result="pass",
        counts=[Count(option="yes", value=7), Count(option="no", value=2)],
    )
    assert motion.result is MotionResult.PASS
    assert [count.option for count in vote_event.counts] == [
        VoteOption.YES,
        VoteOption.NO,
    ]


def test_count_requires_option_and_value() -> None:
    with pytest.raises(ValidationError):
        Count(option="yes")
    with pytest.raises(ValidationError):
        Count(option="yes", value=-1)


def test_vote_names_its_vote_event() -> None:
    vote_event = VoteEvent(created_at=CREATED_AT, organization_id=COUNCIL)
    vote = Vote(vote_event_id=vote_event.id, voter_id=PERSON, option="not voting")
    assert vote.option is VoteOption.NOT_VOTING
    assert vote.weight == 1
    with pytest.raises(ValidationError):
        Vote(voter_id=PERSON, option="yes")


def test_speech_fields() -> None:
    speech = Speech(created_at=CREATED_AT, 
        creator_id=PERSON,
        event_id=uuid4(),
        text="I move to adopt.",
        type="speech",
        role="chair",
        position=3,
        audio="https://example.gov/audio.mp3",
    )
    assert speech.type is SpeechType.SPEECH


ANCHORS = {
    Event: {"created_at": CREATED_AT, "organizer": ORGANIZER},
    Motion: {"created_at": CREATED_AT, "organization_id": COUNCIL},
    VoteEvent: {"created_at": CREATED_AT, "organization_id": COUNCIL},
    Speech: {"created_at": CREATED_AT, "event_id": uuid4()},
}


@pytest.mark.parametrize("model", list(ANCHORS))
def test_proceedings_round_trip_and_keep_unknown_fields(model) -> None:
    record = model(**ANCHORS[model])
    assert model.model_validate(record.model_dump(mode="json")) == record
    assert model(**ANCHORS[model], not_a_field=1).model_dump()["not_a_field"] == 1


@pytest.mark.parametrize("model", [model for model in ANCHORS if model is not Event])
def test_proceedings_must_link_to_the_graph(model) -> None:
    """Without its link, a record could not be reached from a Jurisdiction."""
    with pytest.raises(ValidationError):
        model()


def test_motion_and_vote_event_can_link_through_a_session() -> None:
    from civic_schemas.organization import legislative_session_id

    session = legislative_session_id(COUNCIL, "2025-2026")
    assert Motion(created_at=CREATED_AT, legislative_session_id=session)
    assert VoteEvent(created_at=CREATED_AT, legislative_session_id=session)
    assert VoteEvent(created_at=CREATED_AT, motion_id=Motion(created_at=CREATED_AT, organization_id=COUNCIL).id)


def test_motion_and_vote_event_can_link_through_an_event() -> None:
    sitting = Event(created_at=CREATED_AT, name="Council meeting", organizer=ORGANIZER)
    motion = Motion(created_at=CREATED_AT, event_id=sitting.id)
    vote_event = VoteEvent(created_at=CREATED_AT, event_id=sitting.id)
    assert motion.event_id == vote_event.event_id == sitting.id


SESSION = UUID("6f1c7e7e-0000-4000-8000-000000000010")
SITTING = UUID("6f1c7e7e-0000-4000-8000-000000000011")
MOTION = UUID("6f1c7e7e-0000-4000-8000-000000000012")
VOTE_EVENT = UUID("6f1c7e7e-0000-4000-8000-000000000013")
SPEAKER = UUID("6f1c7e7e-0000-4000-8000-000000000014")


def test_a_motion_id_is_its_context_and_identifier() -> None:
    motion = Motion(organization_id=COUNCIL, identifier="Motion 2025-12")
    assert motion.id == generate_id(f"motion:{COUNCIL}/motion 2025-12")
    assert motion.id == Motion(organization_id=COUNCIL, identifier=" motion  2025-12").id


def test_a_motion_without_an_identifier_uses_its_date_and_text() -> None:
    motion = Motion(organization_id=COUNCIL, date="2025-03-04", text="Adopt the budget")
    assert motion.id == generate_id(
        f"motion:{COUNCIL}/2025-03-04T00:00:00Z/adopt the budget"
    )
    assert motion.id != Motion(
        organization_id=COUNCIL, date="2025-03-04", text="Amend the budget"
    ).id


def test_a_motion_takes_its_most_specific_context() -> None:
    by_event = Motion(
        event_id=SITTING,
        legislative_session_id=SESSION,
        organization_id=COUNCIL,
        identifier="M-1",
    )
    by_session = Motion(
        legislative_session_id=SESSION, organization_id=COUNCIL, identifier="M-1"
    )
    assert by_event.id == generate_id(f"motion:{SITTING}/m-1")
    assert by_session.id == generate_id(f"motion:{SESSION}/m-1")


def test_a_motion_without_an_identifier_or_date_gets_a_random_id() -> None:
    first = Motion(organization_id=COUNCIL, text="Adopt the budget")
    second = Motion(organization_id=COUNCIL, text="Adopt the budget")
    assert isinstance(first.id, UUID)
    assert first.id != second.id


def test_a_given_motion_id_is_kept() -> None:
    given = uuid4()
    assert Motion(id=given, organization_id=COUNCIL, identifier="M-1").id == given


def test_a_vote_event_id_is_its_context_and_identifier() -> None:
    vote_event = VoteEvent(motion_id=MOTION, event_id=SITTING, identifier="Roll call 3")
    assert vote_event.id == generate_id(f"vote_event:{MOTION}/roll call 3")
    by_event = VoteEvent(event_id=SITTING, organization_id=COUNCIL, identifier="Roll call 3")
    assert by_event.id == generate_id(f"vote_event:{SITTING}/roll call 3")


def test_a_vote_event_without_an_identifier_uses_its_start_time_in_utc() -> None:
    utc = VoteEvent(organization_id=COUNCIL, start_date="2025-03-04T22:00:00Z")
    pacific = VoteEvent(organization_id=COUNCIL, start_date="2025-03-04T14:00:00-08:00")
    assert utc.id == pacific.id == generate_id(f"vote_event:{COUNCIL}/2025-03-04T22:00:00Z")


def test_a_vote_event_without_an_identifier_or_start_gets_a_random_id() -> None:
    first = VoteEvent(organization_id=COUNCIL)
    assert isinstance(first.id, UUID)
    assert first.id != VoteEvent(organization_id=COUNCIL).id


def test_a_given_vote_event_id_is_kept() -> None:
    given = uuid4()
    assert VoteEvent(id=given, organization_id=COUNCIL, identifier="V-1").id == given


def test_a_vote_id_is_its_vote_event_and_voter() -> None:
    vote = Vote(vote_event_id=VOTE_EVENT, voter_id=PERSON, option="yes")
    assert vote.id == generate_id(f"vote:{VOTE_EVENT}/{PERSON}")


def test_a_vote_by_an_unknown_voter_gets_a_random_id() -> None:
    first = Vote(vote_event_id=VOTE_EVENT, option="yes")
    assert isinstance(first.id, UUID)
    assert first.id != Vote(vote_event_id=VOTE_EVENT, option="yes").id


def test_a_transcript_turn_id_is_its_event_and_position() -> None:
    speech = Speech(event_id=SITTING, position=3, creator_id=SPEAKER, text="I move.")
    assert speech.id == generate_id(f"speech:{SITTING}/3")


def test_a_standalone_speech_id_is_its_speaker_date_and_title() -> None:
    speech = Speech(creator_id=SPEAKER, date="2025-10-01", title="Campaign Kickoff")
    assert speech.id == generate_id(
        f"speech:/{SPEAKER}/2025-10-01T00:00:00Z/campaign kickoff"
    )
    at_event = Speech(
        event_id=SITTING, creator_id=SPEAKER, date="2025-10-01", title="Campaign Kickoff"
    )
    assert at_event.id == generate_id(
        f"speech:{SITTING}/{SPEAKER}/2025-10-01T00:00:00Z/campaign kickoff"
    )


def test_a_speech_by_an_unknown_speaker_keys_on_the_attribution() -> None:
    speech = Speech(attribution_text="Public Commenter", date="2025-10-01", title="Comment")
    assert speech.id == Speech(
        attribution_text=" public  commenter", date="2025-10-01", title="comment"
    ).id
    assert speech.id == generate_id(
        "speech:/public commenter/2025-10-01T00:00:00Z/comment"
    )


def test_a_speech_needs_an_event_speaker_or_attribution() -> None:
    with pytest.raises(ValidationError, match="event_id, creator_id, or attribution_text"):
        Speech(date="2025-10-01", title="Remarks")


def test_a_speech_needs_no_event() -> None:
    speech = Speech(creator_id=SPEAKER, date="2025-10-01", title="Remarks")
    assert speech.event_id is None


def test_a_speech_without_a_position_date_or_title_gets_a_random_id() -> None:
    first = Speech(event_id=SITTING, creator_id=SPEAKER, text="Remarks")
    second = Speech(event_id=SITTING, creator_id=SPEAKER, text="Remarks")
    assert isinstance(first.id, UUID)
    assert first.id != second.id


def test_a_speech_position_needs_its_event() -> None:
    with pytest.raises(ValidationError, match="position needs an event_id"):
        Speech(creator_id=SPEAKER, position=1)


def test_a_given_speech_id_is_kept() -> None:
    given = uuid4()
    assert Speech(id=given, event_id=SITTING, position=1).id == given
