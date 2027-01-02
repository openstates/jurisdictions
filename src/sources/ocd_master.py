"""
Open Civic Data division-id corpus as an in-memory exact-lookup index.

The national ``country-us.csv`` is the canonical roster of OCD Division
identifiers. Per-state ``state-<st>-local_gov.csv`` files list the local
governments each state file claims; they are loaded alongside the master
so a caller can see which local ids the master lacks.

Membership is an exact string match on the id. Fuzzy suggestions exist for
human review only and are returned by a separate call that never feeds
membership.

Some master ids are aliases: their ``sameAs`` column names the canonical id
for the same division, as ``place:san_francisco`` names
``county:san_francisco``. Upstream keeps these in
``identifiers/country-us/aliases.csv`` and compiles them into the master.
Local alias entries (``src/sources/ocd_aliases.py``) mark further aliases
the same way.

A ``sameAs`` between a state House district and a state Senate district, as
``state:az/sldl:1`` names ``state:az/sldu:1``, is not an alias: the two are
districts of different chambers with the same boundaries, and each is its
own division. They are coterminous (``OCDMasterIndex.coterminous_of``).

Upstream's ``corrections/country-us.csv`` maps ids that were never valid,
such as ``place:st._helens``, to the id they should have been. A correction
lets a lookup by the invalid id find the roster entry; the invalid id is not
an alias and is never written to a Division.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from logging import getLogger

from pydantic import BaseModel, ConfigDict
from rapidfuzz import fuzz

from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.source import SourceType
from src.errors import OCDIdParsingError
from src.models.shared.source import Source
from src.sources.downloader import AsyncDownloader
from src.sources.ocd_aliases import OCDAlias
from src.sources.ocd_master_overrides import (
    CENSUS_GEOID,
    VALID_FROM,
    VALID_THROUGH,
    OCDMasterOverride,
    OverrideAction,
    redundancy,
)
from src.sources.snapshot import (
    Snapshot,
    SnapshotMetadata,
    SnapshotSpec,
    SnapshotStore,
    source_from_snapshot,
)

logger = getLogger(__name__)

SOURCE = "ocd_master"
SOURCE_NAME = "Open Civic Data"
SLUG = "ocd_division_ids"
DATASET_MASTER = "ocd-division-ids/identifiers/country-us.csv"
DATASET_LOCAL = "ocd-division-ids/identifiers/country-us/state-{state}-local_gov.csv"
DEFAULT_RELEASE = "master"
RAW_BASE = "https://raw.githubusercontent.com/opencivicdata/ocd-division-ids/master/identifiers"
MASTER_PATH = "country-us.csv"
LOCAL_TEMPLATE = "country-us/state-{state}-local_gov.csv"
MASTER_FILENAME = MASTER_PATH
LOCAL_FILENAME = "state-{state}-local_gov.csv"
LOCAL_COLUMNS = ("id", "name")
# The canonical id an alias names. Upstream compiles it into the master from
# identifiers/country-us/aliases.csv.
SAME_AS = "sameAs"
DATASET_CORRECTIONS = "ocd-division-ids/corrections/country-us.csv"
CORRECTIONS_FILENAME = "corrections-country-us.csv"
CORRECTIONS_URL = (
    "https://raw.githubusercontent.com/opencivicdata/ocd-division-ids"
    "/master/corrections/country-us.csv"
)


def master_url() -> str:
    return f"{RAW_BASE}/{MASTER_PATH}"


def local_url(state: str) -> str:
    return f"{RAW_BASE}/{LOCAL_TEMPLATE.format(state=state.lower())}"


def master_spec(release: str = DEFAULT_RELEASE) -> SnapshotSpec:
    """Snapshot spec for the national master CSV at ``release`` (a git ref)."""
    return SnapshotSpec(
        source=SOURCE,
        source_name=SOURCE_NAME,
        dataset=DATASET_MASTER,
        release=release,
        filename=MASTER_FILENAME,
        url=master_url(),
    )


def local_spec(state: str, release: str = DEFAULT_RELEASE) -> SnapshotSpec:
    """Snapshot spec for one state's local-government CSV."""
    state = state.lower()
    return SnapshotSpec(
        source=SOURCE,
        source_name=SOURCE_NAME,
        dataset=DATASET_LOCAL.format(state=state),
        release=release,
        filename=LOCAL_FILENAME.format(state=state),
        url=local_url(state),
    )


