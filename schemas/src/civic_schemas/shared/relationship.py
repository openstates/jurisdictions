"""Typed links from a record to any other ``civic_schemas`` record.

A Relationship records a connection that a parent-child hierarchy does not
capture: a government or body that governs, funds, or shapes another, how two
Divisions' areas compare, or a sponsor, speaker, or attendee of an Event.
Each names its target by model and id, and names the target's role.
``RelationshipHolder`` gives a record its ``relationships`` list and the roles
it may hold.
"""

from datetime import datetime
from enum import Enum
from typing import Any, ClassVar
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from civic_schemas.ids import (
    generate_id,
    key_link,
    key_time,
    linked_id,
    parse_record_ocdid,
)
from civic_schemas.shared.base import CivicEnum, CivicModel
from civic_schemas.shared.ocdid import get_ocdid_type, validate_ocdid
from civic_schemas.shared.validity import ValidityWindow


class RelationshipType(CivicEnum):
    """The target's role toward the record that holds the relationship.

    The spatial types compare two Divisions' areas and are recorded only on
    Divisions. They use the OGC Simple Features predicate names (as in
    PostGIS, Shapely, and GeoPandas) and read holder, type, target, as
    ``member_of`` does: ``within`` on the holder means the holder lies within
    the target. ``equals`` is what the Census Bureau calls coextensive.
    Record the most specific one: ``equals`` rather than ``within``.
    """

    LEGISLATIVE_AUTHORITY = "legislative_authority"  # sets its powers and rules by law
    FUNDER = "funder"  # provides its operating money; for an event, pays for it
    BOUNDARY_AUTHORITY = (
        "boundary_authority"  # approves its boundaries, formation, and dissolution
    )
    APPOINTING_AUTHORITY = (
        "appointing_authority"  # appoints some or all of its members
    )
    MEMBER_OF = "member_of"  # a body the holder belongs to as a member, e.g. a council of governments or a joint powers authority
    HOST = "host"  # co-hosts an event run by its organizer
    SPONSOR = "sponsor"  # sponsors or endorses an event
    SPEAKER = "speaker"  # speaks or presents at an event
    ATTENDEE = "attendee"  # attended an event
    INVITED = "invited"  # was invited to an event, e.g. a department head called to testify
    SUBJECT = "subject"  # is what an event is about, e.g. a hearing on a commission
    EQUALS = "equals"  # covers exactly the same area as the target (coextensive)
    WITHIN = "within"  # lies entirely inside the target's area
    CONTAINS = "contains"  # the target lies entirely inside its area; the inverse of within
    OVERLAPS = "overlaps"  # shares part of its area with the target, and each extends beyond the other
    TOUCHES = "touches"  # shares a boundary with the target but no area


#: Roles a government or body (Jurisdiction, Organization) can hold.
GOVERNMENT_ROLES = frozenset(
    {
        RelationshipType.LEGISLATIVE_AUTHORITY,
        RelationshipType.FUNDER,
        RelationshipType.BOUNDARY_AUTHORITY,
        RelationshipType.APPOINTING_AUTHORITY,
        RelationshipType.MEMBER_OF,
    }
)

#: Roles an Event can hold. Who runs the event is ``Event.organizer``.
EVENT_ROLES = frozenset(
    {
        RelationshipType.HOST,
        RelationshipType.SPONSOR,
        RelationshipType.FUNDER,
        RelationshipType.SPEAKER,
        RelationshipType.ATTENDEE,
        RelationshipType.INVITED,
        RelationshipType.SUBJECT,
    }
)

#: Roles a Division can hold: how its area compares with another Division's.
SPATIAL_ROLES = frozenset(
    {
        RelationshipType.EQUALS,
        RelationshipType.WITHIN,
        RelationshipType.CONTAINS,
        RelationshipType.OVERLAPS,
        RelationshipType.TOUCHES,
    }
)


class TargetModel(CivicEnum):
    """The ``civic_schemas`` models a relationship can target: every model with an ``id``.

    Each value is the model's class name.
    """

    DIVISION = "Division"
    JURISDICTION = "Jurisdiction"
    ORGANIZATION = "Organization"
    POST = "Post"
    LEGISLATIVE_SESSION = "LegislativeSession"
    PERSON = "Person"
    MEMBERSHIP = "Membership"
    ELECTION = "Election"
    CANDIDATE_CONTEST = "CandidateContest"
    BALLOT_MEASURE_CONTEST = "BallotMeasureContest"
    RETENTION_CONTEST = "RetentionContest"
    PARTY_CONTEST = "PartyContest"
    CANDIDACY = "Candidacy"
    CONTEST_RESULT = "ContestResult"
    EVENT = "Event"
    MOTION = "Motion"
    VOTE_EVENT = "VoteEvent"
    VOTE = "Vote"
    SPEECH = "Speech"


