"""Meetings, motions, votes, and speeches.

Proceedings are dynamic data: what happens in a body's meetings, attached to
the stable records through Organization, Person, and Post ids.

Follows the Popolo Event, Motion, Vote event, Count, Vote, and Speech
specifications. As elsewhere in this package, references name the
referenced record by its OCD ID, or by its id when it has none, provenance
is one ``sourcing`` index, and each
relationship is stored once — on the record that points (a Vote names its
VoteEvent; a VoteEvent lists no Votes). Code lists that Popolo leaves open
accept other values as plain strings.

Reference: https://www.popoloproject.com/specs/
"""

from decimal import Decimal
from enum import Enum
from typing import ClassVar
from uuid import UUID, uuid4

from pydantic import (
    Field,
    model_validator,
)

from civic_schemas.ids import generate_id, key_link, key_text, key_time
from civic_schemas.shared.base import CivicEnum, CivicModel
from civic_schemas.shared.contact import Link
from civic_schemas.shared.dates import (
    CivicDateTime,
    FuzzyDateTime,
    fuzzy_key,
    fuzzy_precedes,
)
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.mapping import AppMapping
from civic_schemas.shared.ocdid import (
    EventRef,
    JurisdictionRef,
    LegislativeSessionRef,
    MotionRef,
    OrganizationRef,
    PersonRef,
    VoteEventRef,
    VoterRef,
    record_ocdid_field,
)
from civic_schemas.shared.record import Record
from civic_schemas.shared.relationship import (
    EVENT_ROLES,
    Relationship,
    RelationshipHolder,
)
from civic_schemas.shared.url import WebUrl
from civic_schemas.shared.validity import ValidityWindow


class _ProceedingRecord(Record):
    """Fields shared by proceedings records.

    Each record type derives its ``id`` as a UUID5 from a key of its own
    fields when those fields are present, and takes a random UUID when they
    are not. The id is derived when omitted and then kept, so filling in the
    key fields later does not change it. A derived id gives the record its
    ``ocdid``; a random one gives none.
    """

    id: UUID | None = Field(default=None, description="Opaque UUID.")
    ocdid: str | None = Field(default=None, description="Open Civic Data id.")

    def _keep_or_derive_id(self, key: str | None) -> None:
        """Keep a given id; otherwise derive it from ``key``, or pick a random one. Then settle the OCD ID."""
        derived = generate_id(key) if key is not None else None
        if self.id is None:
            self._set("id", derived if derived is not None else uuid4())
        self._settle_ocdid(derived)


def _first_link(*values: UUID | None) -> str:
    """The first present link, as it appears in an id key."""
    return key_link(next((value for value in values if value is not None), None))


def _open_code_list(description: str):
    """A field taking a code-list value, or any other string."""
    return Field(default=None, union_mode="left_to_right", description=description)


class EventStatus(CivicEnum):
    CONFIRMED = "confirmed"
    TENTATIVE = "tentative"
    CANCELLED = "cancelled"
    POSTPONED = "postponed"
    RESCHEDULED = "rescheduled"


class Venue(CivicModel):
    """Where an event takes place (schema.org Place / EventVenue).

    The address parts and coordinates are what a map or geocoder needs to
    find the place; ``room`` narrows it down inside the building.
    """

    name: str = Field(description="Name of the place, e.g. 'Seattle City Hall'.")
    room: str | None = Field(
        default=None,
        description="Room or area within the place, e.g. 'Council Chambers, 2nd floor'.",
    )
    street_address: str | None = Field(
        default=None, description="Street address, e.g. '600 4th Ave'."
    )
    locality: str | None = Field(
        default=None, description="City or town, e.g. 'Seattle'."
    )
    region: str | None = Field(
        default=None, description="State, as a two-letter code, e.g. 'WA'."
    )
    postal_code: str | None = Field(default=None, description="e.g. '98104'.")
    country: str | None = Field(
        default=None,
        description="Two-letter ISO-3166 alpha-2 country code, e.g. 'us'.",
    )
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    url: WebUrl | None = Field(
        default=None,
        description="Page about the place, e.g. directions, parking, and accessibility information.",
    )

    @model_validator(mode="after")
    def check_coordinates(self) -> "Venue":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be given together")
        return self


