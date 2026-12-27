"""
People and meetings pages of local governments, researched from their own sites.

No published list ties a government's member roster or meeting calendar to
an identifier the pipeline holds. Each entry in
``config/jurisdiction_urls.yaml`` lists a Jurisdiction's pages by kind
(``people``, ``meetings``), each cited to the page itself with the date it
was read. The Jurisdiction builder writes them to ``metadata.urls``.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic_schemas.jurisdiction import URLEnum
from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.url import WebUrl
from src.models.shared.source import Source

JURISDICTION_URLS_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "jurisdiction_urls.yaml"
)
_JURISDICTION = "ocd-jurisdiction"


class ListedUrl(BaseModel):
    """One page of a Jurisdiction, cited to the source that shows what it is."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    url_type: URLEnum | str = Field(union_mode="left_to_right")
    url: WebUrl
    source: Source

    @model_validator(mode="after")
    def check_source_retrieval_date(self) -> ListedUrl:
        if self.source.retrieval_date is None:
            raise ValueError("a listed url's source requires retrieval_date")
        return self


class ListedUrls(BaseModel):
    """The pages listed for one Jurisdiction, in the order they are written."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    jurisdiction: str = Field(description="The OCD ID of the Jurisdiction.")
    urls: list[ListedUrl] = Field(min_length=1)

    @field_validator("jurisdiction")
    @classmethod
    def check_jurisdiction(cls, value: str) -> str:
        if OCDIdParsed.parse_ocdid(value).type != _JURISDICTION:
            raise ValueError(f"jurisdiction must be a Jurisdiction OCD ID, got {value!r}")
        return value


class JurisdictionUrls(BaseModel):
    """The jurisdiction urls file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    jurisdiction_urls: list[ListedUrls] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_jurisdictions(self) -> JurisdictionUrls:
        seen: set[str] = set()
        for entry in self.jurisdiction_urls:
            if entry.jurisdiction in seen:
                raise ValueError(f"{entry.jurisdiction} appears more than once")
            seen.add(entry.jurisdiction)
        return self

    def for_jurisdiction(self, jurisdiction_ocdid: str) -> ListedUrls | None:
        """The pages listed for ``jurisdiction_ocdid``, if any."""
        return next(
            (e for e in self.jurisdiction_urls if e.jurisdiction == jurisdiction_ocdid),
            None,
        )


def load_jurisdiction_urls(path: Path = JURISDICTION_URLS_PATH) -> JurisdictionUrls:
    """Read and validate the jurisdiction urls file."""
    data = yaml.safe_load(path.read_text()) or {}
    return JurisdictionUrls.model_validate(data)
