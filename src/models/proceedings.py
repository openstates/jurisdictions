"""Meetings, motions, votes, and speeches.

Proceedings are dynamic data: the pipeline does not create them. The models
exist so applications can attach what happens in a body's meetings to the
stable graph through Organization, Person, and Post ids.

Follows the Popolo Event, Motion, Vote event, Count, Vote, and Speech
specifications. As elsewhere in this repository, references use the
referenced record's id, provenance is one ``sourcing`` index, and each
relationship is stored once — on the record that points (a Vote names its
VoteEvent; a VoteEvent lists no Votes). Code lists that Popolo leaves open
accept other values as plain strings.

Reference: https://www.popoloproject.com/specs/
"""

from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)

from src.models.shared.contact import Link
from src.models.shared.dates import FuzzyDateTime
from src.models.shared.identifiers import Identifiers
from src.models.shared.ocdid import OCDIdStr, get_ocdid_type
from src.models.shared.record import Record
from src.models.shared.relationship import (
    EVENT_ROLES,
    Relationship,
    link_relationships,
)
from src.models.shared.source import missing_item_citations
from src.utils.deterministic_id import generate_id


class _ProceedingRecord(Record):
    """Fields shared by proceedings records."""

    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(default_factory=uuid4, description="Opaque UUID.")
    accurate_asof: datetime | None = Field(
        default=None, description="When the record was known to be accurate."
    )


def _open_code_list(description: str):
    """A field taking a code-list value, or any other string."""
    return Field(default=None, union_mode="left_to_right", description=description)


class EventStatus(str, Enum):
    CONFIRMED = "confirmed"
    TENTATIVE = "tentative"
    CANCELLED = "cancelled"
    POSTPONED = "postponed"
    RESCHEDULED = "rescheduled"


class Venue(BaseModel):
    """Where an event takes place (schema.org Place / EventVenue).

    The address parts and coordinates are what a map or geocoder needs to
    find the place; ``room`` narrows it down inside the building.
    """

    model_config = ConfigDict(extra="forbid")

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
    url: HttpUrl | None = Field(
        default=None,
        description="Page about the place, e.g. directions, parking, and accessibility information.",
    )

    @model_validator(mode="after")
    def check_coordinates(self) -> "Venue":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be given together")
        return self


