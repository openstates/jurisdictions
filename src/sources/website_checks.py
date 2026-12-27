"""
Whether a government's listed website loads, and at what address.

A website listed by a source (the Government Units Survey, the NCES LEA
directory, the USA.gov state government directory) is often out of date: an
old domain that redirects, a host that no longer resolves, a page that
refuses requests, or a server that answers with its stock default page. A
check requests the address, following redirects, and records the final
address, the response status, the page title and the time. A request that
times out is retried once with a longer timeout.

A page that answers but is a web server's default page or an empty
page-builder placeholder (``PLACEHOLDER_PAGES``) is recorded as rejected,
with the reason. A Jurisdiction's ``url`` is written only from a check whose
response was successful and not rejected (``loads``), and is cited to the
address it loaded at.

Checks are the only network step here; they are saved as CSV so the
canonical build reads them offline. Record a run with::

    uv run python -m src.sources.website_checks --out website_checks.csv URL [URL ...]

``--recheck <csv>`` checks again every address a recorded run lists.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import io
import logging
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime
from functools import cached_property
from html.parser import HTMLParser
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
# The timeout of the one retry of a check that timed out.
RETRY_TIMEOUT = httpx.Timeout(60.0)
CHECK_CONCURRENCY = 8
USER_AGENT = "jurisdictions-website-check/1.0"
CSV_FIELDS = (
    "requested_url",
    "final_url",
    "status_code",
    "checked_at",
    "error",
    "title",
    "rejected",
)
_DEFAULT_PORTS = {"http": 80, "https": 443}
_WHITESPACE = re.compile(r"\s+")


class PlaceholderPage(BaseModel):
    """A page that answers without being a government's site, and how to recognize it.

    Each pattern is a case-insensitive regular expression searched in the
    page's title, its visible text (whitespace collapsed) and its markup,
    each on its own. A pattern anchored at both ends (``^It works!$``)
    matches only a page whose whole title or visible text it is.
    """

    model_config = ConfigDict(frozen=True)

    name: str
    patterns: tuple[str, ...]

    @cached_property
    def _compiled(self) -> tuple[re.Pattern[str], ...]:
        return tuple(re.compile(pattern, re.IGNORECASE) for pattern in self.patterns)

    def matches(self, *texts: str) -> bool:
        return any(pattern.search(text) for pattern in self._compiled for text in texts)


#: Web server default pages and empty page-builder placeholders. A check
#: whose page matches one does not load.
PLACEHOLDER_PAGES: tuple[PlaceholderPage, ...] = (
    PlaceholderPage(
        name="IIS default page",
        patterns=(r"\bIIS Windows Server\b", r"^IIS\d*$", r"\biisstart\.(png|htm)\b"),
    ),
    PlaceholderPage(name="nginx default page", patterns=(r"Welcome to nginx!",)),
    PlaceholderPage(
        name="Apache default page",
        patterns=(
            r"Apache2 (Ubuntu|Debian) Default Page",
            r"Test Page for the Apache HTTP Server",
            r"^It works!$",
        ),
    ),
    # Sites also show this in an empty widget of a page with content, so it
    # counts only as the page's whole visible text.
    PlaceholderPage(
        name="empty page builder placeholder", patterns=(r"^No pagebuilder data\.$",)
    ),
)


class _PageText(HTMLParser):
    """The title (the first ``<title>``; an SVG's are not the page's) and visible text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self._open: list[str] = []
        self._titled = False

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("title", "script", "style"):
            self._open.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if self._open and self._open[-1] == tag:
            self._open.pop()
            if tag == "title":
                self._titled = True

    def handle_data(self, data: str) -> None:
        if not self._open:
            self.text_parts.append(data)
        elif self._open[-1] == "title" and not self._titled:
            self.title_parts.append(data)