def corrections_spec(release: str = DEFAULT_RELEASE) -> SnapshotSpec:
    """Snapshot spec for the national corrections CSV."""
    return SnapshotSpec(
        source=SOURCE,
        source_name=SOURCE_NAME,
        dataset=DATASET_CORRECTIONS,
        release=release,
        filename=CORRECTIONS_FILENAME,
        url=CORRECTIONS_URL,
    )


async def fetch_corrections(
    store: SnapshotStore,
    downloader: AsyncDownloader,
    *,
    retrieved_at: datetime,
    release: str = DEFAULT_RELEASE,
    refresh: bool = False,
) -> Snapshot:
    return await store.fetch(
        corrections_spec(release), downloader, retrieved_at=retrieved_at, refresh=refresh
    )


async def fetch_master(
    store: SnapshotStore,
    downloader: AsyncDownloader,
    *,
    retrieved_at: datetime,
    release: str = DEFAULT_RELEASE,
    refresh: bool = False,
) -> Snapshot:
    return await store.fetch(
        master_spec(release), downloader, retrieved_at=retrieved_at, refresh=refresh
    )


async def fetch_local(
    store: SnapshotStore,
    downloader: AsyncDownloader,
    state: str,
    *,
    retrieved_at: datetime,
    release: str = DEFAULT_RELEASE,
    refresh: bool = False,
) -> Snapshot:
    return await store.fetch(
        local_spec(state, release),
        downloader,
        retrieved_at=retrieved_at,
        refresh=refresh,
    )


@dataclass(frozen=True, slots=True)
class OCDMasterEntry:
    """One master row: the id, its upstream name, the parsed id, other columns."""

    ocdid: str
    name: str
    parsed: OCDIdParsed
    attributes: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class OCDRowError:
    """A row that could not be indexed, kept so nothing is dropped silently."""

    file: str
    line: int
    raw_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class Suggestion:
    """A near match offered for human review. Never a membership result."""

    ocdid: str
    name: str
    score: float


class OCDCorrection(BaseModel):
    """An id that was never valid, the id it should have been, and why."""

    model_config = ConfigDict(frozen=True)

    incorrect: str
    correct: str
    note: str = ""


def _parse(
    raw_id: str, file: str, line: int, errors: list[OCDRowError]
) -> OCDIdParsed | None:
    try:
        return OCDIdParsed.parse_ocdid(raw_id)
    except OCDIdParsingError as error:
        errors.append(
            OCDRowError(file=file, line=line, raw_id=raw_id, reason=str(error.message))
        )
        return None


def parse_master_csv(
    text: str, file: str = MASTER_FILENAME
) -> tuple[list[OCDMasterEntry], list[OCDRowError]]:
    """Parse the master CSV (upstream header) into entries and row errors."""
    entries: list[OCDMasterEntry] = []
    errors: list[OCDRowError] = []
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None or "id" not in reader.fieldnames:
        errors.append(
            OCDRowError(file=file, line=1, raw_id="", reason="missing id column")
        )
        return entries, errors
    for row in reader:
        line = reader.line_num
        raw_id = (row.get("id") or "").strip()
        if not raw_id:
            errors.append(
                OCDRowError(file=file, line=line, raw_id="", reason="empty id")
            )
            continue
        parsed = _parse(raw_id, file, line, errors)
        if parsed is None:
            continue
        attributes = {
            key: (value or "")
            for key, value in row.items()
            if key not in ("id", "name") and key is not None
        }
        entries.append(
            OCDMasterEntry(
                ocdid=raw_id,
                name=(row.get("name") or "").strip(),
                parsed=parsed,
                attributes=attributes,
            )
        )
    return entries, errors


def parse_local_csv(
    text: str, file: str
) -> tuple[list[tuple[str, str]], list[OCDRowError]]:
    """Parse a headerless ``id,name`` state file into (id, name) pairs."""
    rows: list[tuple[str, str]] = []
    errors: list[OCDRowError] = []
    reader = csv.reader(io.StringIO(text, newline=""))
    for line, record in enumerate(reader, start=1):
        if not record or not any(cell.strip() for cell in record):
            continue
        raw_id = record[0].strip()
        name = record[1].strip() if len(record) > 1 else ""
        if _parse(raw_id, file, line, errors) is None:
            continue
        rows.append((raw_id, name))
    return rows, errors


