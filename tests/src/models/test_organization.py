"""Rules an Organization must pass to be written by this pipeline."""

from datetime import UTC, datetime

import pytest
import yaml
from pydantic import ValidationError

from civic_schemas import organization as schema
from civic_schemas.organization import legislative_session_id, organization_id
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
SAUSALITO = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
DC_GOV = "ocd-jurisdiction/country:us/district:dc/government"
CITY_SITE = {
    "slug": "city_of_sausalito",
    "source_name": "City of Sausalito",
    "source_type": "human_researched",
    "license": "unknown",
    "source_url": "https://www.sausalito.gov/",
}
AT_LARGE = {"label": "At-Large", "classification": "at_large", "maximum_memberships": 5}
SESSION = {"identifier": "2025-2026", "name": "2025-2026 Regular Session"}


def _cites(path: str) -> dict:
    return {"sources": {"city_of_sausalito": CITY_SITE}, "fields": {path: ["city_of_sausalito"]}}


def _organization(ocdid: str = SAUSALITO, **fields) -> Organization:
    return Organization.model_validate(
        {"created_at": ACCURATE_ASOF, "jurisdiction_id": ocdid, **fields}
    )


def test_pipeline_organization_is_a_schema_organization() -> None:
    council = _organization(name="Sausalito City Council")
    assert isinstance(council, schema.Organization)


@pytest.mark.parametrize(
    "field", ["district_seats", "at_large_seats", "selection", "term"]
)
def test_organization_rejects_fields_it_does_not_have(field: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs"):
        _organization(name="Sausalito City Council", **{field: None})


def test_jurisdiction_rejects_legislative_sessions() -> None:
    with pytest.raises(ValidationError, match="legislative_sessions"):
        Jurisdiction(
            ocdid=SAUSALITO,
            name="City of Sausalito",
            classification="government",
            accurate_asof=ACCURATE_ASOF,
            created_at=ACCURATE_ASOF,
            legislative_sessions=[],
        )


def test_organization_sourcing_rejects_unknown_paths() -> None:
    with pytest.raises(ValidationError, match="not_a_field"):
        _organization(name="Sausalito City Council", sourcing=_cites("not_a_field"))


def test_organization_sourcing_rejects_a_missing_post() -> None:
    with pytest.raises(ValidationError, match="posts.not-a-post"):
        _organization(
            name="Sausalito City Council",
            posts=[AT_LARGE],
            sourcing=_cites("posts.not-a-post"),
        )


def test_organization_sourcing_rejects_a_missing_session() -> None:
    council = organization_id(SAUSALITO, "Sausalito City Council")
    session = legislative_session_id(council, "2025-2026")
    sourcing = _cites(f"legislative_sessions.{session}")
    _organization(
        name="Sausalito City Council", legislative_sessions=[SESSION], sourcing=sourcing
    )
    with pytest.raises(ValidationError, match="legislative_sessions"):
        _organization(name="Sausalito City Council", sourcing=sourcing)


def test_organization_sourcing_rejects_a_missing_relationship() -> None:
    with pytest.raises(ValidationError, match="relationships.not-a-link"):
        _organization(
            DC_GOV,
            name="Advisory Neighborhood Commission 1A",
            sourcing=_cites("relationships.not-a-link"),
        )


def test_pipeline_organization_names_its_jurisdiction_by_ocd_id() -> None:
    with pytest.raises(ValidationError, match="jurisdiction_id"):
        Organization(
            created_at=ACCURATE_ASOF,
            name="Sausalito City Council",
            jurisdiction_id="6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60",
        )


def test_strict_organization_keeps_the_schema_field_order() -> None:
    assert list(Organization.model_fields) == list(schema.Organization.model_fields)


def test_pipeline_organization_requires_created_at() -> None:
    with pytest.raises(ValidationError, match="created_at"):
        Organization(jurisdiction_id=SAUSALITO, name="Sausalito City Council")


def test_pipeline_organization_requires_its_jurisdiction() -> None:
    with pytest.raises(ValidationError, match="jurisdiction_id"):
        Organization(created_at=ACCURATE_ASOF, name="Sausalito City Council")
    assert Organization.model_fields["jurisdiction_id"].is_required()


def test_pipeline_organization_derives_its_id_and_its_posts_ids() -> None:
    council = _organization(name="Sausalito City Council", posts=[AT_LARGE])
    assert council.id == organization_id(SAUSALITO, "Sausalito City Council")
    assert council.posts[0].organization_id == council.id
    assert council.posts[0].id is not None


def test_a_stale_post_id_is_recorded_on_its_organization() -> None:
    council = _organization(
        name="Sausalito City Council",
        posts=[{**AT_LARGE, "id": "6f1c9a52-6a8e-4f0c-9d0e-1b2c3d4e5f60"}],
    )
    [review] = council.reviews
    assert review.field == "posts.0.id"


def test_organization_loads_from_its_own_yaml_file(tmp_path) -> None:
    council = _organization(name="Sausalito City Council", posts=[AT_LARGE])
    path = tmp_path / "sausalito_city_council.yaml"
    path.write_text(yaml.safe_dump(council.model_dump(mode="json")))

    assert Organization.load_organization(path) == council
