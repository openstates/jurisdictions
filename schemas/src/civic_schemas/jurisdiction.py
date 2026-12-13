"""The government that governs a Division.

A Jurisdiction has a classification, typed URLs, and the Organizations
(councils, boards, committees) that make up the government. Its OCD ID is
``ocd-jurisdiction/<division>/<classification>``. Shapes follow the Open
Civic Data jurisdiction.
"""

from enum import Enum
from typing import Any, ClassVar
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from civic_schemas.ids import generate_id, key_link
from civic_schemas.organization import Organization
from civic_schemas.shared.administrative_level import AdministrativeLevelName
from civic_schemas.shared.base import CivicEnum, CivicModel, NonEmptyStr
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.ocdid import OCDIdParsed, OCDIdStr, get_ocdid_type
from civic_schemas.shared.record import Record
from civic_schemas.shared.relationship import (
    GOVERNMENT_ROLES,
    Relationship,
    RelationshipHolder,
)
from civic_schemas.shared.url import WebUrl


# United states only
class ClassificationEnum(CivicEnum):
    """Kinds of government a Jurisdiction can be.

    A Jurisdiction is a government: the entity that governs a Division.
    Branches, bodies, and offices within it (legislature and its chambers,
    executive, courts, prosecutors, commissions) are Organizations. Only
    these values are accepted.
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


class URLEnum(CivicEnum):
    """Common kinds of jurisdiction URL. ``URLObject.url_type`` also accepts other values."""

    PEOPLE = "people"
    MEETINGS = "meetings"


class URLObject(CivicModel):
    """A URL object for defining known url types for a jurisdiction."""

    url_type: URLEnum | str = Field(
        ...,
        union_mode="left_to_right",
        description="The type of url being defined: 'people', 'meetings', or another value.",
    )
    description: str | None = Field(
        default=None,
        description="Optional description of the URL.",
    )
    url: WebUrl = Field(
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

    The OCD ID is recommended but optional; without one, give the ``id``.
    Its organizations then name it, and derive their ids, by that ``id``.

    Organizations placed in it are copied, given its ``jurisdiction_id``,
    and so their ids; the Organization objects passed in are not changed.

    Reference: https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/data/datatypes.rst#id3
    """

    relationship_roles: ClassVar[frozenset[Enum]] = GOVERNMENT_ROLES

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from the ocdid alone. Stable across regenerations: no other field, including updated_at, affects it. Derived when omitted, checked when given; required when there is no ocdid.",
    )
    ocdid: OCDIdStr | None = Field(
        default=None,
        description="Recommended. Jurisdictions IDs take the form ocd-jurisdiction/<jurisdiction_id>/<jurisdiction_type> where jurisdiction_id is the ID for the related division without the ocd-division/ prefix and jurisdiction_type is council, legislature, etc.",
    )
    administrative_levels: list[AdministrativeLevelName] = Field(
        default_factory=list,
        description="Levels of government this jurisdiction operates at, using the Google Civic Information API levels vocabulary (e.g. country, administrativeArea1, locality). The first is the level of the unit its OCD ID names; a jurisdiction governing a subdivision (council district, ward) takes the level of the unit that governs it. A consolidated government lists its other levels after the first, e.g. San Francisco: locality, administrativeArea2. Each level appears once. Empty when not recorded.",
    )
    name: NonEmptyStr = Field(
        ...,
        description="Name of the government (e.g. City of Seattle), from official government source data such as the Census. Surrounding whitespace is removed.",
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
    url: WebUrl | None = Field(
        default=None,
        description="URL pointing to jurisdiction's website, if known. Validated as an http(s) URL. None when no official website has been resolved — website resolution is a separate enrichment concern and its absence must not invalidate an otherwise valid Jurisdiction.",
    )
    classification: ClassificationEnum | None = Field(
        default=None,
        description="The kind of government. See ClassificationEnum. Derived from the ocdid's last segment when omitted; must match it when given.",
    )
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="External identifiers for the government entity, e.g. the Government Units Survey PID (authority 'census', id_type 'gus_pid').",
    )
    feature_flags: list[str] = Field(
        default_factory=list,
        description="Features available for this jurisdiction, each a string. Empty when none.",
    )
    valid_from: CivicDateTime | None = Field(
        default=None,
        description="Date the government was, or will be, established. None for an open-ended start.",
    )
    valid_to: CivicDateTime | None = Field(
        default=None,
        description="Date the government was, or will be, dissolved or merged. None while active.",
    )
    organizations: list[Organization] = Field(
        default_factory=list,
        description="The organizing bodies that govern a jurisdiction. Examples: City Council Committee, Parks and Recreation, Library Board, etc.",
    )
    governing_charter: WebUrl | None = Field(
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

    @field_validator("classification", mode="before")
    @classmethod
    def explain_bodies(cls, value: Any) -> Any:
        """Explain that a body within a government is an Organization, not a Jurisdiction."""
        if isinstance(value, str) and value.strip():
            try:
                ClassificationEnum(value)
            except ValueError:
                raise ValueError(_not_a_government(value)) from None
        return value

    @field_validator("administrative_levels")
    @classmethod
    def list_each_level_once(cls, levels: list[Any]) -> list[Any]:
        repeated = sorted({level.civic_name for level in levels if levels.count(level) > 1})
        if repeated:
            raise ValueError(
                f"administrative_levels lists {', '.join(repeated)} more than once"
            )
        return levels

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
    def validate_jurisdiction_id(self) -> "Jurisdiction":
        """Check the ocdid's prefix, and derive or check the classification from its suffix.

        Jurisdiction ids take the form
        ``ocd-jurisdiction/<division id without prefix>/<classification>``.
        """
        if self.ocdid is None:
            return self
        if get_ocdid_type(self.ocdid) != "ocd-jurisdiction":
            raise ValueError(
                "Jurisdiction ocdid must use the 'ocd-jurisdiction' prefix"
            )
        suffix = OCDIdParsed.get_jurisdiction_classification(self.ocdid)
        if ":" in suffix:
            raise ValueError(
                "Jurisdiction ocdid must end in its classification, e.g. "
                "'.../place:seattle/government'"
            )
        if self.classification is None:
            try:
                self._set("classification", ClassificationEnum(suffix))
            except ValueError:
                raise ValueError(_not_a_government(suffix)) from None
        elif suffix != self.classification.value:
            raise ValueError(
                f"Jurisdiction ocdid suffix {suffix!r} must match the "
                f"classification {self.classification.value!r}"
            )
        return self

    @model_validator(mode="after")
    def ensure_uuid5_id(self) -> "Jurisdiction":
        if self.ocdid is not None:
            self._settle_id(generate_id(self.ocdid))
        elif self.id is None:
            raise ValueError("A Jurisdiction needs an id or an ocdid")
        return self

    @model_validator(mode="after")
    def link_organizations(self) -> "Jurisdiction":
        """Place a copy of each organization in this Jurisdiction, with its jurisdiction_id and id.

        An organization names this Jurisdiction by its ocdid, or by its id
        when there is no ocdid; a link written either way is accepted.
        """
        link = self.ocdid or self.id
        linked: list[Organization] = []
        seen: dict[UUID, str] = {}
        for given in self.organizations or []:
            if given.jurisdiction_id is not None and key_link(
                given.jurisdiction_id
            ) != key_link(link):
                raise ValueError(
                    f"Organization {given.name!r} belongs to "
                    f"{str(given.jurisdiction_id)!r}, not {str(link)!r}"
                )
            organization = given.model_copy(deep=True)
            organization._set("jurisdiction_id", link)
            organization.derive_id()
            if organization.id in seen:
                raise ValueError(
                    f"Organizations {seen[organization.id]!r} and "
                    f"{organization.name!r} share an id: the same name under the "
                    "same parent in one jurisdiction"
                )
            seen[organization.id] = organization.name
            linked.append(organization)
        self._set("organizations", linked)
        return self

    @model_validator(mode="after")
    def check_relationships(self) -> "Jurisdiction":
        """Fill relationship ids from this jurisdiction's id and check the list."""
        self.link_own_relationships()
        return self


def _not_a_government(value: str) -> str:
    kinds = ", ".join(member.value for member in ClassificationEnum)
    return (
        f"{value!r} is not a kind of government ({kinds}). A legislature, "
        "council, chamber, court, or other body within a government is an "
        "Organization: list it in the Jurisdiction's organizations."
    )
