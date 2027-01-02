"""
Official websites of governments, researched and reviewed by a person.

A listed address can be out of date in a way a website check cannot see: an
old domain that still answers, or a page the check cannot read. Each entry in
``config/jurisdiction_websites.yaml`` names a Jurisdiction's official
website, cited to the page itself with the date it was read. A listed
website is the Jurisdiction's ``url`` ahead of every other source, and is
cited only to its entry's source (see ``src.jurisdiction_websites``).
"""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.source import SourceType
from civic_schemas.shared.url import WebUrl
from src.models.shared.source import Source

JURISDICTION_WEBSITES_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "jurisdiction_websites.yaml"
)
_JURISDICTION = "ocd-jurisdiction"


class ListedWebsite(BaseModel):
    """One Jurisdiction's official website, cited to the person-researched source."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    jurisdiction: str = Field(description="The OCD ID of the Jurisdiction.")
    url: WebUrl
    source: Source

    @field_validator("jurisdiction")
    @classmethod
    def check_jurisdiction(cls, value: str) -> str:
        if OCDIdParsed.parse_ocdid(value).type != _JURISDICTION:
            raise ValueError(f"jurisdiction must be a Jurisdiction OCD ID, got {value!r}")
        return value

    @model_validator(mode="after")
    def check_source(self) -> ListedWebsite:
        if self.source.retrieval_date is None:
            raise ValueError("a listed website's source requires retrieval_date")
        if self.source.source_type != SourceType.HUMAN:
            raise ValueError(
                f"a listed website's source must be {SourceType.HUMAN.value}, "
                f"got {self.source.source_type!r}"
            )
        return self


class JurisdictionWebsites(BaseModel):
    """The jurisdiction websites file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    jurisdiction_websites: list[ListedWebsite] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_unique_jurisdictions(self) -> JurisdictionWebsites:
        seen: set[str] = set()
        for entry in self.jurisdiction_websites:
            if entry.jurisdiction in seen:
                raise ValueError(f"{entry.jurisdiction} appears more than once")
            seen.add(entry.jurisdiction)
        return self

    def for_jurisdiction(self, jurisdiction_ocdid: str) -> ListedWebsite | None:
        """The website listed for ``jurisdiction_ocdid``, if any."""
        return next(
            (e for e in self.jurisdiction_websites if e.jurisdiction == jurisdiction_ocdid),
            None,
        )


def load_jurisdiction_websites(
    path: Path = JURISDICTION_WEBSITES_PATH,
) -> JurisdictionWebsites:
    """Read and validate the jurisdiction websites file."""
    data = yaml.safe_load(path.read_text()) or {}
    return JurisdictionWebsites.model_validate(data)
