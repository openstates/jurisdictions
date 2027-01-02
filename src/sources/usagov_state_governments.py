"""
State government websites from the USA.gov state government directory.

USA.gov, run by the General Services Administration, lists every state, the
District of Columbia and the territories at
``https://www.usa.gov/state-governments``, each as ``<name> (<USPS code>)``
linking to a page ``https://www.usa.gov/states/<slug>``. Each page names the
government's website under the heading "State government website". USA.gov
is a work of the federal government and in the public domain.

A snapshot reads the index and every page and keeps one CSV row per entry:
its USPS code, its name, its page and the website the page lists. A state,
the District or a territory is uniquely named, so its USPS code identifies
it: an entry is matched to a Jurisdiction by that code, the one the
Jurisdiction's OCD ID names (``state:tx``, ``district:dc``). Each entry is
cited to its own page.

    uv run python -m src.sources.usagov_state_governments --snapshot-root data/raw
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
from html.parser import HTMLParser
from logging import getLogger
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.sources.snapshot import (
    DEFAULT_ROOT,
    Snapshot,
    SnapshotSpec,
    SnapshotStore,
    source_from_snapshot,
)

logger = getLogger(__name__)

SOURCE = "usagov"
SOURCE_NAME = "USA.gov"
DATASET = "State government websites"
RELEASE = "current"
# One record cites one state's page, so every page shares the directory's slug.
SLUG = "usagov_state_directory"
FILENAME = "state_government_websites.csv"
BASE_URL = "https://www.usa.gov"
INDEX_URL = f"{BASE_URL}/state-governments"
STATE_PAGE_PREFIX = "/states/"
WEBSITE_HEADING = "state government website"
WEBSITE_FIELD_CLASS = "field--name-field-website"
CSV_COLUMNS = ("usps", "name", "page_url", "website")
USER_AGENT = "jurisdictions-source-snapshot/1.0"
FETCH_TIMEOUT = httpx.Timeout(30.0)
FETCH_CONCURRENCY = 4

_LISTED = re.compile(r"^(?P<name>.+?)\s*\((?P<usps>[A-Z]{2})\)$")
_WHITESPACE = re.compile(r"\s+")


class StateWebsite(BaseModel):
    """One directory entry: its USPS code, name, USA.gov page and listed website."""

    model_config = ConfigDict(frozen=True)

    usps: str
    name: str
    page_url: str
    website: str | None = None


class StateWebsites(BaseModel):
    """Directory entries keyed by USPS code, with the snapshot's source."""

    model_config = ConfigDict(frozen=True)

    entries: dict[str, StateWebsite] = {}
    source: Source | None = None

    def for_state(self, usps: str) -> StateWebsite | None:
        """The entry of the state, district or territory with USPS code ``usps``."""
        return self.entries.get(usps.upper())

    def source_for(self, entry: StateWebsite) -> Source:
        """The citation for ``entry``: its own USA.gov page, read with the snapshot."""
        if self.source is None:
            raise ValueError("the state government websites carry no source")
        return Source.model_validate(
            {
                **self.source.model_dump(),
                "source_url": entry.page_url,
                "source_description": (
                    f"USA.gov lists {entry.website} as the state government website "
                    f"of {entry.name}."
                ),
            }
        )


def state_websites_spec() -> SnapshotSpec:
    """Snapshot spec for the parsed USA.gov state government directory."""
    return SnapshotSpec(
        source=SOURCE,
        source_name=SOURCE_NAME,
        dataset=DATASET,
        release=RELEASE,
        filename=FILENAME,
        url=INDEX_URL,
    )


def _collapse(text: str) -> str:
    return _WHITESPACE.sub(" ", text).strip()


class _IndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        href = dict(attrs).get("href") or ""
        if tag == "a" and href.startswith(STATE_PAGE_PREFIX):
            self._href = href
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((self._href, _collapse("".join(self._text))))
            self._href = None

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)


def parse_index(html: str) -> list[StateWebsite]:
    """The entries the index lists, in order, each with its page and no website yet."""
    parser = _IndexParser()
    parser.feed(html)
    parser.close()
    entries: dict[str, StateWebsite] = {}
    for href, text in parser.links:
        match = _LISTED.match(text)
        if match is None:
            continue
        usps = match.group("usps")
        entries.setdefault(
            usps,
            StateWebsite(usps=usps, name=match.group("name"), page_url=f"{BASE_URL}{href}"),
        )
    return list(entries.values())