#: The OCD ID type that names a target of each model.
TARGET_OCDID_TYPES: dict[TargetModel, str] = {
    TargetModel.DIVISION: "division",
    TargetModel.JURISDICTION: "jurisdiction",
    TargetModel.ORGANIZATION: "organization",
    TargetModel.POST: "post",
    TargetModel.LEGISLATIVE_SESSION: "legislative_session",
    TargetModel.PERSON: "person",
    TargetModel.MEMBERSHIP: "membership",
    TargetModel.ELECTION: "election",
    TargetModel.CANDIDATE_CONTEST: "contest",
    TargetModel.BALLOT_MEASURE_CONTEST: "contest",
    TargetModel.RETENTION_CONTEST: "contest",
    TargetModel.PARTY_CONTEST: "contest",
    TargetModel.CANDIDACY: "candidacy",
    TargetModel.CONTEST_RESULT: "contest_result",
    TargetModel.EVENT: "event",
    TargetModel.MOTION: "motion",
    TargetModel.VOTE_EVENT: "vote_event",
    TargetModel.VOTE: "vote",
    TargetModel.SPEECH: "speech",
}


def _target_ocdid_type(value: str) -> str | None:
    """The OCD ID type of a target named by OCD ID, or None when it is not a valid one."""
    parsed = parse_record_ocdid(value)
    if parsed is not None:
        return parsed[0]
    try:
        return get_ocdid_type(validate_ocdid(value)).removeprefix("ocd-")
    except ValueError:
        return None


def target_model_name(model: type) -> str:
    """The ``TargetModel`` value for a model class, or for an application's subclass of one."""
    names = {target.value for target in TargetModel}
    for cls in model.__mro__:
        if cls.__module__.startswith("civic_schemas.") and cls.__name__ in names:
            return cls.__name__
    raise ValueError(f"{model.__name__} is not a civic_schemas model a relationship can target")


def relationship_id(
    holder_id: UUID | str,
    relationship_type: str,
    target_id: UUID | str,
    valid_from: datetime | None = None,
) -> UUID:
    """UUID5 for a relationship, derived from its holder, type, target, and start.

    ``valid_from`` is part of the key only when it is set, so a relationship
    without one keeps the id it would have without the argument, and leaving
    and rejoining give two relationships with different ids.
    """
    key = (
        f"{key_link(holder_id)}/relationship:{_role_code(relationship_type)}"
        f":{key_link(target_id)}"
    )
    if valid_from is not None:
        key += f"@{key_time(valid_from)}"
    return generate_id(key)


def _role_code(relationship_type: Any) -> str:
    if isinstance(relationship_type, Enum):
        return str(relationship_type.value)
    return str(relationship_type)


class Relationship(ValidityWindow):
    """A link from a record to any other ``civic_schemas`` record, naming the target's role.

    The target is named by its model (``target_model``) and its OCD ID, or
    its ``id`` when it has none (``target_id``). Either form gives the same
    relationship id.

    On a Jurisdiction or Organization: a government or body that governs,
    funds, or shapes it (``GOVERNMENT_ROLES``). On an Event: a host, sponsor,
    funder, speaker, attendee, invitee, or subject (``EVENT_ROLES``). On a
    Division: how its area compares with another Division's
    (``SPATIAL_ROLES``). A spatial role always targets a Division; the only
    other role that may target a Division is ``subject``, e.g. a
    redistricting hearing about a ward.

    The same role and target may appear more than once with different
    ``valid_from`` dates, e.g. a city that left a council of governments and
    later rejoined it.

    Stored only on the record it describes: the target's own record does not
    list it back. The type names the target's role, e.g. a council that is the
    ``legislative_authority`` of a commission is recorded on the commission.
    A government or body that belongs to another as a member, e.g. a city in
    a council of governments, records ``member_of`` on itself; Memberships
    are for people only.
    Structural nesting, such as a committee inside its council, uses
    ``Organization.parent_id`` instead.
    """

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from the holder's id, relationship_type, target_id, and valid_from when it is set. Derived by the holder when omitted; an id that does not match is reported by the holder.",
    )
    relationship_type: RelationshipType = Field(
        description="The target's role toward the holder. See RelationshipType."
    )
    target_model: TargetModel = Field(
        description="The target's model, e.g. 'Jurisdiction'. Accepts the model class, or an application's subclass of it, and stores the package model's name. See TargetModel."
    )
    target_id: str | UUID = Field(
        union_mode="left_to_right",
        description="The target: its OCD ID, of the target_model's type, e.g. 'ocd-jurisdiction/...' or 'ocd-organization/<id>'; or its id when it has none.",
    )
    description: str | None = Field(
        default=None,
        description="What the relationship covers, in plain text, e.g. 'Allocates the commission's annual funds.'",
    )

    @field_validator("target_model", mode="before")
    @classmethod
    def name_the_target_model(cls, value: Any) -> Any:
        if isinstance(value, type) and not issubclass(value, Enum):
            return target_model_name(value)
        return value

    @field_validator("target_id", mode="before")
    @classmethod
    def read_the_target(cls, value: Any) -> Any:
        """Keep an OCD ID as text, in lowercase; read anything else as a UUID."""
        if isinstance(value, str):
            text = value.strip()
            if text.lower().startswith("ocd-"):
                return text.lower()
            return UUID(text)
        return value

    @model_validator(mode="after")
    def check_target(self) -> "Relationship":
        if isinstance(self.target_id, str):
            expected = TARGET_OCDID_TYPES[self.target_model]
            if _target_ocdid_type(self.target_id) != expected:
                raise ValueError(
                    f"target_id {self.target_id!r} is not the OCD ID of a "
                    f"{self.target_model.value} ('ocd-{expected}/...')"
                )
        spatial = self.relationship_type in SPATIAL_ROLES
        division = self.target_model == TargetModel.DIVISION
        if spatial and not division:
            raise ValueError(
                f"A {self.relationship_type.value!r} relationship compares two "
                "areas and needs a Division target"
            )
        if division and not (spatial or self.relationship_type is RelationshipType.SUBJECT):
            raise ValueError(
                "A Division target is only for 'subject' and the spatial "
                "relationships: "
                + ", ".join(sorted(role.value for role in SPATIAL_ROLES))
            )
        return self


