import re
import socket
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from civic_schemas.jurisdiction import ClassificationEnum
from civic_schemas.shared.administrative_level import AdministrativeLevel
from civic_schemas.shared.relationship import RelationshipType, TargetModel
from civic_schemas.shared.source import SourceType
from src.build_canonical_models import (
    CanonicalModels,
    GovernedCounty,
    build_canonical_models,
    build_division,
    validate_canonical_models,
)
from src.models.division import Population
from src.models.shared.source import Source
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
from src.resolve_government import CensusDivisionRecord, DivisionCounties
from src.sources import census_2020_population, census_governments, census_gus
from src.sources.census_2020_population import DecennialPopulationTable
from src.sources.division_names import DivisionNames
from src.sources.division_relationships import load_division_relationships
from src.sources.government_units import GovernmentKind, listing_slug
from src.sources.government_units_merge import merge
from src.sources.jurisdiction_websites import JurisdictionWebsites
from src.sources.nces_lea_directory import LeaDirectory, LeaDirectoryEntry
from src.sources.place_legislative_districts import (
    PlaceDistricts,
    PlaceLegislativeDistricts,
)
from src.sources.snapshot import load_snapshot, source_from_snapshot
from src.sources.usagov_state_governments import StateWebsite, StateWebsites
from src.sources.website_checks import WebsiteCheck, WebsiteChecks, website_source
from src.utils.deterministic_id import generate_id
from src.utils.feature_flags import missing_flagged_fields

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
# No researched websites, so a test sees only the listed and checked ones.
NO_RESEARCHED_WEBSITES = JurisdictionWebsites()


def _slug(text: str) -> str:
    return "_".join(re.findall(r"[a-z0-9]+", text.lower()))


def _source(*, dataset: str) -> Source:
    return Source(
        slug=_slug(f"census {dataset} 2026"),
        source_name="U.S. Census Bureau",
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://www.census.gov/",
        source_description="Controlled Phase 9 fixture",
        dataset=dataset,
        release="2026",
        retrieval_date=datetime(2026, 9, 23, 17, 17, 58, tzinfo=UTC),
    )


def _government(**overrides) -> GovernmentRecord:
    values = {
        "census_government_id": "161205",
        "name": "CITY OF SAUSALITO",
        "normalized_name": "city of sausalito",
        "government_type": GovernmentType.MUNICIPAL,
        "government_subtype": "2 - MUNICIPAL",
        "unit_type_code": "2",
        "state_fips": "06",
        "county_fips": "041",
        "place_fips": "70364",
        "state": "CA",
        "county_name": "MARIN",
        "website": "https://www.sausalito.gov/",
        "is_active": True,
        "source": _source(dataset="Government Units Survey"),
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
        "place_fips": "70364",
        "cousub_fips": None,
        "lea": None,
        "lsad": "25",
        "classfp": "C1",
        "mtfcc": "G4110",
        "funcstat": "A",
        "geometry_source": _source(dataset="TIGER/Line"),
        "geometry_url": (
            "https://tigerweb.geo.census.gov/example?where=GEOID%3D'0670364'&f=geojson"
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


AUSTIN_ISD = "ocd-division/country:us/state:tx/county:travis/school_district:austin_isd"


def _austin_isd_division() -> CensusDivisionRecord:
    return _division(
        layer="school_district_unified",
        geography_type="school_district",
        geoid="4808940",
        geoidfq="9700000US4808940",
        name="Austin Independent School District",
        namelsad=None,
        state_fips="48",
        place_fips=None,
        lea="08940",
        lsad="00",
        classfp=None,
        mtfcc="G5420",
        funcstat="E",
    )


def _austin_isd_verified() -> OCDIDValidationResult:
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=_candidate(AUSTIN_ISD),
        canonical_ocdid=AUSTIN_ISD,
        canonical_name="austin isd",
        canonical_geoid="4808940",
    )


def test_a_school_district_display_name_is_its_tiger_name() -> None:
    division = build_division(
        division=_austin_isd_division(), validation=_austin_isd_verified()
    )

    assert division.display_name == "Austin Independent School District"
    assert division.other_names == []
    assert division.sourcing.fields["display_name"] == list(
        division.sourcing.fields["geometries"]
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
        for identifier in division.identifiers or []
    }
    assert identifiers == {
        ("census", "geoid"): "0670364",
        ("census", "geoidfq"): "1600000US0670364",
        ("census", "statefp"): "06",
        ("census", "placefp"): "70364",
        ("census", "lsad"): "25",
        ("census", "classfp"): "C1",
        ("census", "mtfcc"): "G4110",
        ("census", "funcstat"): "A",
        ("census", "namelsad"): "Sausalito city",
    }

    assert len(division.geometries or []) == 1
    geometry = division.geometries[0]
    assert str(geometry.url).endswith("where=GEOID%3D%270670364%27&f=geojson")
    assert geometry.valid_from == datetime(2026, 1, 1, tzinfo=UTC)
    assert geometry.valid_to is None

    [geometry_source] = division.sourcing.sources_for("geometries")
    assert geometry_source.dataset == "TIGER/Line"
    [geoid_source] = division.sourcing.sources_for("identifiers.census.geoid")
    assert geoid_source == geometry_source


def test_build_division_lists_each_county_cited_to_its_source() -> None:
    place_counties = _source(dataset="National Place by County")
    county_names = _source(dataset="TIGER/Line Shapefiles, COUNTY")
    division = build_division(
        division=_division(
            geoid="4805000",
            counties=DivisionCounties(
                countyfp=["209", "453", "491"],
                names=["Hays", "Travis", "Williamson"],
                countyfp_source=place_counties,
                names_source=county_names,
            ),
        ),
        validation=_verified(),
    )

    census = [
        (identifier.id_type, identifier.value)
        for identifier in division.identifiers or []
        if identifier.id_type in ("countyfp", "county_names")
    ]
    assert census == [
        ("countyfp", "209"),
        ("countyfp", "453"),
        ("countyfp", "491"),
        ("county_names", "Hays"),
        ("county_names", "Travis"),
        ("county_names", "Williamson"),
    ]
    assert division.sourcing.sources_for("identifiers.census.countyfp") == [
        place_counties
    ]
    assert division.sourcing.sources_for("identifiers.census.county_names") == [
        county_names
    ]
    assert division.sourcing.uncited_sources() == []


def test_build_division_without_counties_lists_no_county_identifiers() -> None:
    division = build_division(division=_division(), validation=_verified())

    assert not [
        identifier
        for identifier in division.identifiers or []
        if identifier.id_type in ("countyfp", "county_names")
    ]
    assert division.sourcing.sources_for("identifiers.census.countyfp") == []


def test_build_division_puts_the_land_and_water_area_on_its_geometry() -> None:
    division = build_division(
        division=_division(land_area_m2=4568670, water_area_m2=1279706),
        validation=_verified(),
    )

    [geometry] = division.geometries
    assert (geometry.land_area_m2, geometry.water_area_m2) == (4568670, 1279706)
    assert division.sourcing.sources_for("geometries")[0].dataset == "TIGER/Line"


def test_build_division_leaves_area_unset_when_census_gives_none() -> None:
    division = build_division(division=_division(), validation=_verified())

    [geometry] = division.geometries
    assert (geometry.land_area_m2, geometry.water_area_m2) == (None, None)


def test_build_division_records_the_gnis_id_cited_to_tiger() -> None:
    division = build_division(
        division=_division(gnis="02411834"), validation=_verified()
    )

    gnis = [
        identifier.value
        for identifier in division.identifiers or []
        if (identifier.authority, identifier.id_type) == ("usgs", "gnis")
    ]
    assert gnis == ["02411834"]
    assert division.sourcing.sources_for("identifiers.usgs.gnis") == (
        division.sourcing.sources_for("geometries")
    )


def test_build_division_without_a_gnis_id_lists_none() -> None:
    division = build_division(division=_division(), validation=_verified())

    assert not [
        identifier
        for identifier in division.identifiers or []
        if identifier.authority == "usgs"
    ]
    assert division.sourcing.sources_for("identifiers.usgs.gnis") == []


def test_build_division_leaves_geometry_undated_without_release() -> None:
    source = _source(dataset="TIGER/Line").model_copy(
        update={"release": None}
    )

    division = build_division(
        division=_division(geometry_source=source),
        validation=_verified(),
    )

    assert division.geometries[0].valid_from is None
    assert division.geometries[0].valid_to is None


def test_build_division_preserves_distinct_tiger_names_as_aliases() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
    )

    assert division.other_names == ["Sausalito city"]


def test_canonical_construction_rejects_quarantined_identity() -> None:
    candidate = _candidate("ocd-division/country:us/state:ca/place:not_canonical")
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
    """The governs edge is stored once, on the Division."""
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
    assert jurisdiction.name == "City of Sausalito"
    assert jurisdiction.other_names == []
    assert [source.dataset for source in jurisdiction.sourcing.sources_for("name")] == [
        "Government Units Survey",
        "TIGER/Line",
    ]
    assert jurisdiction.classification is ClassificationEnum.GOVERNMENT
    assert jurisdiction.administrative_levels == [AdministrativeLevel.LOCALITY]
    assert jurisdiction.identifiers.get("gus_pid", "census").value == "161205"
    assert "division_relationships" not in jurisdiction.model_dump()

    assert models.division.jurisdiction_id == jurisdiction.ocdid
    [edge_source] = models.division.sourcing.sources_for("jurisdiction_id")
    assert edge_source.dataset == "Government Units Survey"


