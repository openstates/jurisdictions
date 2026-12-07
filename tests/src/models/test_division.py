from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.models.division import (
    Boundary,
    Centroid,
    Division,
    DivisionClassificationEnum,
    DivisionMetadata,
    Extent,
    Geometry,
    Population,
)
from src.models.shared.identifiers import Identifier, find_identifier
from src.models.shared.source import Source, SourceType, Sourcing
from src.utils.deterministic_id import generate_id

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)


@st.composite
def division_ocdid_strategy(draw) -> str:
    state = draw(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=2))
    place = draw(
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=12)
    )
    return f"ocd-division/country:us/state:{state}/place:{place}"


def _build_division(ocdid: str, id_value=None) -> Division:
    kwargs = {"accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF, 
        "ocdid": ocdid,
        "country": "us",
        "display_name": "Sample Division",
        "jurisdiction_id": "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    }
    if id_value is not None:
        kwargs["id"] = id_value
    return Division(**kwargs)


def _sample_source() -> Source:
    return Source(
        source_name="civicdata.tech",
        source_url="https://example.test/civicdata",
        source_type=SourceType.HUMAN,
    )


def _cited(*paths: str, source: Source | None = None) -> Sourcing:
    sourcing = Sourcing()
    for path in paths:
        sourcing.add(path, source or _geometry_source())
    return sourcing


@given(ocdid=division_ocdid_strategy())
def test_division_id_defaults_to_uuid5_of_ocdid(ocdid: str) -> None:
    """Identity is the UUID5 of the ocdid alone; the timestamp plays no part."""
    division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        ocdid=ocdid,
        country="us",
        display_name="Sample Division",
        jurisdiction_id="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        updated_at=datetime(2026, 4, 8, 12, 0, tzinfo=UTC),
    )

    assert division.id == uuid5(NAMESPACE_URL, ocdid)
    assert division.id == generate_id(ocdid)


