import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import pytest
import yaml

from src.init_migration.generate_pipeline import GeneratePipeline
from src.init_migration.jurisdiction_seed import (
    derive_jurisdiction_ocdid,
    infer_jurisdiction_seed,
    state_legislature_ocdid,
)
from src.init_migration.pipeline_models import GeneratorReq, OCDidIngestResp
from src.models.jurisdiction import ClassificationEnum
from src.models.ocdid import OCDIdParsed


def test_infer_jurisdiction_seed_rejects_unknown_lsad_code() -> None:
    with pytest.raises(ValueError, match="Unknown LSAD code 'ZZ'"):
        infer_jurisdiction_seed(
            "ocd-division/country:us/state:ca/place:seattle",
            lsad_code="ZZ",
        )


def test_infer_jurisdiction_seed_treats_cdp_lsad_as_statistical() -> None:
    seed = infer_jurisdiction_seed(
        "ocd-division/country:us/state:ca/place:seattle",
        lsad_code="57",
    )

    assert seed.has_jurisdiction is False
    assert seed.reason == "statistical geography"


def test_infer_jurisdiction_seed_keeps_parish_lsad_as_governing() -> None:
    seed = infer_jurisdiction_seed(
        "ocd-division/country:us/state:la/county:orleans",
        lsad_code="15",
    )

    assert seed.has_jurisdiction is True
    assert seed.classification == ClassificationEnum.GOVERNMENT.value
    assert seed.reason == "general government fallback"


def test_infer_jurisdiction_seed_keeps_census_area_lsad_statistical() -> None:
    seed = infer_jurisdiction_seed(
        "ocd-division/country:us/state:ak/county:yukon_koyukuk",
        lsad_code="05",
    )

    assert seed.has_jurisdiction is False
    assert seed.reason == "statistical geography"


def test_derive_jurisdiction_ocdid_from_standard_division() -> None:
    """A division with no non-parent segment maps to itself."""
    result = derive_jurisdiction_ocdid(
        "ocd-division/country:us/state:ca/place:seattle",
        classification="government",
    )

    assert result == "ocd-jurisdiction/country:us/state:ca/place:seattle/government"


def test_derive_jurisdiction_ocdid_uses_given_classification() -> None:
    division_ocdid = "ocd-division/country:us/state:ca"

    result_gov = derive_jurisdiction_ocdid(division_ocdid, classification="government")
    result_leg = derive_jurisdiction_ocdid(division_ocdid, classification="legislature")

    assert result_gov.endswith("/government")
    assert result_leg.endswith("/legislature")


def test_derive_jurisdiction_ocdid_defaults_to_government() -> None:
    """DivGenerator relies on the default when it has no classification."""
    result = derive_jurisdiction_ocdid("ocd-division/country:us/state:ca/place:seattle")

    assert result.endswith("/government")


def test_derive_jurisdiction_ocdid_removes_council_district() -> None:
    """A council district's jurisdiction belongs to its parent place."""
    result = derive_jurisdiction_ocdid(
        "ocd-division/country:us/state:ca/place:seattle/council_district:1",
        classification="government",
    )

    assert result == "ocd-jurisdiction/country:us/state:ca/place:seattle/government"


def test_derive_jurisdiction_ocdid_removes_ward() -> None:
    """A ward's jurisdiction belongs to its parent place, same as a council district."""
    result = derive_jurisdiction_ocdid(
        "ocd-division/country:us/state:oh/place:cincinnati/ward:1",
        classification="government",
    )

    assert result == "ocd-jurisdiction/country:us/state:oh/place:cincinnati/government"


def test_derive_jurisdiction_ocdid_dedupes_wards_of_one_place() -> None:
    """Every ward of a place must resolve to the same jurisdiction ocdid.

    This is what lets _jurisdiction_exists() skip creating a duplicate: 26
    Cincinnati wards should produce one Cincinnati government, not 26.
    """
    derived = {
        derive_jurisdiction_ocdid(
            f"ocd-division/country:us/state:oh/place:cincinnati/ward:{n}"
        )
        for n in range(1, 27)
    }

    assert derived == {
        "ocd-jurisdiction/country:us/state:oh/place:cincinnati/government"
    }


@pytest.mark.parametrize(
    "ocdid",
    [
        "ocd-division/country:us/state:wy/sldl:10",
        "ocd-division/country:us/state:wy/sldu:3",
        "ocd-division/country:us/state:wy/cd:at-large",
    ],
)
def test_legislative_district_is_not_its_own_jurisdiction(ocdid: str) -> None:
    """A district division is not a legislature. Creating one per district
    appends /legislature to the district OCD ID."""
    seed = infer_jurisdiction_seed(ocdid)

    assert seed.has_jurisdiction is False


def test_house_senate_and_state_share_one_legislature_ocdid() -> None:
    """sldl and sldu are divisions the state legislature represents."""
    expected = "ocd-jurisdiction/country:us/state:wy/legislature"
    assert (
        state_legislature_ocdid("ocd-division/country:us/state:wy/sldl:10")
        == expected
    )
    assert (
        state_legislature_ocdid("ocd-division/country:us/state:wy/sldu:3") == expected
    )
    assert state_legislature_ocdid("ocd-division/country:us/state:wy") == expected


def test_congressional_district_and_place_do_not_ensure_a_legislature() -> None:
    assert (
        state_legislature_ocdid("ocd-division/country:us/state:wy/cd:at-large") is None
    )
    assert (
        state_legislature_ocdid("ocd-division/country:us/state:wy/place:cheyenne")
        is None
    )


def _wyoming_validation_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    """One Wyoming state row, which is what district ids currently match."""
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


def test_wyoming_run_writes_one_state_legislature(tmp_path: Path) -> None:
    """A Wyoming-like run must not mint a legislature per district."""

    async def _run() -> None:
        files = _wyoming_validation_files(tmp_path)
        division_output = tmp_path / "out" / "divisions"
        jurisdiction_output = tmp_path / "out" / "jurisdictions"
        ocdids = [
            "ocd-division/country:us/state:wy/cd:at-large",
            "ocd-division/country:us/state:wy/sldl:10",
            "ocd-division/country:us/state:wy/sldl:11",
            "ocd-division/country:us/state:wy/sldu:3",
            "ocd-division/country:us/state:wy",
        ]
        for ocdid in ocdids:
            pipeline = GeneratePipeline(
                _req(ocdid, files),
                division_output_dir=division_output,
                jurisdiction_output_dir=jurisdiction_output,
            )
            await pipeline.run()

        written: list[dict] = []
        for path in jurisdiction_output.rglob("*.yaml"):
            written.append(yaml.safe_load(path.read_text(encoding="utf-8")))

        ocd_ids = [record["ocdid"] for record in written]
        for token in ("sldl:", "sldu:", "cd:"):
            assert not any(token in ocd_id for ocd_id in ocd_ids), ocd_ids

        legislatures = [
            record
            for record in written
            if record["ocdid"] == "ocd-jurisdiction/country:us/state:wy/legislature"
        ]
        assert len(legislatures) == 1
        assert legislatures[0]["name"] == "Wyoming Legislature"
        assert legislatures[0]["classification"] == ClassificationEnum.LEGISLATURE.value

    asyncio.run(_run())
