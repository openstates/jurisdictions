"""A body within a government, or a political party, and its legislative sessions.

An Organization holds its seats (Posts) and the named periods in which it
meets and acts (LegislativeSessions). Shapes follow the Popolo organization
and the Open Civic Data legislative session.
"""

from enum import Enum
from typing import ClassVar
from uuid import UUID

from pydantic import (
    Field,
    model_validator,
)

from civic_schemas.ids import generate_id, key_link, key_text
from civic_schemas.post import Post, post_id
from civic_schemas.shared.base import CivicEnum, CivicModel, NonEmptyStr
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.image import Image
from civic_schemas.shared.mapping import AppMapping
from civic_schemas.shared.ocdid import JurisdictionRef
from civic_schemas.shared.record import Record
from civic_schemas.shared.relationship import (
    GOVERNMENT_ROLES,
    Relationship,
    RelationshipHolder,
)
from civic_schemas.shared.url import WebUrl


class OrganizationClassificationEnum(CivicEnum):
    """Popolo-compliant organization classification types.

    ``Organization.classification`` also accepts other values, such as
    ``council`` or ``caucus``, and stores them as given.

    Reference: https://www.popoloproject.com/specs/organization.html
    """

    # Government entities
    GOVERNMENT = "government"
    LEGISLATURE = "legislature"
    UPPER = "upper"  # upper chamber of a bicameral legislature, e.g. a state senate
    LOWER = "lower"  # lower chamber of a bicameral legislature, e.g. a state house
    EXECUTIVE = "executive"
    JUDICIARY = "judiciary"

    # Bodies and subdivisions
    LEGISLATIVE_BODY = "legislative_body"
    DEPARTMENT = "department"
    AGENCY = "agency"
    AUTHORITY = "authority"

    # Committees and boards
    COMMITTEE = "committee"
    BOARD = "board"
    COMMISSION = "commission"
    ADVISORY_BOARD = "advisory_board"

    # Political parties, referenced by Membership.on_behalf_of_id
    PARTY = "party"


class SessionClassificationEnum(CivicEnum):
    """Whether a legislative session is a regular or a special session.

    ``LegislativeSession.classification`` also accepts other values, such as
    ``extraordinary``.
    """

    PRIMARY = "primary"
    SPECIAL = "special"


def legislative_session_id(organization_id: UUID | str, identifier: str) -> UUID:
    """UUID5 for a legislative session, derived from its organization and identifier."""

    return generate_id(f"{key_link(organization_id)}/session:{key_text(identifier)}")


class LegislativeSession(CivicModel, AppMapping):
    """A named period in which a body meets and acts, e.g. the 2025-2026 session.

    A session belongs to the body that holds it. For a bicameral legislature
    it belongs to the parent legislature, not to either chamber. Motions and
    vote events point to it by ``legislative_session_id``; individual sittings
    are Events.
    """

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from organization_id and identifier. Derived when the organization is known.",
    )
    organization_id: UUID | None = Field(
        default=None,
        description="id of the Organization holding the session. Set by the owning Organization when omitted.",
    )
    identifier: NonEmptyStr = Field(
        description="Short name, unique within the organization, e.g. '2025-2026' or '2026s1'."
    )
    name: str | None = Field(
        default=None, description="Full name, e.g. '2025-2026 Regular Session'."
    )
    classification: SessionClassificationEnum | str | None = Field(
        default=None,
        union_mode="left_to_right",
        description="'primary' for a regular session, 'special' otherwise, or another value.",
    )
    start_date: CivicDateTime | None = Field(
        default=None, description="Start of the session."
    )
    end_date: CivicDateTime | None = Field(default=None, description="End of the session.")
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="Ids in other systems, e.g. authority 'openstates', id_type 'session'.",
    )

    @model_validator(mode="after")
    def check_dates(self) -> "LegislativeSession":
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("end_date cannot be before start_date")
        return self


def organization_id(
    jurisdiction_id: str | UUID, name: str, parent_id: UUID | None = None
) -> UUID:
    """UUID5 for an organization, derived from its jurisdiction, parent, and name.

    A top-level organization (no parent) is keyed by jurisdiction and name; a
    nested one also by its parent, so same-named committees of different
    bodies stay distinct. ``jurisdiction_id`` is the jurisdiction's OCD ID or
    its id; both give the same key.
    """
    jurisdiction = key_link(jurisdiction_id)
    if parent_id is None:
        return generate_id(f"{jurisdiction}/organization:{key_text(name)}")
    return generate_id(
        f"{jurisdiction}/organization:{key_link(parent_id)}/{key_text(name)}"
    )


