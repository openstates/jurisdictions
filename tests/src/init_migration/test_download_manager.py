"""Tests for DownloadManager — URL building and DuckDB loading."""

import duckdb
import httpx
import pytest

from src.init_migration.download_manager import DownloadManager
from src.sources.ocd_master_overrides import OCDMasterOverride, load_overrides

# --- URL Building ---


def test_build_master_url():
    """Master URL should point to country-us.csv on GitHub raw."""
    dm = DownloadManager(states=["wa"])
    url = dm.master_url()
    assert "country-us.csv" in url
    assert "raw.githubusercontent.com" in url or "api.github.com" in url


def test_build_local_urls_single_state():
    """Local URL for one state should contain the lowercased state code."""
    dm = DownloadManager(states=["WA"])
    urls = dm.local_urls()
    assert len(urls) == 1
    assert "state-wa-local_gov.csv" in urls[0]


def test_build_local_urls_multiple_states():
    """Local URLs for multiple states should produce one URL per state."""
    dm = DownloadManager(states=["wa", "tx", "oh"])
    urls = dm.local_urls()
    assert len(urls) == 3


def test_all_urls_includes_master_plus_locals():
    """all_urls() should return master + all local URLs."""
    dm = DownloadManager(states=["wa", "tx"])
    urls = dm.all_urls()
    assert len(urls) == 3  # 1 master + 2 local


# --- DuckDB Loading ---


def test_load_master_csv_to_duckdb(tmp_path):
    """Loading master CSV bytes should create master_ocdids table in DuckDB."""
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["wa"], db_path=db_path)

    csv_bytes = b"id,name\nocd-division/country:us/state:wa/place:seattle,Seattle\nocd-division/country:us/state:wa/place:tacoma,Tacoma\n"
    dm.load_master_csv(csv_bytes)

    conn = duckdb.connect(db_path)
    count = conn.execute("SELECT COUNT(*) FROM master_ocdids").fetchone()[0]
    conn.close()
    assert count == 2


def test_load_local_csv_to_duckdb(tmp_path):
    """Loading a local CSV should insert rows into local_ocdids table with state column.

    Note: Real local CSVs from the OCD repo have no header row.
    """
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["wa"], db_path=db_path)

    csv_bytes = b"ocd-division/country:us/state:wa/place:seattle,Seattle\n"
    dm.load_local_csv(csv_bytes, state="wa")

    conn = duckdb.connect(db_path)
    rows = conn.execute("SELECT * FROM local_ocdids WHERE state = 'wa'").fetchall()
    conn.close()
    assert len(rows) == 1


def test_load_multiple_states_to_duckdb(tmp_path):
    """Loading CSVs for multiple states should combine into one local_ocdids table.

    Note: Real local CSVs from the OCD repo have no header row.
    """
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["wa", "tx"], db_path=db_path)

    wa_csv = b"ocd-division/country:us/state:wa/place:seattle,Seattle\n"
    tx_csv = b"ocd-division/country:us/state:tx/place:austin,Austin\n"
    dm.load_local_csv(wa_csv, state="wa")
    dm.load_local_csv(tx_csv, state="tx")

    conn = duckdb.connect(db_path)
    count = conn.execute("SELECT COUNT(*) FROM local_ocdids").fetchone()[0]
    conn.close()
    assert count == 2


# --- Async Download Orchestration ---


@pytest.mark.asyncio
async def test_run_downloads_fetches_and_loads(tmp_path, respx_mock):
    """run_downloads() should fetch all URLs and load into DuckDB."""
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["wa"], db_path=db_path)

    master_csv = b"id,name\nocd-division/country:us/state:wa/place:seattle,Seattle\n"
    local_csv = b"ocd-division/country:us/state:wa/place:seattle,Seattle\n"

    respx_mock.get(dm.master_url()).mock(
        return_value=httpx.Response(200, content=master_csv)
    )
    respx_mock.get(dm.local_urls()[0]).mock(
        return_value=httpx.Response(200, content=local_csv)
    )

    stats = await dm.run_downloads(force=True, show_progress=False)

    assert stats["master_rows"] > 0
    assert stats["local_rows"] > 0
    assert stats["files_downloaded"] >= 1