class VirtualLocation(BaseModel):
    """An online place to join or watch an event (schema.org VirtualLocation)."""

    model_config = ConfigDict(extra="forbid")

    url: HttpUrl = Field(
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


class AttendanceMode(str, Enum):
    """How people can take part in an event (schema.org EventAttendanceModeEnumeration)."""

    IN_PERSON = "in_person"  # OfflineEventAttendanceMode
    ONLINE = "online"  # OnlineEventAttendanceMode
    MIXED = "mixed"  # MixedEventAttendanceMode: in person and online


class OfferAvailability(str, Enum):
    """Whether tickets or registrations can be had (schema.org ItemAvailability)."""

    AVAILABLE = "available"
    LIMITED = "limited"
    SOLD_OUT = "sold_out"
    PRE_ORDER = "pre_order"  # not on sale yet


class Offer(BaseModel):
    """A ticket or registration for an event (schema.org Offer).

    A free event that needs registration is an Offer with ``price`` 0.
    """

    model_config = ConfigDict(extra="forbid")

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
    url: HttpUrl | None = Field(
        default=None, description="Where to buy the ticket or register."
    )
    availability: OfferAvailability | str | None = _open_code_list(
        "e.g. available, limited, sold_out, pre_order."
    )
    valid_from: datetime | None = Field(
        default=None, description="When sales or registration open."
    )
    valid_to: datetime | None = Field(
        default=None, description="When sales or registration close."
    )

    @model_validator(mode="after")
    def check_offer(self) -> "Offer":
        if self.price is not None and self.price > 0 and self.price_currency is None:
            raise ValueError("a priced offer needs a price_currency")
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        return self


class Organizer(BaseModel):
    """Who runs an event: exactly one Person, Organization, or Jurisdiction."""

    model_config = ConfigDict(extra="forbid")

    person_id: UUID | None = None
    organization_id: UUID | None = None
    jurisdiction_id: OCDIdStr | None = None

    @field_validator("jurisdiction_id")
    @classmethod
    def jurisdiction_id_is_a_jurisdiction(cls, value: str | None) -> str | None:
        if value is not None and get_ocdid_type(value) != "ocd-jurisdiction":
            raise ValueError("jurisdiction_id must use the 'ocd-jurisdiction' prefix")
        return value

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
        """The organizer's key: its OCD ID, organization id, or person id."""
        return self.jurisdiction_id or str(self.organization_id or self.person_id)


class Event(_ProceedingRecord):
    """Any civic event people may attend (Popolo Event), e.g. a meeting or town hall.

    Populated by: applications. Dynamic data this pipeline never fills.

    Hearings, campaign rallies, and community events are Events too.
    ``organizer`` names who runs the event and links it to the graph. Every
    other role (host, sponsor, funder, speaker, attendee, invitee, subject) is
    a Relationship, recorded here only and cited in sourcing under
    ``relationships.<relationship id>``.
    """

    id: UUID | None = Field(  # type: ignore[assignment]
        default=None,
        description="UUID5 derived from the organizer, start_date, and name; random when the event has neither a start date nor a name. Derived when omitted.",
    )
    name: str | None = None
    description: str | None = None
    classification: str | None = Field(
        default=None,
        description="e.g. 'committee-meeting', 'hearing', 'legislative session'.",
    )
    start_date: FuzzyDateTime | None = None
    end_date: FuzzyDateTime | None = None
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
    url: HttpUrl | None = Field(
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
    organizer: Organizer = Field(
        description="Who runs the event: a Person, Organization, or Jurisdiction. Its link to the graph."
    )
    parent_id: UUID | None = Field(
        default=None, description="id of the Event this one is part of."
    )
    relationships: list[Relationship] = Field(
        default_factory=list,
        description="Everyone else with a role in the event: hosts, sponsors, funders, speakers, attendees, invitees, and subjects. Recorded here only, not on the target.",
    )
    identifiers: Identifiers | None = None

    @model_validator(mode="after")
    def derive_id(self) -> "Event":
        if self.id is None:
            if self.start_date is None and self.name is None:
                self.id = uuid4()
            else:
                self.id = generate_id(
                    f"event:{self.organizer.key}/{self.start_date or ''}/{self.name or ''}"
                )
        return self

    @model_validator(mode="after")
    def check_relationships(self) -> "Event":
        """Fill relationship ids from this event's id and check their citations."""
        link_relationships(
            self.relationships,
            self.id,
            own_keys={str(self.id)},
            name=self.name or str(self.id),
            allowed=EVENT_ROLES,
        )
        missing = missing_item_citations(
            self.sourcing,
            "relationships",
            {(str(relationship.id),) for relationship in self.relationships},
        )
        if missing:
            raise ValueError(
                f"Sourcing cites items this Event does not have: {', '.join(missing)}"
            )
        return self


class MotionResult(str, Enum):
    PASS = "pass"
    FAIL = "fail"


class Motion(_ProceedingRecord):
    """A formal proposal put to a body for a decision (Popolo Motion).

    Populated by: applications. Dynamic data this pipeline never fills.
    """

    organization_id: UUID | None = Field(
        default=None, description="id of the Organization the motion is put to."
    )
    legislative_session_id: UUID | None = Field(
        default=None, description="id of the LegislativeSession it was made in."
    )
    event_id: UUID | None = Field(
        default=None, description="id of the Event (sitting) at which it was made."
    )
    creator_id: UUID | None = Field(
        default=None, description="id of the Person who made the motion."
    )
    text: str | None = None
    identifier: str | None = Field(default=None, description="e.g. a motion number.")
    classification: str | None = None
    date: datetime | None = None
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


class VoteOption(str, Enum):
    YES = "yes"
    NO = "no"
    ABSTAIN = "abstain"
    ABSENT = "absent"
    NOT_VOTING = "not voting"
    PAIRED = "paired"


class Count(BaseModel):
    """The number of votes for one option in a vote event (Popolo Count)."""

    model_config = ConfigDict(extra="forbid")

    option: VoteOption | str = Field(
        union_mode="left_to_right",
        description="e.g. yes, no, abstain, absent, not voting, paired.",
    )
    value: int = Field(ge=0)
    group_id: UUID | None = Field(
        default=None, description="id of the Organization (e.g. party) counted, if any."
    )


class VoteEvent(_ProceedingRecord):
    """A single vote on a motion, with its tallies (Popolo Vote event).

    Populated by: applications. Dynamic data this pipeline never fills.
    """

    organization_id: UUID | None = Field(
        default=None, description="id of the Organization voting."
    )
    legislative_session_id: UUID | None = Field(
        default=None, description="id of the LegislativeSession the vote was held in."
    )
    event_id: UUID | None = Field(
        default=None,
        description="id of the Event (sitting) at which the vote was held.",
    )
    motion_id: UUID | None = Field(default=None, description="id of the Motion.")
    identifier: str | None = None
    classification: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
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


class Vote(BaseModel):
    """One voter's vote in a vote event (Popolo Vote).

    Populated by: applications. Dynamic data this pipeline never fills.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from vote_event_id and voter_id; random when the voter is unknown. Derived when omitted.",
    )
    vote_event_id: UUID = Field(description="id of the VoteEvent.")
    voter_id: UUID | None = Field(
        default=None, description="id of the Person (or Organization) voting."
    )
    option: VoteOption | str | None = _open_code_list(
        "e.g. yes, no, abstain, absent, not voting, paired."
    )
    group_id: UUID | None = Field(
        default=None, description="id of the voter's group, e.g. party Organization."
    )
    role: str | None = None
    weight: float = Field(default=1, description="Weight of the vote.")
    pair_id: UUID | None = Field(
        default=None, description="id of the Person this voter is paired with."
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Vote":
        if self.id is None:
            self.id = (
                generate_id(f"vote:{self.vote_event_id}/{self.voter_id}")
                if self.voter_id is not None
                else uuid4()
            )
        return self


class SpeechType(str, Enum):
    SPEECH = "speech"
    QUESTION = "question"
    ANSWER = "answer"
    SCENE = "scene"
    NARRATIVE = "narrative"
    SUMMARY = "summary"
    OTHER = "other"


class Speech(_ProceedingRecord):
    """A speech, question, or answer given at an event (Popolo Speech).

    Populated by: applications. Dynamic data this pipeline never fills.
    """

    creator_id: UUID | None = Field(
        default=None, description="id of the Person speaking."
    )
    role: str | None = Field(default=None, description="e.g. chair, speaker.")
    attribution_text: str | None = Field(
        default=None, description="Speaker as written, when not a known Person."
    )
    audience_id: UUID | None = Field(
        default=None, description="id of the Person addressed."
    )
    text: str | None = None
    audio: HttpUrl | None = None
    video: HttpUrl | None = None
    date: datetime | None = None
    title: str | None = None
    type: SpeechType | str | None = _open_code_list(
        "e.g. speech, question, answer, scene, narrative, summary, other."
    )
    position: int | None = Field(
        default=None, description="Order of the speech within its event."
    )
    event_id: UUID = Field(
        description="id of the Event the speech was given at; its link to the graph."
    )
