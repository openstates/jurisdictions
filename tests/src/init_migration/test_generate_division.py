from datetime import UTC, datetime
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

import pytest
import yaml

from civic_schemas.shared.identifiers import find_identifier
from civic_schemas.shared.ocdid import OCDIdParsed
from src.init_migration.generate_division import (
    DivGenerator,
    _leaf_segment_display_name,
)
from src.init_migration.pipeline_models import GeneratorReq, OCDidIngestResp
from src.models.division import Division
from src.models.shared.identifiers import Identifiers

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)


def _identifier_values(
    identifiers: Identifiers, id_type: str, authority: str = "census"
) -> list[str]:
    """Every value for an id_type.

    ``find_identifier`` returns only the first match, but a division spanning
    several counties carries one ``countyfp`` entry per county.
    """
    return [
        identifier.value
        for identifier in identifiers
        if identifier.authority == authority and identifier.id_type == id_type
    ]


@pytest.fixture
def sample_req(tmp_path) -> GeneratorReq:
    """Create a GeneratorReq with current OCDidIngestResp types."""
    parsed = OCDIdParsed.parse_ocdid("ocd-division/country:us/state:ca")
    resp = OCDidIngestResp(
        uuid=uuid5(
            NAMESPACE_URL,
            "ocd-division/country:us/state:ca",
        ),
        ocdid=parsed,
        raw_record={},
    )
    req = GeneratorReq(
        data=resp,
        build_base_object=False,
        jurisdiction_ai_url=False,
        division_geo_req=False,
    )
    return req


@pytest.fixture()
def sample_validation_csv(tmp_path) -> Path:
    csv_path = tmp_path / "validation.csv"
    csv_path.write_text("STATEFP,name\n06,Los Angeles\n12,Miami\n")
    return csv_path


def test_div_generator_initializes(sample_req):
    """DivGenerator should initialize with parsed ocdid and state lookup."""
    dg = DivGenerator(req=sample_req)

    # parsed_ocdid should be a dict from ocdid_parser()
    assert isinstance(dg.parsed_ocdid, dict)
    assert dg.parsed_ocdid.get("state") == "ca"
    assert dg.parsed_ocdid.get("country") == "us"

    # state_lookup should be loaded
    assert isinstance(dg.state_lookup, list)
    assert len(dg.state_lookup) > 0

    # uuid should be a UUID5 object
    assert isinstance(dg.uuid, UUID)
    assert dg.uuid.version == 5

    # division should be None before generation
    assert dg.division is None


def _req_for(ocdid: str) -> GeneratorReq:
    parsed = OCDIdParsed.parse_ocdid(ocdid)
    resp = OCDidIngestResp(
        uuid=uuid5(
            NAMESPACE_URL,
            ocdid,
        ),
        ocdid=parsed,
        raw_record={},
    )
    return GeneratorReq(
        data=resp,
        build_base_object=False,
        jurisdiction_ai_url=False,
        division_geo_req=False,
    )


# A county row as it comes off the Counties validation tab.
COUNTY_VAL_REC = {
    "GEOID_Census": "47009",
    "STATEFP": "47",
    "NAMELSAD": "Blount County",
    "LSAD": "06",
    "SLDUST_list": "",
    "SLDLST_list": "",
    "COUNTYFP_list": "009",
    "COUNTY_NAMES": "Blount",
    "COUSUBFP": "",
    "PLACEFP": "",
    "layer": "tl_2025_47_county",
}


def test_generate_division_from_county_record():
    """A bare `county:` OCDid takes its display name from the county NAMELSAD."""
    ocdid = "ocd-division/country:us/state:tn/county:blount"
    dg = DivGenerator(req=_req_for(ocdid))

    division = dg.generate_division(COUNTY_VAL_REC, dg.uuid)

    identifiers = division.identifiers

    assert division.display_name == "Blount"
    assert find_identifier(identifiers, "geoid", "census") == "47009"
    assert find_identifier(identifiers, "statefp", "census") == "47"
    assert _identifier_values(identifiers, "countyfp") == ["009"]
    assert _identifier_values(identifiers, "county_names") == ["Blount"]