def test_build_jurisdiction_records_the_gus_unit_type_after_its_gus_pid() -> None:
    jurisdiction = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    ).jurisdiction

    assert [(i.authority, i.id_type, i.value) for i in jurisdiction.identifiers] == [
        ("census", "gus_pid", "161205"),
        ("census", "gus_unit_type", "2"),
    ]
    [source] = jurisdiction.sourcing.sources_for("identifiers.census.gus_unit_type")
    assert source.dataset == "Government Units Survey"


def test_build_jurisdiction_rejects_a_government_without_a_unit_type_code() -> None:
    with pytest.raises(ValidationError, match="gus_unit_type"):
        build_canonical_models(
            government=_government(unit_type_code=None),
            resolved_division=_division(),
            validation=_verified(),
        )


def test_a_listed_website_that_loads_is_the_jurisdiction_url() -> None:
    check = WebsiteCheck(
        requested_url="https://www.sausalito.gov/",
        final_url="https://www.sausalito.gov/",
        status_code=200,
        checked_at=datetime(2026, 12, 27, tzinfo=UTC),
    )

    jurisdiction = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        website_checks=WebsiteChecks.from_checks([check]),
        jurisdiction_websites=NO_RESEARCHED_WEBSITES,
    ).jurisdiction

    assert str(jurisdiction.url) == "https://www.sausalito.gov/"
    assert jurisdiction.sourcing.sources_for("url") == [
        _government().source,
        website_source(check),
    ]


def test_a_listed_website_without_a_check_that_loads_leaves_url_empty_and_uncited() -> None:
    jurisdiction = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        jurisdiction_websites=NO_RESEARCHED_WEBSITES,
    ).jurisdiction

    assert jurisdiction.url is None
    assert "url" not in jurisdiction.sourcing.fields


def test_a_researched_website_in_the_repository_file_is_the_url() -> None:
    placeholder = WebsiteCheck(
        requested_url="http://www.ci.sausalito.ca.us",
        final_url="http://www.ci.sausalito.ca.us/",
        status_code=200,
        checked_at=datetime(2026, 12, 27, tzinfo=UTC),
        title="IIS Windows Server",
        rejected="IIS default page",
    )

    jurisdiction = build_canonical_models(
        government=_government(website="http://www.ci.sausalito.ca.us"),
        resolved_division=_division(),
        validation=_verified(),
        website_checks=WebsiteChecks.from_checks([placeholder]),
    ).jurisdiction

    assert str(jurisdiction.url) == "https://www.sausalito.gov/"
    [cited] = jurisdiction.sourcing.sources_for("url")
    assert cited.source_type == SourceType.HUMAN
    assert str(cited.source_url) == "https://www.sausalito.gov/"


SAUSALITO_GOV = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"


def test_people_and_meetings_pages_are_on_the_governing_body_not_the_jurisdiction() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )

    assert models.jurisdiction.metadata is None
    assert "metadata.urls" not in models.jurisdiction.sourcing.fields
    (council,) = models.organizations
    assert [page["url_type"] for page in council.metadata.model_extra["urls"]] == [
        "people",
        "meetings",
    ]
    assert council.sourcing.sources_for("metadata.urls")


def test_school_government_uses_school_system_jurisdiction_classification() -> None:
    division_ocdid = (
        "ocd-division/country:us/state:tx/county:travis/"
        "school_district:austin_independent_school_district"
    )
    validation = OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=OCDIDCandidate(
            value=division_ocdid,
            rule="school.county",
            rule_version="1",
            transformations=(
                "state_code.lower",
                "county_name.slug",
                "division_name.slug",
            ),
            hierarchy=(
                "country:us",
                "state:tx",
                "county:travis",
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
            place_fips=None,
            lea="08940",
        ),
        validation=validation,
    )

    assert models.jurisdiction.classification is ClassificationEnum.SCHOOL_SYSTEM
    assert models.jurisdiction.ocdid.endswith("/school_system")
    assert models.jurisdiction.name == "Austin Independent School District"
    assert models.jurisdiction.other_names == ["AUSTIN IND SCH DIST 901"]
    assert [
        source.dataset for source in models.jurisdiction.sourcing.sources_for("name")
    ] == ["TIGER/Line"]
    assert [
        source.dataset
        for source in models.jurisdiction.sourcing.sources_for("other_names")
    ] == ["Government Units Survey"]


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

    assert (
        models.division.updated_at == resolved_division.geometry_source.retrieval_date
    )
    assert models.jurisdiction.updated_at == government.source.retrieval_date


def test_new_records_are_created_when_observed_and_not_deleted() -> None:
    government = _government()
    resolved_division = _division()

    models = build_canonical_models(
        government=government,
        resolved_division=resolved_division,
        validation=_verified(),
    )

    assert (
        models.division.created_at == resolved_division.geometry_source.retrieval_date
    )
    assert models.jurisdiction.created_at == government.source.retrieval_date
    assert models.division.deleted_at is None
    assert models.jurisdiction.deleted_at is None


def test_build_jurisdiction_carries_prior_created_at_forward() -> None:
    first_written = datetime(2025, 3, 1, tzinfo=UTC)
    prior = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    ).jurisdiction.model_copy(update={"created_at": first_written})

    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        prior_jurisdiction=prior,
    )

    assert models.jurisdiction.created_at == first_written
    assert models.jurisdiction.updated_at == _government().source.retrieval_date


def test_build_division_carries_prior_created_at_forward() -> None:
    first_written = datetime(2025, 3, 1, tzinfo=UTC)
    prior = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    ).division.model_copy(update={"created_at": first_written})

    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        prior_division=prior,
    )

    assert models.division.created_at == first_written


def _rechecked(dataset: str) -> Source:
    return _source(dataset=dataset).model_copy(
        update={"retrieval_date": datetime(2026, 11, 2, 8, 0, tzinfo=UTC)}
    )


def test_unchanged_regeneration_keeps_updated_at_and_advances_accurate_asof() -> None:
    last_changed = datetime(2025, 6, 1, tzinfo=UTC)
    first = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )
    prior_division = first.division.model_copy(update={"updated_at": last_changed})
    prior_jurisdiction = first.jurisdiction.model_copy(
        update={"updated_at": last_changed}
    )

    models = build_canonical_models(
        government=_government(source=_rechecked("Government Units Survey")),
        resolved_division=_division(geometry_source=_rechecked("TIGER/Line")),
        validation=_verified(),
        prior_division=prior_division,
        prior_jurisdiction=prior_jurisdiction,
    )

    checked = datetime(2026, 11, 2, 8, 0, tzinfo=UTC)
    assert models.division.updated_at == last_changed
    assert models.division.accurate_asof == checked
    assert models.jurisdiction.updated_at == last_changed
    assert models.jurisdiction.accurate_asof == checked


def test_changed_content_advances_updated_at() -> None:
    last_changed = datetime(2025, 6, 1, tzinfo=UTC)
    first = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )

    models = build_canonical_models(
        government=_government(
            source=_rechecked("Government Units Survey"),
            name="TOWN OF SAUSALITO",
        ),
        resolved_division=_division(
            geometry_source=_rechecked("TIGER/Line"),
            namelsad="Sausalito town",
        ),
        validation=_verified(),
        prior_division=first.division.model_copy(update={"updated_at": last_changed}),
        prior_jurisdiction=first.jurisdiction.model_copy(
            update={"updated_at": last_changed}
        ),
    )

    checked = datetime(2026, 11, 2, 8, 0, tzinfo=UTC)
    assert models.division.updated_at == checked
    assert models.jurisdiction.updated_at == checked
    assert models.division.created_at == first.division.created_at
    assert models.jurisdiction.created_at == first.jurisdiction.created_at


def test_build_jurisdiction_sets_sorted_feature_flags_for_populated_fields() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        website_checks=WebsiteChecks.from_checks(
            [
                WebsiteCheck(
                    requested_url="https://www.sausalito.gov/",
                    final_url="https://www.sausalito.gov/",
                    status_code=200,
                    checked_at=datetime(2026, 12, 27, tzinfo=UTC),
                )
            ]
        ),
    )

    assert models.jurisdiction.feature_flags == [
        "identifiers",
        "sourcing",
        "url",
    ]


def test_build_jurisdiction_omits_url_flag_when_website_is_unknown() -> None:
    models = build_canonical_models(
        government=_government(website=None),
        resolved_division=_division(),
        validation=_verified(),
        jurisdiction_websites=NO_RESEARCHED_WEBSITES,
    )

    assert "url" not in models.jurisdiction.feature_flags


def test_build_jurisdiction_carries_prior_flags_forward_and_keeps_dropped_ones() -> (
    None
):
    prior = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    ).jurisdiction.model_copy(update={"feature_flags": ["governing_charter", "url"]})

    models = build_canonical_models(
        government=_government(website=None),
        resolved_division=_division(),
        validation=_verified(),
        prior_jurisdiction=prior,
        jurisdiction_websites=NO_RESEARCHED_WEBSITES,
    )

    flags = models.jurisdiction.feature_flags
    assert flags == sorted(flags)
    assert "governing_charter" in flags  # carried forward though the record has none
    assert "url" in flags  # kept though the website is now missing
    assert models.jurisdiction.url is None
    assert missing_flagged_fields(models.jurisdiction) == ["governing_charter", "url"]


