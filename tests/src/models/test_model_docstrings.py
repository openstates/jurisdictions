import ast
from pathlib import Path

import pytest

import src.models

MODULES = sorted(
    path
    for path in Path(src.models.__path__[0]).rglob("*.py")
    if path.name != "__init__.py"
)


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_every_pipeline_model_module_has_a_docstring(path) -> None:
    assert ast.get_docstring(ast.parse(path.read_text())), path