def test_division_mutable_facts_do_not_change_uuid() -> None:
    """Timestamps, geometry, provenance, identifiers and metadata are not identity.

    Regenerating the same Division on another day, with a new boundary,
    a new source release, or a new retrieval date, yields the same id.
    """
    ocdid = "ocd-division/country:us/state:ca/place:sausalito"
    base = {"accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF, 
        "ocdid": ocdid,
        "country": "us",
        "display_name": "Sausalito",
        "jurisdiction_id": "ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        "updated_at": datetime(2025, 10, 27, 1, 29, 51, tzinfo=UTC),
    }
    source = _geometry_source()
    later_release = source.model_copy(
        update={"release": "2025", "retrieval_date": datetime(2026, 9, 1, tzinfo=UTC)}
    )
    variants = [
        Division(**base),
        Division(
            **{**base, "updated_at": datetime(2026, 9, 14, tzinfo=UTC)}
        ),
        Division(**{**base, "accurate_asof": datetime(2026, 2, 1, tzinfo=UTC)}),
        Division(
            **base,
            geometries=[
                Geometry(
                    boundary=Boundary(centroid=Centroid(coordinates=[-122.48, 37.86])),
                    valid_from=datetime(2024, 1, 1, tzinfo=UTC),
                )
            ],
        ),
        Division(**base, sourcing=_cited("display_name", source=source)),
        Division(**base, sourcing=_cited("display_name", source=later_release)),
        Division(
            **base,
            identifiers=[
                Identifier(
                    authority="census", id_type="geoid", value="0670364"
                )
            ],
        ),
        Division(
            **{**base, "display_name": "City of Sausalito"},
            other_names=["Sausalito city"],
        ),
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
    leading_zero_values = {
        "statefp": "06",
        "placefp": "06000",
        "cousubfp": "00000",
        "sldust": "002",
        "geoid": "0670364",
    }
    for id_type, value in leading_zero_values.items():
        ident = Identifier(
            authority="census", id_type=id_type, value=value
        )
        payload = ident.model_dump_json()
        restored = Identifier.model_validate_json(payload)

        assert restored.value == value, (
            f"{id_type} lost leading zero on round-trip: "
            f"{value!r} -> {restored.value!r}"
        )
        assert isinstance(restored.value, str)


def test_identifier_rejects_an_inline_source() -> None:
    """Provenance lives in the record's sourcing index, not on each identifier."""
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Identifier(
            authority="census",
            id_type="geoid",
            value="0670364",
            source=_sample_source(),
        )


def test_find_identifier_returns_first_match_by_authority_and_type() -> None:
    identifiers = [
        Identifier(authority="census", id_type="statefp", value="06"),
        Identifier(
            authority="census", id_type="countyfp", value="041"
        ),
        Identifier(
            authority="census", id_type="countyfp", value="075"
        ),
        Identifier(
            authority="dcgis", id_type="anc_id", value="1A"
        ),
    ]

    assert find_identifier(identifiers, "statefp") == "06"
    assert find_identifier(identifiers, "countyfp") == "041"
    assert find_identifier(identifiers, "anc_id", authority="dcgis") == "1A"
    assert find_identifier(identifiers, "missing_type") is None
    assert find_identifier(None, "statefp") is None
    assert find_identifier([], "statefp") is None


def _geometry_source() -> Source:
    return Source(
        source_name="Census TIGER/Line",
        source_url="https://example.test/tiger",
        source_type=SourceType.HUMAN,
    )


def test_geometry_json_round_trip_is_lossless() -> None:
    """Geometry must serialize and deserialize without loss."""
    geometry = Geometry(
        valid_from=datetime(2020, 1, 1, tzinfo=UTC),
        valid_to=datetime(2023, 12, 31, tzinfo=UTC),
        boundary=Boundary(
            centroid=Centroid(coordinates=[-122.4853, 37.8591]),
            extent=Extent(extent=[-122.51, 37.84, -122.46, 37.87]),
        ),
        url="https://example.test/boundaries/query?where=GEOID%3D%270670364%27&f=geojson",
    )

    restored = Geometry.model_validate_json(geometry.model_dump_json())

    assert restored == geometry
    assert restored.valid_from == geometry.valid_from
    assert restored.valid_to == geometry.valid_to


def test_geometry_validity_window_accepts_none() -> None:
    """Open-ended validity ranges are legal on both ends."""
    geometry = Geometry(boundary=Boundary())

    assert geometry.valid_from is None
    assert geometry.valid_to is None

    restored = Geometry.model_validate_json(geometry.model_dump_json())
    assert restored.valid_from is None
    assert restored.valid_to is None

    open_ended_end = Geometry(
        boundary=Boundary(), valid_from=datetime(2024, 1, 1, tzinfo=UTC)
    )
    assert open_ended_end.valid_to is None


def test_division_geometries_are_parts_of_one_series() -> None:
    """Same-series parts coexist; boundary history lives in versioned files."""
    as_of = datetime(2024, 1, 1, tzinfo=UTC)
    division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        ocdid="ocd-division/country:us/state:ca/place:sausalito",
        country="us",
        display_name="Sausalito",
        geometries=[
            Geometry(boundary=Boundary(), valid_from=as_of),
            Geometry(boundary=Boundary(), valid_from=as_of),
        ],
    )
    assert len(division.geometries) == 2


def test_division_rejects_geometries_from_different_series() -> None:
    with pytest.raises(ValueError, match="one series"):
        Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            ocdid="ocd-division/country:us/state:ca/place:sausalito",
            country="us",
            display_name="Sausalito",
            geometries=[
                Geometry(boundary=Boundary(), valid_from=datetime(2024, 1, 1, tzinfo=UTC)),
                Geometry(
                    boundary=Boundary(),
                    valid_from=datetime(2010, 1, 1, tzinfo=UTC),
                    valid_to=datetime(2023, 12, 31, tzinfo=UTC),
                ),
            ],
        )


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


@pytest.mark.parametrize(
    ("ocdid", "parent"),
    [
        ("ocd-division/country:us", None),
        ("ocd-division/country:us/state:ca", "ocd-division/country:us"),
        (
            "ocd-division/country:us/state:ca/place:sausalito/council_district:1",
            "ocd-division/country:us/state:ca/place:sausalito",
        ),
    ],
)
def test_parent_ocdid_is_derived_from_the_ocdid(ocdid, parent) -> None:
    """The parent edge is derived from the child, so no children list is stored."""
    division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, ocdid=ocdid, country="us", display_name="x")
    assert division.parent_ocdid == parent
    assert "children" not in division.model_dump()


def test_division_other_names_serializes_alternate_display_names() -> None:
    """``other_names`` holds alternate display name strings, not OCDids."""
    division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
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


# --- Metadata ---


def test_population_has_value_and_as_of_date():
    population = Population(value=7199, as_of=datetime(2021, 1, 1, tzinfo=UTC))
    assert population.model_dump(mode="json") == {
        "value": 7199,
        "as_of": "2021-01-01T00:00:00Z",
    }


