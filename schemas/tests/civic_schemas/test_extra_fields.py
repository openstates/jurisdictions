"""Every published model keeps keys it does not declare."""

import importlib
import inspect
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import BaseModel, RootModel

import civic_schemas
from civic_schemas.organization import Organization
from civic_schemas.shared.record import SHARED_FIELDS


def _models() -> list[type[BaseModel]]:
    found: dict[str, type[BaseModel]] = {}
    root = Path(civic_schemas.__path__[0])
    for path in sorted(root.rglob("*.py")):
        name = ".".join(("civic_schemas", *path.relative_to(root).with_suffix("").parts))
        module = importlib.import_module(name.removesuffix(".__init__"))
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(obj, BaseModel)
                and not issubclass(obj, RootModel)
                and obj.__module__ == module.__name__
            ):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return [found[name] for name in sorted(found)]


@pytest.mark.parametrize("model", _models(), ids=lambda cls: cls.__qualname__)
def test_every_model_allows_extra_fields(model) -> None:
    assert model.model_config.get("extra") == "allow"


def test_extra_fields_follow_the_records_own_fields_and_precede_the_shared_fields() -> None:
    organization = Organization(
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        name="Seattle City Council",
        app_slug="seattle-council",
    )

    keys = list(organization.model_dump())

    assert keys.index("deleted_at") < keys.index("app_slug") < keys.index("identifiers")
    assert keys[-len(SHARED_FIELDS) :] == list(SHARED_FIELDS)