@pytest.mark.parametrize(
    ("ocdid", "expected_name"),
    [
        (
            "ocd-division/country:us/state:tn/county:blount/council_district:1",
            "Blount County Council District 1",
        ),
        (
            "ocd-division/country:us/state:tn/county:blount/council_district:10",
            "Blount County Council District 10",
        ),
    ],
)
def test_county_council_districts_get_distinct_names(ocdid, expected_name):
    """Council districts under a county are named per district, not per county.

    All districts in a county match the same county row, so without the
    district in the name they would share a display name and — since the
    filename is display name plus GEOID — overwrite each other.
    """
    dg = DivGenerator(req=_req_for(ocdid))

    division = dg.generate_division(COUNTY_VAL_REC, dg.uuid)

    assert division.display_name == expected_name


def test_county_council_district_name_keeps_the_entity_word():
    """The NAMELSAD drives the name, so parishes and boroughs stay correct."""
    ocdid = "ocd-division/country:us/state:la/county:orleans/council_district:2"
    val_rec = dict(
        COUNTY_VAL_REC,
        NAMELSAD="Orleans Parish",
        STATEFP="22",
        GEOID_Census="22071",
        COUNTY_NAMES="Orleans",
    )
    dg = DivGenerator(req=_req_for(ocdid))

    division = dg.generate_division(val_rec, dg.uuid)

    assert division.display_name == "Orleans Parish Council District 2"


def test_generate_division_reuses_existing_ocdid(tmp_path, monkeypatch):
    """An existing Division OCD ID should be reused instead of duplicated."""
    import yaml

    monkeypatch.chdir(tmp_path)

    ocdid = "ocd-division/country:us/state:wa/place:seattle"
    req = _req_for(ocdid)

    existing = Division(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        id=uuid5(NAMESPACE_URL, "existing-seattle"),
        ocdid=ocdid,
        country="us",
        display_name="Existing Seattle",
        jurisdiction_id=(
            "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
        ),
    )

    div_dir = tmp_path / "divisions" / "wa" / "local"
    div_dir.mkdir(parents=True)
    existing_path = div_dir / "existing_seattle.yaml"
    existing_path.write_text(
        yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
    )

    val_rec = {
        "GEOID_Census": "5363000",
        "STATEFP": "53",
        "NAMELSAD": "Seattle city",
        "LSAD": "25",
        "SLDUST_list": "",
        "SLDLST_list": "",
        "COUNTYFP_list": "033",
        "COUNTY_NAMES": "King",
        "COUSUBFP": "",
        "PLACEFP": "63000",
        "layer": "tl_2025_53_place",
    }

    dg = DivGenerator(req=req)
    result = dg.generate_division(val_rec, dg.uuid)
    output_path = dg.dump_division(output_dir=tmp_path)

    assert result.id == existing.id
    assert result.ocdid == ocdid
    assert result.display_name == "Existing Seattle"
    assert output_path.resolve() == existing_path.resolve()
    assert len(list(div_dir.glob("*.yaml"))) == 1


def test_generate_division_reuses_existing_dc_district_ocdid(tmp_path, monkeypatch):
    """DC district OCD IDs should reuse existing YAML under divisions/dc/local."""
    import yaml

    monkeypatch.chdir(tmp_path)

    ocdid = "ocd-division/country:us/district:dc/anc:1a/council_district:1"
    existing = Division(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        id=uuid5(NAMESPACE_URL, "existing-dc-anc-1a-district-1"),
        ocdid=ocdid,
        country="us",
        display_name="Existing ANC 1A District 1",
        jurisdiction_id="ocd-jurisdiction/country:us/district:dc/anc:1a/government",
    )

    div_dir = tmp_path / "divisions" / "dc" / "local"
    div_dir.mkdir(parents=True)
    existing_path = div_dir / "existing_dc_anc.yaml"
    existing_path.write_text(
        yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
    )

    dg = DivGenerator(req=_req_for(ocdid))
    result = dg.generate_division(
        {
            "GEOID_Census": "",
            "STATEFP": "11",
            "NAMELSAD": "ANC 1A",
            "LSAD": "",
            "SLDUST_list": "",
            "SLDLST_list": "",
            "COUNTYFP_list": "",
            "COUNTY_NAMES": "",
            "COUSUBFP": "",
            "PLACEFP": "",
            "layer": "dcgis_anc",
        },
        dg.uuid,
    )
    output_path = dg.dump_division(output_dir=tmp_path)

    assert result.id == existing.id
    assert result.display_name == "Existing ANC 1A District 1"
    assert output_path.resolve() == existing_path.resolve()
    assert len(list(div_dir.glob("*.yaml"))) == 1


