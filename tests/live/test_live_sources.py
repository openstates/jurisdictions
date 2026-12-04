"""Live-source refresh checks: the real upstream sources still match our fixtures.

Every other test runs offline against snapshots under ``tests/fixtures/``.
These tests download the real files through the same source adapters and
check that

- each source still downloads and parses with its adapter, and
- every record in the checked-in fixtures still exists upstream.

A failure here means an upstream source moved, changed format, or dropped a
record the fixtures depend on. It is a signal to review the source adapter
and the fixtures, not a reason to edit ``tests/sample_output/``.

They are marked ``live``: skipped unless pytest runs with ``--run-live``, and
run by the scheduled "Live sources" workflow, never by PR CI.
"""

from __future__ import annotations

import asyncio
import csv
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from src.init_migration.downloader import AsyncDownloader
from src.sources import census_governments, census_gus, census_tiger, ocd_master
from src.sources.government_units import GovernmentKind
from src.sources.snapshot import Snapshot, SnapshotSpec, SnapshotStore, load_snapshot

pytestmark = pytest.mark.live

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
GUS_YEAR = 2026
COG_YEAR = 2022
TIGER_YEAR = 2025
TIMEOUT = httpx.Timeout(120.0)

# Fixture rows that are deliberately not in the upstream source. Each needs a
# reason; any other fixture id missing upstream fails the test.
KNOWN_NOT_UPSTREAM = {
    "ocd-division/country:us/state:ca/county:marin/cdp:marin_city": (
        "golden Marin City CDP id; the OCD master list has no cdp: row for it, "
        "so the pipeline quarantines it (docs/rework/golden_input_mapping.md)"
    ),
}


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> SnapshotStore:
    """One download cache per module, so each file is fetched once."""
    return SnapshotStore(tmp_path_factory.mktemp("live_raw"))


def fetch(store: SnapshotStore, spec: SnapshotSpec) -> Snapshot:
    async def _fetch() -> Snapshot:
        async with AsyncDownloader() as downloader:
            return await store.fetch(
                spec, downloader, retrieved_at=datetime.now(timezone.utc)
            )

    return asyncio.run(_fetch())


def fixture_census_ids(adapter, directory: str, pattern: str) -> dict[str, set[str]]:
    """Census ids the adapter accepts in each fixture sheet under ``directory``.

    Rows the adapter rejects (the fixtures' deliberate malformed rows) are
    left out: they have no upstream counterpart by design.
    """
    ids = {}
    for path in sorted((FIXTURES / directory).glob(pattern)):
        kind = next(k for k in GovernmentKind if path.stem.endswith(k.value))
        result = adapter.parse_sheet_snapshot(load_snapshot(path), kind)
        ids[path.name] = {record.census_id for record in result.records}
    assert ids, f"no fixtures match {directory}/{pattern}"
    return ids


def assert_fixture_ids_upstream(
    fixtures: dict[str, set[str]], upstream: set[str], label: str
):
    missing = {}
    for name, ids in fixtures.items():
        gone = sorted(ids - upstream - KNOWN_NOT_UPSTREAM.keys())
        if gone:
            missing[name] = gone
    assert not missing, f"fixture records no longer in {label}: {missing}"


# --- Census Government Units -------------------------------------------------


def test_annual_government_units_listing_still_parses_and_has_fixture_ids(store):
    snapshot = fetch(store, census_gus.government_units_spec(GUS_YEAR))
    result = census_gus.parse_snapshot(snapshot)

    assert census_gus.governments(result), "no governments parsed"
    upstream = {record.census_id for record in result.records}
    assert_fixture_ids_upstream(
        fixture_census_ids(census_gus, "census_gus", f"gov_units_{GUS_YEAR}_*.csv"),
        upstream,
        f"the {GUS_YEAR} Government Units listing",
    )