@pytest.mark.asyncio
async def test_run_downloads_handles_missing_local(tmp_path, respx_mock):
    """run_downloads() should continue if a state's local CSV returns 404."""
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["wa", "zz"], db_path=db_path)

    master_csv = b"id,name\nocd-division/country:us/state:wa/place:seattle,Seattle\n"
    local_wa = b"ocd-division/country:us/state:wa/place:seattle,Seattle\n"

    respx_mock.get(dm.master_url()).mock(
        return_value=httpx.Response(200, content=master_csv)
    )
    respx_mock.get(dm.local_urls()[0]).mock(
        return_value=httpx.Response(200, content=local_wa)
    )
    respx_mock.get(dm.local_urls()[1]).mock(return_value=httpx.Response(404))

    stats = await dm.run_downloads(force=True, show_progress=False)

    assert stats["files_failed"] == 1
    assert stats["local_rows"] > 0


def test_load_local_csv_replaces_existing_state_rows(tmp_path):
    """Reloading one state should replace, not duplicate, its staging rows."""
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["wa"], db_path=db_path)

    first_csv = (
        b"ocd-division/country:us/state:wa/place:seattle,Seattle\n"
        b"ocd-division/country:us/state:wa/place:tacoma,Tacoma\n"
    )
    second_csv = (
        b"ocd-division/country:us/state:wa/place:seattle,Seattle\n"
        b"ocd-division/country:us/state:wa/place:spokane,Spokane\n"
    )

    dm.load_local_csv(first_csv, state="wa")
    dm.load_local_csv(second_csv, state="wa")

    conn = duckdb.connect(db_path)
    rows = conn.execute(
        "SELECT id FROM local_ocdids WHERE state = 'wa' ORDER BY id"
    ).fetchall()
    conn.close()

    assert len(rows) == 2
    assert rows == [
        ("ocd-division/country:us/state:wa/place:seattle",),
        ("ocd-division/country:us/state:wa/place:spokane",),
    ]


MASTER_HEADER = b"id,name,validThrough,validFrom\n"
ANC_1A = "ocd-division/country:us/district:dc/anc:1a"
ANC_1A_11 = f"{ANC_1A}/council_district:11"
ANC_1A_12 = f"{ANC_1A}/council_district:12"


def _override(**data) -> OCDMasterOverride:
    return OCDMasterOverride.model_validate(
        {
            "reason": "r",
            "sources": ["https://oanc.dc.gov/anc-profile/anc-1a"],
            "tracking_issue": "https://github.com/openstates/jurisdictions/issues/223",
        }
        | data
    )


def _master_rows(db_path: str) -> dict[str, tuple]:
    conn = duckdb.connect(db_path)
    rows = conn.execute(
        "SELECT id, name, CAST(validThrough AS VARCHAR), CAST(validFrom AS VARCHAR) "
        "FROM master_ocdids"
    ).fetchall()
    conn.close()
    return {row[0]: row[1:] for row in rows}


def test_load_master_csv_applies_the_shipped_overrides(tmp_path):
    """The DC ANC 1A districts 11 and 12 ended when the 2023 map took effect."""
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["dc"], db_path=db_path, overrides=load_overrides())
    dm.load_master_csv(
        MASTER_HEADER
        + f"{ANC_1A}/council_district:1,District 1,,\n".encode()
        + f"{ANC_1A_11},District 11,,\n{ANC_1A_12},District 12,,\n".encode()
    )

    rows = _master_rows(db_path)
    assert rows[ANC_1A_11][1] == "2022-12-31"
    assert rows[ANC_1A_12][1] == "2022-12-31"
    assert rows[f"{ANC_1A}/council_district:1"][1] is None
    assert rows["ocd-division/country:us/state:ca/cdp:marin_city"][0] == (
        "Marin City CDP"
    )


def test_no_overrides_by_default(tmp_path):
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["dc"], db_path=db_path)
    assert dm.overrides == ()
    assert dm.load_master_csv(MASTER_HEADER + f"{ANC_1A_11},District 11,,\n".encode()) == 1
    assert _master_rows(db_path)[ANC_1A_11][1] is None


