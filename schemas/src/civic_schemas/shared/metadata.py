"""Open-ended extra information attached to a record."""

from pydantic import ConfigDict

from civic_schemas.shared.base import CivicModel


class Metadata(CivicModel):
    """Any other information about a record that a researcher wants to keep.

    Arbitrary keys are allowed so third parties can attach their own lookups
    and notes. A record type with typed facts subclasses it, e.g.
    ``DivisionMetadata.population``.
    """

    model_config = ConfigDict(extra="allow")
