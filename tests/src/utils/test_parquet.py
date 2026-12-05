"""Tests for src/utils/parquet.py: a run exports only its own states' files."""

from pathlib import Path

import duckdb
import pytest

from src.utils.parquet import (
    STATELESS,
    TableExportConfig,
    export_partitioned,
    export_to_parquet,
    ocdid_state,
    register_ocdid_state,
)

TRACKING_TABLE = "generation_tracking_2026_11_14"

MASTER_IDS = [
    "ocd-division/country:us/state:gu/place:hagatna",
    "ocd-division/country:us/state:vi/place:charlotte_amalie",
    "ocd-division/country:us/district:dc/ward:1",
    "ocd-division/country:us/territory:pr/municipio:ponce",
    "ocd-division/country:us/court_of_appeals:9",
]

UNLISTED_TERRITORY_ID = "ocd-division/country:us/territory:um/place:wake_island"
MALFORMED_ID = "ocd-division/country:us/state:gu/"


def make_db(
    path: Path, tracking_ids: list[str], extra_master_ids: tuple[str, ...] = ()
) -> str:
    conn = duckdb.connect(str(path))
    try:
        conn.execute("CREATE TABLE master_ocdids (id TEXT, name TEXT)")
        conn.executemany(
            "INSERT INTO master_ocdids VALUES (?, ?)",
            [
                (ocdid, f"division {i}")
                for i, ocdid in enumerate([*MASTER_IDS, *extra_master_ids])
            ],
        )
        conn.execute(
            f"CREATE TABLE {TRACKING_TABLE} (original_id TEXT, status TEXT, "
            "error TEXT, division_path TEXT, jurisdiction_path TEXT)"
        )
        for ocdid in tracking_ids:
            conn.execute(
                f"INSERT INTO {TRACKING_TABLE} VALUES (?, 'success', NULL, NULL, NULL)",
                [ocdid],
            )
    finally:
        conn.close()
    return str(path)


def files_under(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


def read_ids(path: Path) -> list[str]:
    rows = duckdb.sql(f"SELECT id FROM read_parquet('{path}') ORDER BY id").fetchall()
    return [row[0] for row in rows]


def test_master_ocdids_writes_only_run_states(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=["gu"])

    assert files_under(out / "master_ocdids") == ["state=gu/data_0.parquet"]


def test_master_ocdids_full_run_writes_every_partition_including_stateless(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=None)

    assert files_under(out / "master_ocdids") == [
        "state=/data_0.parquet",
        "state=dc/data_0.parquet",
        "state=gu/data_0.parquet",
        "state=pr/data_0.parquet",
        "state=vi/data_0.parquet",
    ]
    assert read_ids(out / "master_ocdids" / "state=" / "data_0.parquet") == [MASTER_IDS[4]]


def test_full_run_writes_codes_missing_from_state_lookup(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [], extra_master_ids=(UNLISTED_TERRITORY_ID,))
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=None)

    assert read_ids(out / "master_ocdids" / "state=um" / "data_0.parquet") == [
        UNLISTED_TERRITORY_ID
    ]


def test_full_run_removes_folders_for_states_with_no_rows(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"
    stale = out / "master_ocdids" / "state=wy" / "data_0.parquet"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"stale wy partition")

    export_to_parquet(db, str(out), states=None)

    assert not stale.parent.exists()


def test_partial_run_removes_its_state_folder_when_it_has_no_rows(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"
    stale = out / "master_ocdids" / "state=wy" / "data_0.parquet"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"stale wy partition")

    export_to_parquet(db, str(out), states=["wy"])

    assert not stale.parent.exists()


def test_partial_run_removes_leftover_files_in_its_state_folder(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"
    leftover = out / "master_ocdids" / "state=gu" / "data_1.parquet"
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"leftover from a larger run")

    export_to_parquet(db, str(out), states=["gu"])

    assert files_under(out / "master_ocdids") == ["state=gu/data_0.parquet"]


def test_malformed_ocdid_does_not_abort_a_partial_run(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [], extra_master_ids=(MALFORMED_ID,))
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=["gu"])

    assert read_ids(out / "master_ocdids" / "state=gu" / "data_0.parquet") == [MASTER_IDS[0]]


def test_malformed_ocdid_goes_to_stateless_on_a_full_run(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [], extra_master_ids=(MALFORMED_ID,))
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=None)

    assert read_ids(out / "master_ocdids" / "state=" / "data_0.parquet") == sorted(
        [MASTER_IDS[4], MALFORMED_ID]
    )


