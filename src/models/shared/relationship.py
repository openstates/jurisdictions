from datetime import datetime
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.models.shared.ocdid import OCDIdStr, get_ocdid_type
from src.utils.deterministic_id import generate_id


class RelationshipType(str, Enum):
    """The target's role toward the record that holds the relationship."""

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


def relationship_id(holder_id: UUID, relationship_type: str, target: str) -> UUID:
    """UUID5 for a relationship, derived from its holder, type, and target."""

    return generate_id(f"{holder_id}/relationship:{relationship_type}:{target}")


class Relationship(BaseModel):
    """A link from a record to a Jurisdiction, Organization, or Person, naming the target's role.

    On a Jurisdiction or Organization: a government or body that governs,
    funds, or shapes it (``GOVERNMENT_ROLES``). On an Event: a host, sponsor,
    funder, speaker, attendee, invitee, or subject (``EVENT_ROLES``).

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

    model_config = ConfigDict(extra="forbid")

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from the holder's id, relationship_type, and target. Derived by the holder when omitted.",
    )
    relationship_type: RelationshipType = Field(
        description="The target's role toward the holder. See RelationshipType."
    )
    target_jurisdiction_id: OCDIdStr | None = Field(
        default=None,
        description="OCD ID of the target when it is a whole government (a Jurisdiction).",
    )
    target_organization_id: UUID | None = Field(
        default=None,
        description="id of the target when it is one Organization.",
    )
    target_person_id: UUID | None = Field(
        default=None,
        description="id of the target when it is a Person, e.g. an event's speaker.",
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
    def target_is_a_jurisdiction(cls, value: str | None) -> str | None:
        if value is not None and get_ocdid_type(value) != "ocd-jurisdiction":
            raise ValueError(
                "target_jurisdiction_id must use the 'ocd-jurisdiction' prefix"
            )
        return value

    @model_validator(mode="after")
    def check_target_and_window(self) -> "Relationship":
        targets = [
            self.target_jurisdiction_id,
            self.target_organization_id,
            self.target_person_id,
        ]
        if sum(target is not None for target in targets) != 1:
            raise ValueError(
                "A relationship needs exactly one of target_jurisdiction_id, "
                "target_organization_id, and target_person_id"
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
        """The target's key: its OCD ID, organization id, or person id."""
        return self.target_jurisdiction_id or str(
            self.target_organization_id or self.target_person_id
        )


def link_relationships(
    relationships: list[Relationship],
    holder_id: UUID,
    *,
    own_keys: set[str],
    name: str,
    allowed: frozenset[RelationshipType],
) -> None:
    """Fill each relationship's id from its holder and check the list.

    ``own_keys`` are the holder's own keys (its id, and its OCD ID for a
    Jurisdiction); a relationship may not target them. ``allowed`` is the set
    of roles this kind of holder can record.
    """
    seen: set[tuple[RelationshipType, str]] = set()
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
