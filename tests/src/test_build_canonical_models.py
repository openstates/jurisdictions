import socket
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.build_canonical_models import (
    build_canonical_models,
    build_division,
    validate_canonical_models,
)
from src.models.division import Population
from src.models.jurisdiction import (
    ClassificationEnum,
    DivisionRelationshipType,
)
from src.models.source import SourceObj, SourceType
from src.normalize_government import (
    GovernmentRecord,
    GovernmentType,
    normalize_merge,
    normalize_records,
)
from src.ocdid_rule_engine import OCDIDCandidate
from src.ocdid_validation import (
    OCDIDValidationResult,
    OCDIDValidationStatus,
)
from src.resolve_government import CensusDivisionRecord
from src.sources import census_2020_population, census_governments, census_gus
from src.sources.census_2020_population import DecennialPopulationTable
from src.sources.government_units import GovernmentKind
from src.sources.government_units_merge import merge
from src.sources.snapshot import load_snapshot, source_obj_from_snapshot
from src.utils.deterministic_id import generate_id


def _source(*, field: list[str], dataset: str) -> SourceObj:
    return SourceObj(
        field=field,
        source_name="U.S. Census Bureau",
        source_type=SourceType.SCRAPED,
        source_url="https://www.census.gov/",
        source_description="Controlled Phase 9 fixture",
        dataset=dataset,
        release="2026",
        retrieval_date=datetime(2026, 9, 23, 17, 17, 58, tzinfo=timezone.utc),
    )


def _government(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "161205",
        "name": "CITY OF SAUSALITO",
        "normalized_name": "city of sausalito",
        "government_type": GovernmentType.MUNICIPAL,
        "government_subtype": "2 - MUNICIPAL",
        "state_fips": "06",
        "county_fips": "041",
        "place_fips": "70364",
        "state": "CA",
        "county_name": "MARIN",
        "website": "https://www.sausalito.gov/",
        "is_active": True,
        "source": _source(field=["government"], dataset="Government Units Survey"),
    }
    values.update(overrides)
    return GovernmentRecord(**values)


def _division(**overrides) -> CensusDivisionRecord:
    values = {
        "layer": "place",
        "geography_type": "place",
        "geoid": "0670364",
        "geoidfq": "1600000US0670364",
        "name": "Sausalito",
        "namelsad": "Sausalito city",
        "state_fips": "06",
        "county_fips": None,
        "place_fips": "70364",
        "cousub_fips": None,
        "lea": None,
        "geometry_source": _source(field=["geometry"], dataset="TIGER/Line"),
        "geometry_url": (
            "https://tigerweb.geo.census.gov/example?"
            "where=GEOID%3D'0670364'&f=geojson"
        ),
    }
    values.update(overrides)
    return CensusDivisionRecord(**values)


def _candidate(value: str) -> OCDIDCandidate:
    return OCDIDCandidate(
        value=value,
        rule="municipality.default",
        rule_version="1",
        transformations=("state_code.lower", "division_name.slug"),
        hierarchy=("country:us", "state:ca", "place:sausalito"),
    )


def _verified() -> OCDIDValidationResult:
    value = "ocd-division/country:us/state:ca/place:sausalito"
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=_candidate(value),
        canonical_ocdid=value,
        canonical_name="Sausalito",
    )


def test_build_division_uses_verified_canonical_identity() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
    )

    assert division.ocdid == "ocd-division/country:us/state:ca/place:sausalito"
    assert division.id == generate_id(division.ocdid)
    assert division.country == "us"
    assert division.display_name == "Sausalito"
    assert division.classification == "place"
    assert division.jurisdiction_id is None


def test_build_division_carries_external_identifiers_and_geometry() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
    )

    identifiers = {
        (identifier.authority, identifier.id_type): identifier.value
        for identifier in division.government_identifiers or []
    }
    assert identifiers == {
        ("census", "geoid"): "0670364",
        ("census", "geoidfq"): "1600000US0670364",
        ("census", "statefp"): "06",
        ("census", "placefp"): "70364",
    }

    assert len(division.geometries or []) == 1
    geometry = division.geometries[0]
    assert str(geometry.url).endswith("where=GEOID%3D%270670364%27&f=geojson")
    assert geometry.valid_from is None
    assert geometry.valid_to is None
    assert geometry.source is not None
    assert geometry.source.dataset == "TIGER/Line"


def test_build_division_preserves_distinct_tiger_names_as_aliases() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
    )

    assert division.other_names == ["Sausalito city"]


def test_canonical_construction_rejects_quarantined_identity() -> None:
    candidate = _candidate(
        "ocd-division/country:us/state:ca/place:not_canonical"
    )
    validation = OCDIDValidationResult(
        status=OCDIDValidationStatus.QUARANTINED,
        candidate=candidate,
        canonical_ocdid=None,
        canonical_name=None,
        reason="not_in_canonical_corpus",
    )

    with pytest.raises(ValueError, match="requires a VERIFIED OCDID"):
        build_division(
            division=_division(),
            validation=validation,
        )


