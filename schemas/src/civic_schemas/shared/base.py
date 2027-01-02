"""The base every published model builds on, and the small types it shares."""

import difflib
import re
from enum import Enum
from types import NoneType, UnionType
from typing import Annotated, Any, ClassVar, Union, get_args, get_origin
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from civic_schemas.errors import IdMismatchError
from civic_schemas.ids import record_ocdid

#: Text that cannot be empty, with surrounding whitespace removed. Used for
#: names and labels that identify a record.
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _code(text: str) -> str:
    return re.sub(r"[\s_-]+", "_", text.strip().casefold())


class CivicEnum(str, Enum):
    """An Enum whose values match regardless of case, spaces, ``-``, and ``_``.

    ``"At-Large"`` and ``"AT_LARGE"`` both give ``at_large``.
    """

    @classmethod
    def _missing_(cls, value: object) -> "CivicEnum | None":
        if isinstance(value, str):
            wanted = _code(value)
            for member in cls:
                if _code(member.value) == wanted:
                    return member
        return None


def _allows_none(annotation: Any) -> bool:
    while get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]
    if annotation is NoneType or annotation is None:
        return True
    if get_origin(annotation) in (Union, UnionType):
        return any(_allows_none(arg) for arg in get_args(annotation))
    return False


class CivicModel(BaseModel):
    """Base for every model in this package.

    Unknown keys are kept: they validate, stay on the object
    (``model_extra``), and are written back out. ``unknown_fields`` lists
    them, with the declared field each was probably meant to be. A key may
    not take the name of a property the model derives, such as a Division's
    ``parent_ocdid``.

    An empty or blank string in a field that may be None is read as None, so
    data from spreadsheets and CSV files validates. Assigning to a field
    validates the new value, and the whole record, again.

    Helpers that apply to every model belong here, such as ``list_fields``
    and serialization helpers that convert field values to and from plain
    types (URLs to strings, datetimes to ISO strings, enums to their values)
    or write a model in a fixed format. They add to pydantic's own helpers
    (``model_validate``, ``model_dump``, ``model_dump_json``,
    ``model_json_schema``, ...) and never replace or rename them.

    A serialization helper changes how a model's own fields are written; the
    model and its field names stay the same. A mapper translates between a
    model and another schema, with different fields and structure: an
    application's own models (``from_app`` / ``to_app`` on ``AppMapping``)
    or a published standard such as Popolo or schema.org. Mappers do not
    belong here.
    """

    model_config = ConfigDict(extra="allow", validate_assignment=True)

    _nullable: ClassVar[dict[type, frozenset[str]]] = {}

    @classmethod
    def _nullable_fields(cls) -> frozenset[str]:
        if cls not in CivicModel._nullable:
            CivicModel._nullable[cls] = frozenset(
                name
                for name, field in cls.model_fields.items()
                if _allows_none(field.annotation)
            )
        return CivicModel._nullable[cls]

    @model_validator(mode="before")
    @classmethod
    def read_blank_as_none(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        for key in data:
            if key not in cls.model_fields and isinstance(
                getattr(cls, key, None), property
            ):
                raise ValueError(
                    f"{key!r} is derived from the record's other fields and "
                    "cannot be given"
                )
        nullable = cls._nullable_fields()
        blank = [
            key
            for key, value in data.items()
            if key in nullable and isinstance(value, str) and not value.strip()
        ]
        if not blank:
            return data
        return {**data, **{key: None for key in blank}}

    @classmethod
    def list_fields(cls) -> list[str]:
        """Field names in the order this model writes them, inherited fields included.

        Unknown keys a particular object holds are not listed; they are in
        its ``model_extra``.
        """
        return list(cls.model_fields)

    def unknown_fields(self) -> dict[str, str | None]:
        """This object's unknown keys, each with the declared field it most resembles.

        A key that resembles no field maps to None. Use it to catch a
        misspelled or misnamed field, such as ``administrative_level`` for
        ``administrative_levels``, which would otherwise be kept quietly.
        """
        fields = list(type(self).model_fields)
        return {
            key: next(iter(difflib.get_close_matches(key, fields, n=1, cutoff=0.8)), None)
            for key in self.model_extra or {}
        }

    def on_id_mismatch(self, expected: UUID) -> None:
        """Handle an ``id`` that is not the one this record's key fields give.

        Raises ``IdMismatchError``. An application that would rather keep
        the record and flag it overrides this method, for example to append
        a Review. Mutate the record here; assigning a field validates the
        record again.
        """
        raise IdMismatchError(type(self).__name__, getattr(self, "id", None), expected)

    def on_nested_id_mismatch(
        self, item: "CivicModel", path: str, expected: UUID
    ) -> None:
        """Handle a nested object, such as a Post or Relationship, whose ``id`` does not match.

        ``path`` locates the object, e.g. ``posts.0``. Raises
        ``IdMismatchError``; an application overrides it as it would
        ``on_id_mismatch``.
        """
        raise IdMismatchError(type(item).__name__, getattr(item, "id", None), expected)

    def _set(self, name: str, value: Any) -> None:
        """Set a field from inside a validator without validating the record again."""
        self.__dict__[name] = value
        self.__pydantic_fields_set__.add(name)

    def _settle_id(self, expected: UUID | None) -> None:
        """Fill ``id`` with ``expected``, or check the ``id`` already given against it."""
        if expected is None:
            return
        current = self.__dict__.get("id")
        if current is None:
            self._set("id", expected)
        elif current != expected:
            self.on_id_mismatch(expected)

    #: The OCD ID type of a model whose derived id gives it an OCD ID,
    #: ``ocd-<type>/<id>``; None for a model without one.
    ocdid_type: ClassVar[str | None] = None

    def _settle_ocdid(self, derived: UUID | None) -> None:
        """Fill ``ocdid`` when ``id`` is the one the model derives, or check the one given.

        ``derived`` is the id the record's fields give, or None when they give
        none. A record whose id is not the derived one, such as a random id,
        gets no OCD ID. An OCD ID given with the record is kept when it
        matches ``id``, and rejected when it does not.
        """
        record_id = self.__dict__.get("id")
        if record_id is None or self.ocdid_type is None:
            return
        expected = record_ocdid(self.ocdid_type, record_id)
        current = self.__dict__.get("ocdid")
        if current is None:
            if derived is not None and record_id == derived:
                self._set("ocdid", expected)
        elif current != expected:
            raise ValueError(f"ocdid {current!r} does not match id; expected {expected!r}")

    def _settle_item_id(self, item: "CivicModel", expected: UUID, path: str) -> None:
        """Fill a nested object's ``id``, or check it, reporting a mismatch through this record."""
        current = item.__dict__.get("id")
        if current is None:
            item._set("id", expected)
        elif current != expected:
            self.on_nested_id_mismatch(item, path, expected)