def test_build_jurisdiction_flags_are_identical_across_builds() -> None:
    first = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )
    second = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        prior_jurisdiction=first.jurisdiction,
    )

    assert second.jurisdiction.feature_flags == first.jurisdiction.feature_flags


def test_build_division_classification_is_the_ocd_type_not_the_tiger_layer() -> None:
    """A TIGER county subdivision is filed under its OCD type, not 'county_subdivision'."""
    value = "ocd-division/country:us/state:ma/place:amherst"
    validation = OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=_candidate(value),
        canonical_ocdid=value,
        canonical_name="Amherst",
    )
    division = build_division(
        division=_division(
            layer="county_subdivision",
            geography_type="county_subdivision",
            geoid="2501501325",
            name="Amherst",
            state_fips="25",
            cousub_fips="01325",
            place_fips=None,
        ),
        validation=validation,
    )
    assert division.classification == "place"


def test_canonical_models_take_the_organizations_from_the_resolver(monkeypatch) -> None:
    import src.build_canonical_models as builder
    from src.models.organization import Organization

    seen: list[str] = []

    def fake_resolver(jurisdiction_ocdid: str) -> list[Organization]:
        seen.append(jurisdiction_ocdid)
        return [
            Organization(
                created_at=CREATED_AT,
                jurisdiction_id=jurisdiction_ocdid,
                name="Sausalito City Council",
                classification="legislature",
            )
        ]

    monkeypatch.setattr(builder, "resolve_organizations", fake_resolver)
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )
    jurisdiction = models.jurisdiction
    assert seen == [jurisdiction.ocdid]
    assert "organizations" not in type(jurisdiction).model_fields
    [council] = models.organizations
    assert council.jurisdiction_id == jurisdiction.ocdid
    assert council.ocdid == f"ocd-organization/{council.id}"
    assert [post.label for post in models.posts] == ["Mayor", "Vice Mayor", "Councilmember"]
    assert {post.organization_id for post in models.posts} == {council.ocdid}


def _seat(organization_id, label: str):
    from src.models.post import Post

    return Post(
        created_at=CREATED_AT,
        organization_id=organization_id,
        label=label,
        classification="at_large",
    )


def test_canonical_models_carry_the_posts_of_their_organizations() -> None:
    from src.models.organization import Organization

    council = Organization(
        created_at=CREATED_AT,
        jurisdiction_id=SAUSALITO_GOV,
        name="Sausalito City Council",
        classification="legislature",
    )
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        organizations=[council],
        posts=[_seat(council.ocdid, "Seat 2"), _seat(council.ocdid, "Seat 1")],
    )

    assert [post.label for post in models.posts] == ["Seat 1", "Seat 2"]
    assert {post.organization_id for post in models.posts} == {council.ocdid}


def test_canonical_models_reject_a_post_of_another_organization() -> None:
    from src.models.organization import Organization

    council = Organization(
        created_at=CREATED_AT, jurisdiction_id=SAUSALITO_GOV, name="Sausalito City Council"
    )
    other = Organization(
        created_at=CREATED_AT, jurisdiction_id=SAUSALITO_GOV, name="Planning Commission"
    )
    with pytest.raises(ValueError, match="does not have"):
        build_canonical_models(
            government=_government(),
            resolved_division=_division(),
            validation=_verified(),
            organizations=[council],
            posts=[_seat(other.ocdid, "Seat 1")],
        )


def test_canonical_models_reject_an_organization_of_another_jurisdiction() -> None:
    from src.models.organization import Organization

    tacoma = Organization(
        created_at=CREATED_AT,
        jurisdiction_id="ocd-jurisdiction/country:us/state:wa/place:tacoma/government",
        name="Tacoma City Council",
    )
    with pytest.raises(ValueError, match="belongs to"):
        build_canonical_models(
            government=_government(),
            resolved_division=_division(),
            validation=_verified(),
            organizations=[tacoma],
        )


SF_PLACE = "ocd-division/country:us/state:ca/place:san_francisco"
SF_COUNTY = "ocd-division/country:us/state:ca/county:san_francisco"


def _verified_as(value: str, name: str, rule: str) -> OCDIDValidationResult:
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=OCDIDCandidate(
            value=value,
            rule=rule,
            rule_version="1",
            transformations=("state_code.lower", "division_name.slug"),
            hierarchy=tuple(value.removeprefix("ocd-division/").split("/")),
        ),
        canonical_ocdid=value,
        canonical_name=name,
    )


def _san_francisco_models(**overrides) -> CanonicalModels:
    values = {
        "government": _government(
            census_government_id="161258",
            name="CITY AND COUNTY OF SAN FRANCISCO",
            normalized_name="city and county of san francisco",
            county_fips="075",
            place_fips="67000",
            county_name="SAN FRANCISCO",
            website="https://www.sf.gov/",
        ),
        "resolved_division": _division(
            geoid="0667000",
            geoidfq="1600000US0667000",
            name="San Francisco",
            namelsad="San Francisco city",
            place_fips="67000",
        ),
        "validation": _verified_as(
            SF_PLACE, "San Francisco city", "municipality.default"
        ),
        "governed_counties": [
            _governed_county("06", "075", "San Francisco", SF_COUNTY),
        ],
    }
    values.update(overrides)
    return build_canonical_models(**values)


def _governed_county(statefp: str, countyfp: str, name: str, ocdid: str) -> GovernedCounty:
    return GovernedCounty(
        division=_division(
            layer="county",
            geography_type="county",
            geoid=f"{statefp}{countyfp}",
            geoidfq=f"0500000US{statefp}{countyfp}",
            name=name,
            namelsad=f"{name} County",
            state_fips=statefp,
            place_fips=None,
            lsad="06",
            classfp="H6",
            mtfcc="G4020",
            funcstat="C",
            geometry_source=_source(dataset="TIGER/Line Shapefiles, COUNTY"),
        ),
        validation=_verified_as(ocdid, f"{name} County", "county.default"),
    )


def test_a_city_that_governs_its_county_lists_both_levels() -> None:
    models = _san_francisco_models()

    assert models.jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:ca/place:san_francisco/government"
    )
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.LOCALITY,
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
    ]
    assert models.division.ocdid == SF_PLACE
    assert models.division.jurisdiction_id == models.jurisdiction.ocdid


def test_the_county_a_city_governs_points_at_the_citys_jurisdiction() -> None:
    models = _san_francisco_models()

    [county] = models.counties
    assert county.ocdid == SF_COUNTY
    assert county.jurisdiction_id == models.jurisdiction.ocdid
    assert county.identifiers.get("classfp", "census").value == "H6"
    assert {
        source.dataset
        for source in county.sourcing.sources_for("jurisdiction_id")
    } == {"Government Units Survey", "TIGER/Line Shapefiles, COUNTY"}
    assert {
        source.dataset
        for source in models.jurisdiction.sourcing.sources_for("administrative_levels")
    } == {"Government Units Survey", "TIGER/Line Shapefiles, COUNTY"}
    assert county.sourcing.uncited_sources() == []


def test_a_city_without_a_county_writes_no_county() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
    )

    assert models.counties == []


def test_the_county_a_city_governs_keeps_its_prior_created_at() -> None:
    first_written = datetime(2025, 3, 1, tzinfo=UTC)
    prior = _san_francisco_models().counties[0].model_copy(
        update={"created_at": first_written}
    )

    models = _san_francisco_models(prior_counties=[prior])

    assert models.counties[0].created_at == first_written


NYC_PLACE = "ocd-division/country:us/state:ny/place:new_york"
NEW_YORK_COUNTY = "ocd-division/country:us/state:ny/county:new_york"
BRONX = "ocd-division/country:us/state:ny/county:bronx"


def _new_york_models(**overrides) -> CanonicalModels:
    return build_canonical_models(
        **overrides,
        government=_government(
            census_government_id="166289",
            name="CITY OF NEW YORK",
            normalized_name="city of new york",
            state_fips="36",
            state="NY",
            county_fips="061",
            place_fips="51000",
            county_name="NEW YORK",
            website="https://www.nyc.gov/",
        ),
        resolved_division=_division(
            geoid="3651000",
            geoidfq="1600000US3651000",
            name="New York",
            namelsad="New York city",
            state_fips="36",
            place_fips="51000",
            counties=DivisionCounties(
                countyfp=["005", "061"],
                countyfp_source=_source(dataset="Place by County Relationship File"),
            ),
        ),
        validation=_verified_as(NYC_PLACE, "New York city", "municipality.default"),
        governed_counties=[
            _governed_county("36", "005", "Bronx", BRONX),
            _governed_county("36", "061", "New York", NEW_YORK_COUNTY),
        ],
    )


def test_a_city_governing_several_counties_points_each_at_its_jurisdiction() -> None:
    models = _new_york_models()

    assert [county.ocdid for county in models.counties] == [BRONX, NEW_YORK_COUNTY]
    assert {county.jurisdiction_id for county in models.counties} == {
        models.jurisdiction.ocdid
    }
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.LOCALITY,
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
    ]


