"""External identifiers shared by every record type."""

from collections.abc import Iterator
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    model_serializer,
    model_validator,
)


class Identifier(BaseModel):
    """A single external identifier from a specific authority.

    ``value`` is always a string so leading-zero identifiers (Census FIPS,
    GEOIDs, LEA IDs) are not mutated. Provenance is cited in the owning
    record's sourcing under ``<field>.<authority>.<id_type>``.
    """

    model_config = ConfigDict(extra="forbid")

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


class Identifiers(RootModel[dict[IdentifierKey, list[Identifier]]]):
    """External identifiers indexed by ``(authority, id_type)``.

    Validates from and serializes to a flat list of ``Identifier`` so the
    YAML shape is a list. A key may hold several entries (e.g. a division
    carrying two ``sldlst`` codes); entries sharing a key serialize
    together, in first-seen key order.
    """

    root: dict[IdentifierKey, list[Identifier]] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def index_by_key(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return data
        indexed: dict[IdentifierKey, list[Identifier]] = {}
        for item in data:
            identifier = Identifier.model_validate(item)
            key = (identifier.authority, identifier.id_type)
            indexed.setdefault(key, []).append(identifier)
        return indexed

    @model_serializer
    def serialize_as_list(self) -> list[Identifier]:
        return list(self)

    def __iter__(self) -> Iterator[Identifier]:  # type: ignore[override]
        for entries in self.root.values():
            yield from entries

    def __len__(self) -> int:
        return sum(len(entries) for entries in self.root.values())

    def __getitem__(self, key: IdentifierKey) -> list[Identifier]:
        return self.root[key]

    def __contains__(self, key: object) -> bool:
        return key in self.root

    def get(self, id_type: str, authority: str = "census") -> Identifier | None:
        """Return the first entry for ``(authority, id_type)``, or None."""
        entries = self.root.get((authority, id_type))
        return entries[0] if entries else None


def find_identifier(
    identifiers: Identifiers | list[Identifier] | None,
    id_type: str,
    authority: str = "census",
) -> str | None:
    """Return the matching identifier value, or None."""
    if not identifiers:
        return None
    indexed = (
        identifiers
        if isinstance(identifiers, Identifiers)
        else Identifiers.model_validate(identifiers)
    )
    identifier = indexed.get(id_type, authority)
    return identifier.value if identifier else None