class Organization(Record, RelationshipHolder):
    """A body within a government, or a party.

    Example organizations: City Council, Mayor's Office, Parks Department,
    Planning Commission, County Board of Supervisors, etc.

    Once its id is known (derived from ``jurisdiction_id`` and ``name``, or
    given), it fills in its own Posts' and sessions' ``organization_id`` and
    ``id``. It keeps copies, so Post objects passed in are not changed.

    Provenance for the Organization, its Posts, its sessions, and its
    relationships is cited in its own ``sourcing``: a Post under
    ``posts.<post id>``, a session under ``legislative_sessions.<session id>``,
    a relationship under ``relationships.<relationship id>``.
    """

    relationship_roles: ClassVar[frozenset[Enum]] = GOVERNMENT_ROLES

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from jurisdiction_id, parent_id, and name. Derived when omitted and jurisdiction_id is known; an id that does not match is reported.",
    )
    jurisdiction_id: JurisdictionRef | None = Field(
        default=None,
        description="The Jurisdiction this organization belongs to: its OCD ID, or its id when it has no OCD ID. Set by the owning Jurisdiction when omitted.",
    )
    parent_id: UUID | None = Field(
        default=None,
        description="id of the organization this one sits under, e.g. a committee's council. None for a top-level organization.",
    )
    name: NonEmptyStr = Field(
        description="Official name of the body, e.g. 'Seattle City Council'. Surrounding whitespace is removed."
    )
    classification: OrganizationClassificationEnum | str | None = Field(
        default=None,
        union_mode="left_to_right",
        description="An organization category. See OrganizationClassificationEnum; other values, such as 'council', are kept as given.",
    )
    other_names: list[str] = Field(
        default_factory=list,
        description="Commonly used names for the organization, if different from the official name. Provide as a list of strings to support search functionality and matching.",
    )
    description: str | None = Field(
        default=None,
        description="What the body is and how its seats are made up, e.g. the split between district and at-large seats or how a presiding officer is chosen.",
    )
    image: Image | None = Field(
        default=None,
        description="The organization's logo or seal, with its license.",
    )
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="Ids in other systems, e.g. an FEC committee id or a Census government-unit id.",
    )
    term_rules: str | None = Field(
        default=None,
        description="How terms work for this body, in plain text, e.g. 'Members serve staggered four-year terms; no more than two consecutive terms.'",
    )
    url: WebUrl | None = Field(
        None,
        description="URL pointing to organization's official website. Internal links within government websites to a specific page permitted.",
    )
    contact_details: list[ContactDetail] = Field(
        default_factory=list,
        description="Contact details for the body, e.g. the council clerk's phone or a board's email.",
    )
    posts: list[Post] = Field(
        default_factory=list,
        description="Seats in this organization, e.g. council districts and at-large positions. May list only some of them.",
    )
    total_seats: int | None = Field(
        default=None,
        ge=1,
        description="Number of members of this body, e.g. 9 for a nine-member council, 1 for a mayor. At least the sum of the listed posts' maximum_memberships, excluding concurrent posts.",
    )
    number_of_employees: int | None = Field(
        default=None,
        ge=0,
        description="Number of staff the organization employs, as of accurate_asof or the cited source; not its members or seats (see total_seats).",
    )
    legislative_sessions: list[LegislativeSession] = Field(
        default_factory=list,
        description="Sessions this body holds. For a bicameral legislature, listed on the parent legislature, not on its chambers.",
    )
    relationships: list[Relationship] = Field(
        default_factory=list,
        description="Bodies or governments that legislate for, fund, or appoint this body, e.g. a council that sets a commission's powers. Recorded here only, not on the target.",
    )
    valid_from: CivicDateTime | None = Field(
        default=None,
        description="Date the body was, or will be, established. None for an open-ended start.",
    )
    valid_to: CivicDateTime | None = Field(
        default=None,
        description="Date the body was, or will be, dissolved. None while active.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Organization":
        """Derive or check the id when the jurisdiction is known, then link the parts.

        An organization nested in a Jurisdiction gets its jurisdiction_id, and
        so its id, from the Jurisdiction.
        """
        if self.jurisdiction_id is not None:
            self._settle_id(
                organization_id(self.jurisdiction_id, self.name, self.parent_id)
            )
        self._check_unique_parts()
        if self.id is not None:
            self.link_sessions()
        return self

    def _check_unique_parts(self) -> None:
        labels: set[str] = set()
        for post in self.posts or []:
            label = key_text(post.label)
            if label in labels:
                raise ValueError(
                    f"Organization {self.name!r} has more than one post labelled "
                    f"{post.label!r}"
                )
            labels.add(label)
        identifiers: set[str] = set()
        for session in self.legislative_sessions:
            identifier = key_text(session.identifier)
            if identifier in identifiers:
                raise ValueError(
                    f"Organization {self.name!r} has more than one legislative "
                    f"session {session.identifier!r}"
                )
            identifiers.add(identifier)

    def link_sessions(self) -> None:
        """Fill the ids of this organization's posts, sessions, and relationships from its id.

        The organization keeps copies; the objects it was given are not changed.
        """
        self.link_own_relationships()
        if self.posts:
            posts = []
            for index, given in enumerate(self.posts):
                post = given.model_copy(deep=True)
                if post.organization_id is None:
                    post._set("organization_id", self.id)
                elif post.organization_id != self.id:
                    raise ValueError(
                        f"Post {post.label!r} belongs to organization "
                        f"{post.organization_id}, not {self.name!r}"
                    )
                self._settle_item_id(post, post_id(self.id, post.label), f"posts.{index}")
                posts.append(post)
            self._set("posts", posts)
        sessions = []
        for index, given in enumerate(self.legislative_sessions):
            session = given.model_copy(deep=True)
            if session.organization_id is None:
                session._set("organization_id", self.id)
            elif session.organization_id != self.id:
                raise ValueError(
                    f"Legislative session {session.identifier!r} belongs to "
                    f"organization {session.organization_id}, not {self.name!r}"
                )
            self._settle_item_id(
                session,
                legislative_session_id(self.id, session.identifier),
                f"legislative_sessions.{index}",
            )
            sessions.append(session)
        self._set("legislative_sessions", sessions)

    @model_validator(mode="after")
    def check_validity_window(self) -> "Organization":
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        return self

    @model_validator(mode="after")
    def check_seat_counts(self) -> "Organization":
        if self.posts and self.total_seats is not None:
            memberships = sum(
                post.maximum_memberships for post in self.posts if not post.concurrent
            )
            if memberships > self.total_seats:
                raise ValueError(
                    f"total_seats ({self.total_seats}) is less than the listed posts' "
                    f"maximum_memberships ({memberships})"
                )
        return self