def test_build_jurisdiction_carries_government_identity_and_governs_edge() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )

    jurisdiction = models.jurisdiction
    assert jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
    )
    assert jurisdiction.id == generate_id(jurisdiction.ocdid)
    assert jurisdiction.name == "CITY OF SAUSALITO"
    assert jurisdiction.classification is ClassificationEnum.GOVERNMENT
    assert jurisdiction.census_government_id == "161205"
    assert str(jurisdiction.url) == "https://www.sausalito.gov/"
    assert len(jurisdiction.division_relationships) == 1
    assert jurisdiction.division_relationships[0].division_id == (
        "ocd-division/country:us/state:ca/place:sausalito"
    )
    assert (
        jurisdiction.division_relationships[0].relationship
        is DivisionRelationshipType.GOVERNS
    )


def test_school_government_uses_school_system_jurisdiction_classification() -> None:
    division_ocdid = (
        "ocd-division/country:us/state:tx/"
        "school_district:austin_independent_school_district"
    )
    validation = OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=OCDIDCandidate(
            value=division_ocdid,
            rule="school.state",
            rule_version="1",
            transformations=("state_code.lower", "division_name.slug"),
            hierarchy=(
                "country:us",
                "state:tx",
                "school_district:austin_independent_school_district",
            ),
        ),
        canonical_ocdid=division_ocdid,
        canonical_name="Austin Independent School District",
    )

    models = build_canonical_models(
        government=_government(
            census_government_id="213227",
            name="AUSTIN IND SCH DIST 901",
            normalized_name="austin ind sch dist 901",
            government_type=GovernmentType.SCHOOL_DISTRICT,
            government_subtype="03 - ELEMENTARY AND SECONDARY",
            state="TX",
            state_fips="48",
            county_fips="453",
            place_fips=None,
            county_name="TRAVIS",
            website=None,
        ),
        resolved_division=_division(
            layer="school_district_unified",
            geography_type="school_district",
            geoid="4808940",
            geoidfq="9700000US4808940",
            name="Austin Independent School District",
            namelsad=None,
            state_fips="48",
            county_fips=None,
            place_fips=None,
            lea="08940",
        ),
        validation=validation,
    )

    assert models.jurisdiction.classification is ClassificationEnum.SCHOOL_SYSTEM
    assert models.jurisdiction.ocdid.endswith("/school_system")


def test_phase9_validation_round_trips_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_network(*args, **kwargs):
        raise AssertionError("Phase 9 canonical model validation made a network call")

    monkeypatch.setattr(socket, "socket", fail_network)
    monkeypatch.setattr(socket, "create_connection", fail_network)

    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )
    restored = validate_canonical_models(models)

    assert restored.model_dump(mode="json") == models.model_dump(mode="json")


def test_unsupported_phase9_government_type_fails_closed() -> None:
    with pytest.raises(ValueError, match="no Phase 9 Jurisdiction classification"):
        build_canonical_models(
            government=_government(
                government_type=GovernmentType.SPECIAL_DISTRICT,
                government_subtype="fire protection",
            ),
            resolved_division=_division(),
            validation=_verified(),
        )


def test_canonical_models_use_snapshot_observation_time() -> None:
    government = _government()
    resolved_division = _division()

    models = build_canonical_models(
        government=government,
        resolved_division=resolved_division,
        validation=_verified(),
    )

    assert models.division.last_updated == resolved_division.geometry_source.retrieval_date
    assert models.jurisdiction.last_updated == government.source.retrieval_date


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BENCHMARK_GENERAL_PURPOSE = (
    FIXTURES / "census_governments" / "govt_units_2022_general_purpose.csv"
)
ANNUAL_GENERAL_PURPOSE = FIXTURES / "census_gus" / "gov_units_2026_general_purpose.csv"
DECENNIAL_PLACES = FIXTURES / "census_2020" / "census2020_place_pop100.csv"
POPULATION_FIELDS = ["metadata", "metadata.population"]


def _listing(path: Path, adapter):
    return adapter.parse_sheet_snapshot(
        load_snapshot(path),
        GovernmentKind.GENERAL_PURPOSE,
    )


def _sausalito_from(normalized) -> GovernmentRecord:
    return next(
        record
        for record in normalized.records
        if record.census_government_id == "161205"
    )


def _benchmark_sausalito() -> GovernmentRecord:
    parsed = _listing(BENCHMARK_GENERAL_PURPOSE, census_governments)
    assert parsed.metadata is not None
    return _sausalito_from(
        normalize_records(
            parsed.records,
            source=source_obj_from_snapshot(parsed.metadata, field=["government"]),
        )
    )