def test_a_county_no_government_names_cites_the_place_link() -> None:
    bronx, new_york = _new_york_models().counties

    assert {
        source.dataset for source in bronx.sourcing.sources_for("jurisdiction_id")
    } == {
        "Government Units Survey",
        "TIGER/Line Shapefiles, COUNTY",
        "Place by County Relationship File",
    }
    assert {
        source.dataset for source in new_york.sourcing.sources_for("jurisdiction_id")
    } == {"Government Units Survey", "TIGER/Line Shapefiles, COUNTY"}
    assert bronx.sourcing.uncited_sources() == []


def test_a_county_cites_further_sources_for_its_link() -> None:
    publication = _source(dataset="Individual State Descriptions: 2022 Census of Governments")
    governed = _governed_county("06", "075", "San Francisco", SF_COUNTY).model_copy(
        update={"sources": [publication]}
    )

    [county] = _san_francisco_models(governed_counties=[governed]).counties

    assert {
        source.dataset for source in county.sourcing.sources_for("jurisdiction_id")
    } == {
        "Government Units Survey",
        "TIGER/Line Shapefiles, COUNTY",
        "Individual State Descriptions: 2022 Census of Governments",
    }


def test_a_city_governing_several_counties_round_trips_through_validation() -> None:
    models = _new_york_models()

    assert validate_canonical_models(models) == models


def test_the_county_a_city_governs_round_trips_through_validation() -> None:
    models = _san_francisco_models()

    assert validate_canonical_models(models) == models


def test_a_division_lists_its_ocd_aliases_cited_to_open_civic_data() -> None:
    roster = _source(dataset="ocd-division-ids/identifiers/country-us.csv")
    validation = _verified_as(
        "ocd-division/country:us/state:md/place:baltimore", "Baltimore city",
        "municipality.default",
    ).model_copy(
        update={
            "aliases": ("ocd-division/country:us/state:md/county:baltimore_city",),
            "aliases_sources": (roster,),
        }
    )

    division = build_division(division=_division(), validation=validation)

    assert [
        identifier.value for identifier in division.identifiers.get_all("alias", "ocd")
    ] == ["ocd-division/country:us/state:md/county:baltimore_city"]
    assert {
        source.dataset for source in division.sourcing.sources_for("identifiers.ocd.alias")
    } == {"ocd-division-ids/identifiers/country-us.csv"}
    assert division.sourcing.uncited_sources() == []


def test_a_division_without_aliases_lists_no_alias() -> None:
    division = build_division(division=_division(), validation=_verified())

    assert division.identifiers.get_all("alias", "ocd") == []


def _roster() -> Source:
    return _source(dataset="ocd-division-ids/identifiers/country-us.csv")


def _canonical(
    value: str, name: str, rule: str, geoid: str, aliases: tuple[str, ...]
) -> OCDIDValidationResult:
    return _verified_as(value, name, rule).model_copy(
        update={"canonical_geoid": geoid, "aliases": aliases, "aliases_sources": (_roster(),)}
    )


def _coterminous_san_francisco_models() -> CanonicalModels:
    canonical = _canonical(
        SF_COUNTY, "San Francisco County", "municipality.default", "06075", (SF_PLACE,)
    )
    county = _governed_county("06", "075", "San Francisco", SF_COUNTY)
    return _san_francisco_models(
        validation=canonical,
        governed_counties=[county.model_copy(update={"validation": canonical})],
    )


def test_a_city_and_county_with_one_canonical_id_write_one_division() -> None:
    models = _coterminous_san_francisco_models()

    assert models.division.ocdid == SF_COUNTY
    assert models.division.identifiers.get("geoid", "census").value == "06075"
    assert [
        identifier.value for identifier in models.division.identifiers.get_all("alias", "ocd")
    ] == [SF_PLACE]
    assert models.counties == []


def test_a_government_on_its_canonical_county_lists_the_county_level_first() -> None:
    models = _coterminous_san_francisco_models()

    assert models.jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:ca/county:san_francisco/government"
    )
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        AdministrativeLevel.LOCALITY,
    ]
    assert models.division.jurisdiction_id == models.jurisdiction.ocdid
    assert {
        source.dataset for source in models.division.sourcing.sources_for("jurisdiction_id")
    } == {"Government Units Survey", "TIGER/Line Shapefiles, COUNTY"}


def test_one_division_for_a_city_and_county_round_trips_through_validation() -> None:
    models = _coterminous_san_francisco_models()

    assert validate_canonical_models(models) == models


BALTIMORE = "ocd-division/country:us/state:md/place:baltimore"
BALTIMORE_CITY_COUNTY = "ocd-division/country:us/state:md/county:baltimore_city"


def _baltimore_models() -> CanonicalModels:
    canonical = _canonical(
        BALTIMORE, "Baltimore city", "municipality.default", "2404000",
        (BALTIMORE_CITY_COUNTY,),
    )
    county = _governed_county("24", "510", "Baltimore", BALTIMORE_CITY_COUNTY)
    county = county.model_copy(
        update={
            "division": county.division.model_copy(update={"classfp": "C7"}),
            "validation": canonical,
        }
    )
    return build_canonical_models(
        government=_government(
            census_government_id="185028",
            name="CITY OF BALTIMORE",
            normalized_name="city of baltimore",
            state_fips="24",
            state="MD",
            county_fips="510",
            place_fips="04000",
            county_name="BALTIMORE CITY",
            website="https://www.baltimorecity.gov/",
        ),
        resolved_division=_division(
            geoid="2404000",
            geoidfq="1600000US2404000",
            name="Baltimore",
            namelsad="Baltimore city",
            state_fips="24",
            place_fips="04000",
        ),
        validation=canonical,
        governed_counties=[county],
    )


def test_an_independent_city_writes_one_division_on_its_canonical_place() -> None:
    models = _baltimore_models()

    assert models.division.ocdid == BALTIMORE
    assert models.division.identifiers.get("geoid", "census").value == "2404000"
    assert [
        identifier.value for identifier in models.division.identifiers.get_all("alias", "ocd")
    ] == [BALTIMORE_CITY_COUNTY]
    assert models.counties == []
    assert models.jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:md/place:baltimore/government"
    )
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.LOCALITY,
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
    ]


DENVER = "ocd-division/country:us/state:co/place:denver"
DENVER_COUNTY = "ocd-division/country:us/state:co/county:denver"


def _denver_models() -> CanonicalModels:
    canonical = _canonical(
        DENVER_COUNTY, "Denver County", "municipality.default", "08031", (DENVER,)
    )
    county = _governed_county("08", "031", "Denver", DENVER_COUNTY)
    return build_canonical_models(
        government=_government(
            census_government_id="117346",
            name="CITY AND COUNTY OF DENVER",
            normalized_name="city and county of denver",
            political_code="CITY AND COUNTY",
            state_fips="08",
            state="CO",
            county_fips="031",
            place_fips="20000",
            county_name="DENVER",
            website="https://www.denvergov.org/",
        ),
        resolved_division=_division(
            geoid="0820000",
            geoidfq="1600000US0820000",
            name="Denver",
            namelsad="Denver city",
            state_fips="08",
            place_fips="20000",
        ),
        validation=canonical,
        governed_counties=[county.model_copy(update={"validation": canonical})],
    )


def test_a_consolidated_city_and_county_writes_one_division_on_its_canonical_county() -> None:
    models = _denver_models()

    assert models.division.ocdid == DENVER_COUNTY
    assert models.division.identifiers.get("geoid", "census").value == "08031"
    assert models.division.identifiers.get("classfp", "census").value == "H6"
    assert [
        identifier.value for identifier in models.division.identifiers.get_all("alias", "ocd")
    ] == [DENVER]
    assert models.counties == []
    assert models.jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:co/county:denver/government"
    )
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        AdministrativeLevel.LOCALITY,
    ]
    assert models.division.jurisdiction_id == models.jurisdiction.ocdid
    assert validate_canonical_models(models) == models


KING_COUNTY = "ocd-division/country:us/state:wa/county:king"


def test_an_ordinary_county_government_writes_its_own_county_division() -> None:
    models = build_canonical_models(
        government=_government(
            census_government_id="183002",
            name="KING COUNTY",
            normalized_name="king county",
            government_type=GovernmentType.COUNTY,
            government_subtype="1 - COUNTY",
            state_fips="53",
            state="WA",
            county_fips="033",
            place_fips=None,
            county_name="KING",
            website="https://kingcounty.gov/",
        ),
        resolved_division=_division(
            layer="county",
            geography_type="county",
            geoid="53033",
            geoidfq="0500000US53033",
            name="King",
            namelsad="King County",
            state_fips="53",
            place_fips=None,
            lsad="06",
            classfp="H1",
            mtfcc="G4020",
        ),
        validation=_verified_as(KING_COUNTY, "King County", "county.default"),
    )

    assert models.division.ocdid == KING_COUNTY
    assert models.division.identifiers.get("classfp", "census").value == "H1"
    assert models.jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:wa/county:king/government"
    )
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.ADMINISTRATIVE_AREA_2
    ]
    assert models.division.relationships == []
    assert models.counties == []


INDIANAPOLIS = "ocd-division/country:us/state:in/place:indianapolis"
MARION = "ocd-division/country:us/state:in/county:marion"