class VirtualLocation(CivicModel):
    """An online place to join or watch an event (schema.org VirtualLocation)."""

    url: WebUrl = Field(
        description="Link to join or watch, e.g. a Zoom meeting or a livestream."
    )
    name: str | None = Field(
        default=None,
        description="What the link is, e.g. 'Zoom', 'YouTube livestream', 'Seattle Channel'.",
    )
    note: str | None = Field(
        default=None,
        description="How to take part, e.g. a meeting ID, a dial-in number, or 'watch only; public comment by phone'.",
    )


class AttendanceMode(CivicEnum):
    """How people can take part in an event (schema.org EventAttendanceModeEnumeration)."""

    IN_PERSON = "in_person"  # OfflineEventAttendanceMode
    ONLINE = "online"  # OnlineEventAttendanceMode
    MIXED = "mixed"  # MixedEventAttendanceMode: in person and online


class OfferAvailability(CivicEnum):
    """Whether tickets or registrations can be had (schema.org ItemAvailability)."""

    AVAILABLE = "available"
    LIMITED = "limited"
    SOLD_OUT = "sold_out"
    PRE_ORDER = "pre_order"  # not on sale yet


class Offer(ValidityWindow):
    """A ticket or registration for an event (schema.org Offer).

    A free event that needs registration is an Offer with ``price`` 0. Its
    validity window is when sales or registration open and close.
    """

    name: str | None = Field(
        default=None, description="e.g. 'General admission', 'Student'."
    )
    price: Decimal | None = Field(
        default=None, ge=0, description="Price per ticket; 0 for free registration."
    )
    price_currency: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{3}$",
        description="ISO 4217 currency code, e.g. 'USD'.",
    )
    url: WebUrl | None = Field(
        default=None, description="Where to buy the ticket or register."
    )
    availability: OfferAvailability | str | None = _open_code_list(
        "e.g. available, limited, sold_out, pre_order."
    )

    @model_validator(mode="after")
    def check_offer(self) -> "Offer":
        if self.price is not None and self.price > 0 and self.price_currency is None:
            raise ValueError("a priced offer needs a price_currency")
        return self


class Organizer(CivicModel):
    """Who runs an event: exactly one Person, Organization, or Jurisdiction."""

    person_id: PersonRef | None = Field(
        default=None,
        description="The Person running the event: their OCD ID, or their id when they have none.",
    )
    organization_id: OrganizationRef | None = Field(
        default=None,
        description="The Organization running the event: its OCD ID, or its id when it has none.",
    )
    jurisdiction_id: JurisdictionRef | None = Field(
        default=None,
        description="The Jurisdiction running the event: its OCD ID, or its id when it has no OCD ID.",
    )

    @model_validator(mode="after")
    def check_exactly_one(self) -> "Organizer":
        given = [self.person_id, self.organization_id, self.jurisdiction_id]
        if sum(value is not None for value in given) != 1:
            raise ValueError(
                "An organizer needs exactly one of person_id, organization_id, "
                "and jurisdiction_id"
            )
        return self

    @property
    def key(self) -> str:
        """The organizer's id as it appears in an id key; an OCD ID gives the id it hashes to."""
        return key_link(self.jurisdiction_id or self.organization_id or self.person_id)


