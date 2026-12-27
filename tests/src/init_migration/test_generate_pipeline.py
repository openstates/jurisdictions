import asyncio
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import polars as pl
import pytest
import yaml

from src.init_migration.generate_pipeline import GeneratePipeline
from src.init_migration.pipeline_models import GeneratorReq, OCDidIngestResp
from src.models.ocdid import OCDIdParsed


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

    matches = pipeline.find_matches("ocd-division/country:us/state:tx/place:mesquite")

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

    matches = pipeline.find_matches("ocd-division/country:us/state:tx/place:example")

    assert matches.height == 3


def _wyoming_state_row():
    return {
        "STATEFP": "56",
        "layer": "tl_2025_us_state",
        "normalized_place_name": "wyoming",
        "NAMELSAD": "Wyoming",
        "GEOID_Census": "56",
        "LSAD": "00",
    }


def test_state_division_still_matches_the_state_row():
    pipeline = _pipeline_with_rows([_wyoming_state_row()])

    matches = pipeline.find_matches("ocd-division/country:us/state:wy")

    assert matches.height == 1
    assert matches["GEOID_Census"].to_list() == ["56"]
    assert matches["NAMELSAD"].to_list() == ["Wyoming"]


@pytest.mark.parametrize(
    ("ocdid", "expected_name"),
    [
        (
            "ocd-division/country:us/state:wy/sldl:10",
            "Wyoming State House District 10",
        ),
        (
            "ocd-division/country:us/state:wy/sldl:010",
            "Wyoming State House District 10",
        ),
        (
            "ocd-division/country:us/state:wy/sldu:3",
            "Wyoming State Senate District 3",
        ),
        (
            "ocd-division/country:us/state:wy/cd:at-large",
            "Wyoming Congressional District At-Large",
        ),
    ],
)
def test_legislative_district_lookup_does_not_use_the_state_row(ocdid, expected_name):
    pipeline = _pipeline_with_rows([_wyoming_state_row()])

    matches = pipeline.find_matches(ocdid)

    assert matches.height == 1
    row = matches.row(0, named=True)
    assert row.get("NAMELSAD") == expected_name
    assert row.get("GEOID_Census") in (None, "")
    assert row.get("STATEFP") in (None, "")
    assert row.get("LSAD") in (None, "")


def _validation_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    header = "GEOID_Census,STATEFP,NAMELSAD,LSAD,layer\n"
    state_row = "56,56,Wyoming,00,tl_2025_us_state\n"
    divisions = tmp_path / "divisions.csv"
    states = tmp_path / "states.csv"
    counties = tmp_path / "counties.csv"
    divisions.write_text(header, encoding="utf-8")
    states.write_text(header + state_row, encoding="utf-8")
    counties.write_text(header, encoding="utf-8")
    return divisions, states, counties


def _req(ocdid: str, files: tuple[Path, Path, Path]) -> GeneratorReq:
    asof = datetime(2026, 12, 16, tzinfo=UTC)
    divisions, states, counties = files
    return GeneratorReq(
        data=OCDidIngestResp(
            uuid=uuid5(NAMESPACE_URL, f"{ocdid}|{asof.date().isoformat()}"),
            ocdid=OCDIdParsed.parse_ocdid(ocdid),
            raw_record={},
        ),
        validation_data_division_filepath=str(divisions),
        validation_data_states_filepath=str(states),
        validation_data_counties_filepath=str(counties),
        asof_datetime=asof,
    )


def test_legislative_district_files_name_the_district(tmp_path: Path) -> None:
    """sldl, sldu, and cd divisions must not be written as the state."""

    async def _run() -> None:
        files = _validation_files(tmp_path)
        division_output = tmp_path / "out" / "divisions"
        jurisdiction_output = tmp_path / "out" / "jurisdictions"
        expected = {
            "ocd-division/country:us/state:wy/sldl:10": "Wyoming State House District 10",
            "ocd-division/country:us/state:wy/sldu:3": "Wyoming State Senate District 3",
            "ocd-division/country:us/state:wy/cd:at-large": (
                "Wyoming Congressional District At-Large"
            ),
        }
        for ocdid in expected:
            pipeline = GeneratePipeline(
                _req(ocdid, files),
                division_output_dir=division_output,
                jurisdiction_output_dir=jurisdiction_output,
            )
            response = await pipeline.run()
            assert response.division_path is not None

        written = {}
        for path in division_output.rglob("*.yaml"):
            record = yaml.safe_load(path.read_text(encoding="utf-8"))
            if record.get("ocdid") in expected:
                written[record["ocdid"]] = (path, record)
        assert set(written) == set(expected)
        prefixes = set()
        for ocdid, name in expected.items():
            path, record = written[ocdid]
            assert record["display_name"] == name
            identifiers = record.get("government_identifiers") or []
            for id_type in ("geoid", "statefp", "lsad", "namelsad"):
                assert not [
                    item
                    for item in identifiers
                    if item.get("authority") == "census" and item.get("id_type") == id_type
                ], (ocdid, id_type, identifiers)
            slug = name.lower().replace(" ", "_")
            assert slug in path.name
            assert "wyoming_56" not in path.name
            # Drop the trailing uuid so uniqueness does not depend on it.
            prefix = re.sub(
                r"_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
                "",
                path.stem,
                flags=re.IGNORECASE,
            )
            prefixes.add(prefix)
        assert len(prefixes) == len(expected)

    asyncio.run(_run())


def test_pipeline_uses_passed_validation_frame_without_reading_csvs(monkeypatch):
    """A frame passed in is used as-is; the CSV paths in the request are not read."""
    from uuid import uuid4

    def fail_read_csv(*args, **kwargs):
        raise AssertionError("validation CSV should not be read")

    monkeypatch.setattr(pl, "read_csv", fail_read_csv)
    validation_df = pl.DataFrame({"normalized_place_name": ["seattle"]})
    ocdid = "ocd-division/country:us/state:wa/place:seattle"
    req = GeneratorReq(
        data=OCDidIngestResp(
            uuid=uuid4(), ocdid=OCDIdParsed.parse_ocdid(ocdid), raw_record={}
        ),
        validation_data_division_filepath="missing_divisions.csv",
        validation_data_states_filepath="missing_states.csv",
        validation_data_counties_filepath="missing_counties.csv",
    )

    pipeline = GeneratePipeline(req, validation_df=validation_df)

    assert pipeline.validation_df is validation_df