def link_relationships(
    relationships: list[Relationship],
    holder_id: UUID,
    *,
    name: str,
    allowed: frozenset[Enum],
    holder: CivicModel | None = None,
) -> list[Relationship]:
    """Return copies of ``relationships`` with ids filled from the holder, after checking the list.

    A relationship may not target its holder, and ``allowed`` is the set of
    roles this kind of holder can record. A relationship whose id does not
    match is passed to ``holder.on_nested_id_mismatch``, or raises
    ``IdMismatchError`` when no holder is given. The given objects are not
    changed.
    """
    seen: set[tuple[Enum, UUID, Any]] = set()
    linked: list[Relationship] = []
    for index, given in enumerate(relationships):
        relationship = given.model_copy()
        if relationship.relationship_type not in allowed:
            raise ValueError(
                f"{name!r} cannot record a "
                f"{relationship.relationship_type.value!r} relationship"
            )
        target = linked_id(relationship.target_id)
        if target == holder_id:
            raise ValueError(f"{name!r} has a relationship with itself")
        start = key_time(relationship.valid_from)
        key = (relationship.relationship_type, target, start)
        if key in seen:
            raise ValueError(
                f"{name!r} has more than one {relationship.relationship_type.value!r} "
                f"relationship with {relationship.target_id}"
                + (f" starting {start}" if start else "")
            )
        seen.add(key)
        expected = relationship_id(
            holder_id,
            relationship.relationship_type,
            relationship.target_id,
            relationship.valid_from,
        )
        (holder or relationship)._settle_item_id(
            relationship, expected, f"relationships.{index}"
        )
        linked.append(relationship)
    return linked


class RelationshipHolder(CivicModel):
    """Mixin for a record that holds ``relationships``.

    A holder sets ``relationship_roles`` to the roles it may record and
    declares the field itself, where it belongs in the record's field order::

        class MyPerson(RelationshipHolder, Person):
            relationship_roles = frozenset({RelationshipType.MEMBER_OF})
            relationships: list[Relationship] = Field(default_factory=list)

    Each relationship's id is filled from the holder's id, and the list is
    checked: every role is one the holder may record, no relationship
    targets the holder, and no role, target, and ``valid_from`` repeat. The
    holder keeps copies, so a Relationship object passed in is not changed.
    This runs once the holder has an id; a holder that derives its id in its
    own validator calls ``link_own_relationships`` after deriving it.

    To record a role the package does not define, subclass ``Relationship``
    with a ``relationship_type`` that also accepts your own Enum, re-declare
    ``relationships`` with that subclass, and add your roles to
    ``relationship_roles``. To target a model of your own, do the same with
    ``target_model``.
    """

    relationship_roles: ClassVar[frozenset[Enum]] = frozenset()

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        if "relationships" not in cls.model_fields:
            raise TypeError(
                f"{cls.__name__} uses RelationshipHolder but declares no "
                "relationships field"
            )

    def link_own_relationships(self) -> None:
        """Fill relationship ids from this record's id and check the list."""
        linked = link_relationships(
            self.relationships,  # type: ignore[attr-defined]
            self.id,  # type: ignore[attr-defined]
            name=getattr(self, "name", None)
            or getattr(self, "display_name", None)
            or str(getattr(self, "id", None)),
            allowed=type(self).relationship_roles,
            holder=self,
        )
        self._set("relationships", linked)

    @model_validator(mode="after")
    def link_identified_relationships(self) -> "RelationshipHolder":
        if getattr(self, "id", None) is not None:
            self.link_own_relationships()
        return self
