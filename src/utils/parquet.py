import logging
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import duckdb
from duckdb.sqltypes import VARCHAR

from src.errors import OCDIdParsingError
from src.models.ocdid import OCDIdParsed

"""
Exports pipeline DuckDB tables to state-partitioned Parquet under data/parquet/.
A run replaces only its own states' folders, so populate PRs for different
states never change the same file. The stateless `state=` folder is shared by
every state, so only a run over all states writes it; that run replaces every
folder of each table it exports. The site's one-file-per-table copy and
manifest.json are built at deploy time by src/utils/build_pages_data.py.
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
    """The partition code for an OCD ID (DC and territories included).

    '' when there is none, or when the ID cannot be parsed.
    """
    try:
        parsed = OCDIdParsed.parse_ocdid(raw_ocdid)
    except OCDIdParsingError:
        logger.warning("Unparseable OCD ID exported as stateless", extra={"ocdid": raw_ocdid})
        return STATELESS
    segments = {"state": parsed.state, **(parsed.model_extra or {})}
    for segment in STATE_SEGMENTS:
        if segments.get(segment):
            return segments[segment]
    return STATELESS


@dataclass(frozen=True)
class TableExportConfig:
    """`state_from` names the ID column state is derived from; None uses the stored state column.

    `replace_stored_state` drops a stored state column first ('' for DC and
    territory lookup rows) so the derived one takes its place.
    """

    name: str
    sort_cols: list[str]
    state_from: str | None = None
    replace_stored_state: bool = False
    partition_col: str = "state"

    @property
    def select_expr(self) -> str:
        if self.state_from is None:
            return "*"
        columns = "* EXCLUDE (state)" if self.replace_stored_state else "*"
        return f"{columns}, {OCDID_STATE_SQL_FUNCTION}({self.state_from}) AS state"


TABLE_CONFIG = [
    TableExportConfig(name="master_ocdids", sort_cols=["state", "id"], state_from="id"),
    TableExportConfig(name="local_ocdids", sort_cols=["state", "id"]),
    TableExportConfig(
        name="ocdid_uuid_lookup",
        sort_cols=["state", "ocdid"],
        state_from="ocdid",
        replace_stored_state=True,
    ),
    TableExportConfig(name="local_orphans", sort_cols=["state", "id"]),
    TableExportConfig(name="master_orphans", sort_cols=["state", "id"], state_from="id"),
]


LOOKUP_CONFIG = next(cfg for cfg in TABLE_CONFIG if cfg.name == "ocdid_uuid_lookup")


def register_ocdid_state(conn: duckdb.DuckDBPyConnection) -> None:
    conn.create_function(OCDID_STATE_SQL_FUNCTION, ocdid_state, [VARCHAR], VARCHAR)


def tracking_config(table: str) -> TableExportConfig:
    return TableExportConfig(
        name=table, sort_cols=["state", "original_id"], state_from="original_id"
    )


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def sql_string_list(values: list[str]) -> str:
    return ", ".join(sql_literal(value) for value in values)


def id_prefilter(id_col: str, partitions: list[str]) -> str:
    """A cheap superset of the rows in `partitions`, so the Python UDF runs only on those."""
    needles = [f"/{segment}:{code}" for code in partitions for segment in STATE_SEGMENTS]
    return " OR ".join(f"contains({id_col}, {sql_literal(needle)})" for needle in needles)


def clear_partitions(table_dir: Path, partitions: list[str] | None) -> None:
    if partitions is None:
        shutil.rmtree(table_dir, ignore_errors=True)
        return
    for code in partitions:
        shutil.rmtree(table_dir / f"state={code}", ignore_errors=True)


def export_partitioned(
    conn: duckdb.DuckDBPyConnection,
    cfg: TableExportConfig,
    table_dir: Path,
    partitions: list[str] | None,
    file_format: FileFormat = "PARQUET",
) -> None:
    """Replace `<table_dir>/state=xx/` for each partition given; None replaces every folder.

    A partition with no rows ends up with no folder. Folders for other states
    are left exactly as committed. The connection needs register_ocdid_state
    when cfg derives state from an ID.
    """
    if partitions is not None and not partitions:
        return

    clear_partitions(table_dir, partitions)

    source = f"SELECT {cfg.select_expr} FROM {cfg.name}"
    query = f"SELECT * FROM ({source})"
    if partitions is not None:
        if cfg.state_from is not None and STATELESS not in partitions:
            source += f" WHERE {id_prefilter(cfg.state_from, partitions)}"
        query = (
            f"SELECT * FROM ({source}) "
            f"WHERE {cfg.partition_col} IN ({sql_string_list(partitions)})"
        )
    order_by = ", ".join(cfg.sort_cols)
    header = ", HEADER" if file_format == "CSV" else ""

    conn.execute(
        f"COPY ({query} ORDER BY {order_by}) "
        f"TO {sql_literal(str(table_dir))} (FORMAT {file_format}{header}, "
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
    states: list[str] | None,
) -> None:
    """Export `states`' partitions; None is a run over all states and writes every partition."""
    conn = duckdb.connect(duckdb_path, read_only=True)
    register_ocdid_state(conn)
    Path(out_dir).mkdir(parents=True, exist_ok=True)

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
            export_partitioned(conn, cfg, Path(out_dir) / cfg.name, states)

        tracking_tables = sorted(
            t for t in tables if t.startswith(GENERATION_TRACKING_PREFIX)
        )
        for table in tracking_tables:
            export_partitioned(
                conn, tracking_config(table), Path(out_dir) / table, states
            )
    finally:
        conn.close()
