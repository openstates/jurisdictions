"""YAML written by the models keeps the models' field order.

``yaml.safe_dump`` sorts keys alphabetically unless told not to, which
scatters related fields and makes diffs noisier than the change behind
them. These tests pin the dump paths to declaration order.
"""

from datetime import UTC, datetime
from pathlib import Path

import yaml

from civic_schemas.shared.source import SourceType
from src.models.division import (
    Boundary,
    Centroid,
    Division,
    Geometry,
)
from src.models.jurisdiction import Jurisdiction
from src.models.shared.identifiers import Identifier
from src.models.shared.source import (
    Source,
    Sourcing,
)

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)


def _sourcing(path: str) -> Sourcing:
    sourcing = Sourcing()
    sourcing.add(
        path,
        Source(
            slug="census",
            source_name="census",
            source_type=SourceType.HUMAN,
            license="public-domain",
            source_url="https://www.census.gov/",
            source_description="Census TIGER/Line.",
        ),
    )
    return sourcing


def _division() -> Division:
    return Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        ocdid="ocd-division/country:us/state:wa/place:seattle",
        country="us",
        display_name="Seattle",
        jurisdiction_id="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        other_names=["City of Seattle"],
        geometries=[
            Geometry(
                boundary=Boundary(centroid=Centroid(coordinates=[-122.3, 47.6])),
                valid_from=datetime(2020, 1, 1, tzinfo=UTC),
            )
        ],
        identifiers=[
            Identifier(
                authority="census", id_type="geoid", value="5363000"
            ),
            Identifier(authority="census", id_type="mtfcc", value="G4110"),
        ],
        sourcing=_sourcing("geometries"),
    )


def _keys_in_written_yaml(path: Path) -> list[str]:
    return list(yaml.safe_load(path.read_text()))


def test_division_yaml_follows_model_field_order(tmp_path) -> None:
    """A dumped Division lists keys in declaration order, not alphabetically."""
    division = _division()

    written = division.dump_division(base_dir=tmp_path)
    keys = _keys_in_written_yaml(written)

    assert keys == [name for name in Division.list_fields() if name in keys]
    assert keys != sorted(keys), "keys came out alphabetical; sort_keys=False lost"


def test_jurisdiction_yaml_follows_model_field_order(tmp_path) -> None:
    """A dumped Jurisdiction lists keys in declaration order."""
    jurisdiction = Jurisdiction(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        name="Seattle City Government",
        url="https://www.seattle.gov/",
        classification="government",
        feature_flags=[],
    )

    written = jurisdiction.dump_jurisdiction(base_dir=tmp_path)
    keys = _keys_in_written_yaml(written)

    assert keys == [name for name in Jurisdiction.list_fields() if name in keys]
    assert keys != sorted(keys), "keys came out alphabetical; sort_keys=False lost"


def test_nested_geometry_follows_sub_model_field_order(tmp_path) -> None:
    """Sub-models keep their own field order inside the parent file."""
    division = _division()

    written = division.dump_division(base_dir=tmp_path)
    data = yaml.safe_load(written.read_text())
    geometry_keys = list(data["geometries"][0])

    assert geometry_keys == [
        name for name in Geometry.list_fields() if name in geometry_keys
    ]
    assert geometry_keys[-2:] == ["valid_from", "valid_to"]


def test_nested_identifier_follows_sub_model_field_order(tmp_path) -> None:
    """Identifier entries keep declaration order."""
    division = _division()

    written = division.dump_division(base_dir=tmp_path)
    data = yaml.safe_load(written.read_text())
    identifier_keys = list(data["identifiers"][0])

    assert identifier_keys == [
        name for name in Identifier.model_fields if name in identifier_keys
    ]