class Event(_ProceedingRecord, RelationshipHolder):
    """Any civic event people may attend (Popolo Event), e.g. a meeting or town hall.

    Hearings, campaign rallies, and community events are Events too.
    ``organizer`` names who runs the event and links it to the graph. Every
    other role (host, sponsor, funder, speaker, attendee, invitee, subject) is
    a Relationship, recorded here only and cited in sourcing under
    ``relationships.<relationship id>``.
    """

    relationship_roles: ClassVar[frozenset[Enum]] = EVENT_ROLES
    ocdid_type: ClassVar[str | None] = "event"

    id: UUID | None = Field(  # type: ignore[assignment]
        default=None,
        description="UUID5 derived from the organizer, start_date (in UTC when it has a time), and name; random when the event has neither a start date nor a name. Derived when omitted, then kept: it is not checked against those fields later.",
    )
    ocdid: str | None = record_ocdid_field("event")
    name: str | None = None
    description: str | None = None
    classification: str | None = Field(
        default=None,
        description="e.g. 'committee-meeting', 'hearing', 'legislative session'.",
    )
    start_date: FuzzyDateTime | None = Field(
        default=None,
        description="When the event starts: a date ('2025-03-04') or a date and time with its UTC offset ('2025-03-04T14:00:00-08:00'). Written in that canonical form.",
    )
    end_date: FuzzyDateTime | None = Field(
        default=None,
        description="When the event ends, in the same forms as start_date; not before it.",
    )
    location: Venue | None = Field(
        default=None, description="Where the event takes place in person."
    )
    virtual_locations: list[VirtualLocation] = Field(
        default_factory=list,
        description="Online places to join or watch, e.g. a Zoom meeting and a livestream. Empty for an in-person-only event.",
    )
    attendance_mode: AttendanceMode | None = Field(
        default=None,
        description="Whether people take part in person, online, or both.",
    )
    maximum_attendee_capacity: int | None = Field(
        default=None,
        ge=1,
        description="Most people who can attend, e.g. the room's capacity.",
    )
    url: WebUrl | None = Field(
        default=None,
        description="Official page for the event, e.g. where people can RSVP or add it to a calendar.",
    )
    offers: list[Offer] = Field(
        default_factory=list,
        description="Tickets or registrations, e.g. general admission and student prices. Empty when the event is free and open.",
    )
    recordings: list[Link] = Field(
        default_factory=list,
        description="Where the event was recorded, e.g. the meeting video or audio archive.",
    )
    status: EventStatus | str | None = _open_code_list(
        "e.g. confirmed, tentative, cancelled, postponed, rescheduled."
    )
    organizer: Organizer | None = Field(
        default=None,
        description="Who runs the event: a Person, Organization, or Jurisdiction. Its link to the graph. None when not recorded.",
    )
    parent_id: EventRef | None = Field(
        default=None,
        description="The Event this one is part of: its OCD ID, or its id when it has none.",
    )
    relationships: list[Relationship] = Field(
        default_factory=list,
        description="Everyone else with a role in the event: hosts, sponsors, funders, speakers, attendees, invitees, and subjects. Recorded here only, not on the target.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Event":
        if (
            self.start_date is not None
            and self.end_date is not None
            and fuzzy_precedes(self.end_date, self.start_date)
        ):
            raise ValueError("end_date cannot be before start_date")
        if self.start_date is None and self.name is None:
            key = None
        else:
            organizer = self.organizer.key if self.organizer else ""
            key = f"event:{organizer}/{fuzzy_key(self.start_date)}/{key_text(self.name)}"
        self._keep_or_derive_id(key)
        return self

    @model_validator(mode="after")
    def check_relationships(self) -> "Event":
        """Fill relationship ids from this event's id and check the list."""
        self.link_own_relationships()
        return self


class MotionResult(CivicEnum):
    PASS = "pass"
    FAIL = "fail"


class Motion(_ProceedingRecord):
    """A formal proposal put to a body for a decision (Popolo Motion).
    """

    ocdid_type: ClassVar[str | None] = "motion"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from the motion's most specific link (event_id, else legislative_session_id, else organization_id) and its identifier, or its date and text when it has no identifier; random when it has neither an identifier nor a date. Derived when omitted, then kept.",
    )
    ocdid: str | None = record_ocdid_field("motion")
    organization_id: OrganizationRef | None = Field(
        default=None,
        description="The Organization the motion is put to: its OCD ID, or its id when it has none.",
    )
    legislative_session_id: LegislativeSessionRef | None = Field(
        default=None,
        description="The LegislativeSession it was made in: its OCD ID, or its id when it has none.",
    )
    event_id: EventRef | None = Field(
        default=None,
        description="The Event (sitting) at which it was made: its OCD ID, or its id when it has none.",
    )
    creator_id: PersonRef | None = Field(
        default=None,
        description="The Person who made the motion: their OCD ID, or their id when they have none.",
    )
    text: str | None = None
    identifier: str | None = Field(default=None, description="e.g. a motion number.")
    classification: str | None = None
    date: CivicDateTime | None = None
    requirement: str | None = Field(
        default=None, description="Vote needed to pass, e.g. 'majority'."
    )
    result: MotionResult | str | None = _open_code_list("e.g. pass, fail.")

    @model_validator(mode="after")
    def check_link(self) -> "Motion":
        if (
            self.organization_id is None
            and self.legislative_session_id is None
            and self.event_id is None
        ):
            raise ValueError(
                "A motion needs an organization_id, legislative_session_id, or event_id"
            )
        return self

    @model_validator(mode="after")
    def derive_id(self) -> "Motion":
        context = _first_link(
            self.event_id, self.legislative_session_id, self.organization_id
        )
        if self.identifier is not None:
            key = f"motion:{context}/{key_text(self.identifier)}"
        elif self.date is not None:
            key = f"motion:{context}/{key_time(self.date)}/{key_text(self.text)}"
        else:
            key = None
        self._keep_or_derive_id(key)
        return self