def _merged_sausalito() -> GovernmentRecord:
    merged = merge(
        _listing(BENCHMARK_GENERAL_PURPOSE, census_governments),
        _listing(ANNUAL_GENERAL_PURPOSE, census_gus),
    )
    return _sausalito_from(normalize_merge(merged))


def _decennial() -> DecennialPopulationTable:
    return census_2020_population.parse_csv_snapshot(load_snapshot(DECENNIAL_PLACES))


def _marin_city_division() -> CensusDivisionRecord:
    return _division(
        geoid="0645820",
        geoidfq="1600000US0645820",
        name="Marin City",
        namelsad="Marin City CDP",
        place_fips="45820",
    )


def _marin_city_verified() -> OCDIDValidationResult:
    value = "ocd-division/country:us/state:ca/county:marin/cdp:marin_city"
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=OCDIDCandidate(
            value=value,
            rule="cdp.default",
            rule_version="1",
            transformations=("state_code.lower", "division_name.slug"),
            hierarchy=("country:us", "state:ca", "county:marin", "cdp:marin_city"),
        ),
        canonical_ocdid=value,
        canonical_name="Marin City",
    )


def _population_sources(division) -> list[SourceObj]:
    return [
        source
        for source in division.sourcing or []
        if "metadata.population" in source.field
    ]


def test_benchmark_population_sets_division_metadata() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        government=_benchmark_sausalito(),
    )

    assert division.metadata is not None
    assert division.metadata.population == Population(population=7199, as_of="2021")


def test_benchmark_population_is_cited_to_benchmark_snapshot() -> None:
    benchmark = load_snapshot(BENCHMARK_GENERAL_PURPOSE).metadata

    division = build_division(
        division=_division(),
        validation=_verified(),
        government=_benchmark_sausalito(),
    )

    [source] = _population_sources(division)
    assert source.field == POPULATION_FIELDS
    assert source.dataset == benchmark.dataset
    assert source.release == "2022"
    assert str(source.source_url) == benchmark.url


def test_merged_listing_population_uses_annual_figure_and_snapshot() -> None:
    annual = load_snapshot(ANNUAL_GENERAL_PURPOSE).metadata

    division = build_division(
        division=_division(),
        validation=_verified(),
        government=_merged_sausalito(),
    )

    assert division.metadata is not None
    assert division.metadata.population == Population(population=7075, as_of="2024")
    [source] = _population_sources(division)
    assert source.dataset == annual.dataset
    assert source.release == "2026"


def test_government_units_population_wins_over_decennial_count() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        government=_merged_sausalito(),
        decennial_population=_decennial(),
    )

    assert division.metadata is not None
    assert division.metadata.population == Population(population=7075, as_of="2024")
    [source] = _population_sources(division)
    assert source.release == "2026"


def test_place_without_government_record_uses_decennial_pop100() -> None:
    division = build_division(
        division=_marin_city_division(),
        validation=_marin_city_verified(),
        decennial_population=_decennial(),
    )

    assert division.metadata is not None
    assert division.metadata.population == Population(
        population=2993,
        as_of="2020-04-01",
    )
    [source] = _population_sources(division)
    assert source.field == POPULATION_FIELDS
    assert source.release == "2020"
    assert source.dataset is not None and "2020 Census" in source.dataset


def test_government_without_reported_population_keeps_metadata_empty() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        government=_government(),
        decennial_population=_decennial(),
    )

    assert division.metadata is None or division.metadata.population is None
    assert _population_sources(division) == []


def test_place_without_government_or_decennial_record_keeps_metadata_empty() -> None:
    division = build_division(
        division=_division(geoid="0600000", place_fips="00000"),
        validation=_verified(),
        decennial_population=_decennial(),
    )

    assert division.metadata is None or division.metadata.population is None
    assert _population_sources(division) == []


def test_decennial_place_count_is_not_applied_to_other_geographies() -> None:
    division = build_division(
        division=_division(
            layer="school_district_unified",
            geography_type="school_district",
            geoid="0645820",
            place_fips=None,
            lea="45820",
        ),
        validation=_verified(),
        decennial_population=_decennial(),
    )

    assert division.metadata is None or division.metadata.population is None
    assert _population_sources(division) == []


def test_canonical_models_carry_government_population_to_division() -> None:
    models = build_canonical_models(
        government=_merged_sausalito(),
        resolved_division=_division(),
        validation=_verified(),
    )

    assert models.division.metadata is not None
    assert models.division.metadata.population == Population(
        population=7075,
        as_of="2024",
    )
    restored = validate_canonical_models(models)
    assert restored.model_dump(mode="json") == models.model_dump(mode="json")