def test_population_fields_are_optional():
    assert Population().model_dump() == {"value": None, "as_of": None}


def test_division_metadata_fields_are_optional():
    assert DivisionMetadata().population is None


def test_division_metadata_keeps_third_party_keys():
    """Third parties may add their own lookups and comments."""
    metadata = DivisionMetadata.model_validate(
        {
            "population": None,
            "source": "DC Open Data ANC shapefile obtained via DCGIS.",
            "partner_lookup": {"crm_id": "abc-123"},
        }
    )
    dumped = metadata.model_dump(mode="json")
    assert dumped["source"] == "DC Open Data ANC shapefile obtained via DCGIS."
    assert dumped["partner_lookup"] == {"crm_id": "abc-123"}


# --- Graph-readiness contracts ---

_SAUSALITO = "ocd-division/country:us/state:ca/place:sausalito"
def test_division_country_must_match_the_ocdid() -> None:
    with pytest.raises(ValueError, match="country"):
        Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, ocdid=_SAUSALITO, country="ca", display_name="Sausalito")


def test_division_jurisdiction_id_must_be_a_jurisdiction_ocdid() -> None:
    with pytest.raises(ValueError, match="jurisdiction_id"):
        Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            ocdid=_SAUSALITO,
            country="us",
            display_name="Sausalito",
            jurisdiction_id=_SAUSALITO,
        )
    with pytest.raises(ValueError):
        Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            ocdid=_SAUSALITO,
            country="us",
            display_name="Sausalito",
            jurisdiction_id="sausalito",
        )


def test_division_classification_uses_a_fixed_vocabulary() -> None:
    division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        ocdid=_SAUSALITO, country="us", display_name="Sausalito", classification="place"
    )
    assert division.classification is DivisionClassificationEnum.PLACE
    with pytest.raises(ValueError):
        Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            ocdid=_SAUSALITO, country="us", display_name="Sausalito", classification="town"
        )


def test_division_rejects_sourcing_paths_it_does_not_have() -> None:
    with pytest.raises(ValueError, match="display_nme"):
        Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            ocdid=_SAUSALITO,
            country="us",
            display_name="Sausalito",
            sourcing=_cited("display_nme"),
        )


@pytest.mark.parametrize(
    ("ocdid", "classification"),
    [
        (_SAUSALITO, "place"),
        ("ocd-division/country:us/state:oh/place:cincinnati/ward:4", "ward"),
        ("ocd-division/country:us/district:dc/anc:1a", "anc"),
        ("ocd-division/country:us/district:dc", "district"),
        ("ocd-division/country:us/state:la/parish:orleans", "parish"),
    ],
)
def test_division_classification_is_derived_from_the_ocdid(ocdid, classification):
    division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, ocdid=ocdid, country="us", display_name="x")
    assert division.classification == classification


def test_division_classification_must_match_the_ocdid() -> None:
    with pytest.raises(ValueError, match="classification"):
        Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            ocdid=_SAUSALITO,
            country="us",
            display_name="Sausalito",
            classification="county",
        )


def test_unknown_ocd_segment_type_leaves_classification_unset() -> None:
    division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        ocdid="ocd-division/country:us/state:wa/new_kind:x",
        country="us",
        display_name="x",
    )
    assert division.classification is None


def test_division_rejects_a_citation_for_a_missing_identifier() -> None:
    with pytest.raises(ValueError, match="identifiers.census.geoid"):
        Division(
            accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
            ocdid=_SAUSALITO,
            country="us",
            display_name="Sausalito",
            identifiers=[
                {"authority": "census", "id_type": "statefp", "value": "06"}
            ],
            sourcing=_cited("identifiers.census.geoid"),
        )


def test_division_accepts_citations_for_present_identifiers_and_authorities() -> None:
    division = Division(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        ocdid=_SAUSALITO,
        country="us",
        display_name="Sausalito",
        identifiers=[
            {"authority": "census", "id_type": "geoid", "value": "0670364"}
        ],
        sourcing=_cited(
            "identifiers", "identifiers.census", "identifiers.census.geoid"
        ),
    )
    assert len(division.sourcing.fields) == 3


def test_division_rejects_geometry_sub_paths_in_sourcing() -> None:
    """One series, one source: geometries are cited as ``geometries`` only."""
    with pytest.raises(ValueError, match="geometries.2024-01-01"):
        Division(
            accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
            ocdid=_SAUSALITO,
            country="us",
            display_name="Sausalito",
            sourcing=_cited("geometries.2024-01-01"),
        )