def _chamber(parsed: OCDIdParsed) -> str | None:
    """``sldl`` for a state House district, ``sldu`` for a Senate district."""
    segments = parsed.model_extra or {}
    for chamber in ("sldl", "sldu"):
        if segments.get(chamber) is not None:
            return chamber
    return None


def _chamber_pair(first: OCDIdParsed, second: OCDIdParsed) -> bool:
    """Whether one id is a state House district and the other a Senate district."""
    return {_chamber(first), _chamber(second)} == {"sldl", "sldu"}


def parse_corrections_csv(
    text: str, file: str = CORRECTIONS_FILENAME
) -> tuple[list[OCDCorrection], list[OCDRowError]]:
    """Parse the corrections CSV (``incorrectId,id,note``).

    Only the correct id is parsed: the incorrect one was never a valid id.
    """
    corrections: list[OCDCorrection] = []
    errors: list[OCDRowError] = []
    reader = csv.DictReader(io.StringIO(text, newline=""))
    for row in reader:
        line = reader.line_num
        incorrect = (row.get("incorrectId") or "").strip()
        correct = (row.get("id") or "").strip()
        if not incorrect:
            errors.append(
                OCDRowError(file=file, line=line, raw_id="", reason="empty incorrectId")
            )
            continue
        if _parse(correct, file, line, errors) is None:
            continue
        corrections.append(
            OCDCorrection(
                incorrect=incorrect,
                correct=correct,
                note=(row.get("note") or "").strip(),
            )
        )
    return corrections, errors


def apply_overrides(
    entries: Iterable[OCDMasterEntry], overrides: Iterable[OCDMasterOverride]
) -> list[OCDMasterEntry]:
    """Apply local roster corrections to parsed master entries.

    A retire sets the entry's ``validThrough``; an add appends a new entry.
    An override upstream no longer needs is skipped with a warning.
    """
    by_id = {entry.ocdid: entry for entry in entries}
    for override in overrides:
        current = by_id.get(override.ocdid)
        reason = redundancy(override, current.attributes if current else None)
        if reason is not None:
            logger.warning(
                "ocd master override redundant",
                extra={
                    "ocdid": override.ocdid,
                    "redundancy": reason,
                    "tracking_issue": str(override.tracking_issue),
                },
            )
            continue
        if override.action is OverrideAction.RETIRE and current is not None:
            by_id[override.ocdid] = replace(
                current,
                attributes={
                    **current.attributes,
                    VALID_THROUGH: override.valid_through.isoformat(),
                },
            )
        elif override.action is OverrideAction.ADD:
            by_id[override.ocdid] = OCDMasterEntry(
                ocdid=override.ocdid,
                name=override.name or "",
                parsed=OCDIdParsed.parse_ocdid(override.ocdid),
                attributes={
                    CENSUS_GEOID: override.census_geoid or "",
                    VALID_FROM: (
                        override.valid_from.isoformat() if override.valid_from else ""
                    ),
                },
            )
        logger.info(
            "ocd master override applied",
            extra={"ocdid": override.ocdid, "action": override.action.value},
        )
    return list(by_id.values())


