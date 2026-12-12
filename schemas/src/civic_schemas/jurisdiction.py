"""The government that governs a Division.

A Jurisdiction has a classification, typed URLs, and the Organizations
(councils, boards, committees) that make up the government. Its OCD ID is
``ocd-jurisdiction/<division>/<classification>``. Shapes follow the Open
Civic Data jurisdiction.
"""

from datetime import datetime
from enum import Enum
from typing import ClassVar
from uuid import UUID

from pydantic import Field, HttpUrl, model_validator

from civic_schemas.ids import generate_id
from civic_schemas.organization import Organization, organization_id
from civic_schemas.post import post_id
from civic_schemas.shared.administrative_level import AdministrativeLevelName
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.ocdid import OCDIdParsed, OCDIdStr, get_ocdid_type
from civic_schemas.shared.record import Record
from civic_schemas.shared.relationship import (
    GOVERNMENT_ROLES,
    Relationship,
    RelationshipHolder,
)


# United states only
class ClassificationEnum(str, Enum):
    """Kinds of government a Jurisdiction can be.

    A Jurisdiction is a government: the entity that governs a Division.
    Branches, bodies, and offices within it (legislature and its chambers,
    executive, courts, prosecutors, commissions) are Organizations.
    """

    GOVERNMENT = "government"  # e.g. a city, county, or state government
    SCHOOL_SYSTEM = (
        "school_system"  # e.g. a school district or community college district
    )
    TRANSIT_AUTHORITY = (
        "transit_authority"  # e.g. Port Authority of New York and New Jersey
    )
    SPECIAL_PURPOSE_DISTRICT = "special_purpose_district"  # e.g. fire, water, or park districts with their own governing body
    ADVISORY_BOARD = "advisory_board"  # e.g. an elected advisory council for a county subdivision under county fiscal oversight
    BOUNDARY_AUTHORITY = "boundary_authority"  # e.g. a local agency formation commission, which approves local government boundary changes across a county


class URLEnum(str, Enum):
    """These are the allowed defined types for jurisdiction urls"""

    PEOPLE = "people"
    MEETINGS = "meetings"


class URLObject(CivicModel):
    """A URL object for defining known url types for a jurisdiction."""

    url_type: URLEnum = Field(..., description="The type of url being defined.")
    description: str | None = Field(
        default=None,
        description="Optional description of the URL.",
    )
    url: HttpUrl = Field(
        ...,
        description="The url associated with the url type. Validated as an http(s) URL.",
    )


class JurisdictionMetadata(Metadata):
    """Optional, typed facts about a Jurisdiction, plus any extra keys."""

    urls: list[URLObject] = Field(
        default_factory=list,
        description="List of URLs related to the jurisdiction.",
    )


