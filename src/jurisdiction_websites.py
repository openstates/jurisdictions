"""A Jurisdiction's ``url``: its official website, from the first source that has one.

The sources are tried in this order:

1. ``config/jurisdiction_websites.yaml`` (``src.sources.jurisdiction_websites``):
   a website a person researched for the Jurisdiction, cited only to its
   entry's source. An entry corrects the Government Units Survey: when the
   survey lists the same host and path, whatever the scheme or case, the
   entry is skipped and logged as ``jurisdiction website redundant``, and
   the steps below apply.
2. For a state government and the District of Columbia government, the
   USA.gov state government directory (``src.sources.usagov_state_governments``),
   matched by the USPS code the Jurisdiction's OCD ID names (``state:tx``,
   ``district:dc``). The listed website is cited to its USA.gov page. When it
   was checked, it is written only if the check loads, at the address it
   loaded at, and is also cited to the check.
3. The websites the NCES LEA directory (for a school district, found by the
   district's GEOID, its NCES ``LEAID``) and the Government Units Survey
   list, in that order. The first whose website check
   (``src.sources.website_checks``) loads is written at its final address,
   cited to the source that listed it and to the address it loaded at. A
   check that ended in a server default or placeholder page does not load.

A listed website that was not checked, or did not load, is never written
from the last step: ``url`` stays empty and uncited.
"""

from __future__ import annotations

from logging import getLogger
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from civic_schemas.shared.ocdid import OCDIdParsed
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.resolve_government import CensusDivisionRecord
from src.sources.jurisdiction_websites import JurisdictionWebsites
from src.sources.nces_lea_directory import LeaDirectory
from src.sources.usagov_state_governments import StateWebsites
from src.sources.website_checks import WebsiteChecks, normalize_url, website_source

logger = getLogger(__name__)

GOVERNMENT_CLASSIFICATION = "government"
# OCD segment types of a Jurisdiction the USA.gov directory lists, each named
# by its USPS code.
STATE_LEVEL_SEGMENTS = frozenset({"state", "district"})
NO_WEBSITE_LISTED = "no website listed"
NOT_CHECKED = "not checked"
LOADS = "loads"


class JurisdictionWebsite(BaseModel):
    """A Jurisdiction's ``url`` and the sources it is cited to; both empty when none loads."""

    model_config = ConfigDict(frozen=True)

    url: str | None = None
    sources: list[Source] = []


def state_level_usps(jurisdiction_ocdid: str) -> str | None:
    """The USPS code of a state or district government's Jurisdiction, else ``None``.

    ``ocd-jurisdiction/country:us/state:tx/government`` gives ``TX`` and
    ``ocd-jurisdiction/country:us/district:dc/government`` gives ``DC``.
    """
    parsed = OCDIdParsed.parse_ocdid(jurisdiction_ocdid)
    if OCDIdParsed.get_jurisdiction_classification(parsed) != GOVERNMENT_CLASSIFICATION:
        return None
    segments = parsed.get_segments()
    if len(segments) != 2 or segments[0][0] != "country":
        return None
    kind, code = segments[1]
    return code.upper() if kind in STATE_LEVEL_SEGMENTS else None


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


def _same_website(first: str, second: str) -> bool:
    """Whether two addresses name the same host and path, whatever their scheme or case."""
    a, b = urlsplit(_with_scheme(first)), urlsplit(_with_scheme(second))
    return (a.hostname or "").lower() == (b.hostname or "").lower() and (
        a.path.rstrip("/") == b.path.rstrip("/")
    )


def _with_scheme(url: str) -> str:
    stripped = url.strip()
    return stripped if "://" in stripped else f"http://{stripped}"


def _from_usagov(
    usps: str, state_websites: StateWebsites, checks: WebsiteChecks
) -> JurisdictionWebsite | None:
    entry = state_websites.for_state(usps)
    if entry is None or entry.website is None:
        return None
    listed_by = state_websites.source_for(entry)
    check = checks.check_for(entry.website)
    if check is None:
        return JurisdictionWebsite(url=normalize_url(entry.website), sources=[listed_by])
    if check.loads and check.final_url is not None:
        return JurisdictionWebsite(
            url=check.final_url, sources=[listed_by, website_source(check)]
        )
    return None


def jurisdiction_website(
    government: GovernmentRecord,
    record: CensusDivisionRecord,
    *,
    jurisdiction_ocdid: str | None = None,
    website_checks: WebsiteChecks | None = None,
    lea_directory: LeaDirectory | None = None,
    listed_websites: JurisdictionWebsites | None = None,
    state_websites: StateWebsites | None = None,
) -> JurisdictionWebsite:
    """The ``url`` of the Jurisdiction ``jurisdiction_ocdid`` of ``government``.

    ``record`` is the TIGER record the Jurisdiction's Division was built from.
    The researched and USA.gov websites apply only when ``jurisdiction_ocdid``
    is given.
    """
    checks = website_checks or WebsiteChecks()
    if jurisdiction_ocdid is not None:
        researched = (
            listed_websites.for_jurisdiction(jurisdiction_ocdid)
            if listed_websites is not None
            else None
        )
        if researched is not None and government.website and _same_website(
            str(researched.url), government.website
        ):
            logger.warning(
                "jurisdiction website redundant",
                extra={
                    "jurisdiction": jurisdiction_ocdid,
                    "researched_website": str(researched.url),
                    "survey_website": government.website,
                },
            )
            researched = None
        if researched is not None:
            return JurisdictionWebsite(url=str(researched.url), sources=[researched.source])
        usps = state_level_usps(jurisdiction_ocdid)
        if usps is not None and state_websites is not None:
            found = _from_usagov(usps, state_websites, checks)
            if found is not None:
                return found
    for address, listed_by in _listed(government, record, lea_directory):
        check = checks.check_for(address)
        if check is not None and check.loads and check.final_url is not None:
            return JurisdictionWebsite(
                url=check.final_url, sources=[listed_by, website_source(check)]
            )
    return JurisdictionWebsite()


def survey_website_failure(
    government: GovernmentRecord, website_checks: WebsiteChecks | None
) -> str:
    """Why the Government Units Survey's website for ``government`` gave no ``url``.

    ``no website listed``, ``not checked``, the check's failure (an error
    such as ``ConnectError``, ``HTTP 403``, or the placeholder page it
    served), or ``loads`` when its check loaded.
    """
    if not government.website:
        return NO_WEBSITE_LISTED
    check = (website_checks or WebsiteChecks()).check_for(government.website)
    if check is None:
        return NOT_CHECKED
    return check.failure_reason or LOADS
