"""Typed links from a record to a Division, Jurisdiction, Organization, or Person.

A Relationship records a connection that a parent-child hierarchy does not
capture: a government or body that governs, funds, or shapes another, how two
Divisions' areas compare, or a sponsor, speaker, or attendee of an Event.
Each names the target's role. ``RelationshipHolder`` gives a record its
``relationships`` list and the roles it may hold.
"""

from datetime import datetime
from enum import Enum
from typing import Any, ClassVar
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from civic_schemas.ids import generate_id
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.ocdid import OCDIdStr, get_ocdid_type


class RelationshipType(str, Enum):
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


def relationship_id(holder_id: UUID, relationship_type: str, target: str) -> UUID:
    """UUID5 for a relationship, derived from its holder, type, and target."""

    return generate_id(f"{holder_id}/relationship:{relationship_type}:{target}")


class Relationship(CivicModel):
    """A link from a record to a Division, Jurisdiction, Organization, or Person, naming the target's role.

    On a Jurisdiction or Organization: a government or body that governs,
    funds, or shapes it (``GOVERNMENT_ROLES``). On an Event: a host, sponsor,
    funder, speaker, attendee, invitee, or subject (``EVENT_ROLES``). On a
    Division: how its area compares with another Division's
    (``SPATIAL_ROLES``); a spatial role always targets a Division, and only a
    spatial role does.

    Populated by: this pipeline.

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
        description="UUID5 derived from the holder's id, relationship_type, and target. Derived by the holder when omitted.",
    )
    relationship_type: RelationshipType = Field(
        description="The target's role toward the holder. See RelationshipType."
    )
    target_jurisdiction_id: OCDIdStr | UUID | None = Field(
        default=None,
        description="The target when it is a whole government (a Jurisdiction): its OCD ID, or its id when it has no OCD ID.",
    )
    target_organization_id: UUID | None = Field(
        default=None,
        description="id of the target when it is one Organization.",
    )
    target_person_id: UUID | None = Field(
        default=None,
        description="id of the target when it is a Person, e.g. an event's speaker.",
    )
    target_division_id: OCDIdStr | UUID | None = Field(
        default=None,
        description="The target when it is a Division, for a spatial relationship: its OCD ID, or its id when it has no OCD ID.",
    )
    description: str | None = Field(
        default=None,
        description="What the relationship covers, in plain text, e.g. 'Allocates the commission's annual funds.'",
    )
    valid_from: datetime | None = Field(
        default=None,
        description="Date the relationship began. None for an open-ended start.",
    )
    valid_to: datetime | None = Field(
        default=None, description="Date the relationship ended. None while active."
    )

    @field_validator("target_jurisdiction_id")
    @classmethod
    def target_is_a_jurisdiction(cls, value: str | UUID | None) -> str | UUID | None:
        if isinstance(value, str) and get_ocdid_type(value) != "ocd-jurisdiction":
            raise ValueError(
                "target_jurisdiction_id must use the 'ocd-jurisdiction' prefix"
            )
        return value

    @field_validator("target_division_id")
    @classmethod
    def target_is_a_division(cls, value: str | UUID | None) -> str | UUID | None:
        if isinstance(value, str) and get_ocdid_type(value) != "ocd-division":
            raise ValueError("target_division_id must use the 'ocd-division' prefix")
        return value

    @model_validator(mode="after")
    def check_target_and_window(self) -> "Relationship":
        targets = [
            self.target_jurisdiction_id,
            self.target_organization_id,
            self.target_person_id,
            self.target_division_id,
        ]
        if sum(target is not None for target in targets) != 1:
            raise ValueError(
                "A relationship needs exactly one of target_jurisdiction_id, "
                "target_organization_id, target_person_id, and target_division_id"
            )
        spatial = self.relationship_type in SPATIAL_ROLES
        if spatial and self.target_division_id is None:
            raise ValueError(
                f"A {self.relationship_type.value!r} relationship compares two "
                "areas and needs target_division_id"
            )
        if self.target_division_id is not None and not spatial:
            raise ValueError(
                "target_division_id is only for spatial relationships: "
                + ", ".join(sorted(role.value for role in SPATIAL_ROLES))
            )
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        return self

    @property
    def target(self) -> str:
        """The target's key: its OCD ID or id, as a string."""
        return str(
            self.target_jurisdiction_id
            or self.target_division_id
            or self.target_organization_id
            or self.target_person_id
        )


def link_relationships(
    relationships: list[Relationship],
    holder_id: UUID,
    *,
    own_keys: set[str],
    name: str,
    allowed: frozenset[Enum],
) -> None:
    """Fill each relationship's id from its holder and check the list.

    ``own_keys`` are the holder's own keys (its id, and its OCD ID for a
    Division or Jurisdiction); a relationship may not target them.
    ``allowed`` is the set of roles this kind of holder can record.
    """
    seen: set[tuple[Enum, str]] = set()
    for relationship in relationships:
        if relationship.relationship_type not in allowed:
            raise ValueError(
                f"{name!r} cannot record a "
                f"{relationship.relationship_type.value!r} relationship"
            )
        if relationship.target in own_keys:
            raise ValueError(f"{name!r} has a relationship with itself")
        key = (relationship.relationship_type, relationship.target)
        if key in seen:
            raise ValueError(
                f"{name!r} has more than one {relationship.relationship_type.value!r} "
                f"relationship with {relationship.target}"
            )
        seen.add(key)
        if relationship.id is None:
            relationship.id = relationship_id(
                holder_id, relationship.relationship_type.value, relationship.target
            )


class RelationshipHolder(CivicModel):
    """Mixin for a record that holds ``relationships``.

    A holder sets ``relationship_roles`` to the roles it may record and
    declares the field itself, where it belongs in the record's field order::

        class MyPerson(RelationshipHolder, Person):
            relationship_roles = frozenset({RelationshipType.MEMBER_OF})
            relationships: list[Relationship] = Field(default_factory=list)

    Each relationship's id is filled from the holder's id, and the list is
    checked: every role is one the holder may record, no relationship
    targets the holder, and no role and target repeat. This runs once the
    holder has an id; a holder that derives its id in its own validator
    calls ``link_own_relationships`` after deriving it.

    To record a role the package does not define, subclass ``Relationship``
    with a ``relationship_type`` that also accepts your own Enum, re-declare
    ``relationships`` with that subclass, and add your roles to
    ``relationship_roles``.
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

    def relationship_keys(self) -> set[str]:
        """The holder's own keys, which a relationship may not target: its id and OCD ID."""
        keys = {str(getattr(self, "id", None))}
        ocdid = getattr(self, "ocdid", None)
        if ocdid is not None:
            keys.add(ocdid)
        return keys

    def link_own_relationships(self) -> None:
        """Fill relationship ids from this record's id and check the list."""
        link_relationships(
            self.relationships,  # type: ignore[attr-defined]
            self.id,  # type: ignore[attr-defined]
            own_keys=self.relationship_keys(),
            name=getattr(self, "name", None)
            or getattr(self, "display_name", None)
            or str(getattr(self, "id", None)),
            allowed=type(self).relationship_roles,
        )

    @model_validator(mode="after")
    def link_identified_relationships(self) -> "RelationshipHolder":
        if getattr(self, "id", None) is not None:
            self.link_own_relationships()
        return self
