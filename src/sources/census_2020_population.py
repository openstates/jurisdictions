"""2020 decennial census population counts for Census places.

The source is the ``POP100`` attribute of the TIGERweb ``tigerWMS_Census2020``
place layers (Incorporated Places and Census Designated Places). It supplies a
population for a place the Census government units listings do not cover,
such as a statistical CDP. The count describes Census Day, April 1, 2020.
"""

from __future__ import annotations

import csv
import io
from logging import getLogger

from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.sources.snapshot import Snapshot, source_from_snapshot

logger = getLogger(__name__)

CENSUS_DAY = "2020-04-01"
POPULATION_FIELD = "metadata.population"
SLUG = "census_2020_place_population"


class DecennialPopulationTable(BaseModel):
    """POP100 by place GEOID, with the provenance of the snapshot it came from."""

    model_config = ConfigDict(frozen=True)

    counts: dict[str, int]
    source: Source

    def pop100(self, geoid: str) -> int | None:
        return self.counts.get(geoid)


def parse_csv_snapshot(snapshot: Snapshot) -> DecennialPopulationTable:
    """Read a ``GEOID,…,POP100`` excerpt. Malformed or duplicate rows raise."""
    counts: dict[str, int] = {}
    reader = csv.DictReader(io.StringIO(snapshot.read_text()))
    for line, row in enumerate(reader, start=2):
        geoid = (row.get("GEOID") or "").strip()
        raw = (row.get("POP100") or "").strip()
        if not geoid.isdigit():
            raise ValueError(f"{snapshot.path.name}:{line}: GEOID {geoid!r} is not numeric")
        if not raw.isdigit():
            raise ValueError(f"{snapshot.path.name}:{line}: POP100 {raw!r} is not an integer")
        if geoid in counts:
            raise ValueError(f"{snapshot.path.name}:{line}: duplicate GEOID {geoid}")
        counts[geoid] = int(raw)

    logger.info(
        "decennial population parsed",
        extra={"file": snapshot.path.name, "places": len(counts)},
    )
    return DecennialPopulationTable(
        counts=counts,
        source=source_from_snapshot(
            snapshot.metadata,
            slug=SLUG,
            source_description="2020 decennial census count (POP100), Census Day 2020-04-01",
        ),
    )