def _indianapolis_models() -> CanonicalModels:
    publication = _source(dataset="Individual State Descriptions: 2022 Census of Governments")
    return build_canonical_models(
        government=_government(
            census_government_id="207957",
            name="CITY OF INDIANAPOLIS",
            normalized_name="city of indianapolis",
            state_fips="18",
            state="IN",
            county_fips="097",
            place_fips="36003",
            county_name="MARION",
            website="https://www.indy.gov/",
        ),
        resolved_division=_division(
            layer="consolidated_city",
            geography_type="consolidated_city",
            geoid="1836000",
            geoidfq="1700000US1836000",
            name="Indianapolis",
            namelsad="Indianapolis city",
            state_fips="18",
            place_fips=None,
            concity_fips="36000",
            classfp="C3",
            mtfcc="G4120",
            geometry_source=_source(dataset="TIGER/Line Shapefiles, CONCITY"),
            counties=DivisionCounties(countyfp=["097"], countyfp_source=publication),
        ),
        validation=_verified_as(INDIANAPOLIS, "Indianapolis", "municipality.default"),
        governed_counties=[
            _governed_county("18", "097", "Marion", MARION).model_copy(
                update={"sources": [publication]}
            ),
        ],
    )


def test_a_city_on_its_consolidated_city_governs_its_county() -> None:
    models = _indianapolis_models()

    assert models.jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:in/place:indianapolis/government"
    )
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.LOCALITY,
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
    ]
    [marion] = models.counties
    assert marion.ocdid == MARION
    assert marion.jurisdiction_id == models.jurisdiction.ocdid


def test_a_consolidated_city_lists_its_code_and_its_county() -> None:
    division = _indianapolis_models().division

    assert division.identifiers.get("concityfp", "census").value == "36000"
    assert division.identifiers.get("placefp", "census") is None
    assert division.identifiers.get("countyfp", "census").value == "097"
    assert {
        source.dataset
        for source in division.sourcing.sources_for("identifiers.census.countyfp")
    } == {"Individual State Descriptions: 2022 Census of Governments"}


def test_a_city_on_its_consolidated_city_round_trips_through_validation() -> None:
    models = _indianapolis_models()

    assert validate_canonical_models(models) == models


def _within(division) -> list:
    return [
        relationship
        for relationship in division.relationships
        if relationship.relationship_type is RelationshipType.WITHIN
    ]


def test_a_consolidated_city_lies_within_the_county_it_governs() -> None:
    division = _indianapolis_models().division

    [within] = _within(division)
    assert within.target_model is TargetModel.DIVISION
    assert within.target_id == MARION
    assert {
        source.dataset
        for source in division.sourcing.sources_for(f"relationships.{within.id}")
    } == {"Individual State Descriptions: 2022 Census of Governments"}


JACKSONVILLE = "ocd-division/country:us/state:fl/place:jacksonville"
DUVAL = "ocd-division/country:us/state:fl/county:duval"


def _jacksonville_models() -> CanonicalModels:
    return build_canonical_models(
        government=_government(
            census_government_id="113475",
            name="CITY OF JACKSONVILLE",
            normalized_name="city of jacksonville",
            state_fips="12",
            state="FL",
            county_fips="031",
            place_fips="35000",
            county_name="DUVAL",
            website="https://www.jacksonville.gov/",
        ),
        resolved_division=_division(
            geoid="1235000",
            geoidfq="1600000US1235000",
            name="Jacksonville",
            namelsad="Jacksonville city",
            state_fips="12",
            place_fips="35000",
            counties=DivisionCounties(
                countyfp=["031"],
                countyfp_source=_source(dataset="Place by County Relationship File"),
            ),
        ),
        validation=_verified_as(JACKSONVILLE, "Jacksonville", "municipality.default"),
        governed_counties=[_governed_county("12", "031", "Duval", DUVAL)],
    )


def test_a_city_in_one_county_lies_within_the_county_it_governs() -> None:
    models = _jacksonville_models()

    [within] = _within(models.division)
    assert within.target_id == DUVAL
    assert {
        source.dataset
        for source in models.division.sourcing.sources_for(f"relationships.{within.id}")
    } == {"Place by County Relationship File"}
    assert _within(models.counties[0]) == []


def test_a_city_in_one_county_round_trips_through_validation() -> None:
    models = _jacksonville_models()

    assert validate_canonical_models(models) == models


def test_a_city_in_several_counties_lies_within_none_of_them() -> None:
    models = _new_york_models()

    assert _within(models.division) == []


def test_each_county_a_listed_source_puts_inside_the_city_lies_within_it() -> None:
    models = _new_york_models(division_relationships=load_division_relationships())

    for county in models.counties:
        [within] = _within(county)
        assert within.target_id == NYC_PLACE
        assert {
            source.dataset
            for source in county.sourcing.sources_for(f"relationships.{within.id}")
        } == {"Individual State Descriptions: 2022 Census of Governments"}
        assert county.sourcing.uncited_sources() == []
    assert models.division.relationships == []


def test_listed_relationships_round_trip_through_validation() -> None:
    models = _new_york_models(division_relationships=load_division_relationships())

    assert validate_canonical_models(models) == models


PHILADELPHIA = "ocd-division/country:us/state:pa/place:philadelphia"
PHILADELPHIA_COUNTY = "ocd-division/country:us/state:pa/county:philadelphia"


def _philadelphia_models(**overrides) -> CanonicalModels:
    return build_canonical_models(
        government=_government(
            census_government_id="138997",
            name="CITY OF PHILADELPHIA",
            normalized_name="city of philadelphia",
            state_fips="42",
            state="PA",
            county_fips="101",
            place_fips="60000",
            county_name="PHILADELPHIA",
            website="https://www.phila.gov/",
        ),
        resolved_division=_division(
            geoid="4260000",
            geoidfq="1600000US4260000",
            name="Philadelphia",
            namelsad="Philadelphia city",
            state_fips="42",
            place_fips="60000",
            classfp="C5",
            counties=DivisionCounties(
                countyfp=["101"],
                countyfp_source=_source(dataset="Place by County Relationship File"),
            ),
        ),
        validation=_verified_as(PHILADELPHIA, "Philadelphia city", "municipality.default"),
        governed_counties=[
            _governed_county("42", "101", "Philadelphia", PHILADELPHIA_COUNTY)
        ],
        **overrides,
    )


def test_a_city_and_county_a_listed_source_makes_one_area_are_equal() -> None:
    models = _philadelphia_models(division_relationships=load_division_relationships())

    [equals] = models.division.relationships
    assert equals.relationship_type is RelationshipType.EQUALS
    assert equals.target_id == PHILADELPHIA_COUNTY
    assert {
        source.source_name
        for source in models.division.sourcing.sources_for(f"relationships.{equals.id}")
    } == {"Pennsylvania Historical and Museum Commission"}
    assert models.counties[0].relationships == []
    assert validate_canonical_models(models) == models


def test_without_a_listed_source_a_city_in_one_county_lies_within_it() -> None:
    [within] = _within(_philadelphia_models().division)

    assert within.target_id == PHILADELPHIA_COUNTY


def test_a_listed_relationship_needs_both_divisions_in_the_build() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        division_relationships=load_division_relationships(),
    )

    assert models.division.relationships == []


def test_a_city_and_county_written_as_one_division_relate_to_nothing() -> None:
    assert _coterminous_san_francisco_models().division.relationships == []


def test_a_city_that_governs_no_county_relates_to_nothing() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(
            counties=DivisionCounties(
                countyfp=["041"],
                countyfp_source=_source(dataset="Place by County Relationship File"),
            ),
        ),
        validation=_verified(),
    )

    assert models.division.relationships == []


DAVIDSON = "ocd-division/country:us/state:tn/county:davidson"


def _nashville_models() -> CanonicalModels:
    return build_canonical_models(
        government=_government(
            census_government_id="175728",
            name="METROPOLITAN GOVERNMENT OF NASHVILLE-DAVIDSON COUNTY",
            normalized_name="metropolitan government of nashville-davidson county",
            political_code="METROPOLITAN GOVERNMENT",
            state_fips="47",
            state="TN",
            county_fips="037",
            place_fips="52004",
            county_name="DAVIDSON",
            website="https://www.nashville.gov/",
        ),
        resolved_division=_division(
            layer="county",
            geography_type="county",
            geoid="47037",
            geoidfq="0500000US47037",
            name="Davidson",
            namelsad="Davidson County",
            state_fips="47",
            place_fips=None,
            lsad="06",
            classfp="H6",
            mtfcc="G4020",
            funcstat="C",
        ),
        validation=_verified_as(
            DAVIDSON, "Davidson County", "municipality.consolidated_county"
        ),
    )


def test_a_city_held_on_its_county_lists_the_county_level_then_locality() -> None:
    models = _nashville_models()

    assert models.jurisdiction.ocdid == (
        "ocd-jurisdiction/country:us/state:tn/county:davidson/government"
    )
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        AdministrativeLevel.LOCALITY,
    ]
    assert models.division.ocdid == DAVIDSON
    assert models.division.jurisdiction_id == models.jurisdiction.ocdid
    assert models.counties == []


DC = "ocd-division/country:us/district:dc"


