"""Errors are readable, helpers catch mistakes, and small defaults are safe."""

import tomllib
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

import civic_schemas
from civic_schemas.division import Division
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.organization import Organization
from civic_schemas.post import Post
from civic_schemas.shared.identifiers import Identifiers

DIVISION = "ocd-division/country:us/state:wa/place:seattle"
SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def test_a_bad_ocd_id_or_uuid_link_gives_one_error():
    with pytest.raises(ValidationError) as caught:
        Post(label="D1", division_id="not an id")
    errors = caught.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("division_id",)
    assert "OCD ID" in errors[0]["msg"]
    assert "UUID" in errors[0]["msg"]


def test_a_link_with_the_wrong_ocd_id_prefix_says_so():
    with pytest.raises(ValidationError, match="ocd-division"):
        Post(label="D1", division_id=SEATTLE)


def test_a_country_mismatch_is_reported_on_the_country_field():
    with pytest.raises(ValidationError) as caught:
        Division(ocdid=DIVISION, display_name="Seattle", country="ca")
    assert caught.value.errors()[0]["loc"] == ("country",)


def test_identifier_errors_keep_their_position():
    with pytest.raises(ValidationError) as caught:
        Organization(
            name="X",
            identifiers=[
                {"authority": "census", "id_type": "geoid", "value": "1"},
                {"authority": "census", "value": "2"},
            ],
        )
    locs = [error["loc"] for error in caught.value.errors()]
    assert ("identifiers", 1, "id_type") in locs


def test_a_single_identifier_may_be_given_without_a_list():
    organization = Organization(
        name="X", identifiers={"authority": "census", "id_type": "geoid", "value": "1"}
    )
    assert len(organization.identifiers) == 1


def test_identifiers_keep_the_order_they_were_given():
    given = [
        {"authority": "a", "id_type": "x", "value": "1"},
        {"authority": "b", "id_type": "y", "value": "2"},
        {"authority": "a", "id_type": "x", "value": "3"},
    ]
    assert [item.value for item in Identifiers.model_validate(given)] == ["1", "2", "3"]


def test_a_record_with_no_identifiers_can_still_be_searched():
    organization = Organization(name="X")
    assert organization.identifiers.get("geoid", authority="census") is None


def test_identifier_lookup_needs_an_authority():
    organization = Organization(
        name="X", identifiers=[{"authority": "my_app", "id_type": "agency", "value": "1"}]
    )
    assert organization.identifiers.get("agency", authority="my_app").value == "1"
    with pytest.raises(TypeError):
        organization.identifiers.get("agency")


def test_unknown_fields_suggest_the_field_that_was_probably_meant():
    jurisdiction = Jurisdiction(
        ocdid=SEATTLE, name="Seattle", administrative_level="locality", color="blue"
    )
    assert jurisdiction.unknown_fields() == {
        "administrative_level": "administrative_levels",
        "color": None,
    }


def test_an_extra_key_cannot_shadow_a_derived_property():
    with pytest.raises(ValidationError, match="parent_ocdid"):
        Division(ocdid=DIVISION, display_name="Seattle", parent_ocdid="bogus")


def test_check_paths_catches_a_bad_path_on_a_published_model():
    organization = Organization(
        name="X",
        sourcing={
            "sources": {"s": {"source_name": "a", "source_url": "https://a.org", "source_type": "human_researched"}},
            "fields": {"not_a_field": ["s"], "metadata.theme_color": ["s"]},
        },
    )
    with pytest.raises(ValueError, match="not_a_field"):
        organization.sourcing.check_paths(Organization)


def test_metadata_paths_may_name_any_key():
    organization = Organization(
        name="X",
        sourcing={
            "sources": {"s": {"source_name": "a", "source_url": "https://a.org", "source_type": "human_researched"}},
            "fields": {"metadata.theme_color": ["s"]},
        },
    )
    organization.sourcing.check_paths(Organization)


def test_a_post_names_its_organization():
    assert Post(label="D1", organization_id=Organization(name="X", id=uuid4()).id).id


def test_the_package_reports_its_version():
    pyproject = Path(civic_schemas.__file__).parents[2] / "pyproject.toml"
    version = tomllib.loads(pyproject.read_text())["project"]["version"]
    assert civic_schemas.__version__ == version
