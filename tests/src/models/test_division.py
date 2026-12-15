from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from src.models.division import (
    Boundary,
    Centroid,
    Division,
    Extent,
    Geometry,
    Identifier,
    Population,
    find_identifier,
    sort_geometries,
)
from src.models.source import SourceObj, SourceType
from src.utils.deterministic_id import generate_id


@st.composite
def division_ocdid_strategy(draw) -> str:
    state = draw(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=2))
    place = draw(
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=12)
    )
    return f"ocd-division/country:us/state:{state}/place:{place}"


def _build_division(ocdid: str, id_value=None) -> Division:
    kwargs = {
        "ocdid": ocdid,
        "country": "us",
        "display_name": "Sample Division",
        "jurisdiction_id": "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    }
    if id_value is not None:
        kwargs["id"] = id_value
    return Division(**kwargs)


def _sample_source() -> SourceObj:
    return SourceObj(
        field=["government_identifiers"],
        source_name="civicdata.tech",
        source_url="https://example.test/civicdata",
        source_type=SourceType.HUMAN,
        source_description=None,
    )


@given(ocdid=division_ocdid_strategy())
def test_division_id_defaults_to_uuid5_of_ocdid(ocdid: str) -> None:
    """Identity is the UUID5 of the ocdid alone; the timestamp plays no part."""
    division = Division(
        ocdid=ocdid,
        country="us",
        display_name="Sample Division",
        jurisdiction_id="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        last_updated=datetime(2026, 4, 8, 12, 0, tzinfo=timezone.utc),
    )

    assert division.id == uuid5(NAMESPACE_URL, ocdid)
    assert division.id == generate_id(ocdid)


def test_division_mutable_facts_do_not_change_uuid() -> None:
    """Timestamps, geometry, provenance, identifiers and metadata are not identity.

    Regenerating the same Division on another day, with a new boundary,
    a new source release, or a new retrieval date, yields the same id.
    """
    ocdid = "ocd-division/country:us/state:ca/place:sausalito"
    base = {
        "ocdid": ocdid,
        "country": "us",
        "display_name": "Sausalito",
        "jurisdiction_id": "ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        "last_updated": datetime(2025, 10, 27, 1, 29, 51, tzinfo=timezone.utc),
    }
    source = _geometry_source()
    later_release = SourceObj(
        field=["geometries"],
        source_name="Census TIGER/Line",
        source_url="https://example.test/tiger",
        source_type=SourceType.HUMAN,
        source_description=None,
        release="2025",
        retrieval_date=datetime(2026, 9, 1, tzinfo=timezone.utc),
    )
    variants = [
        Division(**base),
        Division(
            **{**base, "last_updated": datetime(2026, 9, 14, tzinfo=timezone.utc)}
        ),
        Division(**base, accurate_asof=datetime(2026, 1, 1, tzinfo=timezone.utc)),
        Division(
            **base,
            geometries=[
                Geometry(
                    boundary=Boundary(centroid=Centroid(coordinates=[-122.48, 37.86])),
                    valid_from=datetime(2024, 1, 1, tzinfo=timezone.utc),
                    source=source,
                )
            ],
        ),
        Division(**base, sourcing=[source]),
        Division(**base, sourcing=[later_release]),
        Division(
            **base,
            government_identifiers=[
                Identifier(
                    authority="census", id_type="geoid", value="0670364", source=source
                )
            ],
        ),
        Division(
            **{**base, "display_name": "City of Sausalito"},
            other_names=["Sausalito city"],
        ),
        Division(**base, children=[f"{ocdid}/council_district:1"]),
    ]

    ids = {division.id for division in variants}

    assert ids == {generate_id(ocdid)}


def test_division_accepts_explicit_id() -> None:
    explicit_id = uuid4()
    division = _build_division(
        "ocd-division/country:us/state:wa/place:seattle", id_value=explicit_id
    )
    assert division.id == explicit_id


def test_identifier_json_round_trip_preserves_leading_zeros() -> None:
    """Serialization round-trip must preserve leading-zero identifier values.

    Census FIPS, GEOID, and SLD district codes are strings that carry leading
    zeros; the Identifier model must keep them intact through
    model_dump_json → model_validate_json.
    """
    source = _sample_source()
    leading_zero_values = {
        "statefp": "06",
        "placefp": "06000",
        "cousubfp": "00000",
        "sldust": "002",
        "geoid": "0670364",
    }
    for id_type, value in leading_zero_values.items():
        ident = Identifier(
            authority="census", id_type=id_type, value=value, source=source
        )
        payload = ident.model_dump_json()
        restored = Identifier.model_validate_json(payload)

        assert restored.value == value, (
            f"{id_type} lost leading zero on round-trip: "
            f"{value!r} -> {restored.value!r}"
        )
        assert isinstance(restored.value, str)


def test_identifier_rejects_missing_source() -> None:
    """Every identifier must carry provenance."""
    with pytest.raises(ValidationError):
        Identifier(authority="census", id_type="geoid", value="0670364")


def test_find_identifier_returns_first_match_by_authority_and_type() -> None:
    source = _sample_source()
    identifiers = [
        Identifier(authority="census", id_type="statefp", value="06", source=source),
        Identifier(
            authority="census", id_type="countyfp", value="041", source=source
        ),
        Identifier(
            authority="census", id_type="countyfp", value="075", source=source
        ),
        Identifier(
            authority="dcgis", id_type="anc_id", value="1A", source=source
        ),
    ]

    assert find_identifier(identifiers, "statefp") == "06"
    assert find_identifier(identifiers, "countyfp") == "041"
    assert find_identifier(identifiers, "anc_id", authority="dcgis") == "1A"
    assert find_identifier(identifiers, "missing_type") is None
    assert find_identifier(None, "statefp") is None
    assert find_identifier([], "statefp") is None


def _geometry_source() -> SourceObj:
    return SourceObj(
        field=["geometries"],
        source_name="Census TIGER/Line",
        source_url="https://example.test/tiger",
        source_type=SourceType.HUMAN,
        source_description=None,
    )


def test_geometry_json_round_trip_is_lossless() -> None:
    """Geometry must serialize and deserialize without loss."""
    source = _geometry_source()
    geometry = Geometry(
        valid_from=datetime(2020, 1, 1, tzinfo=timezone.utc),
        valid_to=datetime(2023, 12, 31, tzinfo=timezone.utc),
        boundary=Boundary(
            centroid=Centroid(coordinates=[-122.4853, 37.8591]),
            extent=Extent(extent=[-122.51, 37.84, -122.46, 37.87]),
        ),
        url="https://example.test/boundaries/query?where=GEOID%3D%270670364%27&f=geojson",
        identifiers=[
            Identifier(
                authority="census", id_type="geoid", value="0670364", source=source
            )
        ],
        source=source,
    )

    restored = Geometry.model_validate_json(geometry.model_dump_json())

    assert restored == geometry
    assert restored.valid_from == geometry.valid_from
    assert restored.valid_to == geometry.valid_to
    assert restored.identifiers[0].value == "0670364"
    assert restored.source == source


def test_geometry_validity_window_accepts_none() -> None:
    """Open-ended validity ranges are legal on both ends."""
    geometry = Geometry(boundary=Boundary())

    assert geometry.valid_from is None
    assert geometry.valid_to is None

    restored = Geometry.model_validate_json(geometry.model_dump_json())
    assert restored.valid_from is None
    assert restored.valid_to is None

    open_ended_end = Geometry(
        boundary=Boundary(), valid_from=datetime(2024, 1, 1, tzinfo=timezone.utc)
    )
    assert open_ended_end.valid_to is None


def test_division_geometry_versions_sort_by_valid_from() -> None:
    """Multiple geometry versions coexist on one Division and order by valid_from."""
    current = Geometry(
        boundary=Boundary(), valid_from=datetime(2024, 1, 1, tzinfo=timezone.utc)
    )
    historic = Geometry(
        boundary=Boundary(),
        valid_from=datetime(2010, 1, 1, tzinfo=timezone.utc),
        valid_to=datetime(2023, 12, 31, tzinfo=timezone.utc),
    )
    unbounded = Geometry(boundary=Boundary(), valid_to=datetime(2009, 12, 31, tzinfo=timezone.utc))

    division = Division(
        ocdid="ocd-division/country:us/state:ca/place:sausalito",
        country="us",
        display_name="Sausalito",
        jurisdiction_id="ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        geometries=[current, unbounded, historic],
    )

    assert sort_geometries(division.geometries) == [unbounded, historic, current]
    assert sort_geometries(None) == []
    assert sort_geometries([]) == []


def test_geometry_url_is_provider_neutral() -> None:
    """Any http(s) provider is valid — nothing requires a TIGERweb URL."""
    non_census_urls = [
        "https://maps2.dcgis.dc.gov/dcgis/rest/services/DCGIS_DATA/MapServer/54/query?f=geojson",
        "https://services.arcgis.com/0L95CJ0VTaxqcmED/ArcGIS/rest/services/districts/0/query",
        "https://data.example.gov/boundaries/city.geojson",
        "http://legacy.example.org/shapes.json",
    ]
    for url in non_census_urls:
        geometry = Geometry(boundary=Boundary(), url=url)
        assert geometry.url is not None
        assert not str(geometry.url).startswith("https://tigerweb.geo.census.gov")


def test_division_children_lists_child_division_ids() -> None:
    """Parent→child Division links (the PARENT_OF edge) survive a round-trip."""
    child_ids = [
        "ocd-division/country:us/state:ca/place:sausalito/council_district:1",
        "ocd-division/country:us/state:ca/place:sausalito/council_district:2",
    ]
    division = Division(
        ocdid="ocd-division/country:us/state:ca/place:sausalito",
        country="us",
        display_name="Sausalito",
        jurisdiction_id="ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        children=child_ids,
    )

    restored = Division.model_validate_json(division.model_dump_json())

    assert restored.children == child_ids
    assert all(isinstance(child, str) for child in restored.children)


def test_division_children_defaults_to_empty_list() -> None:
    """A Division with no known children serializes an empty list, not null."""
    division = _build_division("ocd-division/country:us/state:wa/place:tacoma")

    assert division.children == []
    assert division.model_dump(mode="json")["children"] == []


def test_division_children_rejects_malformed_ocdids() -> None:
    """Child ids are validated as OCDids, not accepted as arbitrary strings."""
    for bad_child in [
        "sausalito",
        "country:us/state:ca/place:sausalito",
        "ocd-divison/country:us/state:ca/place:sausalito",
        "",
    ]:
        with pytest.raises(ValidationError):
            Division(
                ocdid="ocd-division/country:us/state:ca/place:sausalito",
                country="us",
                display_name="Sausalito",
                jurisdiction_id="ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
                children=[bad_child],
            )



def test_division_other_names_serializes_alternate_display_names() -> None:
    """``other_names`` holds alternate display name strings, not OCDids."""
    division = Division(
        ocdid="ocd-division/country:us/state:ca/place:marin_city",
        country="us",
        display_name="Marin City",
        jurisdiction_id="ocd-jurisdiction/country:us/state:ca/place:marin_city/government",
        other_names=["Marin City Census Designated Place"],
    )

    dumped = division.model_dump(mode="json")

    assert dumped["other_names"] == ["Marin City Census Designated Place"]


def test_division_other_names_defaults_to_empty_list() -> None:
    """A Division with no alternate display names serializes an empty list."""
    division = _build_division(
        "ocd-division/country:us/state:wa/place:tacoma"
    )

    assert division.other_names == []
    assert division.model_dump(mode="json")["other_names"] == []


def test_population_carries_as_of_as_year_or_date() -> None:
    assert Population(population=7075, as_of="2024").as_of == "2024"
    assert Population(population=2993, as_of="2020-04-01").as_of == "2020-04-01"


def test_population_as_of_is_optional_for_legacy_records() -> None:
    assert Population(population=2993).as_of is None


def test_population_rejects_non_iso_as_of() -> None:
    with pytest.raises(ValidationError):
        Population(population=2993, as_of="April 2020")
