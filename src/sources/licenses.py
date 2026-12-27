"""Licenses of the sources the pipeline reads.

Every ``Source`` the pipeline writes names the license its data is offered
under. Snapshot sources look theirs up here by snapshot source key; a key
with no entry is an error, so a new source cannot be cited without a
license.

- U.S. Census Bureau and NCES products, and USA.gov pages, are works of the
  federal government and in the public domain (17 U.S.C. § 105).
- Open Civic Data's ``ocd-division-ids`` is dedicated to the public domain
  under CC0 1.0 (its ``LICENSE`` file).
- The ``openstates-metadata`` package is MIT licensed (its package metadata).
- This repository is AGPL-3.0 licensed (its ``LICENSE`` file).
"""

from pydantic import BaseModel, ConfigDict

from civic_schemas.shared.base import NonEmptyStr
from civic_schemas.shared.url import WebUrl
from src.errors import SourceLicenseError


class SourceLicense(BaseModel):
    """The license fields of a ``Source``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    license: NonEmptyStr
    license_url: WebUrl | None = None
    credit: str | None = None

    def source_fields(self) -> dict[str, object]:
        """The values to set on a ``Source``."""
        return self.model_dump()


FEDERAL_WORK = SourceLicense(
    license="public-domain",
    license_url="https://www.copyright.gov/title17/92chap1.html#105",
)
CC0 = SourceLicense(
    license="CC0-1.0",
    license_url="https://creativecommons.org/publicdomain/zero/1.0/",
)
MIT = SourceLicense(license="MIT", license_url="https://opensource.org/license/mit")
#: Records this repository wrote, cited when a record is derived from another.
THIS_REPOSITORY = SourceLicense(
    license="AGPL-3.0",
    license_url="https://github.com/openstates/jurisdictions/blob/main/LICENSE",
)
#: A source whose terms were looked for and not found.
UNKNOWN = SourceLicense(license="unknown")

#: License by snapshot source key (``SnapshotSpec.source``).
SNAPSHOT_LICENSES: dict[str, SourceLicense] = {
    "census_2020": FEDERAL_WORK,
    "census_codes": FEDERAL_WORK,
    "census_governments": FEDERAL_WORK,
    "census_gus": FEDERAL_WORK,
    "census_rel2020": FEDERAL_WORK,
    "census_school_finance": FEDERAL_WORK,
    "government_units": FEDERAL_WORK,
    "nces_ccd": FEDERAL_WORK,
    "nces_edge": FEDERAL_WORK,
    "ocd_master": CC0,
    "tiger": FEDERAL_WORK,
    "usagov": FEDERAL_WORK,
}


def license_for(source: str) -> SourceLicense:
    """The license of the snapshot source ``source``."""
    try:
        return SNAPSHOT_LICENSES[source]
    except KeyError:
        raise SourceLicenseError(
            "no license recorded for this snapshot source", source=source
        ) from None