def test_census_of_governments_listing_still_parses_and_has_fixture_ids(store):
    snapshot = fetch(store, census_governments.census_of_governments_spec(COG_YEAR))
    result = census_governments.parse_snapshot(snapshot)

    assert result.records, "no governments parsed"
    upstream = {record.census_id for record in result.records}
    assert_fixture_ids_upstream(
        fixture_census_ids(
            census_governments, "census_governments", f"govt_units_{COG_YEAR}_*.csv"
        ),
        upstream,
        f"the {COG_YEAR} Census of Governments listing",
    )


# --- OCD master ----------------------------------------------------------------


def test_ocd_master_still_parses_and_has_fixture_ids(store):
    snapshot = fetch(store, ocd_master.master_spec())
    entries, errors = ocd_master.parse_master_csv(snapshot.read_text())

    assert entries, "no OCD ids parsed"
    assert not [e for e in errors if e.reason == "missing id column"], errors[:5]

    fixture = FIXTURES / "ocd_master" / "country-us.csv"
    with fixture.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fixture_columns = list(reader.fieldnames or [])
        fixture_ids = {row["id"] for row in reader}

    upstream_columns = next(csv.reader([snapshot.read_text().splitlines()[0]]))
    assert set(fixture_columns) <= set(upstream_columns), (
        f"upstream header dropped {sorted(set(fixture_columns) - set(upstream_columns))}"
    )
    assert_fixture_ids_upstream(
        {fixture.name: fixture_ids},
        {entry.ocdid for entry in entries},
        "the OCD master list",
    )


# --- TIGER ---------------------------------------------------------------------


@pytest.fixture(scope="module")
def tiger_config() -> census_tiger.TigerConfig:
    return census_tiger.load_tiger_config()


def test_every_tiger_line_layer_is_published(tiger_config):
    """Each configured layer's file exists (California for per-state layers)."""
    missing = []
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        for key, layer in tiger_config.layers.items():
            state = "06" if layer.tiger_line.scope == "state" else None
            url = census_tiger.tiger_line_url(tiger_config, key, TIGER_YEAR, state)
            response = client.head(url)
            if response.status_code != 200:
                missing.append((key, response.status_code, url))
    assert not missing, f"TIGER/Line files not published: {missing}"


@pytest.mark.parametrize(
    ("layer_key", "state_fips", "fixture"),
    [
        ("state", None, f"tl_{TIGER_YEAR}_us_state.csv"),
        ("place", "06", f"tl_{TIGER_YEAR}_place.csv"),
    ],
)
def test_tiger_line_file_still_parses_and_has_fixture_geoids(
    store, tiger_config, layer_key, state_fips, fixture
):
    spec = census_tiger.tiger_line_spec(tiger_config, layer_key, TIGER_YEAR, state_fips)
    result = census_tiger.parse_snapshot(fetch(store, spec), tiger_config, layer_key)

    assert result.records, f"no records parsed from {spec.filename}"
    with (FIXTURES / "tiger" / fixture).open(newline="") as handle:
        geoids = {
            row["GEOID"]
            for row in csv.DictReader(handle)
            if state_fips is None or row["STATEFP"] == state_fips
        }
    assert geoids, f"{fixture} has no rows for state {state_fips}"
    assert_fixture_ids_upstream(
        {fixture: geoids},
        {record.geoid for record in result.records},
        spec.filename,
    )


@pytest.mark.parametrize(
    ("layer_key", "geoid"),
    [
        ("place", "0670364"),  # Sausalito city, CA
        ("census_designated_place", "0645820"),  # Marin City CDP, CA
        ("county", "06041"),  # Marin County, CA
    ],
)
def test_tigerweb_query_returns_the_golden_boundary(tiger_config, layer_key, geoid):
    url = census_tiger.tigerweb_query_url(tiger_config, layer_key, geoid)
    with httpx.Client(timeout=TIMEOUT, follow_redirects=True) as client:
        response = client.get(url)
    response.raise_for_status()

    features = response.json().get("features", [])
    assert [f["properties"]["GEOID"] for f in features] == [geoid], url
    assert features[0]["geometry"], f"no geometry returned for {geoid}"