def _dc_models() -> CanonicalModels:
    county = _governed_county("11", "001", "District of Columbia", DC)
    county = county.model_copy(
        update={
            "division": county.division.model_copy(
                update={"namelsad": "District of Columbia", "lsad": "00", "funcstat": "F"}
            ),
            "validation": _verified_as(DC, "District of Columbia", "county.dc"),
        }
    )
    return build_canonical_models(
        government=_government(
            census_government_id="124214",
            name="CITY OF WASHINGTON DC",
            normalized_name="city of washington dc",
            state="DC",
            state_fips="11",
            county_fips="001",
            place_fips="50000",
            county_name="WASHINGTON DC",
            website="http://www.dc.gov",
        ),
        resolved_division=county.division,
        validation=_verified_as(DC, "District of Columbia", "municipality.dc"),
        governed_counties=[county],
    )


def test_dc_lists_its_district_level_then_the_county_level_then_locality() -> None:
    models = _dc_models()

    assert models.jurisdiction.ocdid == "ocd-jurisdiction/country:us/district:dc/government"
    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.ADMINISTRATIVE_AREA_1,
        AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        AdministrativeLevel.LOCALITY,
    ]
    assert models.division.ocdid == DC
    assert models.counties == []


def test_dc_is_named_by_its_legal_name_and_keeps_the_survey_name() -> None:
    jurisdiction = _dc_models().jurisdiction

    assert jurisdiction.name == "District of Columbia"
    assert jurisdiction.other_names == ["CITY OF WASHINGTON DC"]
    [cited] = jurisdiction.sourcing.sources_for("name")
    assert str(cited.source_url) == (
        "https://code.dccouncil.gov/us/dc/council/code/sections/1-102"
    )


def test_dc_takes_its_url_from_the_usagov_directory() -> None:
    usagov = _source(dataset="State government websites")
    websites = StateWebsites(
        entries={
            "DC": StateWebsite(
                usps="DC",
                name="District of Columbia",
                page_url="https://www.usa.gov/states/district-of-columbia",
                website="https://dc.gov/",
            )
        },
        source=usagov,
    )
    county = _governed_county("11", "001", "District of Columbia", DC)

    jurisdiction = build_canonical_models(
        government=_government(
            census_government_id="124214",
            name="CITY OF WASHINGTON DC",
            normalized_name="city of washington dc",
            state="DC",
            state_fips="11",
            county_fips="001",
            place_fips="50000",
            website="http://www.dc.gov",
        ),
        resolved_division=county.division,
        validation=_verified_as(DC, "District of Columbia", "municipality.dc"),
        state_websites=websites,
    ).jurisdiction

    assert str(jurisdiction.url) == "https://dc.gov/"
    [cited] = jurisdiction.sourcing.sources_for("url")
    assert str(cited.source_url) == "https://www.usa.gov/states/district-of-columbia"


def test_an_ordinary_county_government_lists_only_the_county_level() -> None:
    models = build_canonical_models(
        government=_government(
            census_government_id="161189",
            name="COUNTY OF MARIN",
            normalized_name="county of marin",
            government_type=GovernmentType.COUNTY,
            government_subtype="1 - COUNTY",
            place_fips=None,
        ),
        resolved_division=_division(
            layer="county",
            geography_type="county",
            geoid="06041",
            geoidfq="0500000US06041",
            name="Marin",
            namelsad="Marin County",
            place_fips=None,
            lsad="06",
            classfp="H1",
            mtfcc="G4020",
        ),
        validation=_verified_as(
            "ocd-division/country:us/state:ca/county:marin",
            "Marin County",
            "county.default",
        ),
    )

    assert models.jurisdiction.administrative_levels == [
        AdministrativeLevel.ADMINISTRATIVE_AREA_2
    ]


def test_a_city_held_on_its_county_lists_the_citys_id_as_an_alias() -> None:
    whitelist = _source(dataset="ocd-division-ids/identifiers/country-us/census_whitelist.csv")
    nashville = "ocd-division/country:us/state:tn/place:nashville"
    validation = _verified_as(
        DAVIDSON, "Davidson County", "municipality.consolidated_county"
    ).model_copy(update={"aliases": (nashville,), "aliases_sources": (whitelist,)})

    models = build_canonical_models(
        government=_government(
            census_government_id="175728",
            name="METROPOLITAN GOVERNMENT OF NASHVILLE-DAVIDSON COUNTY",
            normalized_name="metropolitan government of nashville-davidson county",
            political_code="METROPOLITAN GOVERNMENT",
            state_fips="47",
            state="TN",
            county_fips="037",
            place_fips="52004",
            county_name="DAVIDSON",
        ),
        resolved_division=_division(
            layer="county", geography_type="county", geoid="47037",
            geoidfq="0500000US47037", name="Davidson", namelsad="Davidson County",
            state_fips="47", place_fips=None, lsad="06", classfp="H6",
            mtfcc="G4020", funcstat="C",
        ),
        validation=validation,
    )

    assert models.division.ocdid == DAVIDSON
    assert [
        identifier.value for identifier in models.division.identifiers.get_all("alias", "ocd")
    ] == [nashville]
    assert {
        source.dataset
        for source in models.division.sourcing.sources_for("identifiers.ocd.alias")
    } == {"ocd-division-ids/identifiers/country-us/census_whitelist.csv"}


def test_a_city_held_on_its_county_round_trips_through_validation() -> None:
    models = _nashville_models()

    assert validate_canonical_models(models) == models


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BENCHMARK_GENERAL_PURPOSE = (
    FIXTURES / "census_governments" / "govt_units_2022_general_purpose.csv"
)
ANNUAL_GENERAL_PURPOSE = FIXTURES / "census_gus" / "gov_units_2026_general_purpose.csv"
DECENNIAL_PLACES = FIXTURES / "census_2020" / "census2020_place_pop100.csv"
MARIN_CITY = "ocd-division/country:us/state:ca/cdp:marin_city"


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
            source=source_from_snapshot(parsed.metadata, slug=listing_slug(parsed.metadata)),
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
        lsad="57",
        classfp="U1",
        funcstat="S",
    )


def _marin_city_verified() -> OCDIDValidationResult:
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=OCDIDCandidate(
            value=MARIN_CITY,
            rule="cdp.default",
            rule_version="1",
            transformations=("state_code.lower", "division_name.slug"),
            hierarchy=("country:us", "state:ca", "cdp:marin_city"),
        ),
        canonical_ocdid=MARIN_CITY,
        canonical_name="Marin City",
    )


def _population_sources(division) -> list[Source]:
    return division.sourcing.sources_for("metadata.population")


def test_benchmark_population_sets_division_metadata() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        government=_benchmark_sausalito(),
    )

    assert division.metadata is not None
    assert division.metadata.population == Population(value=7199, asof="2021")


def test_benchmark_population_is_cited_to_benchmark_snapshot() -> None:
    benchmark = load_snapshot(BENCHMARK_GENERAL_PURPOSE).metadata

    division = build_division(
        division=_division(),
        validation=_verified(),
        government=_benchmark_sausalito(),
    )

    [source] = _population_sources(division)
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
    assert division.metadata.population == Population(value=7075, asof="2024")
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
    assert division.metadata.population == Population(value=7075, asof="2024")
    [source] = _population_sources(division)
    assert source.release == "2026"


def test_place_without_government_record_uses_decennial_pop100() -> None:
    division = build_division(
        division=_marin_city_division(),
        validation=_marin_city_verified(),
        decennial_population=_decennial(),
    )

    assert division.metadata is not None
    assert division.metadata.population == Population(value=2993, asof="2020-04-01")
    [source] = _population_sources(division)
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
    assert models.division.metadata.population == Population(value=7075, asof="2024")
    assert validate_canonical_models(models) == models


def _verified_named(name: str) -> OCDIDValidationResult:
    return _verified().model_copy(update={"canonical_name": name})


def _census_values(division, id_type: str) -> list[str]:
    return [
        identifier.value
        for identifier in division.identifiers or []
        if (identifier.authority, identifier.id_type) == ("census", id_type)
    ]


def test_a_place_display_name_is_its_tiger_name_not_the_ocd_name() -> None:
    division = build_division(
        division=_division(), validation=_verified_named("Sausalito city")
    )

    assert division.display_name == "Sausalito"
    assert division.other_names == ["Sausalito city"]
    assert division.sourcing.sources_for("display_name") == (
        division.sourcing.sources_for("geometries")
    )


def test_a_cdp_display_name_is_its_tiger_name() -> None:
    division = build_division(
        division=_marin_city_division(),
        validation=_marin_city_verified().model_copy(
            update={"canonical_name": "Marin City CDP"}
        ),
    )

    assert division.display_name == "Marin City"
    assert division.other_names == ["Marin City CDP"]
    assert _census_values(division, "namelsad") == ["Marin City CDP"]


def test_a_place_records_its_namelsad_cited_to_tiger() -> None:
    division = build_division(division=_division(), validation=_verified())

    assert _census_values(division, "namelsad") == ["Sausalito city"]
    assert division.sourcing.sources_for("identifiers.census.namelsad") == (
        division.sourcing.sources_for("geometries")
    )


@pytest.mark.parametrize(
    ("layer", "geoid", "name", "namelsad", "codes"),
    [
        (
            "consolidated_city",
            "1836000",
            "Indianapolis",
            "Indianapolis city",
            {"concity_fips": "36000", "place_fips": None},
        ),
        (
            "county_subdivision",
            "2501501325",
            "Amherst",
            "Amherst town",
            {"cousub_fips": "01325", "place_fips": None},
        ),
    ],
)
def test_other_place_type_divisions_use_the_tiger_name_and_record_namelsad(
    layer: str, geoid: str, name: str, namelsad: str, codes: dict
) -> None:
    division = build_division(
        division=_division(
            layer=layer,
            geography_type=layer,
            geoid=geoid,
            name=name,
            namelsad=namelsad,
            **codes,
        ),
        validation=_verified_named(namelsad),
    )

    assert division.display_name == name
    assert division.other_names == [namelsad]
    assert _census_values(division, "namelsad") == [namelsad]


