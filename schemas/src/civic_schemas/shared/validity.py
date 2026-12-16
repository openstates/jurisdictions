"""When the thing a model describes existed or applied."""

from typing import Any, ClassVar

from pydantic import (
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.dates import CivicDateTime

#: The fields this base adds, written after a model's own fields.
WINDOW_FIELDS = ("valid_from", "valid_to")


class ValidityWindow(CivicModel):
    """Base for models that describe something with a start and an end in the real world.

    Every record has a window, and so do the parts of a record that begin
    and end on their own: a boundary geometry, a relationship, a seat, a
    contact detail, a ticket offer. What the window covers follows from the
    model: when a division or government existed, when a body or seat was
    created and abolished, when a person held a seat, when a contact detail
    was in use, when tickets were on sale.

    Both ends are optional, and ``valid_to`` cannot be before ``valid_from``.
    A date known only to the year or month is stored as the first day of that
    period. Serialization writes the window after the model's own fields.
    """

    valid_from: CivicDateTime | None = Field(
        default=None,
        description="When it began, or will begin, as an ISO 8601 date or datetime. A year or month alone is stored as the first day of that period. None for an open-ended or unknown start.",
    )
    valid_to: CivicDateTime | None = Field(
        default=None,
        description="When it ended, or will end, as an ISO 8601 date or datetime. None while it is current or when unknown.",
    )

    @model_validator(mode="after")
    def check_validity_window(self) -> "ValidityWindow":
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        return self

    @model_serializer(mode="wrap")
    def order_fields(self, handler: SerializerFunctionWrapHandler) -> Any:
        data = handler(self)
        if not isinstance(data, dict):
            return data
        return {name: data[name] for name in type(self)._order(list(data))}

    #: Fields written after the model's own fields, in this order.
    _trailing: ClassVar[tuple[str, ...]] = WINDOW_FIELDS
    #: Fields written last, after any unknown keys.
    _last: ClassVar[tuple[str, ...]] = ()

    @classmethod
    def _order(cls, names: list[str]) -> list[str]:
        placed = {*cls._trailing, *cls._last}
        own = [name for name in names if name in cls.model_fields and name not in placed]
        extra = [name for name in names if name not in cls.model_fields]
        return [
            *own,
            *(name for name in cls._trailing if name in names),
            *extra,
            *(name for name in cls._last if name in names),
        ]

    @classmethod
    def list_fields(cls) -> list[str]:
        """Field names in the order this model writes them, inherited fields included.

        The model's own fields come first, then ``valid_from`` and
        ``valid_to``. Unknown keys a particular object holds are not listed;
        they are in its ``model_extra`` and are written after the window.
        """
        return cls._order(list(cls.model_fields))
