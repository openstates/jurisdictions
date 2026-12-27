"""
Whether a government's listed website loads, and at what address.

A website listed by a source (the Government Units Survey, the NCES LEA
directory) is often out of date: an old domain that redirects, a host that
no longer resolves, or a page that refuses requests. A check requests the
address once, following redirects, and records the final address, the
response status and the time. A Jurisdiction's ``url`` is written only from
a check whose response was successful (``loads``), and is cited to the
address it loaded at.

Checks are the only network step here; they are saved as CSV so the
canonical build reads them offline.
"""

from __future__ import annotations

import asyncio
import csv
import io
from collections.abc import Iterable
from datetime import datetime
from logging import getLogger
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, ConfigDict

from civic_schemas.shared.source import SourceType
from src.models.shared.source import Source
from src.sources.licenses import UNKNOWN

logger = getLogger(__name__)

CHECK_TIMEOUT = httpx.Timeout(20.0)
CHECK_CONCURRENCY = 8
USER_AGENT = "jurisdictions-website-check/1.0"
CSV_FIELDS = ("requested_url", "final_url", "status_code", "checked_at", "error")
_DEFAULT_PORTS = {"http": 80, "https": 443}


def normalize_url(url: str) -> str:
    """``url`` with its host in lowercase, its default port dropped, and a path of at least ``/``."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.port is not None and parts.port != _DEFAULT_PORTS.get(parts.scheme):
        host = f"{host}:{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, parts.fragment))


def _request_url(url: str) -> str:
    stripped = url.strip()
    return stripped if "://" in stripped else f"http://{stripped}"


class WebsiteCheck(BaseModel):
    """One request of a listed website: where it ended, with what status, and when."""

    model_config = ConfigDict(frozen=True)

    requested_url: str
    final_url: str | None = None
    status_code: int | None = None
    checked_at: datetime
    error: str | None = None

    @property
    def loads(self) -> bool:
        """Whether the request ended in a successful response."""
        return (
            self.final_url is not None
            and self.status_code is not None
            and 200 <= self.status_code < 300
        )


class WebsiteChecks(BaseModel):
    """Website checks keyed by the address as the source lists it."""

    model_config = ConfigDict(frozen=True)

    checks: dict[str, WebsiteCheck] = {}

    @classmethod
    def from_checks(cls, checks: Iterable[WebsiteCheck]) -> WebsiteChecks:
        return cls(checks={check.requested_url: check for check in checks})

    def check_for(self, url: str) -> WebsiteCheck | None:
        return self.checks.get(url)

    def to_csv(self) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=CSV_FIELDS, lineterminator="\n")
        writer.writeheader()
        for url in sorted(self.checks):
            check = self.checks[url]
            writer.writerow(
                {
                    "requested_url": check.requested_url,
                    "final_url": check.final_url or "",
                    "status_code": "" if check.status_code is None else check.status_code,
                    "checked_at": check.checked_at.isoformat(),
                    "error": check.error or "",
                }
            )
        return buffer.getvalue()


def parse_website_checks(text: str) -> WebsiteChecks:
    """Read checks written by ``WebsiteChecks.to_csv``."""
    checks = []
    for row in csv.DictReader(io.StringIO(text, newline="")):
        checks.append(
            WebsiteCheck(
                requested_url=row["requested_url"],
                final_url=row["final_url"] or None,
                status_code=int(row["status_code"]) if row["status_code"] else None,
                checked_at=datetime.fromisoformat(row["checked_at"]),
                error=row["error"] or None,
            )
        )
    return WebsiteChecks.from_checks(checks)


def load_website_checks(path: Path) -> WebsiteChecks:
    """Read a checks file."""
    return parse_website_checks(Path(path).read_text(encoding="utf-8"))


async def check_website(
    url: str, client: httpx.AsyncClient, *, checked_at: datetime
) -> WebsiteCheck:
    """Request ``url`` once, following redirects."""
    try:
        response = await client.get(_request_url(url))
    except httpx.HTTPError as error:
        logger.info(
            "website check failed",
            extra={"requested_url": url, "error": type(error).__name__},
        )
        return WebsiteCheck(
            requested_url=url, checked_at=checked_at, error=type(error).__name__
        )
    return WebsiteCheck(
        requested_url=url,
        final_url=normalize_url(str(response.url)),
        status_code=response.status_code,
        checked_at=checked_at,
    )


async def check_websites(
    urls: Iterable[str],
    *,
    checked_at: datetime,
    client: httpx.AsyncClient | None = None,
) -> WebsiteChecks:
    """Check each distinct address in ``urls``; ``checked_at`` is recorded on every check."""
    owned = client is None
    client = client or httpx.AsyncClient(
        follow_redirects=True,
        timeout=CHECK_TIMEOUT,
        headers={"User-Agent": USER_AGENT},
    )
    limit = asyncio.Semaphore(CHECK_CONCURRENCY)

    async def bounded(url: str) -> WebsiteCheck:
        async with limit:
            return await check_website(url, client, checked_at=checked_at)

    try:
        checks = await asyncio.gather(*(bounded(url) for url in sorted(set(urls))))
    finally:
        if owned:
            await client.aclose()
    return WebsiteChecks.from_checks(checks)


def website_source(check: WebsiteCheck) -> Source:
    """The citation for a website that loaded: its final address, read at the check time."""
    if not check.loads or check.final_url is None:
        raise ValueError(f"{check.requested_url} did not load; it has no source")
    return Source(
        source_name=urlsplit(check.final_url).hostname or check.final_url,
        source_type=SourceType.SCRAPED,
        source_url=check.final_url,
        source_description=f"Requested {check.requested_url}; it loaded at this address.",
        retrieval_date=check.checked_at,
        **UNKNOWN.source_fields(),
    )
