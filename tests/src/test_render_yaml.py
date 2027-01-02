from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

import src.render_yaml as renderer
from civic_schemas.jurisdiction import ClassificationEnum
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization
from src.models.post import Post
from src.models.shared.identifiers import Identifier
from src.render_yaml import (
    record_relative_path,
    record_relative_paths,
    render_yaml,
    state_segment,
    write_yaml_record,
    write_yaml_records,
)
from src.utils.deterministic_id import generate_id

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)

ASOF = datetime(2026, 9, 23, 17, 17, 58, tzinfo=UTC)


def _division() -> Division:
    return Division(
        accurate_asof=ACCURATE_ASOF,
        created_at=ACCURATE_ASOF,
        ocdid="ocd-division/country:us/state:ca/place:sausalito",
        country="us",
        display_name="Sausalito",
        classification="place",
        updated_at=ASOF,
    )


def _jurisdiction() -> Jurisdiction:
    return Jurisdiction(
        accurate_asof=ACCURATE_ASOF,
        created_at=ACCURATE_ASOF,
        ocdid="ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        name="City of Sausalito",
        classification=ClassificationEnum.GOVERNMENT,
        updated_at=ASOF,
    )


def test_render_yaml_is_byte_identical_for_unchanged_model() -> None:
    division = _division()

    first = render_yaml(division)
    second = render_yaml(division)

    assert first.encode("utf-8") == second.encode("utf-8")
    assert yaml.safe_load(first) == division.model_dump(
        mode="json",
        exclude_none=False,
    )


def test_record_relative_path_uses_stable_uuid_without_geoid() -> None:
    division = _division()
    expected_id = generate_id(division.ocdid)

    assert record_relative_path(division) == Path(
        f"divisions/ca/place/sausalito_{expected_id}.yaml"
    )
    assert "geoid" not in str(record_relative_path(division))


def test_record_relative_path_supports_controlled_golden_namespace() -> None:
    jurisdiction = _jurisdiction()

    assert record_relative_path(jurisdiction, namespace="test") == Path(
        f"jurisdictions/test/ca/place/city_of_sausalito_{jurisdiction.id}.yaml"
    )


def _census(id_type: str, value: str) -> Identifier:
    return Identifier(authority="census", id_type=id_type, value=value)


def test_a_division_is_filed_by_its_tiger_layer() -> None:
    division = _division().model_copy(update={"identifiers": [_census("mtfcc", "G4210")]})

    assert record_relative_path(division).parent == Path("divisions/ca/cdp")


def test_a_division_without_a_tiger_layer_is_filed_by_its_last_ocd_id_segment() -> None:
    ward = Division(
        accurate_asof=ACCURATE_ASOF,
        created_at=ACCURATE_ASOF,
        ocdid="ocd-division/country:us/state:wa/place:seattle/council_district:1",
        country="us",
        display_name="Seattle Council District 1",
    )

    assert record_relative_path(ward).parent == Path("divisions/wa/council_district")


def test_a_jurisdiction_is_filed_by_its_government_units_survey_type() -> None:
    jurisdiction = _jurisdiction().model_copy(
        update={"identifiers": [_census("gus_unit_type", "2")]}
    )

    assert record_relative_path(jurisdiction).parent == Path("jurisdictions/ca/municipal")


def test_a_states_own_records_sit_at_its_area_root() -> None:
    texas = Division(
        accurate_asof=ACCURATE_ASOF,
        created_at=ACCURATE_ASOF,
        ocdid="ocd-division/country:us/state:tx",
        country="us",
        display_name="Texas",
    )
    government = Jurisdiction(
        accurate_asof=ACCURATE_ASOF,
        created_at=ACCURATE_ASOF,
        ocdid="ocd-jurisdiction/country:us/state:tx/government",
        name="State of Texas",
        classification=ClassificationEnum.GOVERNMENT,
    )

    assert record_relative_path(texas, namespace="test").parent == Path("divisions/test/tx")
    assert record_relative_path(government).parent == Path("jurisdictions/tx")


def test_a_federal_record_sits_under_us() -> None:
    country = Division(
        accurate_asof=ACCURATE_ASOF,
        created_at=ACCURATE_ASOF,
        ocdid="ocd-division/country:us",
        country="us",
        display_name="United States",
    )

    assert record_relative_path(country).parent == Path("divisions/us")


def _council() -> Organization:
    return Organization(
        created_at=ACCURATE_ASOF,
        jurisdiction_id="ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        name="Sausalito City Council",
    )


def test_an_organization_is_filed_in_its_jurisdictions_folder() -> None:
    council = _council()
    jurisdiction = _jurisdiction().model_copy(
        update={"identifiers": [_census("gus_unit_type", "2")]}
    )

    assert record_relative_path(council, namespace="test", related=[jurisdiction]) == Path(
        f"organizations/test/ca/municipal/sausalito_city_council_{council.id}.yaml"
    )


def test_an_organization_without_its_jurisdiction_cannot_be_placed() -> None:
    with pytest.raises(ValueError, match="needs its Jurisdiction"):
        record_relative_path(_council())


def test_a_post_is_filed_in_its_organizations_folder() -> None:
    council = _council()
    seat = Post(
        created_at=ACCURATE_ASOF,
        organization_id=council.ocdid,
        label="Seat 1",
        classification="at_large",
    )

    assert record_relative_paths([seat, council, _jurisdiction()], namespace="test")[0] == Path(
        f"posts/test/ca/place/sausalito_city_council_seat_1_{seat.id}.yaml"
    )


def test_a_post_without_its_organization_cannot_be_placed() -> None:
    seat = Post(
        created_at=ACCURATE_ASOF,
        organization_id=_council().ocdid,
        label="Seat 1",
        classification="at_large",
    )

    with pytest.raises(ValueError, match="needs its Organization"):
        record_relative_path(seat, related=[_jurisdiction()])


def test_write_yaml_records_writes_each_record_at_its_path(tmp_path: Path) -> None:
    records = [_jurisdiction(), _council()]

    paths = write_yaml_records(records, tmp_path, namespace="test")

    assert paths == [tmp_path / p for p in record_relative_paths(records, namespace="test")]
    assert all(p.is_file() for p in paths)


def test_state_segment_supports_district_dc() -> None:
    assert (
        state_segment("ocd-division/country:us/district:dc/anc:1a/council_district:1")
        == "dc"
    )


def test_write_yaml_record_round_trips_model_dump(tmp_path: Path) -> None:
    division = _division()

    path = write_yaml_record(division, tmp_path)
    assert path == tmp_path / record_relative_path(division)
    assert yaml.safe_load(path.read_text()) == division.model_dump(
        mode="json",
        exclude_none=False,
    )


def test_renderer_has_no_resolution_or_construction_imports() -> None:
    source = Path(renderer.__file__).read_text()
    forbidden = (
        "normalize_government",
        "resolve_government",
        "ocdid_rule_engine",
        "ocdid_validation",
        "build_canonical_models",
    )

    assert not any(name in source for name in forbidden)
