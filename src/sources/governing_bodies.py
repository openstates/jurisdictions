"""
Governing bodies of local governments, researched from their own publications.

The Government Units Survey lists governments but not their councils or
boards. Each entry in ``config/governing_bodies.yaml`` names one body of a
Jurisdiction (its name, classification, seat count and term rules) and cites
the charter, code or official page that states them, with the date each was
read. An entry may also list the body's own pages by kind (``people`` for its
member roster, ``meetings`` for its agendas or calendar), each cited to the
page itself: no published list ties a body's roster or meeting calendar to an
identifier the pipeline holds. The body's website and contact details, when
listed, are each cited to their own source. An entry may list the body's seats; a district
seat names the OCD ID of the Division it represents, and the seats not held
concurrently add up to the body's ``total_seats``. ``src.organizations``
writes each entry as an Organization and each seat as a Post.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic_schemas.ids import key_text
from civic_schemas.jurisdiction import URLEnum
from civic_schemas.organization import OrganizationClassificationEnum
from civic_schemas.post import PostClassificationEnum, SelectionEnum
from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.url import WebUrl
from src.models.shared.source import Source

GOVERNING_BODIES_PATH = Path(__file__).resolve().parents[2] / "config" / "governing_bodies.yaml"
_JURISDICTION = "ocd-jurisdiction"
_DIVISION = "ocd-division"


class ListedUrl(BaseModel):
    """One page of a governing body, cited to the source that shows what it is."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url_type: URLEnum | str = Field(union_mode="left_to_right")
    url: WebUrl
    source: Source

    @model_validator(mode="after")
    def check_source_retrieval_date(self) -> ListedUrl:
        if self.source.retrieval_date is None:
            raise ValueError("a listed url's source requires retrieval_date")
        return self


class CitedUrl(BaseModel):
    """The body's website, cited to the source that shows it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url: WebUrl
    source: Source

    @model_validator(mode="after")
    def check_source_retrieval_date(self) -> CitedUrl:
        if self.source.retrieval_date is None:
            raise ValueError("the website's source requires retrieval_date")
        return self


class CitedContact(BaseModel):
    """One contact detail of the body, cited to the source that shows it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    type: str = Field(min_length=1, description="'address', 'email', 'voice', or another medium.")
    value: str = Field(min_length=1)
    label: str | None = None
    source: Source

    @model_validator(mode="after")
    def check_source_retrieval_date(self) -> CitedContact:
        if self.source.retrieval_date is None:
            raise ValueError("a contact detail's source requires retrieval_date")
        return self


class ListedPost(BaseModel):
    """One seat of a governing body, as the body's sources state it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str = Field(min_length=1, description="The seat's name, unique within the body.")
    other_labels: list[str] = Field(default_factory=list)
    role: str | None = Field(default=None, min_length=1)
    classification: PostClassificationEnum
    division_id: str | None = Field(
        default=None, description="The OCD ID of the Division a district seat represents."
    )
    maximum_memberships: int = Field(default=1, ge=1)
    concurrent: bool = False
    selection: SelectionEnum | str | None = Field(default=None, union_mode="left_to_right")
    is_partisan: bool | None = None

    @field_validator("division_id")
    @classmethod
    def check_division_id(cls, value: str | None) -> str | None:
        if value is not None and OCDIdParsed.parse_ocdid(value).type != _DIVISION:
            raise ValueError(f"division_id must be a Division OCD ID, got {value!r}")
        return value

    @model_validator(mode="after")
    def check_division_matches_classification(self) -> ListedPost:
        if self.classification is PostClassificationEnum.DISTRICT and self.division_id is None:
            raise ValueError(f"{self.label}: a district seat requires a division_id")
        if self.classification is PostClassificationEnum.AT_LARGE and self.division_id is not None:
            raise ValueError(f"{self.label}: an at-large seat has no division_id")
        return self


class GoverningBody(BaseModel):
    """One body of a Jurisdiction, cited to the publications that establish it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    jurisdiction: str = Field(description="The OCD ID of the Jurisdiction the body belongs to.")
    name: str = Field(min_length=1, description="The body's name.")
    classification: OrganizationClassificationEnum
    total_seats: int | None = Field(default=None, ge=1)
    term_rules: str | None = Field(default=None, min_length=1)
    sources: list[Source] = Field(
        min_length=1,
        description="The publications that state the body's facts, each with the date it was read.",
    )
    url: CitedUrl | None = Field(
        default=None, description="The body's own website, cited to its own source."
    )
    contact_details: list[CitedContact] = Field(
        default_factory=list,
        description="The body's own contact details, each cited to its own source.",
    )
    urls: list[ListedUrl] = Field(
        default_factory=list,
        description="The body's own pages, such as its member roster and meeting calendar, in the order they are written.",
    )
    posts: list[ListedPost] = Field(
        default_factory=list,
        description="The body's seats, as its sources state them. Those not held concurrently add up to total_seats.",
    )

    @field_validator("jurisdiction")
    @classmethod
    def check_jurisdiction(cls, value: str) -> str:
        if OCDIdParsed.parse_ocdid(value).type != _JURISDICTION:
            raise ValueError(f"jurisdiction must be a Jurisdiction OCD ID, got {value!r}")
        return value

    @model_validator(mode="after")
    def check_source_retrieval_dates(self) -> GoverningBody:
        if any(source.retrieval_date is None for source in self.sources):
            raise ValueError("every governing body source requires retrieval_date")
        return self

    @model_validator(mode="after")
    def check_posts(self) -> GoverningBody:
        labels: set[str] = set()
        for post in self.posts:
            label = key_text(post.label)
            if label in labels:
                raise ValueError(f"{self.name}: seat {label!r} appears more than once")
            labels.add(label)
        seats = sum(post.maximum_memberships for post in self.posts if not post.concurrent)
        if self.posts and self.total_seats is not None and seats != self.total_seats:
            raise ValueError(
                f"{self.name}: the seats add up to {seats}, not total_seats {self.total_seats}"
            )
        return self


class GoverningBodies(BaseModel):
    """The governing bodies file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    governing_bodies: list[GoverningBody] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_bodies(self) -> GoverningBodies:
        seen: set[tuple[str, str]] = set()
        for body in self.governing_bodies:
            key = (body.jurisdiction, body.name)
            if key in seen:
                raise ValueError(f"{body.name} of {body.jurisdiction} appears more than once")
            seen.add(key)
        return self

    def for_jurisdiction(self, jurisdiction_ocdid: str) -> list[GoverningBody]:
        """The bodies listed for ``jurisdiction_ocdid``, in file order."""
        return [body for body in self.governing_bodies if body.jurisdiction == jurisdiction_ocdid]


def load_governing_bodies(path: Path = GOVERNING_BODIES_PATH) -> GoverningBodies:
    """Read and validate the governing bodies file."""
    data = yaml.safe_load(path.read_text()) or {}
    return GoverningBodies.model_validate(data)
