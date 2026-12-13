"""External identifiers shared by every record type."""

from collections.abc import Iterator
from typing import Any

from pydantic import BaseModel, Field, RootModel, model_validator

from civic_schemas.shared.base import CivicModel


class Identifier(CivicModel):
    """A single external identifier from a specific authority.

    ``value`` is always a string so leading-zero identifiers (Census FIPS,
    GEOIDs, LEA IDs) are not mutated. Provenance is cited in the owning
    record's sourcing under ``<field>.<authority>.<id_type>``.
    """

    authority: str = Field(
        description="Authority/provider slug (e.g. 'census', 'nces', 'dcgis')."
    )
    id_type: str = Field(
        description="Identifier type within the authority (e.g. 'geoid', 'statefp', 'placefp', 'lea')."
    )
    value: str = Field(
        description="Identifier value as a string; leading zeros preserved."
    )


IdentifierKey = tuple[str, str]


class Identifiers(RootModel[list[Identifier]]):
    """A record's external identifiers, as a list in the order they were given.

    A single identifier may be given without a list. Several entries may
    share an authority and id type (e.g. a division carrying two ``sldlst``
    codes). Look one up with ``get(id_type, authority)``.
    """

    root: list[Identifier] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def accept_one_or_many(cls, data: Any) -> Any:
        if data is None:
            return []
        if isinstance(data, Identifiers):
            data = data.root
        if isinstance(data, (dict, BaseModel)):
            data = [data]
        if isinstance(data, (list, tuple)):
            return [
                item.model_dump() if isinstance(item, BaseModel) else item
                for item in data
            ]
        return data

    def __iter__(self) -> Iterator[Identifier]:  # type: ignore[override]
        return iter(self.root)

    def __len__(self) -> int:
        return len(self.root)

    def __getitem__(self, index: int) -> Identifier:
        return self.root[index]

    def get(self, id_type: str, authority: str) -> Identifier | None:
        """Return the first entry for ``authority`` and ``id_type``, or None."""
        return next(
            (
                item
                for item in self.root
                if item.authority == authority and item.id_type == id_type
            ),
            None,
        )

    def get_all(self, id_type: str, authority: str) -> list[Identifier]:
        """Return every entry for ``authority`` and ``id_type``, in order."""
        return [
            item
            for item in self.root
            if item.authority == authority and item.id_type == id_type
        ]


def find_identifier(
    identifiers: Identifiers | list[Identifier] | None,
    id_type: str,
    authority: str,
) -> str | None:
    """Return the value of the first identifier for ``authority`` and ``id_type``, or None."""
    if not identifiers:
        return None
    indexed = (
        identifiers
        if isinstance(identifiers, Identifiers)
        else Identifiers.model_validate(identifiers)
    )
    identifier = indexed.get(id_type, authority)
    return identifier.value if identifier else None