def _collapse(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


def _page_text(html: str) -> tuple[str | None, str]:
    parser = _PageText()
    parser.feed(html)
    parser.close()
    title = _collapse(" ".join(parser.title_parts))
    return title or None, _collapse(" ".join(parser.text_parts))


def page_title(html: str) -> str | None:
    """The text of the page's ``<title>``, whitespace collapsed; ``None`` when empty."""
    return _page_text(html)[0]


def placeholder_page(html: str) -> str | None:
    """The name of the placeholder page ``html`` is, or ``None`` for a page with content."""
    if not html:
        return None
    title, text = _page_text(html)
    for page in PLACEHOLDER_PAGES:
        if page.matches(title or "", text, html):
            return page.name
    return None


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
    """One request of a listed website: where it ended, with what status, and when.

    ``title`` is the page's title. ``rejected`` names the placeholder page a
    successful response turned out to be.
    """

    model_config = ConfigDict(frozen=True)

    requested_url: str
    final_url: str | None = None
    status_code: int | None = None
    checked_at: datetime
    error: str | None = None
    title: str | None = None
    rejected: str | None = None

    @property
    def loads(self) -> bool:
        """Whether the request ended in a successful response that is not a placeholder."""
        return (
            self.final_url is not None
            and self.status_code is not None
            and 200 <= self.status_code < 300
            and self.rejected is None
        )

    @property
    def failure_reason(self) -> str | None:
        """Why the check does not load: the error, the placeholder, or the status."""
        if self.loads:
            return None
        if self.error:
            return self.error
        if self.rejected:
            return self.rejected
        if self.status_code is not None:
            return f"HTTP {self.status_code}"
        return "no response"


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
                    "title": check.title or "",
                    "rejected": check.rejected or "",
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
                title=row.get("title") or None,
                rejected=row.get("rejected") or None,
            )
        )
    return WebsiteChecks.from_checks(checks)


def load_website_checks(path: Path) -> WebsiteChecks:
    """Read a checks file."""
    return parse_website_checks(Path(path).read_text(encoding="utf-8"))


def _is_html(response: httpx.Response) -> bool:
    content_type = response.headers.get("content-type", "")
    return not content_type or "html" in content_type


async def _get(client: httpx.AsyncClient, url: str) -> httpx.Response:
    """GET ``url``, retrying once with ``RETRY_TIMEOUT`` when it times out."""
    try:
        return await client.get(url)
    except httpx.TimeoutException as error:
        logger.info(
            "website check timed out; retrying",
            extra={"requested_url": url, "error": type(error).__name__},
        )
        return await client.get(url, timeout=RETRY_TIMEOUT)


async def check_website(
    url: str, client: httpx.AsyncClient, *, checked_at: datetime
) -> WebsiteCheck:
    """Request ``url``, following redirects, and read the page it ends at."""
    try:
        response = await _get(client, _request_url(url))
    except httpx.HTTPError as error:
        logger.info(
            "website check failed",
            extra={"requested_url": url, "error": type(error).__name__},
        )
        return WebsiteCheck(
            requested_url=url, checked_at=checked_at, error=type(error).__name__
        )
    title = rejected = None
    if _is_html(response):
        html = response.text
        title = page_title(html)
        if response.is_success:
            rejected = placeholder_page(html)
    if rejected is not None:
        logger.info(
            "website check rejected a placeholder page",
            extra={"requested_url": url, "rejected": rejected, "title": title},
        )
    return WebsiteCheck(
        requested_url=url,
        final_url=normalize_url(str(response.url)),
        status_code=response.status_code,
        checked_at=checked_at,
        title=title,
        rejected=rejected,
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


def website_slug(host: str) -> str:
    """A website source's slug: its host without ``www.``, e.g. ``traviscountytx_gov``."""
    words = re.split(r"[^a-z0-9]+", host.lower().removeprefix("www."))
    return "_".join(word for word in words if word)


def website_source(check: WebsiteCheck) -> Source:
    """The citation for a website that loaded: its final address, read at the check time."""
    if not check.loads or check.final_url is None:
        raise ValueError(f"{check.requested_url} did not load; it has no source")
    host = urlsplit(check.final_url).hostname or check.final_url
    return Source(
        slug=website_slug(host),
        source_name=host,
        source_type=SourceType.SCRAPED,
        source_url=check.final_url,
        source_description=f"Requested {check.requested_url}; it loaded at this address.",
        retrieval_date=check.checked_at,
        **UNKNOWN.source_fields(),
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check listed websites and record the run as CSV."
    )
    parser.add_argument("urls", nargs="*", help="addresses to check, as the source lists them")
    parser.add_argument(
        "--recheck",
        type=Path,
        default=None,
        help="a recorded check run whose addresses are checked again",
    )
    parser.add_argument("--out", type=Path, required=True, help="CSV file to write")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Check the given addresses and write the run; 2 when there is nothing to check."""
    args = parse_args(argv)
    urls = set(args.urls)
    if args.recheck is not None:
        urls |= set(load_website_checks(args.recheck).checks)
    if not urls:
        print("no addresses to check", file=sys.stderr)
        return 2
    checked_at = datetime.now(tz=UTC).replace(microsecond=0)
    checks = asyncio.run(check_websites(urls, checked_at=checked_at))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(checks.to_csv(), encoding="utf-8")
    logger.info(
        "website checks recorded",
        extra={
            "out": str(args.out),
            "checked_at": checked_at.isoformat(),
            "checks": len(checks.checks),
            "loads": sum(check.loads for check in checks.checks.values()),
        },
    )
    return 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    sys.exit(main())
