"""
Candidate ``.gov`` domains from the CISA ``.gov`` registry, for human review.

CISA publishes every registered ``.gov`` domain in ``cisagov/dotgov-data``
(``current-full.csv``), with the organization that holds it and its state.
The registry carries no Census or OCD identifier, so a domain can be tied to
a government only by its organization's name. Such a match is a candidate
for a person to review: it is listed in the survey run's missing-urls report
and never written to a record.

A domain is a candidate for a government when it is registered in the
government's state and its organization name, normalized
(``normalize_organization``), equals the government's normalized name. Only
the domain, its type, organization, suborganization, city and state are read.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable
from datetime import datetime
from functools import cached_property
from logging import getLogger

from pydantic import BaseModel, ConfigDict

from src.init_migration.downloader import AsyncDownloader
from src.sources.snapshot import Snapshot, SnapshotSpec, SnapshotStore
from src.utils.state_lookup import load_state_code_lookup

logger = getLogger(__name__)

SOURCE = "cisa_dotgov"
SOURCE_NAME = "CISA .gov registry"
DATASET = "dotgov-data current-full.csv"
RELEASE = "main"
FILENAME = "current-full.csv"
URL = "https://raw.githubusercontent.com/cisagov/dotgov-data/main/current-full.csv"

_APOSTROPHES = re.compile(r"['’]")
_NOT_ALPHANUMERIC = re.compile(r"[^0-9a-z]+")
_JOINING_WORDS = frozenset({"of", "the", "and"})


class DotgovEntry(BaseModel):
    """One registered ``.gov`` domain and the organization that holds it."""

    model_config = ConfigDict(frozen=True)

    domain: str
    domain_type: str | None = None
    organization: str
    suborganization: str | None = None
    city: str | None = None
    state: str | None = None


def _state_names() -> dict[str, str]:
    return {entry["stusps"]: entry["name"] for entry in load_state_code_lookup()}


def _words(text: str) -> str:
    text = _APOSTROPHES.sub("", text.casefold().replace("&", " and "))
    return _NOT_ALPHANUMERIC.sub(" ", text).strip()


def normalize_organization(name: str, state: str, state_name: str | None = None) -> str:
    """``name`` in lowercase words, without punctuation or a trailing state name or code.

    "City of Sausalito, California" and "City of Belton, TX" become "city of
    sausalito" and "city of belton". A name that ends in "of" plus the state
    ("Government of the District of Columbia") keeps it.
    """
    words = _words(name)
    if state_name is None:
        state_name = _state_names().get(state.upper())
    for suffix in (_words(state_name) if state_name else None, state.casefold()):
        if not suffix or not words.endswith(f" {suffix}"):
            continue
        rest = words[: -len(suffix) - 1].strip()
        if rest and rest.rsplit(" ", 1)[-1] not in _JOINING_WORDS:
            return rest
    return words


class DotgovRegistry(BaseModel):
    """The registry's domains."""

    model_config = ConfigDict(frozen=True)

    entries: list[DotgovEntry] = []

    @cached_property
    def _by_name(self) -> dict[tuple[str, str], list[str]]:
        names = _state_names()
        index: dict[tuple[str, str], list[str]] = {}
        for entry in self.entries:
            if not entry.state:
                continue
            state = entry.state.upper()
            key = (state, normalize_organization(entry.organization, state, names.get(state)))
            index.setdefault(key, []).append(entry.domain)
        return index

    def candidates(self, state: str, names: Iterable[str]) -> list[str]:
        """Domains registered in ``state`` whose organization name matches one of ``names``."""
        state = state.upper()
        state_name = _state_names().get(state)
        wanted = {normalize_organization(name, state, state_name) for name in names}
        return sorted(
            {domain for name in wanted for domain in self._by_name.get((state, name), [])}
        )


def dotgov_spec() -> SnapshotSpec:
    """Snapshot spec for the registry's ``current-full.csv``."""
    return SnapshotSpec(
        source=SOURCE,
        source_name=SOURCE_NAME,
        dataset=DATASET,
        release=RELEASE,
        filename=FILENAME,
        url=URL,
    )


async def fetch_dotgov(
    store: SnapshotStore,
    downloader: AsyncDownloader,
    *,
    retrieved_at: datetime,
    refresh: bool = False,
) -> Snapshot:
    return await store.fetch(
        dotgov_spec(), downloader, retrieved_at=retrieved_at, refresh=refresh
    )


def _value(row: dict[str, str | None], column: str) -> str | None:
    value = (row.get(column) or "").strip()
    return value or None


def parse_dotgov(text: str) -> DotgovRegistry:
    """Read the registry CSV (header row included)."""
    entries = []
    for row in csv.DictReader(io.StringIO(text, newline="")):
        domain = _value(row, "Domain name")
        organization = _value(row, "Organization name")
        if domain is None or organization is None:
            continue
        entries.append(
            DotgovEntry(
                domain=domain.lower(),
                domain_type=_value(row, "Domain type"),
                organization=organization,
                suborganization=_value(row, "Suborganization name"),
                city=_value(row, "City"),
                state=_value(row, "State"),
            )
        )
    logger.info("dotgov registry parsed", extra={"entries": len(entries)})
    return DotgovRegistry(entries=entries)


def parse_snapshot(snapshot: Snapshot) -> DotgovRegistry:
    """Read the registry snapshot."""
    return parse_dotgov(snapshot.read_text(encoding="utf-8-sig"))