def test_a_county_keeps_its_ocd_name_and_records_its_namelsad() -> None:
    county = "ocd-division/country:us/state:ca/county:marin"
    division = build_division(
        division=_division(
            layer="county",
            geography_type="county",
            geoid="06041",
            geoidfq="0500000US06041",
            name="Marin",
            namelsad="Marin County",
            place_fips=None,
            lsad="06",
            classfp="H1",
            mtfcc="G4020",
        ),
        validation=_verified_as(county, "Marin County", "county.default"),
    )

    assert division.display_name == "Marin County"
    assert division.other_names == ["Marin"]
    assert _census_values(division, "namelsad") == ["Marin County"]
    assert division.sourcing.sources_for("identifiers.census.namelsad") == (
        division.sourcing.sources_for("geometries")
    )


def test_a_state_legislative_district_records_its_namelsad() -> None:
    value = "ocd-division/country:us/state:tx/sldu:14"
    division = build_division(
        division=_division(
            layer="state_legislative_district_upper",
            geography_type="state_legislative_district",
            geoid="48014",
            geoidfq="610U900US48014",
            name="14",
            namelsad="State Senate District 14",
            state_fips="48",
            place_fips=None,
            lsad="LU",
            classfp=None,
            mtfcc="G5210",
            funcstat="N",
        ),
        validation=_verified_as(value, "Texas State Senate District 14", "sld.default"),
    )

    assert _census_values(division, "namelsad") == ["State Senate District 14"]


SAUSALITO_SD = (
    "ocd-division/country:us/state:ca/county:marin/school_district:sausalito_marin_city"
)


def _sausalito_sd_division() -> CensusDivisionRecord:
    return _division(
        layer="school_district_elementary",
        geography_type="school_district",
        geoid="0636000",
        geoidfq="9500000US0636000",
        name="Sausalito Elementary School District",
        namelsad=None,
        place_fips=None,
        lea="36000",
        lsad="00",
        classfp=None,
        mtfcc="G5400",
        funcstat="E",
    )


def _sausalito_sd_verified() -> OCDIDValidationResult:
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=_candidate(SAUSALITO_SD),
        canonical_ocdid=SAUSALITO_SD,
        canonical_name="Sausalito Marin City School District",
        canonical_geoid="0636000",
    )


def _district_site() -> dict:
    return {
        "slug": "sausalito_marin_city_school_district_site",
        "source_name": "Sausalito Marin City School District",
        "source_type": "human_researched",
        "license": "unknown",
        "source_url": "https://www.smcsd.org/",
        "retrieval_date": "2026-12-28",
    }


def _division_names(*names: str, division: str = SAUSALITO_SD) -> DivisionNames:
    return DivisionNames.model_validate(
        {
            "division_names": [
                {"division": division, "name": name, "source": _district_site()}
                for name in names
            ]
        }
    )


def test_a_listed_name_follows_the_census_names_cited_to_its_source() -> None:
    division = build_division(
        division=_sausalito_sd_division(),
        validation=_sausalito_sd_verified(),
        division_names=_division_names("Sausalito Marin City School District"),
    )

    assert division.display_name == "Sausalito Elementary School District"
    assert division.other_names == ["Sausalito Marin City School District"]
    [source] = division.sourcing.sources_for("other_names")
    assert source.slug == "sausalito_marin_city_school_district_site"
    assert str(source.source_url) == "https://www.smcsd.org/"


def test_a_listed_name_comes_after_the_tiger_names() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        division_names=_division_names(
            "City of Sausalito", division="ocd-division/country:us/state:ca/place:sausalito"
        ),
    )

    assert division.other_names == ["Sausalito city", "City of Sausalito"]
    assert [source.slug for source in division.sourcing.sources_for("other_names")] == [
        division.sourcing.sources_for("geometries")[0].slug,
        "sausalito_marin_city_school_district_site",
    ]


def test_tiger_other_names_are_cited_to_tiger() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        division_names=DivisionNames(),
    )

    assert division.sourcing.fields["other_names"] == division.sourcing.fields["geometries"]


def test_a_listed_name_already_given_is_not_repeated_or_cited() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        division_names=_division_names(
            "Sausalito", "Sausalito city",
            division="ocd-division/country:us/state:ca/place:sausalito",
        ),
    )

    assert division.other_names == ["Sausalito city"]
    assert division.sourcing.fields["other_names"] == division.sourcing.fields["geometries"]


def test_names_listed_for_another_division_are_ignored() -> None:
    division = build_division(
        division=_austin_isd_division(),
        validation=_austin_isd_verified(),
        division_names=_division_names("Sausalito Marin City School District"),
    )

    assert division.other_names == []
    assert "other_names" not in division.sourcing.fields


LEA_DIRECTORY_SOURCE = _source(dataset="LEA Universe Survey, Directory")


def _lea_directory(**entries: str | None) -> LeaDirectory:
    return LeaDirectory(
        entries={
            leaid: LeaDirectoryEntry(leaid=leaid, name="AUSTIN ISD", st_leaid=st_leaid)
            for leaid, st_leaid in entries.items()
        },
        source=LEA_DIRECTORY_SOURCE,
    )


def _nces_values(division, id_type: str) -> list[str]:
    return [
        identifier.value
        for identifier in division.identifiers or []
        if (identifier.authority, identifier.id_type) == ("nces", id_type)
    ]


def test_a_school_district_lists_its_seven_digit_nces_leaid_cited_to_tiger() -> None:
    division = build_division(
        division=_austin_isd_division(), validation=_austin_isd_verified()
    )

    assert _nces_values(division, "lea") == ["4808940"]
    assert division.sourcing.fields["identifiers.nces.lea"] == (
        division.sourcing.fields["geometries"]
    )


def test_the_lea_directory_gives_the_state_district_id_after_the_leaid() -> None:
    division = build_division(
        division=_austin_isd_division(),
        validation=_austin_isd_verified(),
        lea_directory=_lea_directory(**{"4808940": "TX-227901"}),
    )

    assert _nces_values(division, "st_leaid") == ["TX-227901"]
    ids = [(i.authority, i.id_type) for i in division.identifiers]
    assert ids.index(("nces", "st_leaid")) == ids.index(("nces", "lea")) + 1
    assert division.sourcing.sources_for("identifiers.nces.st_leaid") == [
        LEA_DIRECTORY_SOURCE
    ]
    assert LEA_DIRECTORY_SOURCE in division.sourcing.sources_for("identifiers.nces.lea")


def test_a_district_the_directory_does_not_list_has_no_state_district_id() -> None:
    division = build_division(
        division=_austin_isd_division(),
        validation=_austin_isd_verified(),
        lea_directory=_lea_directory(**{"5308700": "WA-27010"}),
    )

    assert _nces_values(division, "st_leaid") == []
    assert "identifiers.nces.st_leaid" not in division.sourcing.fields
    assert LEA_DIRECTORY_SOURCE not in division.sourcing.sources_for(
        "identifiers.nces.lea"
    )


def test_a_directory_entry_without_a_state_id_cites_only_the_leaid() -> None:
    division = build_division(
        division=_austin_isd_division(),
        validation=_austin_isd_verified(),
        lea_directory=_lea_directory(**{"4808940": None}),
    )

    assert _nces_values(division, "st_leaid") == []
    assert LEA_DIRECTORY_SOURCE in division.sourcing.sources_for("identifiers.nces.lea")


def test_a_place_has_no_nces_identifiers_even_with_a_directory() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        lea_directory=_lea_directory(**{"0670364": "CA-0000000"}),
    )

    assert _nces_values(division, "lea") == []
    assert _nces_values(division, "st_leaid") == []


def test_canonical_models_give_the_division_the_state_district_id() -> None:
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
        resolved_division=_austin_isd_division(),
        validation=_austin_isd_verified(),
        lea_directory=_lea_directory(**{"4808940": "TX-227901"}),
    )

    assert _nces_values(models.division, "st_leaid") == ["TX-227901"]


def test_the_repository_file_names_the_sausalito_school_district() -> None:
    division = build_division(
        division=_sausalito_sd_division(), validation=_sausalito_sd_verified()
    )

    assert division.other_names == ["Sausalito Marin City School District"]


def _named_directory(leaid: str, name: str, st_leaid: str | None = None) -> LeaDirectory:
    return LeaDirectory(
        entries={leaid: LeaDirectoryEntry(leaid=leaid, name=name, st_leaid=st_leaid)},
        source=LEA_DIRECTORY_SOURCE,
    )


def test_an_nces_name_that_differs_from_tiger_names_the_district() -> None:
    division = build_division(
        division=_sausalito_sd_division(),
        validation=_sausalito_sd_verified(),
        division_names=_division_names("Sausalito Marin City School District"),
        lea_directory=_named_directory("0636000", "Sausalito Marin City", "CA-2165474"),
    )

    assert division.display_name == "Sausalito Marin City"
    assert division.sourcing.sources_for("display_name") == [LEA_DIRECTORY_SOURCE]
    assert division.other_names == [
        "Sausalito Elementary School District",
        "Sausalito Marin City School District",
    ]
    assert [s.slug for s in division.sourcing.sources_for("other_names")] == [
        division.sourcing.sources_for("geometries")[0].slug,
        "sausalito_marin_city_school_district_site",
    ]


