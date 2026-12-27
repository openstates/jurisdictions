"""A Jurisdiction's ``url``: a listed website that was checked and loads.

A government's website is listed by the Government Units Survey and, for a
school district, by the NCES LEA directory, found by the district's GEOID
(its NCES ``LEAID``). The listed addresses are tried in that order, the NCES
one first. The first whose website check (``src.sources.website_checks``)
loads is written at its final address, cited to the source that listed it
and to the address it loaded at. A listed website that was not checked, or
did not load, is never written: ``url`` stays empty and uncited.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.resolve_government import CensusDivisionRecord
from src.sources.nces_lea_directory import LeaDirectory
from src.sources.website_checks import WebsiteChecks, website_source


class JurisdictionWebsite(BaseModel):
    """A Jurisdiction's ``url`` and the sources it is cited to; both empty when none loads."""

    model_config = ConfigDict(frozen=True)

    url: str | None = None
    sources: list[Source] = []


def _listed(
    government: GovernmentRecord,
    record: CensusDivisionRecord,
    lea_directory: LeaDirectory | None,
) -> list[tuple[str, Source]]:
    listed: list[tuple[str, Source]] = []
    if (
        government.government_type is GovernmentType.SCHOOL_DISTRICT
        and lea_directory is not None
        and lea_directory.source is not None
    ):
        entry = lea_directory.entry_for(record.geoid)
        if entry is not None and entry.website:
            listed.append((entry.website, lea_directory.source))
    if government.website:
        listed.append((government.website, government.source))
    return listed


def jurisdiction_website(
    government: GovernmentRecord,
    record: CensusDivisionRecord,
    *,
    website_checks: WebsiteChecks | None = None,
    lea_directory: LeaDirectory | None = None,
) -> JurisdictionWebsite:
    """The ``url`` of the Jurisdiction of ``government``, which governs ``record``."""
    checks = website_checks or WebsiteChecks()
    for address, listed_by in _listed(government, record, lea_directory):
        check = checks.check_for(address)
        if check is not None and check.loads and check.final_url is not None:
            return JurisdictionWebsite(
                url=check.final_url, sources=[listed_by, website_source(check)]
            )
    return JurisdictionWebsite()
