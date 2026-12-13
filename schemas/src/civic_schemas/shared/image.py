"""An image a record references, with its license and copyright holder.

Fields follow schema.org ImageObject: ``url`` is ``contentUrl``, ``license``
and ``license_url`` are ``license`` and ``acquireLicensePage``, ``credit`` is
``creditText``, ``copyright_holder`` is ``copyrightHolder``, ``caption`` is
``caption``, and ``source_url`` is ``isBasedOn``.

Reference: https://schema.org/ImageObject
"""

from pydantic import Field

from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.url import WebUrl


class Image(CivicModel):
    """An image, such as a person's photo or an organization's seal, and the terms it is offered under."""

    url: WebUrl = Field(description="URL of the image at its original source.")
    hosted_url: WebUrl | None = Field(
        default=None,
        description="URL of a copy hosted by the data's publisher or a data partner, e.g. on a CDN, used when the original moves or is rate-limited.",
    )
    license: str | None = Field(
        default=None,
        description="License of the image: an SPDX identifier where one exists ('CC-BY-4.0', 'CC-BY-SA-4.0', 'CC0-1.0'), or 'public-domain', 'all-rights-reserved', or 'unknown'; None when not recorded. 'unknown' says the license was looked for and not found.",
    )
    license_url: WebUrl | None = Field(
        default=None,
        description="The license text, or the page where the terms are stated.",
    )
    copyright_holder: str | None = Field(
        default=None,
        description="Who holds the copyright, e.g. 'City of Sausalito' or a photographer's name. None when unknown or in the public domain.",
    )
    credit: str | None = Field(
        default=None,
        description="Attribution the license requires, e.g. 'Photo: Jane Doe / Wikimedia Commons, CC BY-SA 4.0'.",
    )
    source_url: WebUrl | None = Field(
        default=None,
        description="Page the image was taken from, if different from url, e.g. its Wikimedia Commons file page.",
    )
    caption: str | None = Field(
        default=None,
        description="What the image shows, e.g. 'Official portrait, 2024'.",
    )