def _district(leaid: str, tiger_name: str) -> CensusDivisionRecord:
    return _austin_isd_division().model_copy(
        update={"geoid": leaid, "state_fips": leaid[:2], "lea": leaid[2:], "name": tiger_name}
    )


@pytest.mark.parametrize(
    "leaid, nces_name, tiger_name",
    [
        ("4808940", "AUSTIN ISD", "Austin Independent School District"),
        ("5308700", "Tacoma School District", "Tacoma School District"),
        ("1100030", "District of Columbia Public Schools", "District of Columbia Public Schools"),
        ("0500001", "DEWITT SCHOOL DISTRICT", "DeWitt School District"),
        ("0400001", "Cave Creek Unified District (4244)", "Cave Creek Unified District"),
        ("0100005", "Albertville City", "Albertville City School District"),
    ],
    ids=["abbreviation", "identical", "identical-dc", "case", "state code", "prefix"],
)
def test_an_nces_name_that_agrees_with_tiger_keeps_the_tiger_name(
    leaid: str, nces_name: str, tiger_name: str
) -> None:
    division = build_division(
        division=_district(leaid, tiger_name),
        validation=_austin_isd_verified(),
        division_names=DivisionNames(),
        lea_directory=_named_directory(leaid, nces_name),
    )

    assert division.display_name == tiger_name
    assert division.sourcing.fields["display_name"] == division.sourcing.fields["geometries"]


@pytest.mark.parametrize(
    "leaid, nces_name, tiger_name, display_name",
    [
        ("0200570", "NOME PUBLIC SCHOOLS", "Nome School District", "Nome Public Schools"),
        (
            "0200680",
            "SAINT MARY'S ISD",
            "St. Marys City School District",
            "Saint Mary's Independent School District",
        ),
        (
            "0600033",
            "DOS PALOS ORO LOMA JOINT UNIFIED",
            "Dos Palos-Oro Loma Joint Unified School District",
            "Dos Palos Oro Loma Joint Unified",
        ),
        ("0401000", "Bagdad Unified District (4468)", "Bagdad Unified School District",
         "Bagdad Unified District"),
        ("0200810", "Wrangell Public School District", "Wrangell School District",
         "Wrangell Public School District"),
        ("4800001", "Lake Travis CISD", "Lake Travis Independent School District",
         "Lake Travis Consolidated Independent School District"),
        ("0600002", "PALO ALTO USD", "Palo Alto City Unified School District",
         "Palo Alto Unified School District"),
        ("0600003", "Mesa Union SD", "Mesa Union Elementary School District",
         "Mesa Union School District"),
        ("0600004", "MESA UNION DIST.", "Mesa Union Elementary School District",
         "Mesa Union District"),
    ],
    ids=[
        "all caps",
        "apostrophe and ISD",
        "no type word",
        "state code",
        "mixed case",
        "mixed case CISD",
        "all caps USD",
        "mixed case SD",
        "Dist with period",
    ],
)
def test_a_differing_nces_name_is_written_spelled_out_in_title_case_without_its_state_code(
    leaid: str, nces_name: str, tiger_name: str, display_name: str
) -> None:
    division = build_division(
        division=_district(leaid, tiger_name),
        validation=_austin_isd_verified(),
        division_names=DivisionNames(),
        lea_directory=_named_directory(leaid, nces_name),
    )

    assert division.display_name == display_name
    assert division.other_names == [tiger_name]


def _sausalito_sd_government():
    return _government(
        census_government_id="115874",
        name="SAUSALITO MARIN CITY SCHOOL DIST",
        normalized_name="sausalito marin city school dist",
        government_type=GovernmentType.SCHOOL_DISTRICT,
        government_subtype="03 - ELEMENTARY AND SECONDARY",
        unit_type_code="5",
        state="CA",
        state_fips="06",
        county_fips="041",
        place_fips=None,
        county_name="MARIN",
        website=None,
    )


def test_a_school_district_jurisdiction_takes_a_differing_nces_name() -> None:
    models = build_canonical_models(
        government=_sausalito_sd_government(),
        resolved_division=_sausalito_sd_division(),
        validation=_sausalito_sd_verified(),
        jurisdiction_websites=NO_RESEARCHED_WEBSITES,
        division_names=DivisionNames(),
        lea_directory=_named_directory("0636000", "Sausalito Marin City", "CA-2165474"),
    )
    jurisdiction = models.jurisdiction

    assert jurisdiction.name == "Sausalito Marin City"
    assert jurisdiction.sourcing.sources_for("name") == [LEA_DIRECTORY_SOURCE]
    assert jurisdiction.other_names == [
        "Sausalito Elementary School District",
        "SAUSALITO MARIN CITY SCHOOL DIST",
    ]
    assert [s.dataset for s in jurisdiction.sourcing.sources_for("other_names")] == [
        models.division.sourcing.sources_for("geometries")[0].dataset,
        "Government Units Survey",
    ]


def test_a_school_district_jurisdiction_keeps_a_tiger_name_nces_agrees_with() -> None:
    models = build_canonical_models(
        government=_sausalito_sd_government(),
        resolved_division=_district("0636000", "Sausalito Marin City School District"),
        validation=_sausalito_sd_verified(),
        jurisdiction_websites=NO_RESEARCHED_WEBSITES,
        division_names=DivisionNames(),
        lea_directory=_named_directory("0636000", "Sausalito Marin City", "CA-2165474"),
    )

    assert models.jurisdiction.name == "Sausalito Marin City School District"
    assert LEA_DIRECTORY_SOURCE not in models.jurisdiction.sourcing.sources_for("name")


def test_canonical_models_carry_the_listed_division_names() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        jurisdiction_websites=NO_RESEARCHED_WEBSITES,
        division_names=_division_names(
            "City of Sausalito", division="ocd-division/country:us/state:ca/place:sausalito"
        ),
    )

    assert models.division.other_names == ["Sausalito city", "City of Sausalito"]


def test_a_school_district_records_no_namelsad() -> None:
    division = build_division(
        division=_austin_isd_division().model_copy(
            update={"namelsad": "Austin Independent School District"}
        ),
        validation=_austin_isd_verified(),
    )

    assert _census_values(division, "namelsad") == []


def _relationship_source(chamber: str) -> Source:
    return _source(
        dataset=(
            "2020 Census State Legislative District (2024) to Place Relationship File, "
            f"{chamber} chamber"
        )
    )


def _sausalito_districts() -> PlaceLegislativeDistricts:
    return PlaceLegislativeDistricts(
        upper={
            "0670364": PlaceDistricts(
                codes=["002"], sources=[_relationship_source("upper")]
            )
        },
        lower={
            "0670364": PlaceDistricts(
                codes=["011", "012"], sources=[_relationship_source("lower")]
            )
        },
    )


def test_a_place_lists_its_state_legislative_districts() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        place_legislative_districts=_sausalito_districts(),
    )

    assert _census_values(division, "sldust") == ["002"]
    assert _census_values(division, "sldlst") == ["011", "012"]


def test_state_legislative_districts_follow_the_other_identifiers() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        place_legislative_districts=_sausalito_districts(),
    )

    assert [identifier.id_type for identifier in division.identifiers][-5:] == [
        "funcstat",
        "namelsad",
        "sldust",
        "sldlst",
        "sldlst",
    ]


def test_state_legislative_districts_cite_the_relationship_file_only() -> None:
    division = build_division(
        division=_division(),
        validation=_verified(),
        place_legislative_districts=_sausalito_districts(),
    )

    assert division.sourcing.sources_for("identifiers.census.sldust") == [
        _relationship_source("upper")
    ]
    assert division.sourcing.sources_for("identifiers.census.sldlst") == [
        _relationship_source("lower")
    ]
    assert division.sourcing.uncited_sources() == []


def test_a_place_the_relationship_files_do_not_list_has_no_districts() -> None:
    division = build_division(
        division=_division(geoid="0699999"),
        validation=_verified(),
        place_legislative_districts=_sausalito_districts(),
    )

    assert _census_values(division, "sldust") == []
    assert _census_values(division, "sldlst") == []
    assert division.sourcing.sources_for("identifiers.census.sldust") == []


def test_only_a_place_takes_districts_from_the_place_relationship_file() -> None:
    division = build_division(
        division=_division(
            layer="school_district_unified",
            geography_type="school_district",
            place_fips=None,
            lea="70364",
        ),
        validation=_verified(),
        place_legislative_districts=_sausalito_districts(),
    )

    assert _census_values(division, "sldust") == []
    assert _census_values(division, "sldlst") == []


def test_canonical_models_carry_the_place_legislative_districts() -> None:
    models = build_canonical_models(
        government=_government(),
        resolved_division=_division(),
        validation=_verified(),
        place_legislative_districts=_sausalito_districts(),
    )

    assert _census_values(models.division, "sldust") == ["002"]
    assert _census_values(models.division, "sldlst") == ["011", "012"]
    assert validate_canonical_models(models) == models
