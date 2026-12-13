"""A seat in an Organization and the term it carries.

A Post is a seat that represents either a district, tied to a Division, or
the whole jurisdiction (at-large), such as a mayor's seat. Its Term is set by charter or statute. Shapes follow the Popolo post.
"""

from uuid import UUID

from pydantic import Field, model_validator

from civic_schemas.ids import generate_id, key_link, key_text
from civic_schemas.shared.base import CivicEnum, CivicModel, NonEmptyStr
from civic_schemas.shared.contact import ContactDetail, Link
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.mapping import AppMapping
from civic_schemas.shared.ocdid import DivisionRef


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
    """UUID5 for a post, derived from its organization and label."""

    return generate_id(f"{key_link(organization_id)}/post:{key_text(label)}")


class Post(CivicModel, AppMapping):
    """A seat in an Organization, e.g. "District 1" on a city council.

    Follows the Popolo/Open Civic Data Post: a post cannot exist outside an
    organization. ``division_id`` is the district the seat represents, usually
    a representation subdivision (council district, ward, sldu). A person's
    term in the seat is a membership, not part of the Post.

    Provenance is cited in the owning Organization's sourcing under
    ``posts.<post id>``.
    """

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from organization_id and label. Derived by the owning Organization once its id is known; an id that does not match is reported.",
    )
    organization_id: UUID | None = Field(
        default=None,
        description="id of the Organization this seat belongs to. Set by the owning Organization when omitted.",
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
    valid_from: CivicDateTime | None = Field(
        default=None,
        description="Date the seat was, or will be, created. None for an open-ended start.",
    )
    valid_to: CivicDateTime | None = Field(
        default=None,
        description="Date the seat was, or will be, abolished. None while active.",
    )
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="Ids for this seat in other systems, e.g. a state's office code.",
    )

    @model_validator(mode="after")
    def check_validity_window(self) -> "Post":
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        return self

    @model_validator(mode="after")
    def check_division_matches_classification(self) -> "Post":
        if self.classification is PostClassificationEnum.AT_LARGE and self.division_id is not None:
            raise ValueError("an at_large post cannot have a division_id")
        return self
