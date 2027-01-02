"""A person who holds or has held a seat or is a candidate for a seat.

People are dynamic data that attach to the stable records (Posts,
Organizations) through Memberships. Field names follow the Popolo and Open Civic Data
Person, so records exchange with Open States and similar projects.

References: https://www.popoloproject.com/specs/person.html,
https://open-civic-data.readthedocs.io/en/latest/data/person.html
"""

from typing import Annotated, ClassVar
from uuid import UUID

from pydantic import (
    BeforeValidator,
    Field,
    StringConstraints,
    model_validator,
)

from civic_schemas.ids import generate_id, key_text
from civic_schemas.shared.base import CivicModel, NonEmptyStr
from civic_schemas.shared.contact import ContactDetail, Link
from civic_schemas.shared.dates import PartialDate
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.image import Image
from civic_schemas.shared.ocdid import record_ocdid_field
from civic_schemas.shared.record import Record


def person_id(legal_name: str, id_state: str, id_disambiguator: int | None) -> UUID:
    """UUID5 for a person, from their legal name, ID state, and disambiguator.

    The legal name and state are normalized as ``key_text`` describes:
    Unicode NFC, single-spaced, and lowercase.
    """

    return generate_id(
        f"person:{key_text(legal_name)}|{key_text(id_state)}|{id_disambiguator or ''}"
    )


class OtherName(CivicModel):
    """An alternate or former name (Popolo other name)."""

    name: str
    note: str | None = None
    start_date: PartialDate | None = None
    end_date: PartialDate | None = Field(
        default=None, description="Set when the name is no longer used."
    )


class Person(Record):
    """A person who holds or has held a seat (Post) in an Organization.

    A Person stores no list of memberships: each Membership names its
    person_id, so the relationship is recorded once.

    The id is computed once, when the record is created, from ``legal_name``
    and ``id_state``, and stored: a later change to the legal name keeps it,
    and the old name moves to ``other_names``. A record that gives its
    ``id`` needs neither field. Two people with the same legal name and ``id_state`` are
    told apart by ``id_disambiguator``; whether two records are the same
    person is decided by a person, not by tooling.

    A derived id gives the ``ocdid`` ``ocd-person/<id>``, which the record
    keeps with its id after a change of name. A given id that the person's
    fields do not give has no OCD ID unless one is given with it.
    """

    ocdid_type: ClassVar[str | None] = "person"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from legal_name, id_state, and id_disambiguator when omitted, then kept: it is not checked against those fields later. Ids from other systems (e.g. an Open States ocd-person id) go in identifiers.",
    )
    ocdid: str | None = record_ocdid_field("person")
    legal_name: NonEmptyStr | None = Field(
        default=None,
        description="Full legal name, as official sources (filings, oaths of office) give it, e.g. 'Jane Marie Doe'. Needed to derive the id.",
    )
    id_state: Annotated[
        str,
        BeforeValidator(lambda value: value.strip().lower() if isinstance(value, str) else value),
        StringConstraints(pattern=r"^[a-z]{2}$"),
    ] | None = Field(
        default=None,
        description="Two-letter code of the state of the first seat the person held, stored in lowercase, e.g. 'wa'. Set once; not changed if the person moves. Needed to derive the id.",
    )
    id_disambiguator: int | None = Field(
        default=None,
        ge=2,
        description="None unless a different person already has the same legal_name and id_state; then the next number in that group (2, 3, ...).",
    )
    name: NonEmptyStr = Field(description="Full name as commonly written.")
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
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="Ids in other systems, e.g. authority 'openstates', id_type 'person'. Popolo's identifier scheme maps to authority.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Person":
        derived = None
        if self.legal_name is not None and self.id_state is not None:
            derived = person_id(self.legal_name, self.id_state, self.id_disambiguator)
        if self.id is None:
            if derived is None:
                raise ValueError(
                    "A Person needs an id, or a legal_name and id_state to derive one"
                )
            self._set("id", derived)
        self._settle_ocdid(derived)
        return self
