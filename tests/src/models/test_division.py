"""Rules a Division must pass to be written by this pipeline."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from civic_schemas import division as schema
from civic_schemas.ids import generate_id
from civic_schemas.shared.source import SourceType
from src.models.division import Boundary, Division, Geometry
from src.models.shared.identifiers import Identifier
from src.models.shared.source import Source, Sourcing

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
SAUSALITO = "ocd-division/country:us/state:ca/place:sausalito"


def _cited(*paths: str) -> Sourcing:
    sourcing = Sourcing()
    for path in paths:
        sourcing.add(
            path,
            Source(
                slug="tiger",
                source_name="Census TIGER/Line",
                source_url="https://example.test/tiger",
                source_type=SourceType.HUMAN,
                license="public-domain",
            ),
        )
    return sourcing


def _division(**overrides) -> Division:
    fields = {
        "accurate_asof": ACCURATE_ASOF,
        "created_at": ACCURATE_ASOF,
        "ocdid": SAUSALITO,
        "country": "us",
        "display_name": "Sausalito",
    }
    return Division(**{**fields, **overrides})


def test_pipeline_division_is_a_schema_division() -> None:
    assert isinstance(_division(), schema.Division)


def test_division_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden|Extra inputs"):
        _division(valid_thru=None)


def test_nested_geometry_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        _division(geometries=[{"boundary": {}, "source": {}}])


def test_identifier_rejects_an_inline_source() -> None:
    """Provenance lives in the record's sourcing index, not on each identifier."""
    with pytest.raises(ValidationError):
        Identifier(
            authority="census",
            id_type="geoid",
            value="0670364",
            source={"source_name": "census"},
        )
    with pytest.raises(ValidationError, match="Extra inputs"):
        _division(
            identifiers=[
                {
                    "authority": "census",
                    "id_type": "geoid",
                    "value": "0670364",
                    "source": {},
                }
            ]
        )


def test_division_rejects_geometries_from_different_series() -> None:
    with pytest.raises(ValueError, match="one series"):
        _division(
            geometries=[
                Geometry(
                    boundary=Boundary(), valid_from=datetime(2024, 1, 1, tzinfo=UTC)
                ),
                Geometry(
                    boundary=Boundary(),
                    valid_from=datetime(2010, 1, 1, tzinfo=UTC),
                    valid_to=datetime(2023, 12, 31, tzinfo=UTC),
                ),
            ]
        )


def test_division_rejects_sourcing_paths_it_does_not_have() -> None:
    with pytest.raises(ValueError, match="display_nme"):
        _division(sourcing=_cited("display_nme"))


def test_division_rejects_a_source_no_field_cites() -> None:
    with pytest.raises(ValidationError, match="not cited"):
        _division(
            sourcing={
                "sources": {
                    "tiger": {
                        "slug": "tiger",
                        "source_name": "Census TIGER/Line",
                        "source_url": "https://example.test/tiger",
                        "source_type": "human_researched",
                        "license": "public-domain",
                    }
                },
                "fields": {},
            }
        )


def test_division_rejects_a_citation_for_a_missing_identifier() -> None:
    with pytest.raises(ValueError, match="identifiers.census.geoid"):
        _division(
            identifiers=[{"authority": "census", "id_type": "statefp", "value": "06"}],
            sourcing=_cited("identifiers.census.geoid"),
        )


def test_division_accepts_citations_for_present_identifiers_and_authorities() -> None:
    division = _division(
        identifiers=[
            {"authority": "census", "id_type": "geoid", "value": "0670364"},
            {"authority": "census", "id_type": "mtfcc", "value": "G4110"},
        ],
        sourcing=_cited(
            "identifiers",
            "identifiers.census",
            "identifiers.census.geoid",
            "identifiers.census.mtfcc",
        ),
    )
    assert len(division.sourcing.fields) == 4


def test_a_division_with_a_census_geoid_requires_its_mtfcc() -> None:
    with pytest.raises(ValidationError, match="census mtfcc"):
        _division(
            identifiers=[{"authority": "census", "id_type": "geoid", "value": "0670364"}],
            sourcing=_cited("identifiers.census.geoid"),
        )


def test_a_division_without_a_census_geoid_needs_no_mtfcc() -> None:
    """A council district comes from a city's GIS, which has no Census feature class."""
    division = _division(
        ocdid="ocd-division/country:us/state:ca/place:sausalito/council_district:1",
        display_name="Sausalito Council District 1",
    )
    assert division.identifiers is None


def test_division_rejects_geometry_sub_paths_in_sourcing() -> None:
    """One series, one source: geometries are cited as ``geometries`` only."""
    with pytest.raises(ValueError, match="geometries.2024-01-01"):
        _division(sourcing=_cited("geometries.2024-01-01"))


def test_pipeline_division_requires_an_ocdid() -> None:
    fields = {
        "accurate_asof": ACCURATE_ASOF,
        "created_at": ACCURATE_ASOF,
        "country": "us",
        "display_name": "Sausalito",
        "id": "6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60",
    }
    with pytest.raises(ValidationError, match="ocdid"):
        Division(**fields)
    assert Division.model_fields["ocdid"].is_required()


def test_pipeline_division_names_its_jurisdiction_by_ocd_id() -> None:
    with pytest.raises(ValidationError, match="jurisdiction_id"):
        _division(jurisdiction_id="6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60")


MARIN = "ocd-division/country:us/state:ca/county:marin"


def _within_marin() -> dict:
    return {
        "relationship_type": "within",
        "target_model": "Division",
        "target_id": generate_id(MARIN),
    }


def test_division_relationship_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        _division(relationships=[{**_within_marin(), "note": "x"}])


def test_division_rejects_a_citation_for_a_missing_relationship() -> None:
    with pytest.raises(ValueError, match="relationships.not-an-id"):
        _division(
            relationships=[_within_marin()],
            sourcing=_cited("relationships.not-an-id"),
        )


def test_division_accepts_a_citation_for_a_present_relationship() -> None:
    relationship_id = _division(relationships=[_within_marin()]).relationships[0].id
    division = _division(
        relationships=[_within_marin()],
        sourcing=_cited("relationships", f"relationships.{relationship_id}"),
    )
    assert division.relationships[0].id == relationship_id


def test_strict_fields_keep_schema_descriptions() -> None:
    for name in ("geometries", "identifiers", "relationships", "sourcing", "reviews"):
        assert Division.model_fields[name].description, name
    assert (
        Division.model_fields["identifiers"].description
        == schema.Division.model_fields["identifiers"].description
    )


def test_strict_division_keeps_the_schema_field_order() -> None:
    assert list(Division.model_fields) == list(schema.Division.model_fields)


@pytest.mark.parametrize("field", ["country", "accurate_asof", "created_at"])
def test_pipeline_division_requires_fields_the_schema_leaves_optional(field) -> None:
    fields = {
        "accurate_asof": ACCURATE_ASOF,
        "created_at": ACCURATE_ASOF,
        "ocdid": SAUSALITO,
        "country": "us",
        "display_name": "Sausalito",
    }
    del fields[field]
    with pytest.raises(ValidationError, match=field):
        Division(**fields)
