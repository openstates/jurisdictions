"""A seat in an Organization and the term it carries.

A Post is a seat that represents either a district, tied to a Division, or
the whole jurisdiction (at-large), such as a mayor's seat. Its Term is set by charter or statute. Shapes follow the Popolo post.
"""

from typing import ClassVar
from uuid import UUID

from pydantic import Field, model_validator

from civic_schemas.ids import generate_id, key_link, key_text, record_ocdid
from civic_schemas.shared.base import CivicEnum, CivicModel, NonEmptyStr
from civic_schemas.shared.contact import ContactDetail, Link
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.ocdid import DivisionRef, OrganizationRef, record_ocdid_field
from civic_schemas.shared.record import Record


class PostClassificationEnum(CivicEnum):
    """Whether a seat represents a district or the whole jurisdiction."""

    DISTRICT = "district"
    AT_LARGE = "at_large"


class SelectionEnum(CivicEnum):
    """How a seat's holders are chosen. ``Post.selection`` also accepts other
    values, such as ``ex_officio``."""

    ELECTED = "elected"
    APPOINTED = "appointed"


class Term(CivicModel):
    """The definition of a term for one seat, as set by charter or statute."""

    length_years: int | None = Field(
        default=None, ge=1, description="Length of one term, in years."
    )
    staggered: bool | None = Field(
        default=None,
        description="True when the body's seats are not all elected at the same election.",
    )
    max_consecutive_terms: int | None = Field(
        default=None,
        ge=1,
        description="Most consecutive terms one person may serve. None when unlimited or unknown.",
    )
    description: str | None = Field(
        default=None,
        description="The term defined for this post, e.g. 'Four-year term, elected in even-numbered years; limited to two consecutive terms.'",
    )
    last_known_term_end_date: CivicDateTime | None = Field(
        default=None,
        description="End of the most recent known term, from which later term dates can be computed.",
    )


def post_id(organization_id: UUID | str, label: str) -> UUID:
    """UUID5 for a post, derived from its organization and label.

    The organization may be given by id or by OCD ID; both give the same id.
    """

    return generate_id(f"{key_link(organization_id)}/post:{key_text(label)}")


def post_ocdid(post_id: UUID) -> str:
    """The OCD ID of the Post whose id is ``post_id``."""
    return record_ocdid("post", post_id)


class Post(Record):
    """A seat in an Organization, e.g. "District 1" on a city council.

    Follows the Popolo/Open Civic Data Post: a post belongs to one
    organization, named in ``organization_id``. A Post is a record of its
    own, stored apart from its Organization, with its own provenance in
    ``sourcing``. Once its id is derived, its ``ocdid`` is ``ocd-post/<id>``. ``division_id`` is the district the seat represents,
    usually a representation subdivision (council district, ward, sldu). A
    person's term in the seat is a membership, not part of the Post. Its
    validity window is when the seat was created and abolished.

    Labels are unique within an organization: two Posts of one organization
    with the same label get the same id.
    """

    ocdid_type: ClassVar[str | None] = "post"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from organization_id and label. Derived when omitted and organization_id is known; an id that does not match is reported.",
    )
    ocdid: str | None = record_ocdid_field("post")
    organization_id: OrganizationRef | None = Field(
        default=None,
        description="The Organization this seat belongs to: its OCD ID, e.g. 'ocd-organization/<id>', or its id when it has none.",
    )
    label: NonEmptyStr = Field(
        description="Name of the seat, unique within its organization regardless of case and spacing, e.g. 'District 1' or 'Position 8 (At-Large)'."
    )
    other_labels: list[str] = Field(
        default_factory=list,
        description="Other names for the seat, current or former, e.g. 'Ward 1' before a charter renamed it, or a short form like 'D1'. Used for matching data from other sources.",
    )
    role: str | None = Field(
        default=None,
        description="Title of the person holding the seat, e.g. 'Councilmember', 'Mayor'.",
    )
    classification: PostClassificationEnum | None = Field(
        default=None,
        description="'district' when the seat represents a district (division_id recommended); 'at_large' when it represents the whole jurisdiction, e.g. a mayor's seat (no division_id). None when not recorded.",
    )
    division_id: DivisionRef | None = Field(
        default=None,
        description="The Division this seat represents: its OCD ID, or its id when it has no OCD ID. Recommended for a district seat; None for an at-large seat.",
    )
    contact_details: list[ContactDetail] = Field(
        default_factory=list,
        description="Contact details for the seat's office, e.g. a district council office, independent of who holds it.",
    )
    links: list[Link] = Field(
        default_factory=list,
        description="URLs about the seat itself, independent of who holds it, e.g. its page on the government's website or the charter section that creates it.",
    )
    is_partisan: bool | None = Field(
        default=None,
        description="False when the seat is officially nonpartisan by charter or statute.",
    )
    selection: SelectionEnum | str | None = Field(
        default=None,
        union_mode="left_to_right",
        description="How the seat's holders are chosen: 'elected', 'appointed', or another value such as 'ex_officio'.",
    )
    maximum_memberships: int = Field(
        default=1,
        ge=1,
        description="How many people can hold this seat at once, e.g. 2 for a two-member district or 5 for five interchangeable at-large seats.",
    )
    term: Term | None = Field(
        default=None, description="The term defined for this seat."
    )
    concurrent: bool = Field(
        default=False,
        description="True when the seat is filled by a member of another post in the same organization, e.g. a mayor chosen by the council from its members. A concurrent post adds no members to the organization's total_seats.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Post":
        """Derive or check the id when the organization is known, then the OCD ID."""
        derived = None
        if self.organization_id is not None:
            derived = post_id(self.organization_id, self.label)
            self._settle_id(derived)
        self._settle_ocdid(derived)
        return self

    @model_validator(mode="after")
    def check_division_matches_classification(self) -> "Post":
        if self.classification is PostClassificationEnum.AT_LARGE and self.division_id is not None:
            raise ValueError("an at_large post cannot have a division_id")
        return self
