"""
School district websites from the NCES Common Core of Data LEA directory.

The directory has one row per local education agency, keyed by its
seven-digit NCES ``LEAID`` (state FIPS code and agency number), with the
agency's ``WEBSITE`` and its state's own id for it, ``ST_LEAID`` (as
published: ``TX-227901``). A TIGER/Line school district's GEOID is the same
seven digits, so a district's website and state id are found by identifier. The snapshot is a
zip holding the directory as CSV (and as SAS); a fixture may be the CSV
itself.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from logging import getLogger

from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.sources.snapshot import Snapshot, SnapshotSpec, source_from_snapshot

logger = getLogger(__name__)

LEA_DIRECTORY_SOURCE = "nces_ccd"
LEA_DIRECTORY_SOURCE_NAME = "NCES Common Core of Data"
LEA_DIRECTORY_DATASET = "Local Education Agency (School District) Universe Survey, Directory"
LEA_DIRECTORY_RELEASE = "2024-2025"
LEA_DIRECTORY_URL = "https://nces.ed.gov/ccd/Data/zip/ccd_lea_029_2425_w_1a_073025.zip"

_LEAID = re.compile(r"^\d{7}$")


class LeaDirectoryRowError(BaseModel):
    """A directory row that could not be read."""

    model_config = ConfigDict(frozen=True)

    file: str
    line: int
    key: str
    reason: str


class LeaDirectoryEntry(BaseModel):
    """One school district's directory row: its NCES id, name, website and state id."""

    model_config = ConfigDict(frozen=True)

    leaid: str
    name: str
    website: str | None = None
    st_leaid: str | None = None


class LeaDirectory(BaseModel):
    """Directory entries keyed by ``LEAID``, with the rows that could not be read."""

    model_config = ConfigDict(frozen=True)

    entries: dict[str, LeaDirectoryEntry] = {}
    errors: list[LeaDirectoryRowError] = []
    source: Source | None = None

    def entry_for(self, leaid: str) -> LeaDirectoryEntry | None:
        return self.entries.get(leaid)


def lea_directory_spec() -> SnapshotSpec:
    """Snapshot spec for the 2024-25 LEA directory."""
    return SnapshotSpec(
        source=LEA_DIRECTORY_SOURCE,
        source_name=LEA_DIRECTORY_SOURCE_NAME,
        dataset=LEA_DIRECTORY_DATASET,
        release=LEA_DIRECTORY_RELEASE,
        filename=LEA_DIRECTORY_URL.rsplit("/", 1)[-1],
        url=LEA_DIRECTORY_URL,
    )


def parse_lea_directory(text: str, file: str, source: Source | None = None) -> LeaDirectory:
    """Read the directory CSV (header row included)."""
    entries: dict[str, LeaDirectoryEntry] = {}
    errors: list[LeaDirectoryRowError] = []
    reader = csv.DictReader(io.StringIO(text, newline=""))
    for line, row in enumerate(reader, start=2):
        leaid = (row.get("LEAID") or "").strip()
        if not _LEAID.match(leaid):
            errors.append(
                LeaDirectoryRowError(
                    file=file, line=line, key=leaid, reason=f"LEAID is malformed: {leaid!r}"
                )
            )
            continue
        website = (row.get("WEBSITE") or "").strip()
        st_leaid = (row.get("ST_LEAID") or "").strip()
        entries[leaid] = LeaDirectoryEntry(
            leaid=leaid,
            name=(row.get("LEA_NAME") or "").strip(),
            website=website or None,
            st_leaid=st_leaid or None,
        )
    logger.info(
        "lea directory parsed",
        extra={"lea_directory_file": file, "entries": len(entries), "errors": len(errors)},
    )
    return LeaDirectory(entries=entries, errors=errors, source=source)


def _csv_text(snapshot: Snapshot) -> tuple[str, str]:
    if snapshot.path.suffix.lower() != ".zip":
        return snapshot.read_text(encoding="utf-8-sig"), snapshot.path.name
    with zipfile.ZipFile(snapshot.path) as archive:
        [member] = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        return archive.read(member).decode("utf-8-sig"), member


def lea_directory_slug(release: str) -> str:
    """The directory source's slug, e.g. ``nces_ccd_lea_2024_2025``."""
    return f"nces_ccd_lea_{release.replace('-', '_')}"


def parse_snapshot(snapshot: Snapshot) -> LeaDirectory:
    """Read the directory snapshot, citing it as the source."""
    text, file = _csv_text(snapshot)
    source = source_from_snapshot(
        snapshot.metadata, slug=lea_directory_slug(snapshot.metadata.release)
    )
    return parse_lea_directory(text, file, source=source)
