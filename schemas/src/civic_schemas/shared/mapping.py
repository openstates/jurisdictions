"""Hooks for mapping an application's own data to and from these models.

Every record, and every Post, Vote, and LegislativeSession, has a
``from_app`` class method and a ``to_app`` method. On the published models
both are placeholders: an application subclasses a model and overrides them
with its own mapping code.
"""

from typing import Any, Self


class AppMapping:
    """Placeholders for an application's mapping code.

    Subclass the model and override ``from_app`` and ``to_app``. The subclass
    is still an instance of the published model, so code that accepts the
    published model accepts it.
    """

    @classmethod
    def from_app(cls, data: Any) -> Self:
        """Build this model from your application's data.

        Override in a subclass. ``data`` is whatever your application holds
        for the object: an ORM row, an API payload, a dict. Return an instance
        of the subclass. Conventions:

        - Put your id for the object in ``identifiers`` under your
          application's authority, so ``to_app`` and other applications can
          find it.
        - Put facts that have no field in ``metadata`` where the model has
          it; otherwise they are kept as extra fields.
        - Build nested models with their own subclasses' ``from_app``.
        """
        raise NotImplementedError(
            f"{cls.__name__}.from_app is a placeholder: subclass {cls.__name__} "
            "and override from_app to map your data to it."
        )

    def to_app(self) -> Any:
        """Convert this model to your application's data.

        Override in a subclass. Return whatever your application holds for
        the object: an ORM row, an API payload, a dict. Read your id back from
        ``identifiers`` under your application's authority, and convert
        nested models with their own subclasses' ``to_app``.
        """
        name = type(self).__name__
        raise NotImplementedError(
            f"{name}.to_app is a placeholder: subclass {name} "
            "and override to_app to map it to your data."
        )
