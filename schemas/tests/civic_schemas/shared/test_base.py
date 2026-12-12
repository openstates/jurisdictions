import importlib
import inspect
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import BaseModel, Field, RootModel

import civic_schemas
from civic_schemas.division import Centroid
from civic_schemas.organization import Organization
from civic_schemas.post import Post
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.record import SHARED_FIELDS, Record


def _published_models() -> list[type[BaseModel]]:
    root = Path(civic_schemas.__path__[0])
    found: dict[str, type[BaseModel]] = {}
    for path in sorted(root.rglob("*.py")):
        name = ".".join(("civic_schemas", *path.relative_to(root).with_suffix("").parts))
        module = importlib.import_module(name.removesuffix(".__init__"))
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(obj, BaseModel)
                and not issubclass(obj, RootModel)
                and obj is not CivicModel
                and obj.__module__ == module.__name__
            ):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return [found[key] for key in sorted(found)]


@pytest.mark.parametrize("model", _published_models(), ids=lambda cls: cls.__qualname__)
def test_every_published_model_builds_on_the_shared_base(model) -> None:
    assert issubclass(model, CivicModel)


def test_shared_base_declares_no_fields() -> None:
    assert CivicModel.model_fields == {}


@pytest.mark.parametrize("model", _published_models(), ids=lambda cls: cls.__qualname__)
def test_list_fields_names_every_field_including_inherited_ones(model) -> None:
    assert sorted(model.list_fields()) == sorted(model.model_fields)


def test_list_fields_follows_the_output_of_a_nested_model() -> None:
    post = Post(label="District 1", classification="district",
                division_id="ocd-division/country:us/state:wa/place:seattle/council_district:1")
    centroid = Centroid(coordinates=[-122.33, 47.61])

    assert list(post.model_dump()) == Post.list_fields()
    assert list(centroid.model_dump()) == Centroid.list_fields()


def test_list_fields_follows_the_output_of_a_record() -> None:
    organization = Organization(created_at=datetime(2026, 1, 1, tzinfo=UTC), name="Council")

    assert list(organization.model_dump()) == Organization.list_fields()
    assert Organization.list_fields()[-len(SHARED_FIELDS) :] == list(SHARED_FIELDS)


def test_list_fields_on_a_subclass_includes_its_own_and_inherited_fields() -> None:
    class MyOrganization(Organization):
        app_slug: str | None = Field(default=None, description="My app's slug.")

    fields = MyOrganization.list_fields()

    assert "app_slug" in fields
    assert {"name", "created_at", "identifiers"} <= set(fields)
    assert fields[-len(SHARED_FIELDS) :] == list(SHARED_FIELDS)


def test_records_have_no_field_order_method() -> None:
    assert not hasattr(Record, "field_order")
