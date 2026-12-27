"""Provenance as this pipeline writes it.

Unknown keys are rejected, every source names its slug (the key a
record's sourcing stores it under), its URL, one of the package's source
types, and its license ('unknown' when it was looked for and not found),
and every source in a record's sourcing must be cited by at least one field.
"""

from typing import Annotated, ClassVar

from pydantic import (
    BeforeValidator,
    ConfigDict,
    FileUrl,
    FtpUrl,
    HttpUrl,
    model_validator,
)

from civic_schemas.shared import source
from civic_schemas.shared.base import NonEmptyStr
from civic_schemas.shared.source import SourceType
from civic_schemas.shared.url import add_https
from src.models.shared.fields import narrowed


class Source(source.Source):
    model_config = ConfigDict(extra="forbid")

    slug: Annotated[str, *source.Source.model_fields["slug"].metadata] = narrowed(
        source.Source, "slug"
    )
    source_type: SourceType = narrowed(source.Source, "source_type")
    source_url: Annotated[
        HttpUrl | FtpUrl | FileUrl, BeforeValidator(add_https)
    ] = narrowed(source.Source, "source_url")
    license: NonEmptyStr = narrowed(source.Source, "license")


class Sourcing(source.Sourcing):
    model_config = ConfigDict(extra="forbid")

    source_model: ClassVar[type[source.Source]] = Source

    sources: dict[str, Source] = narrowed(
        source.Sourcing, "sources", default_factory=dict
    )

    @model_validator(mode="after")
    def check_every_source_is_cited(self) -> "Sourcing":
        uncited = self.uncited_sources()
        if uncited:
            raise ValueError(f"Sources {uncited} are not cited by any field")
        return self