def test_dump_division_uses_dc_directory_for_district_ocdid(tmp_path, monkeypatch):
    """A new DC district Division should be written under divisions/dc/local."""
    monkeypatch.chdir(tmp_path)

    ocdid = "ocd-division/country:us/district:dc/anc:1a/council_district:2"
    dg = DivGenerator(req=_req_for(ocdid))

    dg.generate_division(
        {
            "GEOID_Census": "",
            "STATEFP": "11",
            "NAMELSAD": "ANC 1A",
            "LSAD": "",
            "SLDUST_list": "",
            "SLDLST_list": "",
            "COUNTYFP_list": "",
            "COUNTY_NAMES": "",
            "COUSUBFP": "",
            "PLACEFP": "",
            "layer": "dcgis_anc",
        },
        dg.uuid,
    )
    output_path = dg.dump_division(output_dir=tmp_path)

    assert (
        output_path.parent.resolve()
        == (tmp_path / "divisions" / "dc" / "local").resolve()
    )
    assert output_path.exists()


def test_promoted_ingest_stub_preserves_existing_uuid(tmp_path, monkeypatch):
    """Promoting an ingest-only stub enriches it without changing identity."""
    import yaml

    monkeypatch.chdir(tmp_path)

    ocdid = "ocd-division/country:us/state:tx/place:mesquite/council_district:1"
    req = _req_for(ocdid)

    old_id = uuid5(NAMESPACE_URL, "existing-mesquite-stub")

    source = {
        "sources": {
            "ocdid_ingest": {
                "slug": "ocdid_ingest",
                "source_name": "ocdid_ingest",
                "source_type": "human_researched",
                "license": "CC0-1.0",
                "source_url": (
                    "https://raw.githubusercontent.com/opencivicdata/"
                    "ocd-division-ids/master/identifiers/country-us.csv"
                ),
                "source_description": "Open Civic Data ingest stub",
            }
        },
        "fields": {"ocdid": ["ocdid_ingest"]},
    }

    stub = Division(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        id=old_id,
        ocdid=ocdid,
        country="us",
        display_name="Mesquite Council District 1",
        jurisdiction_id=(
            "ocd-jurisdiction/country:us/state:tx/place:mesquite/government"
        ),
        sourcing=source,
    )

    div_dir = tmp_path / "divisions" / "tx" / "local"
    div_dir.mkdir(parents=True)

    stub_path = div_dir / f"unknown__{old_id}.yaml"
    stub_path.write_text(yaml.safe_dump(stub.model_dump(mode="json"), sort_keys=False))

    val_rec = {
        "GEOID_Census": "4847892",
        "STATEFP": "48",
        "NAMELSAD": "Mesquite city",
        "LSAD": "25",
        "SLDUST_list": "",
        "SLDLST_list": "",
        "COUNTYFP_list": "",
        "COUNTY_NAMES": "",
        "COUSUBFP": "",
        "PLACEFP": "47892",
        "layer": "tl_2025_48_place",
    }

    dg = DivGenerator(req=req)
    promoted = dg.generate_division(val_rec, dg.uuid)
    output_path = dg.dump_division(output_dir=tmp_path)

    assert promoted.id == old_id
    assert output_path.exists()
    assert not stub_path.exists()

    data = yaml.safe_load(output_path.read_text())
    assert data["id"] == str(old_id)
    assert find_identifier(promoted.identifiers, "geoid", "census") == "4847892"

    matching = []
    for path in div_dir.glob("*.yaml"):
        row = yaml.safe_load(path.read_text()) or {}
        if row.get("ocdid") == ocdid:
            matching.append(path)

    assert matching == [output_path]


