"""Rules a Jurisdiction must pass to be written by this pipeline."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from civic_schemas import jurisdiction as schema
from civic_schemas.organization import organization_id
from civic_schemas.shared.source import SourceType
from src.models.jurisdiction import Jurisdiction
from src.models.shared.source import Source, Sourcing

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def _cited(path: str) -> dict:
    sourcing = Sourcing()
    sourcing.add(
        path,
        Source(
            slug="census_gus",
            source_name="Government Units Survey",
            source_type=SourceType.SCRAPED,
            license="public-domain",
            source_url="https://www.census.gov/",
        ),
    )
    return sourcing.model_dump(mode="json")


def _data(**overrides) -> dict:
    return {
        "accurate_asof": ACCURATE_ASOF,
        "created_at": ACCURATE_ASOF,
        "ocdid": SEATTLE,
        "name": "Seattle City Government",
        "classification": "government",
        **overrides,
    }


def test_pipeline_jurisdiction_is_a_schema_jurisdiction() -> None:
    assert isinstance(Jurisdiction.model_validate(_data()), schema.Jurisdiction)


def test_pipeline_jurisdiction_requires_an_ocdid() -> None:
    data = _data(id="6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60")
    del data["ocdid"]
    with pytest.raises(ValidationError, match="ocdid"):
        Jurisdiction.model_validate(data)
    assert Jurisdiction.model_fields["ocdid"].is_required()


def test_jurisdiction_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        Jurisdiction.model_validate(_data(legislative_sessions={}))


def test_jurisdiction_rejects_organizations() -> None:
    """Organizations are records of their own, each naming its Jurisdiction."""
    with pytest.raises(ValidationError, match="organizations"):
        Jurisdiction.model_validate(
            _data(organizations=[{"created_at": ACCURATE_ASOF, "name": "Seattle City Council"}])
        )


def test_jurisdiction_rejects_a_citation_for_a_missing_relationship() -> None:
    with pytest.raises(ValidationError, match="relationships.not-a-link"):
        Jurisdiction.model_validate(_data(sourcing=_cited("relationships.not-a-link")))


def test_jurisdiction_rejects_a_citation_for_an_organization() -> None:
    """An organization is cited in its own sourcing, not the Jurisdiction's."""
    council_id = organization_id(SEATTLE, "Seattle City Council")
    with pytest.raises(ValidationError, match="organizations"):
        Jurisdiction.model_validate(_data(sourcing=_cited(f"organizations.{council_id}")))


def test_jurisdiction_rejects_a_citation_for_a_missing_identifier() -> None:
    with pytest.raises(ValidationError, match="identifiers.census.gus_pid"):
        Jurisdiction.model_validate(
            _data(sourcing=_cited("identifiers.census.gus_pid"))
        )


def _gus_cited() -> dict:
    sourcing = Sourcing()
    source = Source(
        slug="census_gus",
        source_name="Government Units Survey",
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://www.census.gov/",
    )
    sourcing.add("identifiers.census.gus_pid", source)
    sourcing.add("identifiers.census.gus_unit_type", source)
    return sourcing.model_dump(mode="json")


def test_a_jurisdiction_with_a_gus_pid_requires_its_gus_unit_type() -> None:
    with pytest.raises(ValidationError, match="census gus_unit_type"):
        Jurisdiction.model_validate(
            _data(
                identifiers=[{"authority": "census", "id_type": "gus_pid", "value": "184255"}],
                sourcing=_cited("identifiers.census.gus_pid"),
            )
        )


def test_a_jurisdiction_with_a_gus_pid_and_unit_type_is_valid() -> None:
    jurisdiction = Jurisdiction.model_validate(
        _data(
            identifiers=[
                {"authority": "census", "id_type": "gus_pid", "value": "184255"},
                {"authority": "census", "id_type": "gus_unit_type", "value": "2"},
            ],
            sourcing=_gus_cited(),
        )
    )
    assert jurisdiction.identifiers.get("gus_unit_type", "census").value == "2"


def test_a_jurisdiction_without_a_gus_pid_needs_no_unit_type() -> None:
    """A DC Advisory Neighborhood Commission has no Government Units Survey row."""
    jurisdiction = Jurisdiction.model_validate(
        _data(ocdid="ocd-jurisdiction/country:us/district:dc/anc:1a/government")
    )
    assert jurisdiction.identifiers is None


def test_jurisdiction_rejects_sourcing_paths_it_does_not_have() -> None:
    with pytest.raises(ValidationError, match="Sourcing paths not on Jurisdiction"):
        Jurisdiction.model_validate(_data(sourcing=_cited("nmae")))


def test_strict_jurisdiction_keeps_the_schema_field_order() -> None:
    assert list(Jurisdiction.model_fields) == list(schema.Jurisdiction.model_fields)


@pytest.mark.parametrize("field", ["classification", "accurate_asof", "created_at"])
def test_pipeline_jurisdiction_requires_fields_the_schema_leaves_optional(field) -> None:
    data = _data()
    del data[field]
    with pytest.raises(ValidationError, match=field):
        Jurisdiction.model_validate(data)


def test_a_stale_id_is_kept_and_recorded_as_an_issue() -> None:
    stale = "6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60"
    jurisdiction = Jurisdiction.model_validate(_data(id=stale))
    assert str(jurisdiction.id) == stale
    [review] = jurisdiction.reviews
    assert review.code == "id_mismatch"
    assert review.field == "id"
    assert review.from_value == stale
    assert review.to_value == str(schema.Jurisdiction(ocdid=SEATTLE, name="x").id)
    assert review.reviewer == "openstates/jurisdictions"


def test_a_recorded_mismatch_is_not_recorded_twice() -> None:
    jurisdiction = Jurisdiction.model_validate(
        _data(id="6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60")
    )
    reloaded = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))
    assert len(reloaded.reviews) == 1