class VoteOption(CivicEnum):
    YES = "yes"
    NO = "no"
    ABSTAIN = "abstain"
    ABSENT = "absent"
    NOT_VOTING = "not voting"
    PAIRED = "paired"


class Count(CivicModel):
    """The number of votes for one option in a vote event (Popolo Count)."""

    option: VoteOption | str = Field(
        union_mode="left_to_right",
        description="e.g. yes, no, abstain, absent, not voting, paired.",
    )
    value: int = Field(ge=0)
    group_id: OrganizationRef | None = Field(
        default=None,
        description="The Organization (e.g. party) counted, if any: its OCD ID, or its id when it has none.",
    )


class VoteEvent(_ProceedingRecord):
    """A single vote on a motion, with its tallies (Popolo Vote event).
    """

    ocdid_type: ClassVar[str | None] = "vote_event"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from the vote event's most specific link (motion_id, else event_id, else legislative_session_id, else organization_id) and its identifier, or its start_date (in UTC, to the second) when it has no identifier; random when it has neither. Derived when omitted, then kept.",
    )
    ocdid: str | None = record_ocdid_field("vote_event")
    organization_id: OrganizationRef | None = Field(
        default=None,
        description="The Organization voting: its OCD ID, or its id when it has none.",
    )
    legislative_session_id: LegislativeSessionRef | None = Field(
        default=None,
        description="The LegislativeSession the vote was held in: its OCD ID, or its id when it has none.",
    )
    event_id: EventRef | None = Field(
        default=None,
        description="The Event (sitting) at which the vote was held: its OCD ID, or its id when it has none.",
    )
    motion_id: MotionRef | None = Field(
        default=None,
        description="The Motion: its OCD ID, or its id when it has none.",
    )
    identifier: str | None = None
    classification: str | None = None
    start_date: CivicDateTime | None = None
    end_date: CivicDateTime | None = None
    result: MotionResult | str | None = _open_code_list("e.g. pass, fail.")
    counts: list[Count] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_link(self) -> "VoteEvent":
        if (
            self.organization_id is None
            and self.motion_id is None
            and self.legislative_session_id is None
            and self.event_id is None
        ):
            raise ValueError(
                "A vote event needs an organization_id, motion_id, "
                "legislative_session_id, or event_id"
            )
        return self

    @model_validator(mode="after")
    def derive_id(self) -> "VoteEvent":
        context = _first_link(
            self.motion_id,
            self.event_id,
            self.legislative_session_id,
            self.organization_id,
        )
        if self.identifier is not None:
            key = f"vote_event:{context}/{key_text(self.identifier)}"
        elif self.start_date is not None:
            key = f"vote_event:{context}/{key_time(self.start_date)}"
        else:
            key = None
        self._keep_or_derive_id(key)
        return self


