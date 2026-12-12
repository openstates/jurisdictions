"""Every record model's docstring says whether this pipeline populates it."""

import ast
import importlib
import inspect
import pkgutil
from pathlib import Path

import pytest
from pydantic import BaseModel

import civic_schemas
from civic_schemas.post import Term

PIPELINE = "Populated by: this pipeline."
APPLICATIONS = "Populated by: applications. Dynamic data this pipeline never fills."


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


EXPECTED = {
    "Division": PIPELINE,
    "Jurisdiction": PIPELINE,
    "Organization": PIPELINE,
    "Post": PIPELINE,
    "LegislativeSession": APPLICATIONS,
    "Person": APPLICATIONS,
    "Membership": APPLICATIONS,
    "Election": APPLICATIONS,
    "CandidateContest": APPLICATIONS,
    "BallotMeasureContest": APPLICATIONS,
    "RetentionContest": APPLICATIONS,
    "PartyContest": APPLICATIONS,
    "Candidacy": APPLICATIONS,
    "ContestResult": APPLICATIONS,
    "Event": APPLICATIONS,
    "Motion": APPLICATIONS,
    "VoteEvent": APPLICATIONS,
    "Vote": APPLICATIONS,
    "Speech": APPLICATIONS,
}


def test_every_record_model_is_listed() -> None:
    assert {cls.__name__ for cls in _record_models()} == set(EXPECTED)


@pytest.mark.parametrize("model", _record_models(), ids=lambda cls: cls.__name__)
def test_docstring_states_who_populates_it(model) -> None:
    """The line sits directly under the one-line summary."""
    lines = [line.strip() for line in (model.__doc__ or "").strip().splitlines()]
    assert lines[2:3] == [EXPECTED[model.__name__]]


def test_field_descriptions_do_not_state_who_populates_them() -> None:
    """Who populates a model is stated once, in its docstring."""
    for model in [*_record_models(), Term]:
        for name, info in model.model_fields.items():
            assert "Populated by" not in (info.description or ""), (model, name)


def test_models_carry_no_population_marker_in_their_data() -> None:
    for model in _record_models():
        assert "populated_by" not in model.model_fields
        assert not hasattr(model, "populated_by")


@pytest.mark.parametrize(
    "path",
    sorted(
        path
        for path in Path(civic_schemas.__path__[0]).rglob("*.py")
        if path.name != "__init__.py"
    ),
    ids=lambda path: path.stem,
)
def test_every_module_has_a_docstring(path) -> None:
    assert ast.get_docstring(ast.parse(path.read_text())), path
