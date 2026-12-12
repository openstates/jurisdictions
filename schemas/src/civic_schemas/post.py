"""A seat in an Organization and the term it carries.

A Post is either a district seat, tied to a Division, or an at-large seat.
Its Term is set by charter or statute. Shapes follow the Popolo post.
"""

from datetime import datetime
from enum import Enum
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from civic_schemas.ids import generate_id
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.contact import ContactDetail, Link
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.mapping import AppMapping
from civic_schemas.shared.ocdid import OCDIdStr, get_ocdid_type


class PostClassificationEnum(str, Enum):
    """Whether a seat represents a district or the whole jurisdiction."""

    DISTRICT = "district"
    AT_LARGE = "at_large"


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
    last_known_term_end_date: datetime | None = Field(
        default=None,
        description="End of the most recent known term, from which later term dates can be computed.",
    )


def post_id(organization_id: UUID, label: str) -> UUID:
    """UUID5 for a post, derived from its organization and label."""

    return generate_id(f"{organization_id}/post:{label}")


class Post(CivicModel, AppMapping):
    """A seat in an Organization, e.g. "District 1" on a city council.

    Populated by: this pipeline.

    Follows the Popolo/Open Civic Data Post: a post cannot exist outside an
    organization. ``division_id`` is the district the seat represents, usually
    a representation subdivision (council district, ward, sldu). A person's
    term in the seat is a membership, not part of the Post.

    Provenance is cited in the owning Organization's sourcing under
    ``posts.<post id>``.
    """

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from organization_id and label. Derived by the owning Jurisdiction when omitted.",
    )
    organization_id: UUID | None = Field(
        default=None,
        description="id of the Organization this seat belongs to. Set by the owning Jurisdiction when omitted.",
    )
    label: str = Field(
        description="Name of the seat, unique within its organization, e.g. 'District 1' or 'Position 8 (At-Large)'."
    )
    other_labels: list[str] = Field(
        default_factory=list,
        description="Other names for the seat, current or former, e.g. 'Ward 1' before a charter renamed it, or a short form like 'D1'. Used for matching data from other sources.",
    )
    role: str | None = Field(
        default=None,
        description="Title of the person holding the seat, e.g. 'Councilmember', 'Mayor'.",
    )
    classification: PostClassificationEnum = Field(
        description="'district' when the seat represents a district (division_id required); 'at_large' when it represents the whole jurisdiction (no division_id).",
    )
    division_id: OCDIdStr | None = Field(
        default=None,
        description="OCD ID of the Division this seat represents. None when the seat represents the whole jurisdiction (at-large).",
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
    selection: Literal["elected", "appointed"] | None = Field(
        default=None, description="How the seat's holders are chosen."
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
    valid_from: datetime | None = Field(
        default=None,
        description="Date the seat was, or will be, created. None for an open-ended start.",
    )
    valid_to: datetime | None = Field(
        default=None,
        description="Date the seat was, or will be, abolished. None while active.",
    )
    identifiers: Identifiers | None = Field(
        default=None,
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
        if self.classification is PostClassificationEnum.DISTRICT and self.division_id is None:
            raise ValueError("a district post requires a division_id")
        if self.classification is PostClassificationEnum.AT_LARGE and self.division_id is not None:
            raise ValueError("an at_large post cannot have a division_id")
        return self

    @field_validator("division_id")
    @classmethod
    def division_id_is_a_division(cls, value: str | None) -> str | None:
        if value is not None and get_ocdid_type(value) != "ocd-division":
            raise ValueError("division_id must use the 'ocd-division' prefix")
        return value