class Vote(CivicModel, AppMapping):
    """One voter's vote in a vote event (Popolo Vote).
    """

    ocdid_type: ClassVar[str | None] = "vote"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from vote_event_id and voter_id; random when the voter is unknown. Derived when omitted, checked when given and the voter is known.",
    )
    ocdid: str | None = record_ocdid_field("vote")
    vote_event_id: VoteEventRef = Field(
        description="The VoteEvent: its OCD ID, or its id when it has none."
    )
    voter_id: VoterRef | None = Field(
        default=None,
        description="The Person (or Organization) voting: its OCD ID, or its id when it has none.",
    )
    option: VoteOption | str | None = _open_code_list(
        "e.g. yes, no, abstain, absent, not voting, paired."
    )
    group_id: OrganizationRef | None = Field(
        default=None,
        description="The voter's group, e.g. party Organization: its OCD ID, or its id when it has none.",
    )
    role: str | None = None
    weight: float = Field(default=1, description="Weight of the vote.")
    pair_id: PersonRef | None = Field(
        default=None,
        description="The Person this voter is paired with: their OCD ID, or their id when they have none.",
    )
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="Ids for this vote in other systems.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Vote":
        derived = None
        if self.voter_id is not None:
            derived = generate_id(
                f"vote:{key_link(self.vote_event_id)}/{key_link(self.voter_id)}"
            )
            self._settle_id(derived)
        elif self.id is None:
            self._set("id", uuid4())
        self._settle_ocdid(derived)
        return self


class SpeechType(CivicEnum):
    SPEECH = "speech"
    QUESTION = "question"
    ANSWER = "answer"
    SCENE = "scene"
    NARRATIVE = "narrative"
    SUMMARY = "summary"
    OTHER = "other"


class Speech(_ProceedingRecord):
    """A speech, question, or answer (Popolo Speech).

    A speech is a turn in an event's transcript, with a ``position``, or a
    standalone address, with a ``date`` and ``title``. It links to the graph
    through its event, its speaker, or, for a speaker who is not a known
    Person, its ``attribution_text``.
    """

    ocdid_type: ClassVar[str | None] = "speech"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from event_id and position for a transcript turn; otherwise from event_id, the speaker (creator_id, or attribution_text), date (in UTC, to the second), and title when it has a date and a title; random when it has neither. Derived when omitted, then kept.",
    )
    ocdid: str | None = record_ocdid_field("speech")
    creator_id: PersonRef | None = Field(
        default=None,
        description="The Person speaking: their OCD ID, or their id when they have none.",
    )
    role: str | None = Field(default=None, description="e.g. chair, speaker.")
    attribution_text: str | None = Field(
        default=None, description="Speaker as written, when not a known Person."
    )
    audience_id: PersonRef | None = Field(
        default=None,
        description="The Person addressed: their OCD ID, or their id when they have none.",
    )
    text: str | None = None
    audio: WebUrl | None = None
    video: WebUrl | None = None
    date: CivicDateTime | None = None
    title: str | None = None
    type: SpeechType | str | None = _open_code_list(
        "e.g. speech, question, answer, scene, narrative, summary, other."
    )
    position: int | None = Field(
        default=None, description="Order of the speech within its event."
    )
    event_id: EventRef | None = Field(
        default=None,
        description="The Event the speech was given at: its OCD ID, or its id when it has none.",
    )

    @model_validator(mode="after")
    def check_link(self) -> "Speech":
        if (
            self.event_id is None
            and self.creator_id is None
            and self.attribution_text is None
        ):
            raise ValueError(
                "A speech needs an event_id, creator_id, or attribution_text"
            )
        if self.position is not None and self.event_id is None:
            raise ValueError("A speech position needs an event_id: it orders the event's speeches")
        return self

    @model_validator(mode="after")
    def derive_id(self) -> "Speech":
        event = key_link(self.event_id)
        if self.position is not None:
            key = f"speech:{event}/{self.position}"
        elif self.date is not None and self.title is not None:
            speaker = (
                key_link(self.creator_id)
                if self.creator_id is not None
                else key_text(self.attribution_text)
            )
            key = (
                f"speech:{event}/{speaker}/{key_time(self.date)}/{key_text(self.title)}"
            )
        else:
            key = None
        self._keep_or_derive_id(key)
        return self