class Jurisdiction(Record, RelationshipHolder):
    """A government that governs a Division.

    Populated by: this pipeline.

    The OCD ID is recommended but optional; without one, give the ``id``.
    Its organizations then name it, and derive their ids, by that ``id``.

    Reference: https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/data/datatypes.rst#id3
    """

    relationship_roles: ClassVar[frozenset[Enum]] = GOVERNMENT_ROLES

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from the ocdid alone. Stable across regenerations: no other field, including updated_at, affects it. Derived when omitted; required when there is no ocdid.",
    )
    ocdid: OCDIdStr | None = Field(
        default=None,
        description="Recommended. Jurisdictions IDs take the form ocd-jurisdiction/<jurisdiction_id>/<jurisdiction_type> where jurisdiction_id is the ID for the related division without the ocd-division/ prefix and jurisdiction_type is council, legislature, etc.",
    )
    administrative_level: AdministrativeLevelName | None = Field(
        default=None,
        description="Level of government this jurisdiction operates at, using the Google Civic Information API levels vocabulary (e.g. country, administrativeArea1, locality). A jurisdiction governing a subdivision (council district, ward) takes the level of the unit that governs it.",
    )
    name: str = Field(
        ...,
        description="Name of jurisdiction (e.g. North Carolina General Assembly). Should be sourced from official gov source data (i.e. Census) **(required)**",
    )
    display_name: str | None = Field(
        default=None,
        description="Display name of the jurisdiction, which may differ from the official name.",
    )
    other_names: list[str] = Field(
        default_factory=list,
        description="Other names in use for the jurisdiction, e.g. abbreviations and variant spellings in official sources.",
    )
    contact_details: list[ContactDetail] = Field(
        default_factory=list,
        description="Contact details for the government itself, e.g. city hall's address and main phone.",
    )
    url: HttpUrl | None = Field(
        default=None,
        description="URL pointing to jurisdiction's website, if known. Validated as an http(s) URL. None when no official website has been resolved — website resolution is a separate enrichment concern and its absence must not invalidate an otherwise valid Jurisdiction.",
    )
    classification: ClassificationEnum = Field(
        ...,
        description="A jurisdiction category. **(required)** See ClassificationEnum.",
    )
    identifiers: Identifiers | None = Field(
        default=None,
        description="External identifiers for the government entity, e.g. the Government Units Survey PID (authority 'census', id_type 'gus_pid').",
    )
    feature_flags: list[str] = Field(
        default_factory=list,
        description="A way to mark certain features as available on a per-jurisdiction basis. Each element in feature_flags is of type (string) **(required, minItems: 0)** ",
    )
    valid_from: datetime | None = Field(
        default=None,
        description="Date the government was, or will be, established. None for an open-ended start.",
    )
    valid_to: datetime | None = Field(
        default=None,
        description="Date the government was, or will be, dissolved or merged. None while active.",
    )
    accurate_asof: datetime = Field(
        description="The datetime ('2025-05-01:00:00:00' ISO 8601 standard format when the data for the record is known to be accurate by the researcher. This may or may not be the same date as 'updated_at'.",
    )
    organizations: list[Organization] = Field(
        default_factory=list,
        description="The organizing bodies that govern a jurisdiction. Examples: City Council Committee, Parks and Recreation, Library Board, etc.",
    )
    governing_charter: HttpUrl | None = Field(
        default=None,
        description="The legal written policy document that clearly defines the respective roles, responsibilities and authorities of the jurisdiction. Example: City Charter, State Constitution, etc.",
    )
    relationships: list[Relationship] = Field(
        default_factory=list,
        description="Bodies or governments that legislate for, fund, or set the boundaries of this government, e.g. the commission that approves a district's boundary changes. Recorded here only, not on the target.",
    )
    metadata: JurisdictionMetadata | None = Field(
        default=None,
        description="Any other useful information that a researcher feels should be included.",
    )

    @model_validator(mode="after")
    def check_validity_window(self) -> "Jurisdiction":
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        return self

    @model_validator(mode="after")
    def ensure_uuid5_id(self):
        if self.id is None:
            if self.ocdid is None:
                raise ValueError("A Jurisdiction needs an id or an ocdid")
            self.id = generate_id(self.ocdid)
        return self

    @model_validator(mode="after")
    def link_organizations(self) -> "Jurisdiction":
        """Fill each organization's jurisdiction_id and id, and check parent links.

        An organization names this Jurisdiction by its ocdid, or by its id
        when there is no ocdid; organization ids are keyed on the same value.
        """
        link = self.ocdid or self.id
        for organization in self.organizations or []:
            if organization.jurisdiction_id is None:
                organization.jurisdiction_id = link
            elif organization.jurisdiction_id != link:
                raise ValueError(
                    f"Organization {organization.name!r} belongs to "
                    f"{str(organization.jurisdiction_id)!r}, not {str(link)!r}"
                )
            if organization.id is None:
                organization.id = organization_id(
                    str(link), organization.name, organization.parent_id
                )
            labels: set[str] = set()
            for post in organization.posts or []:
                if post.label in labels:
                    raise ValueError(
                        f"Organization {organization.name!r} has more than one "
                        f"post labelled {post.label!r}"
                    )
                labels.add(post.label)
                if post.organization_id is None:
                    post.organization_id = organization.id
                elif post.organization_id != organization.id:
                    raise ValueError(
                        f"Post {post.label!r} belongs to organization "
                        f"{post.organization_id}, not {organization.name!r}"
                    )
                if post.id is None:
                    post.id = post_id(organization.id, post.label)
        seen: dict[UUID, str] = {}
        for organization in self.organizations or []:
            if organization.id in seen:
                raise ValueError(
                    f"Organizations {seen[organization.id]!r} and "
                    f"{organization.name!r} share an id: the same name under the "
                    "same parent in one jurisdiction"
                )
            seen[organization.id] = organization.name
            organization.link_sessions()
        ids = set(seen)
        for organization in self.organizations or []:
            if organization.parent_id is not None and organization.parent_id not in ids:
                raise ValueError(
                    f"Organization {organization.name!r} has a parent_id that is "
                    "not an organization of this jurisdiction"
                )
        return self

    @model_validator(mode="after")
    def validate_jurisdiction_id(self) -> "Jurisdiction":
        """Jurisdictions IDs take the form
        ocd-jurisdiction/<jurisdiction_id>/<jurisdiction_type> where
        jurisdiction_id is the ID for the related division without the
        ocd-division/ prefix and jurisdiction_type is council, legislature, as
        defined in the ClassificationEnum. This validator checks that the ocdid field is compliant with this structure and raises an error if not."""
        if self.ocdid is None:
            return self
        if get_ocdid_type(self.ocdid) != "ocd-jurisdiction":
            raise ValueError(
                "Jurisdiction ocdid must use the 'ocd-jurisdiction' prefix"
            )

        jurisdiction_type = OCDIdParsed.get_jurisdiction_classification(self.ocdid)
        if jurisdiction_type != self.classification.value:
            raise ValueError(
                "Jurisdiction ocdid suffix must match the classification value"
            )

        return self

    @model_validator(mode="after")
    def check_relationships(self) -> "Jurisdiction":
        """Fill relationship ids from this jurisdiction's id and check the list."""
        self.link_own_relationships()
        return self
