import ast
import sys
from pathlib import Path

import civic_schemas

PACKAGE_ROOT = Path(civic_schemas.__path__[0])
ALLOWED_THIRD_PARTY = {"pydantic"}
SOURCES = sorted(PACKAGE_ROOT.rglob("*.py"))


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_package_imports_only_itself_pydantic_and_the_standard_library() -> None:
    offenders = {}
    for path in SOURCES:
        foreign = {
            root
            for root in _imported_roots(path)
            if root != "civic_schemas"
            and root not in ALLOWED_THIRD_PARTY
            and root not in sys.stdlib_module_names
        }
        if foreign:
            offenders[str(path.relative_to(PACKAGE_ROOT))] = sorted(foreign)

    assert offenders == {}


def test_package_source_does_not_point_at_repository_docs() -> None:
    """Paths into this repository's docs/ do not exist for package users."""
    offenders = [
        str(path.relative_to(PACKAGE_ROOT))
        for path in SOURCES
        if "docs/" in path.read_text()
    ]

    assert offenders == []