def test_promoted_ingest_stub_keeps_its_created_at(tmp_path, monkeypatch):
    """A promoted stub is the same record: it keeps when it was created.

    Its content changes, so ``updated_at`` takes the run's as-of time.
    """
    monkeypatch.chdir(tmp_path)
    ocdid = "ocd-division/country:us/state:tx/place:mesquite"
    run_asof = datetime(2026, 6, 1, tzinfo=UTC)
    stub = Division(
        accurate_asof=ACCURATE_ASOF,
        created_at=ACCURATE_ASOF,
        updated_at=ACCURATE_ASOF,
        ocdid=ocdid,
        country="us",
        display_name="Mesquite",
        jurisdiction_id=(
            "ocd-jurisdiction/country:us/state:tx/place:mesquite/government"
        ),
        sourcing={
            "sources": {
                "ocdid_ingest": {
                    "slug": "ocdid_ingest",
                    "source_name": "ocdid_ingest",
                    "source_type": "human_researched",
                    "license": "CC0-1.0",
                    "source_url": (
                        "https://raw.githubusercontent.com/opencivicdata/"
                        "ocd-division-ids/master/identifiers/country-us.csv"
                    ),
                }
            },
            "fields": {"ocdid": ["ocdid_ingest"]},
        },
    )
    div_dir = tmp_path / "divisions" / "tx" / "local"
    div_dir.mkdir(parents=True)
    (div_dir / f"mesquite_{stub.id}.yaml").write_text(
        yaml.safe_dump(stub.model_dump(mode="json"), sort_keys=False)
    )
    req = _req_for(ocdid).model_copy(update={"asof_datetime": run_asof})

    dg = DivGenerator(req=req)
    promoted = dg.generate_division(
        {
            "GEOID_Census": "4847892",
            "STATEFP": "48",
            "NAMELSAD": "Mesquite city",
            "LSAD": "25",
            "PLACEFP": "47892",
            "layer": "tl_2025_48_place",
        },
        dg.uuid,
    )

    assert promoted.created_at == ACCURATE_ASOF
    assert promoted.updated_at == run_asof
    assert promoted.accurate_asof == run_asof


@pytest.mark.parametrize("stub", [False, True])
def test_new_division_takes_the_run_asof_for_every_timestamp(stub):
    ocdid = "ocd-division/country:us/state:tn/county:blount"
    run_asof = datetime(2026, 6, 1, tzinfo=UTC)
    req = _req_for(ocdid).model_copy(update={"asof_datetime": run_asof})
    dg = DivGenerator(req=req)

    if stub:
        division = dg.generate_division_stub(dg.uuid)
    else:
        division = dg.generate_division(COUNTY_VAL_REC, dg.uuid)

    assert division.accurate_asof == run_asof
    assert division.created_at == run_asof
    assert division.updated_at == run_asof


_SEATTLE_VAL_REC = {
    "GEOID_Census": "5363000",
    "STATEFP": "53",
    "NAMELSAD": "Seattle city",
    "LSAD": "25",
    "SLDUST_list": "",
    "SLDLST_list": "",
    "COUNTYFP_list": "033",
    "COUNTY_NAMES": "King",
    "COUSUBFP": "",
    "PLACEFP": "63000",
    "layer": "tl_2025_53_place",
}


def test_generate_division_reuses_existing_under_configured_output_root(
    tmp_path, monkeypatch
):
    """Reuse must search the configured output root, not the process CWD.

    A run whose output root is not the working directory would otherwise miss
    its own previous output and write a second file for the same OCD ID.
    """
    import yaml

    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)

    output_root = tmp_path / "generated"
    ocdid = "ocd-division/country:us/state:wa/place:seattle"

    existing = Division(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        id=uuid5(NAMESPACE_URL, "existing-seattle"),
        ocdid=ocdid,
        country="us",
        display_name="Existing Seattle",
        jurisdiction_id=(
            "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
        ),
    )

    div_dir = output_root / "divisions" / "wa" / "local"
    div_dir.mkdir(parents=True)
    existing_path = div_dir / "existing_seattle.yaml"
    existing_path.write_text(
        yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
    )

    dg = DivGenerator(req=_req_for(ocdid), output_root=output_root)
    result = dg.generate_division(_SEATTLE_VAL_REC, dg.uuid)
    output_path = dg.dump_division()

    assert result.id == existing.id
    assert output_path.resolve() == existing_path.resolve()
    assert len(list(div_dir.glob("*.yaml"))) == 1


def test_generate_division_reuses_existing_outside_local_dir(tmp_path):
    """Reuse must find the OCD ID wherever in the state tree it was written.

    Earlier runs left Divisions directly under the state directory, so a
    search limited to `local/` would duplicate them.
    """
    import yaml

    output_root = tmp_path / "generated"
    ocdid = "ocd-division/country:us/state:wa/place:seattle"

    existing = Division(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        id=uuid5(NAMESPACE_URL, "state-level-seattle"),
        ocdid=ocdid,
        country="us",
        display_name="Existing Seattle",
        jurisdiction_id=(
            "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
        ),
    )

    state_dir = output_root / "divisions" / "wa"
    state_dir.mkdir(parents=True)
    existing_path = state_dir / "washington_seattle.yaml"
    existing_path.write_text(
        yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
    )

    dg = DivGenerator(req=_req_for(ocdid), output_root=output_root)
    result = dg.generate_division(_SEATTLE_VAL_REC, dg.uuid)
    output_path = dg.dump_division()

    assert result.id == existing.id
    assert output_path.resolve() == existing_path.resolve()
    assert not (output_root / "divisions" / "wa" / "local").exists()


