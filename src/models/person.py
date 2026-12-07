"""A person who holds or has held a seat.

People are dynamic data: the pipeline does not create them. The model exists
so applications can attach people to the stable graph (Posts, Organizations)
through Memberships. Field names follow the Popolo and Open Civic Data
Person, so records exchange with Open States and similar projects.

References: https://www.popoloproject.com/specs/person.html,
https://open-civic-data.readthedocs.io/en/latest/data/person.html
"""

from datetime import datetime
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from src.models.shared.contact import ContactDetail, Link
from src.models.shared.dates import PartialDate
from src.models.shared.identifiers import Identifiers
from src.models.shared.image import Image
from src.models.shared.record import Record
from src.utils.deterministic_id import generate_id


def person_id(legal_name: str, id_state: str, id_disambiguator: int | None) -> UUID:
    """UUID5 for a person, from their legal name, ID state, and disambiguator.

    The legal name is lowercased with whitespace collapsed to single spaces.
    """

    normalized = " ".join(legal_name.lower().split())
    return generate_id(f"person:{normalized}|{id_state}|{id_disambiguator or ''}")


class OtherName(BaseModel):
    """An alternate or former name (Popolo other name)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    note: str | None = None
    start_date: PartialDate | None = None
    end_date: PartialDate | None = Field(
        default=None, description="Set when the name is no longer used."
    )


class Person(Record):
    """A person who holds or has held a seat (Post) in an Organization.

    Populated by: applications. Dynamic data this pipeline never fills.

    A Person stores no list of memberships: each Membership names its
    person_id, so the relationship is recorded once.

    The id is computed once, when the record is created, and stored: a later
    change to the legal name keeps it, and the old name moves to
    ``other_names``. Two people with the same legal name and ``id_state`` are
    told apart by ``id_disambiguator``; whether two records are the same
    person is decided by a person, not by tooling.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from legal_name, id_state, and id_disambiguator when omitted. Ids from other systems (e.g. an Open States ocd-person id) go in identifiers.",
    )
    legal_name: str = Field(
        min_length=1,
        description="Full legal name, as official sources (filings, oaths of office) give it, e.g. 'Jane Marie Doe'.",
    )
    id_state: str = Field(
        pattern=r"^[a-z]{2}$",
        description="Two-letter lowercase code of the state of the first seat the person held, e.g. 'wa'. Set once; not changed if the person moves.",
    )
    id_disambiguator: int | None = Field(
        default=None,
        ge=2,
        description="None unless a different person already has the same legal_name and id_state; then the next number in that group (2, 3, ...).",
    )
    name: str = Field(description="Full name as commonly written.")
    sort_name: str | None = Field(default=None, description="e.g. 'Doe, Jane'.")
    given_name: str | None = None
    family_name: str | None = None
    additional_name: str | None = Field(default=None, description="Middle name(s).")
    honorific_prefix: str | None = Field(default=None, description="e.g. 'Dr.'.")
    honorific_suffix: str | None = Field(default=None, description="e.g. 'Jr.'.")
    nickname: str | None = Field(
        default=None,
        description="Name commonly used instead of the given name, e.g. 'Bob'; often what appears on a ballot.",
    )
    other_names: list[OtherName] = Field(default_factory=list)
    gender: str | None = None
    pronouns: str | None = None
    birth_date: PartialDate | None = None
    death_date: PartialDate | None = None
    image: Image | None = Field(
        default=None, description="A photo of the person, with its license."
    )
    summary: str | None = Field(default=None, description="A one-line account.")
    biography: str | None = Field(default=None, description="An extended account.")
    contact_details: list[ContactDetail] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    identifiers: Identifiers | None = Field(
        default=None,
        description="Ids in other systems, e.g. authority 'openstates', id_type 'person'. Popolo's identifier scheme maps to authority.",
    )
    accurate_asof: datetime | None = Field(
        default=None,
        description="When the record was known to be accurate.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Person":
        if self.id is None:
            self.id = person_id(self.legal_name, self.id_state, self.id_disambiguator)
        return self