def test_empty_partition_list_writes_nothing(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet" / "master_ocdids"
    conn = duckdb.connect(db, read_only=True)
    register_ocdid_state(conn)
    cfg = TableExportConfig(name="master_ocdids", sort_cols=["state", "id"], state_from="id")
    try:
        export_partitioned(conn, cfg, out, partitions=[])
    finally:
        conn.close()

    assert not out.exists()


@pytest.mark.parametrize(
    ("raw_ocdid", "expected"),
    [
        ("ocd-division/country:us/state:wa/place:seattle", "wa"),
        ("ocd-division/country:us/state:ny/cd:5", "ny"),
        ("ocd-division/country:us/state:ny/district:5", "ny"),
        ("ocd-division/country:us/district:dc/ward:1", "dc"),
        ("ocd-division/country:us/territory:pr/municipio:ponce", "pr"),
        ("ocd-division/country:us/court_of_appeals:9", STATELESS),
        (MALFORMED_ID, STATELESS),
        ("not an ocdid", STATELESS),
    ],
)
def test_ocdid_state(raw_ocdid, expected):
    assert ocdid_state(raw_ocdid) == expected


def test_partial_run_leaves_committed_stateless_files_untouched(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"
    stateless_file = out / "master_ocdids" / "state=" / "data_0.parquet"
    stateless_file.parent.mkdir(parents=True)
    stateless_file.write_bytes(b"committed stateless partition")

    export_to_parquet(db, str(out), states=["gu"])

    assert stateless_file.read_bytes() == b"committed stateless partition"


def test_master_ocdids_leaves_other_states_files_untouched(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"
    wy_file = out / "master_ocdids" / "state=wy" / "data_0.parquet"
    wy_file.parent.mkdir(parents=True)
    wy_file.write_bytes(b"committed wy partition")

    export_to_parquet(db, str(out), states=["gu"])

    assert wy_file.read_bytes() == b"committed wy partition"


def test_master_ocdids_gives_district_and_territories_their_own_folder(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [])
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=["dc", "pr"])

    master = out / "master_ocdids"
    assert read_ids(master / "state=dc" / "data_0.parquet") == [MASTER_IDS[2]]
    assert read_ids(master / "state=pr" / "data_0.parquet") == [MASTER_IDS[3]]


def test_generation_tracking_gives_district_and_territories_their_own_folder(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [MASTER_IDS[2], MASTER_IDS[3]])
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=["dc", "pr"])

    assert files_under(out / TRACKING_TABLE) == [
        "state=dc/data_0.parquet",
        "state=pr/data_0.parquet",
    ]


def test_generation_tracking_same_day_runs_write_separate_files(tmp_path):
    out = tmp_path / "parquet"
    tracking = out / TRACKING_TABLE

    gu_db = make_db(tmp_path / "gu.duckdb", [MASTER_IDS[0]])
    export_to_parquet(gu_db, str(out), states=["gu"])
    gu_bytes = (tracking / "state=gu" / "data_0.parquet").read_bytes()

    vi_db = make_db(tmp_path / "vi.duckdb", [MASTER_IDS[1]])
    export_to_parquet(vi_db, str(out), states=["vi"])

    assert files_under(tracking) == [
        "state=gu/data_0.parquet",
        "state=vi/data_0.parquet",
    ]
    assert (tracking / "state=gu" / "data_0.parquet").read_bytes() == gu_bytes
    assert not (out / f"{TRACKING_TABLE}.parquet").exists()


def test_export_writes_no_manifest(tmp_path):
    db = make_db(tmp_path / "p.duckdb", [MASTER_IDS[0]])
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=["gu"])

    assert not (out / "manifest.json").exists()


def test_lookup_rows_stored_without_state_get_district_and_territory_folders(tmp_path):
    """The matcher stores '' as state for DC and territory rows; export derives it from the ocdid."""
    db = make_db(tmp_path / "p.duckdb", [])
    conn = duckdb.connect(db)
    conn.execute(
        "CREATE TABLE ocdid_uuid_lookup (uuid TEXT, ocdid TEXT, state TEXT, name TEXT)"
    )
    conn.executemany(
        "INSERT INTO ocdid_uuid_lookup VALUES (?, ?, '', ?)",
        [("u1", MASTER_IDS[2], "ward 1"), ("u2", MASTER_IDS[3], "ponce")],
    )
    conn.close()
    out = tmp_path / "parquet"

    export_to_parquet(db, str(out), states=["dc", "pr"])

    lookup = out / "ocdid_uuid_lookup"
    assert files_under(lookup) == ["state=dc/data_0.parquet", "state=pr/data_0.parquet"]
