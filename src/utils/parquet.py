import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import duckdb
from duckdb.sqltypes import VARCHAR

from src.utils.ocdid import ocdid_parser

"""
Exports pipeline DuckDB tables to state-partitioned Parquet under data/parquet/.
A run writes only its own states' folders, so populate PRs for different
states never change the same file. The stateless `state=` folder is shared by
every state, so only a run over all states writes it. The site's
one-file-per-table copy and manifest.json are built at deploy time by
src/utils/build_pages_data.py.
"""

logger = logging.getLogger(__name__)

FileFormat = Literal["PARQUET", "CSV"]

GENERATION_TRACKING_PREFIX = "generation_tracking"

STATELESS = ""
OCDID_STATE_SQL_FUNCTION = "ocdid_state"


# States use `state:`, DC uses `district:`, and territories use `territory:`.
# A real state: comes first, so state:ny/.../district:5 stays ny.
STATE_SEGMENTS = ("state", "district", "territory")


def ocdid_state(raw_ocdid: str) -> str:
    """The partition code for an OCD ID (DC and territories included); '' when there is none."""
    segments = ocdid_parser(raw_ocdid)
    for segment in STATE_SEGMENTS:
        if segments.get(segment):
            return segments[segment]
    return STATELESS


@dataclass(frozen=True)
class TableExportConfig:
    name: str
    sort_cols: list[str]
    select_expr: str = "*"
    partition_col: str = "state"


def with_state_from(id_col: str) -> str:
    return f"*, {OCDID_STATE_SQL_FUNCTION}({id_col}) AS state"


def restate_from(id_col: str) -> str:
    """Replace a stored state column, which is '' for DC and territory lookup rows."""
    return f"* EXCLUDE (state), {OCDID_STATE_SQL_FUNCTION}({id_col}) AS state"


TABLE_CONFIG = [
    TableExportConfig(
        name="master_ocdids",
        sort_cols=["state", "id"],
        select_expr=with_state_from("id"),
    ),
    TableExportConfig(name="local_ocdids", sort_cols=["state", "id"]),
    TableExportConfig(
        name="ocdid_uuid_lookup",
        sort_cols=["state", "ocdid"],
        select_expr=restate_from("ocdid"),
    ),
    TableExportConfig(name="local_orphans", sort_cols=["state", "id"]),
    TableExportConfig(
        name="master_orphans",
        sort_cols=["state", "id"],
        select_expr=with_state_from("id"),
    ),
]


LOOKUP_CONFIG = next(cfg for cfg in TABLE_CONFIG if cfg.name == "ocdid_uuid_lookup")


def register_ocdid_state(conn: duckdb.DuckDBPyConnection) -> None:
    conn.create_function(OCDID_STATE_SQL_FUNCTION, ocdid_state, [VARCHAR], VARCHAR)


def tracking_config(table: str) -> TableExportConfig:
    return TableExportConfig(
        name=table,
        sort_cols=["state", "original_id"],
        select_expr=with_state_from("original_id"),
    )


def sql_string_list(values: list[str]) -> str:
    return ", ".join("'" + value.replace("'", "''") + "'" for value in values)


def export_partitioned(
    conn: duckdb.DuckDBPyConnection,
    cfg: TableExportConfig,
    table_dir: Path,
    partitions: list[str],
    file_format: FileFormat = "PARQUET",
) -> None:
    """Write `<table_dir>/state=xx/` for each partition given.

    Folders for other states are left exactly as committed. The connection
    needs register_ocdid_state when cfg derives state from an ID.
    """
    order_by = ", ".join(cfg.sort_cols)
    wanted = sql_string_list(partitions)
    header = ", HEADER" if file_format == "CSV" else ""

    conn.execute(
        f"COPY (SELECT * FROM (SELECT {cfg.select_expr} FROM {cfg.name}) "
        f"WHERE {cfg.partition_col} IN ({wanted}) ORDER BY {order_by}) "
        f"TO '{table_dir}' (FORMAT {file_format}{header}, "
        f"PARTITION_BY ({cfg.partition_col}), "
        f"FILENAME_PATTERN 'data_{{i}}', OVERWRITE_OR_IGNORE)"
    )
    logger.info(
        "Exported partitioned table",
        extra={
            "table": cfg.name,
            "format": file_format,
            "partitions": partitions,
            "out_dir": str(table_dir),
        },
    )


def export_to_parquet(
    duckdb_path: str,
    out_dir: str,
    states: list[str],
    include_stateless: bool = False,
) -> None:
    conn = duckdb.connect(duckdb_path, read_only=True)
    register_ocdid_state(conn)
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    partitions = [*states, STATELESS] if include_stateless else states

    try:
        tables = {
            r[0]
            for r in conn.execute(
                "SELECT table_name FROM information_schema.tables"
            ).fetchall()
        }

        for cfg in TABLE_CONFIG:
            if cfg.name not in tables:
                logger.warning("Table not found, skipping", extra={"table": cfg.name})
                continue
            export_partitioned(conn, cfg, Path(out_dir) / cfg.name, partitions)

        tracking_tables = sorted(
            t for t in tables if t.startswith(GENERATION_TRACKING_PREFIX)
        )
        for table in tracking_tables:
            export_partitioned(
                conn, tracking_config(table), Path(out_dir) / table, partitions
            )
    finally:
        conn.close()