def test_load_master_csv_retire_adds_a_missing_valid_through_column(tmp_path):
    db_path = str(tmp_path / "test.duckdb")
    override = _override(action="retire", ocdid=ANC_1A_11, valid_through="2022-12-31")
    dm = DownloadManager(states=["dc"], db_path=db_path, overrides=[override])
    dm.load_master_csv(f"id,name\n{ANC_1A_11},District 11\n".encode())

    conn = duckdb.connect(db_path)
    row = conn.execute(
        "SELECT CAST(validThrough AS VARCHAR) FROM master_ocdids WHERE id = ?",
        [ANC_1A_11],
    ).fetchone()
    conn.close()
    assert row == ("2022-12-31",)


def test_load_master_csv_add_inserts_a_row(tmp_path):
    db_path = str(tmp_path / "test.duckdb")
    smd = f"{ANC_1A}/smd:1a01"
    override = _override(
        action="add", ocdid=smd, name="ANC 1A SMD 01", valid_from="2023-01-01"
    )
    dm = DownloadManager(states=["dc"], db_path=db_path, overrides=[override])
    count = dm.load_master_csv(MASTER_HEADER + f"{ANC_1A_11},District 11,,\n".encode())

    assert count == 2
    assert _master_rows(db_path)[smd] == ("ANC 1A SMD 01", None, "2023-01-01")


def test_load_master_csv_add_writes_the_census_geoid(tmp_path):
    db_path = str(tmp_path / "test.duckdb")
    cdp = "ocd-division/country:us/state:ca/cdp:marin_city"
    override = _override(
        action="add", ocdid=cdp, name="Marin City CDP", census_geoid="place-0645820"
    )
    dm = DownloadManager(states=["ca"], db_path=db_path, overrides=[override])
    dm.load_master_csv(MASTER_HEADER + f"{ANC_1A_11},District 11,,\n".encode())

    conn = duckdb.connect(db_path)
    row = conn.execute(
        "SELECT name, census_geoid FROM master_ocdids WHERE id = ?", [cdp]
    ).fetchone()
    conn.close()
    assert row == ("Marin City CDP", "place-0645820")


def test_load_master_csv_skips_and_logs_a_redundant_override(tmp_path, caplog):
    db_path = str(tmp_path / "test.duckdb")
    override = _override(action="retire", ocdid=ANC_1A_11, valid_through="2022-12-31")
    dm = DownloadManager(states=["dc"], db_path=db_path, overrides=[override])
    with caplog.at_level("WARNING"):
        dm.load_master_csv(
            MASTER_HEADER + f"{ANC_1A_11},District 11,2022-12-30,\n".encode()
        )

    assert _master_rows(db_path)[ANC_1A_11][1] == "2022-12-30"
    record = next(
        r for r in caplog.records if r.msg == "ocd master override redundant"
    )
    assert record.ocdid == ANC_1A_11
    assert record.redundancy == "already_retired_upstream"


def test_load_master_csv_with_no_overrides(tmp_path):
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["dc"], db_path=db_path, overrides=[])
    dm.load_master_csv(MASTER_HEADER + f"{ANC_1A_11},District 11,,\n".encode())
    assert _master_rows(db_path)[ANC_1A_11][1] is None


def test_load_local_csv_keeps_previous_rows_when_reload_fails(tmp_path):
    """A failed reload must not leave the state with no staging rows.

    The replacement deletes before it inserts, so without one transaction a
    transient read failure would destroy the last known-good rows.
    """
    db_path = str(tmp_path / "test.duckdb")
    dm = DownloadManager(states=["wa"], db_path=db_path)

    good_csv = (
        b"ocd-division/country:us/state:wa/place:seattle,Seattle\n"
        b"ocd-division/country:us/state:wa/place:tacoma,Tacoma\n"
    )
    dm.load_local_csv(good_csv, state="wa")

    # Three columns against a two-column table — the INSERT fails after the
    # DELETE has already run.
    broken_csv = b"ocd-division/country:us/state:wa/place:spokane,Spokane,extra\n"
    with pytest.raises(duckdb.Error):
        dm.load_local_csv(broken_csv, state="wa")

    conn = duckdb.connect(db_path)
    rows = conn.execute(
        "SELECT id FROM local_ocdids WHERE state = 'wa' ORDER BY id"
    ).fetchall()
    conn.close()

    assert rows == [
        ("ocd-division/country:us/state:wa/place:seattle",),
        ("ocd-division/country:us/state:wa/place:tacoma",),
    ]
