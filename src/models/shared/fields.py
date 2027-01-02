"""Helpers for narrowing a civic_schemas field in a pipeline subclass."""

from typing import Any

from pydantic import BaseModel, Field


def narrowed(model: type[BaseModel], name: str, **kwargs: Any) -> Any:
    """A ``Field`` for re-declaring ``model.name`` with a stricter type.

    Keeps the schema field's description; ``kwargs`` set the default.
    """
    return Field(description=model.model_fields[name].description, **kwargs)
