"""The base every published model builds on."""

from pydantic import BaseModel, ConfigDict


class CivicModel(BaseModel):
    """Base for every model in this package.

    Unknown keys are kept: they validate, stay on the object
    (``model_extra``), and are written back out. The base declares no fields;
    fields shared by records belong on ``Record``.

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

    model_config = ConfigDict(extra="allow")

    @classmethod
    def list_fields(cls) -> list[str]:
        """Field names in the order this model writes them, inherited fields included.

        Unknown keys a particular object holds are not listed; they are in
        its ``model_extra``.
        """
        return list(cls.model_fields)
