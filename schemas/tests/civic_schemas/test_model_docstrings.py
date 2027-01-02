"""Model docstrings describe the models, not any application that fills them."""

import ast
import importlib
import inspect
import pkgutil
import re
from pathlib import Path

import pytest
from pydantic import BaseModel

import civic_schemas
from civic_schemas.post import Term

SOURCES = sorted(
    path
    for path in Path(civic_schemas.__path__[0]).rglob("*.py")
    if path.name != "__init__.py"
)


def _record_models() -> list[type[BaseModel]]:
    """Public models with their own ``id``: the records that become graph nodes."""
    found = []
    for info in pkgutil.iter_modules(civic_schemas.__path__):
        module = importlib.import_module(f"civic_schemas.{info.name}")
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(cls, BaseModel)
                and cls.__module__ == module.__name__
                and not name.startswith("_")
                and "id" in cls.model_fields
            ):
                found.append(cls)
    return found


@pytest.mark.parametrize("path", SOURCES, ids=lambda path: path.stem)
def test_package_does_not_describe_a_pipeline(path) -> None:
    """The package stands alone: no docstring or description names a pipeline that fills it."""
    text = path.read_text()
    assert "Populated by" not in text, path
    assert not re.search(r"\bpipeline\b", text, re.IGNORECASE), path
    assert "this repository" not in text, path


def test_field_descriptions_do_not_state_who_populates_them() -> None:
    for model in [*_record_models(), Term]:
        for name, info in model.model_fields.items():
            assert "Populated by" not in (info.description or ""), (model, name)


def test_models_carry_no_population_marker_in_their_data() -> None:
    for model in _record_models():
        assert "populated_by" not in model.model_fields
        assert not hasattr(model, "populated_by")


@pytest.mark.parametrize("path", SOURCES, ids=lambda path: path.stem)
def test_every_module_has_a_docstring(path) -> None:
    assert ast.get_docstring(ast.parse(path.read_text())), path
