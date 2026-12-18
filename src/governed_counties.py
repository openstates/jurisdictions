"""Verify the OCD identity of each county a city governs."""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

from src.build_canonical_models import GovernedCounty
from src.normalize_government import GovernmentRecord
from src.ocdid_rule_engine import generate_governed_county_candidate
from src.ocdid_validation import (
    OCDIDQuarantineRecord,
    OCDIDValidationStatus,
    build_quarantine_record,
    validate_candidate,
)
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import TigerRecord
from src.sources.consolidated_governments import Consolidations
from src.sources.ocd_master import OCDMasterIndex


class VerifiedGovernedCounties(BaseModel):
    """The counties a city governs whose OCD ID verified, and the rest quarantined."""

    model_config = ConfigDict(frozen=True)

    counties: list[GovernedCounty] = []
    quarantines: list[OCDIDQuarantineRecord] = []


def verify_governed_counties(
    government: GovernmentRecord,
    counties: Iterable[CensusDivisionRecord],
    *,
    state_counties: Iterable[TigerRecord],
    canonical: OCDMasterIndex,
    consolidations: Consolidations | None = None,
) -> VerifiedGovernedCounties:
    """Generate and validate each governed county's OCD ID.

    ``counties`` are the counties ``resolve_governed_counties`` found for
    ``government``, and ``state_counties`` the TIGER county records their
    names are compared with (see ``generate_governed_county_candidate``). A
    county whose ID verifies is also cited to the publication of a listed
    consolidation that names ``government`` as its government. A county whose
    ID does not verify is quarantined for review.
    """
    state_counties = list(state_counties)
    listed = consolidations or Consolidations()
    verified: list[GovernedCounty] = []
    quarantines: list[OCDIDQuarantineRecord] = []
    for county in counties:
        candidate = generate_governed_county_candidate(
            government, county, state_counties=state_counties
        )
        validation = validate_candidate(candidate, canonical)
        if validation.status is not OCDIDValidationStatus.VERIFIED:
            quarantines.append(
                build_quarantine_record(
                    government=government, division=county, validation=validation
                )
            )
            continue
        consolidation = listed.government_for(county.geoid)
        sources = (
            [consolidation.source]
            if consolidation is not None
            and consolidation.census_government_id == government.census_government_id
            else []
        )
        verified.append(
            GovernedCounty(division=county, validation=validation, sources=sources)
        )
    return VerifiedGovernedCounties(counties=verified, quarantines=quarantines)