class OCDMasterIndex:
    """Exact membership over the master roster, with optional local files."""

    def __init__(
        self,
        entries: Iterable[OCDMasterEntry],
        *,
        metadata: SnapshotMetadata,
        errors: Iterable[OCDRowError] = (),
        local: Mapping[str, Iterable[str]] | None = None,
        aliases: Iterable[OCDAlias] = (),
        corrections: Iterable[OCDCorrection] = (),
    ) -> None:
        self._entries: dict[str, OCDMasterEntry] = {}
        for entry in entries:
            self._entries.setdefault(entry.ocdid, entry)
        self._by_census_geoid: dict[str, list[OCDMasterEntry]] = {}
        for entry in self._entries.values():
            geoid = (entry.attributes.get(CENSUS_GEOID) or "").strip()
            if geoid:
                self._by_census_geoid.setdefault(geoid, []).append(entry)
        self.metadata = metadata
        self.errors: list[OCDRowError] = list(errors)
        self._local: dict[str, frozenset[str]] = {
            state.lower(): frozenset(ids) for state, ids in (local or {}).items()
        }
        self._local_aliases: dict[str, OCDAlias] = {}
        for alias in aliases:
            reason = None
            if alias.alias not in self._entries or alias.canonical not in self._entries:
                reason = "not_in_roster"
            elif self._upstream_same_as(alias.alias) is not None:
                reason = "upstream_alias"
            if reason is not None:
                logger.warning(
                    "ocd alias skipped",
                    extra={
                        "alias": alias.alias,
                        "canonical": alias.canonical,
                        "reason": reason,
                    },
                )
                continue
            self._local_aliases[alias.alias] = alias
        self._coterminous: dict[str, list[str]] = {}
        for entry in self._entries.values():
            other = self._upstream_same_as(entry.ocdid)
            if other is not None and self._is_chamber_pair(entry.ocdid):
                self._coterminous.setdefault(entry.ocdid, []).append(other)
                self._coterminous.setdefault(other, []).append(entry.ocdid)
        for districts in self._coterminous.values():
            districts.sort()
        self._aliases: dict[str, list[str]] = {}
        for entry in self._entries.values():
            canonical = self.same_as(entry.ocdid)
            if canonical is not None:
                self._aliases.setdefault(canonical, []).append(entry.ocdid)
        for names in self._aliases.values():
            names.sort()
        self._corrections: dict[str, str] = {}
        for correction in corrections:
            if correction.correct not in self._entries:
                logger.warning(
                    "ocd correction skipped",
                    extra={
                        "incorrect": correction.incorrect,
                        "correct": correction.correct,
                        "reason": "not_in_roster",
                    },
                )
                continue
            self._corrections[correction.incorrect] = correction.correct

    @classmethod
    def from_snapshots(
        cls,
        master: Snapshot,
        local: Mapping[str, Snapshot] | None = None,
        overrides: Iterable[OCDMasterOverride] = (),
        aliases: Iterable[OCDAlias] = (),
        corrections: Snapshot | None = None,
    ) -> OCDMasterIndex:
        """Build the index from a master snapshot and per-state local snapshots.

        ``overrides`` are applied to the master entries; see
        ``apply_overrides``. ``aliases`` are local alias entries; one whose
        ids are not both in the roster, or whose alias upstream already
        marks, is skipped with a warning. ``corrections`` is the corrections
        snapshot; a correction to an id missing from the roster is skipped
        with a warning.
        """
        entries, errors = parse_master_csv(master.read_text(), master.path.name)
        entries = apply_overrides(entries, overrides)
        parsed_corrections: list[OCDCorrection] = []
        if corrections is not None:
            parsed_corrections, correction_errors = parse_corrections_csv(
                corrections.read_text(), corrections.path.name
            )
            errors.extend(correction_errors)
        local_ids: dict[str, list[str]] = {}
        for state, snapshot in (local or {}).items():
            rows, local_errors = parse_local_csv(
                snapshot.read_text(), snapshot.path.name
            )
            errors.extend(local_errors)
            local_ids[state.lower()] = [ocdid for ocdid, _ in rows]
        logger.info(
            "ocd master index loaded",
            extra={
                "entries": len(entries),
                "row_errors": len(errors),
                "local_states": sorted(local_ids),
                "release": master.metadata.release,
            },
        )
        return cls(
            entries,
            metadata=master.metadata,
            errors=errors,
            local=local_ids,
            aliases=aliases,
            corrections=parsed_corrections,
        )

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[OCDMasterEntry]:
        return iter(self._entries.values())

    def __contains__(self, ocdid: object) -> bool:
        return ocdid in self._entries

    def contains(self, ocdid: str) -> bool:
        """Exact membership: the string is a master id, character for character."""
        return ocdid in self._entries

    def get(self, ocdid: str) -> OCDMasterEntry | None:
        return self._entries.get(ocdid)

    def by_census_geoid(self, geoid: str) -> list[OCDMasterEntry]:
        """The entries whose ``census_geoid`` is ``geoid``, exactly as the roster writes it."""
        return list(self._by_census_geoid.get(geoid, []))

    def _upstream_same_as(self, ocdid: str) -> str | None:
        entry = self._entries.get(ocdid)
        if entry is None:
            return None
        return (entry.attributes.get(SAME_AS) or "").strip() or None

    def _is_chamber_pair(self, ocdid: str) -> bool:
        """Whether ``ocdid``'s ``sameAs`` pairs a House and a Senate district."""
        entry = self._entries.get(ocdid)
        other = self._upstream_same_as(ocdid)
        if entry is None or other is None:
            return False
        try:
            other_parsed = OCDIdParsed.parse_ocdid(other)
        except OCDIdParsingError:
            return False
        return _chamber_pair(entry.parsed, other_parsed)

    def same_as(self, ocdid: str) -> str | None:
        """The canonical id an alias names; None for any other id.

        An alias is marked by its ``sameAs``, or by a local alias entry. A
        ``sameAs`` that pairs a House and a Senate district marks coterminous
        districts, not an alias.
        """
        upstream = self._upstream_same_as(ocdid)
        if upstream is not None:
            return None if self._is_chamber_pair(ocdid) else upstream
        local = self._local_aliases.get(ocdid)
        return local.canonical if local is not None else None

    def coterminous_of(self, ocdid: str) -> list[str]:
        """The districts of the other chamber with the same boundaries, sorted."""
        return list(self._coterminous.get(ocdid, []))

    def corrected(self, ocdid: str) -> str | None:
        """The roster id an invalid id was corrected to; None for any other id."""
        return self._corrections.get(ocdid)

    def aliases_of(self, ocdid: str) -> list[str]:
        """The aliases that name ``ocdid``, sorted."""
        return list(self._aliases.get(ocdid, []))

    def alias_sources(self, ocdid: str) -> list[Source]:
        """The sources for the aliases of ``ocdid``: the roster, then local entries."""
        aliases = self.aliases_of(ocdid)
        sources = [self.source()] if any(
            self._upstream_same_as(alias) for alias in aliases
        ) else []
        for alias in aliases:
            local = self._local_aliases.get(alias)
            if local is not None and local.source not in sources:
                sources.append(local.source)
        return sources

    def local_states(self) -> list[str]:
        return sorted(self._local)

    def local_ids(self, state: str) -> frozenset[str]:
        return self._local.get(state.lower(), frozenset())

    def local_orphans(self, state: str) -> list[str]:
        """Ids in the state's local file that the master does not contain."""
        return sorted(
            ocdid for ocdid in self.local_ids(state) if ocdid not in self._entries
        )

    def place_names_by_state(self) -> dict[str, set[str]]:
        """Lowercased upstream names of ``place:`` ids, grouped by state."""
        by_state: dict[str, set[str]] = {}
        for entry in self._entries.values():
            if entry.parsed.place and entry.parsed.state:
                by_state.setdefault(entry.parsed.state, set()).add(entry.name.lower())
        return by_state

    def suggest(
        self, ocdid: str, *, limit: int = 5, min_score: float = 80.0
    ) -> list[Suggestion]:
        """Near matches for review, best first. Independent of membership.

        Candidates are narrowed to the query's state when the query parses
        with one; otherwise every master id is scored.
        """
        state: str | None = None
        try:
            state = OCDIdParsed.parse_ocdid(ocdid).state
        except OCDIdParsingError:
            state = None
        candidates = (
            entry
            for entry in self._entries.values()
            if state is None or entry.parsed.state == state
        )
        scored = [
            Suggestion(ocdid=entry.ocdid, name=entry.name, score=score)
            for entry in candidates
            if (score := float(fuzz.ratio(ocdid, entry.ocdid))) >= min_score
        ]
        scored.sort(key=lambda suggestion: (-suggestion.score, suggestion.ocdid))
        return scored[:limit]

    def source(
        self,
        *,
        source_type: SourceType = SourceType.SCRAPED,
        source_description: str | None = None,
    ) -> Source:
        """Provenance for values taken from this roster."""
        return source_from_snapshot(
            self.metadata,
            slug=SLUG,
            source_type=source_type,
            source_description=source_description,
        )
