"""Contact details and links shared by people, offices, bodies, and governments.

Shapes follow the Popolo contact detail and link.
"""

import re
from typing import Annotated

from pydantic import Field, StringConstraints, TypeAdapter, model_validator

from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.dates import PartialDate
from civic_schemas.shared.url import WebUrl

_HTTP_URL = TypeAdapter(WebUrl)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ContactDetail(CivicModel):
    """A way to contact a person, office, body, or government (Popolo contact detail)."""

    type: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1)] = Field(
        description="Medium: 'address', 'email', 'url', or a telephone type such as 'voice', 'fax', 'cell', 'text'. Stored in lowercase."
    )
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        description="The address, number, or URL, without surrounding whitespace."
    )
    label: str | None = Field(default=None, description="Human-readable label.")
    note: str | None = Field(
        default=None, description="e.g. 'City Hall', 'District Office', 'Clerk'."
    )
    valid_from: PartialDate | None = Field(
        default=None, description="Date from which the detail is valid."
    )
    valid_to: PartialDate | None = Field(
        default=None, description="Date after which the detail is no longer valid."
    )

    @model_validator(mode="after")
    def check_value(self) -> "ContactDetail":
        """A ``url`` must be an http(s) URL and an ``email`` an email address."""
        if self.type == "url":
            _HTTP_URL.validate_python(self.value)
        elif self.type == "email" and not _EMAIL.match(self.value):
            raise ValueError(f"{self.value!r} is not an email address")
        return self


class Link(CivicModel):
    """A URL about a record (Popolo link)."""

    url: WebUrl
    note: str | None = Field(default=None, description="e.g. 'Wikipedia page'.")
