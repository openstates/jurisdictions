"""Contact details and links as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict

from civic_schemas.shared import contact


class ContactDetail(contact.ContactDetail):
    model_config = ConfigDict(extra="forbid")


class Link(contact.Link):
    model_config = ConfigDict(extra="forbid")