class _StatePageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.website: str | None = None
        self._heading: list[str] | None = None
        self._after_heading = False
        self._in_field = False

    def handle_starttag(self, tag: str, attrs) -> None:
        if self.website is not None:
            return
        attributes = dict(attrs)
        if tag == "h2":
            self._heading = []
            self._after_heading = False
            self._in_field = False
        elif (
            tag == "span"
            and self._after_heading
            and WEBSITE_FIELD_CLASS in (attributes.get("class") or "").split()
        ):
            self._in_field = True
        elif tag == "a" and self._in_field and attributes.get("href"):
            self.website = attributes["href"].strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "h2" and self._heading is not None:
            heading = _collapse("".join(self._heading)).casefold()
            self._after_heading = heading == WEBSITE_HEADING
            self._heading = None

    def handle_data(self, data: str) -> None:
        if self._heading is not None:
            self._heading.append(data)


def parse_state_page(html: str) -> str | None:
    """The website a state page lists under "State government website", if any."""
    parser = _StatePageParser()
    parser.feed(html)
    parser.close()
    return parser.website


async def fetch_state_websites(client: httpx.AsyncClient) -> list[StateWebsite]:
    """Read the index and each entry's page; the entries in index order."""
    index = await client.get(INDEX_URL)
    index.raise_for_status()
    listed = parse_index(index.text)
    limit = asyncio.Semaphore(FETCH_CONCURRENCY)

    async def read(entry: StateWebsite) -> StateWebsite:
        async with limit:
            page = await client.get(entry.page_url)
        page.raise_for_status()
        website = parse_state_page(page.text)
        if website is None:
            logger.warning(
                "usagov page lists no state government website",
                extra={"usps": entry.usps, "page_url": entry.page_url},
            )
        return entry.model_copy(update={"website": website})

    entries = list(await asyncio.gather(*(read(entry) for entry in listed)))
    logger.info(
        "usagov state government directory read",
        extra={
            "entries": len(entries),
            "with_website": sum(entry.website is not None for entry in entries),
        },
    )
    return entries


def state_websites_csv(entries: Iterable[StateWebsite]) -> str:
    """The entries as the snapshot's CSV, one row each in the given order."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for entry in entries:
        writer.writerow(
            {
                "usps": entry.usps,
                "name": entry.name,
                "page_url": entry.page_url,
                "website": entry.website or "",
            }
        )
    return buffer.getvalue()


async def snapshot_state_websites(
    store: SnapshotStore,
    *,
    retrieved_at: datetime,
    client: httpx.AsyncClient | None = None,
) -> Snapshot:
    """Read the directory and store it as a snapshot retrieved at ``retrieved_at``."""
    owned = client is None
    client = client or httpx.AsyncClient(
        follow_redirects=True, timeout=FETCH_TIMEOUT, headers={"User-Agent": USER_AGENT}
    )
    try:
        entries = await fetch_state_websites(client)
    finally:
        if owned:
            await client.aclose()
    content = state_websites_csv(entries).encode("utf-8")
    return store.put(state_websites_spec(), content, retrieved_at=retrieved_at)


def parse_state_websites(text: str, source: Source | None = None) -> StateWebsites:
    """Read the snapshot's CSV."""
    entries: dict[str, StateWebsite] = {}
    for row in csv.DictReader(io.StringIO(text, newline="")):
        entry = StateWebsite(
            usps=row["usps"].strip().upper(),
            name=row["name"].strip(),
            page_url=row["page_url"].strip(),
            website=row["website"].strip() or None,
        )
        entries[entry.usps] = entry
    return StateWebsites(entries=entries, source=source)


def parse_snapshot(snapshot: Snapshot) -> StateWebsites:
    """Read the directory snapshot, citing it as the source."""
    return parse_state_websites(
        snapshot.read_text(encoding="utf-8"),
        source=source_from_snapshot(snapshot.metadata, slug=SLUG),
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Snapshot the USA.gov state government directory."
    )
    parser.add_argument(
        "--snapshot-root",
        type=Path,
        default=DEFAULT_ROOT,
        help=f"snapshot store root (default: {DEFAULT_ROOT})",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    retrieved_at = datetime.now(tz=UTC).replace(microsecond=0)
    snapshot = asyncio.run(
        snapshot_state_websites(SnapshotStore(args.snapshot_root), retrieved_at=retrieved_at)
    )
    logger.info("usagov snapshot stored", extra={"path": str(snapshot.path)})
    return 0


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    sys.exit(main())
