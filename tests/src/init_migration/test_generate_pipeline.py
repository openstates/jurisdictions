import asyncio
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import yaml

from civic_schemas.ids import generate_id
from civic_schemas.shared.ocdid import OCDIdParsed
from src.init_migration.generate_pipeline import GeneratePipeline
from src.init_migration.pipeline_models import GeneratorReq, OCDidIngestResp

FIXTURE_SOURCES = Path(__file__).resolve().parents[2] / "fixtures" / "sources"
FIRST_RUN = datetime(2026, 4, 11, 12, 0, tzinfo=UTC)
SECOND_RUN = datetime(2026, 9, 1, 8, 30, tzinfo=UTC)


def _request(ocdid: str, asof: datetime) -> GeneratorReq:
    return GeneratorReq(
        data=OCDidIngestResp(
            uuid=generate_id(ocdid),
            ocdid=OCDIdParsed.parse_ocdid(ocdid),
            raw_record={},
        ),
        validation_data_division_filepath=str(
            FIXTURE_SOURCES / "civicdata_divisions.csv"
        ),
        validation_data_states_filepath=str(FIXTURE_SOURCES / "civicdata_states.csv"),
        validation_data_counties_filepath=str(
            FIXTURE_SOURCES / "civicdata_counties.csv"
        ),
        asof_datetime=asof,
    )


def _run(ocdid: str, asof: datetime, root: Path) -> None:
    pipeline = GeneratePipeline(
        _request(ocdid, asof),
        division_output_dir=root,
        jurisdiction_output_dir=root,
    )
    asyncio.run(pipeline.run())


def _written(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*.yaml"))
    }


def test_new_records_carry_the_run_asof_in_every_timestamp(tmp_path):
    _run("ocd-division/country:us/state:wa/place:seattle", FIRST_RUN, tmp_path)

    written = _written(tmp_path)
    assert written
    for name, content in written.items():
        record = yaml.safe_load(content)
        for field in ("accurate_asof", "created_at", "updated_at"):
            assert record[field] == "2026-04-11T12:00:00Z", (name, field)


def test_rerun_on_the_same_inputs_leaves_every_file_unchanged(tmp_path):
    ocdid = "ocd-division/country:us/state:wa/place:seattle"
    _run(ocdid, FIRST_RUN, tmp_path)
    first = _written(tmp_path)

    _run(ocdid, SECOND_RUN, tmp_path)

    assert _written(tmp_path) == first


def _pipeline_with_rows(rows):
    pipeline = GeneratePipeline.__new__(GeneratePipeline)
    pipeline.validation_df = pl.DataFrame(rows)
    return pipeline


def test_place_exact_match_prefers_single_active_funcstat():
    pipeline = _pipeline_with_rows(
        [
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "mesquite",
                "FUNCSTAT": "A",
                "GEOID": "4847892",
            },
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "mesquite",
                "FUNCSTAT": "S",
                "GEOID": "4847898",
            },
        ]
    )

    matches = pipeline.find_matches(
        "ocd-division/country:us/state:tx/place:mesquite"
    )

    assert matches.height == 1
    assert matches["GEOID"].to_list() == ["4847892"]
    assert matches["FUNCSTAT"].to_list() == ["A"]


def test_place_exact_match_preserves_ambiguity_with_multiple_active_rows():
    pipeline = _pipeline_with_rows(
        [
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "example",
                "FUNCSTAT": "A",
                "GEOID": "4800001",
            },
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "example",
                "FUNCSTAT": "A",
                "GEOID": "4800002",
            },
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "example",
                "FUNCSTAT": "S",
                "GEOID": "4800003",
            },
        ]
    )

    matches = pipeline.find_matches(
        "ocd-division/country:us/state:tx/place:example"
    )

    assert matches.height == 3