def test_duplicate_existing_division_ocdid_fails_closed(tmp_path, monkeypatch):
    """Two files carrying one Division OCDID must not be silently reused."""
    import yaml

    monkeypatch.chdir(tmp_path)

    ocdid = "ocd-division/country:us/state:wa/place:seattle"
    div_dir = tmp_path / "divisions" / "wa" / "local"
    div_dir.mkdir(parents=True)

    for suffix in ("one", "two"):
        existing = Division(
            accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
            id=uuid5(NAMESPACE_URL, f"duplicate-{suffix}"),
            ocdid=ocdid,
            country="us",
            display_name=f"Seattle {suffix}",
            jurisdiction_id=(
                "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
            ),
        )
        (div_dir / f"{suffix}.yaml").write_text(
            yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
        )

    dg = DivGenerator(req=_req_for(ocdid))

    with pytest.raises(ValueError, match="Duplicate Division OCDID"):
        dg.generate_division(
            {
                "GEOID_Census": "5363000",
                "STATEFP": "53",
                "NAMELSAD": "Seattle city",
                "LSAD": "25",
                "SLDUST_list": "",
                "SLDLST_list": "",
                "COUNTYFP_list": "033",
                "COUNTY_NAMES": "King",
                "COUSUBFP": "",
                "PLACEFP": "63000",
                "layer": "tl_2025_53_place",
            },
            dg.uuid,
        )


def test_leaf_segment_display_name_returns_council_district():
    # ocd-division/country:us/state:wa/place:seattle/council_district:1
    parsed_ocdid = {"place": "seattle", "council_district": "1"}

    assert _leaf_segment_display_name(parsed_ocdid) == "Seattle Council District 1"


def test_leaf_segment_display_name_returns_ward():
    # ocd-division/country:us/state:oh/place:cincinnati/ward:4
    parsed_ocdid = {"place": "cincinnati", "ward": "4"}

    assert _leaf_segment_display_name(parsed_ocdid) == "Cincinnati Ward 4"


def test_anc_display_name_returns_anc_and_district():
    # ocd-division/country:us/district:dc/anc:1a/council_district:1
    parsed_ocdid = {"district": "dc", "anc": "1a", "council_district": "1"}

    assert _leaf_segment_display_name(parsed_ocdid) == "ANC 1A District 1"


def test_place_display_name_returns_place_and_district():
    # ocd-division/country:us/state:tx/place:austin/council_district:8
    parsed_ocdid = {"place": "austin", "council_district": "8"}

    assert _leaf_segment_display_name(parsed_ocdid) == "Austin Council District 8"


def test_unmatched_string_returns_none():
    # ocd-division/country:us/state:wa/place:seattle
    parsed_ocdid = {"place": "seattle"}

    assert _leaf_segment_display_name(parsed_ocdid) is None


def test_generated_division_points_at_its_seeded_jurisdiction():
    """A school district's government is its school system, not a /government."""
    ocdid = "ocd-division/country:us/state:tx/school_district:austin_isd"
    dg = DivGenerator(req=_req_for(ocdid))
    record = {
        **COUNTY_VAL_REC,
        "GEOID_Census": "4808940",
        "STATEFP": "48",
        "NAMELSAD": "Austin Independent School District",
        "LSAD": "00",
        "COUNTYFP_list": "",
        "COUNTY_NAMES": "",
    }

    division = dg.generate_division(record, dg.uuid)

    assert division.jurisdiction_id == (
        "ocd-jurisdiction/country:us/state:tx/school_district:austin_isd/school_system"
    )


def test_generated_division_without_a_government_has_no_jurisdiction():
    """A statistical CDP points at no jurisdiction rather than a missing one."""
    ocdid = "ocd-division/country:us/state:tn/county:blount/cdp:walland"
    dg = DivGenerator(req=_req_for(ocdid))
    record = {**COUNTY_VAL_REC, "NAMELSAD": "Walland CDP", "LSAD": "57"}

    division = dg.generate_division(record, dg.uuid)

    assert division.jurisdiction_id is None
