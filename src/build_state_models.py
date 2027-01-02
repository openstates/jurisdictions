"""Build a state's government, its legislature, and its legislative districts.

A state government's Jurisdiction is built like any other government's (see
``build_canonical_models``), with the state legislature's Organizations
(``src.legislature_organizations``) as its organizations and their Posts as
its posts. Each House and Senate district
Open States lists and Census publishes is paired (``src.legislative_districts``)
and written as a Division the state government governs.

Open States names the Jurisdiction its legislature belongs to; the build
stops when that is not the Jurisdiction the pipeline generates for the state.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from src.build_canonical_models import CanonicalModels, build_canonical_models
from src.jurisdiction_names import StateGovernmentNames
from src.legislative_districts import (
    LegislativeDistrictMatches,
    build_legislative_district_divisions,
    match_legislative_districts,
)
from src.legislature_organizations import build_legislature_organizations
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_validation import OCDIDValidationResult
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import TigerConfig, TigerRecord
from src.sources.division_names import DivisionNames, load_division_names
from src.sources.jurisdiction_websites import JurisdictionWebsites
from src.sources.legislative_seats import LegislativeSeats
from src.sources.ocd_master import OCDMasterIndex
from src.sources.openstates_metadata import OpenStatesLegislature
from src.sources.usagov_state_governments import StateWebsites
from src.sources.website_checks import WebsiteChecks


class StateModels(BaseModel):
    """A state's canonical records: its own Division and Jurisdiction, and its districts.

    ``matches`` reports which Open States and Census districts were paired
    and which were not.
    """

    model_config = ConfigDict(frozen=True)

    canonical: CanonicalModels
    districts: list[Division]
    matches: LegislativeDistrictMatches


def build_state_models(
    *,
    government: GovernmentRecord,
    resolved_division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
    legislature: OpenStatesLegislature,
    legislative_districts: Iterable[TigerRecord],
    index: OCDMasterIndex,
    tiger_config: TigerConfig,
    geometry_sources: Mapping[str, Source],
    openstates_source: Source,
    seated: LegislativeSeats | None = None,
    prior_division: Division | None = None,
    prior_jurisdiction: Jurisdiction | None = None,
    prior_districts: Sequence[Division] = (),
    state_names: StateGovernmentNames | None = None,
    website_checks: WebsiteChecks | None = None,
    state_websites: StateWebsites | None = None,
    jurisdiction_websites: JurisdictionWebsites | None = None,
    division_names: DivisionNames | None = None,
) -> StateModels:
    """Build the canonical records for one state government and its legislature.

    ``legislative_districts`` are the state's Census upper and lower
    legislative district records, and ``geometry_sources`` their TIGER
    sources by layer. ``seated`` lists the chambers whose districts elect
    designated seats. The ``prior_*`` records are those already on disk.
    ``state_names`` gives the state government's name, defaulting to
    ``config/state_government_names.yaml``. Its ``url`` is the website
    listed in ``jurisdiction_websites`` (defaulting to
    ``config/jurisdiction_websites.yaml``), else the one the USA.gov
    directory in ``state_websites`` lists, with its check in
    ``website_checks`` when one was run. ``division_names`` are researched
    other names of the state's and its districts' Divisions, defaulting to
    ``config/division_names.yaml``.
    """
    division_names = division_names if division_names is not None else load_division_names()
    if government.government_type is not GovernmentType.STATE:
        raise ValueError(
            "only a state government has a state legislature, got "
            f"{government.government_type.value!r}"
        )
    matches = match_legislative_districts(
        legislature, legislative_districts, index, seated=seated
    )
    legislature_records = build_legislature_organizations(
        legislature, matches, openstates_source=openstates_source, seated=seated
    )
    canonical = build_canonical_models(
        government=government,
        resolved_division=resolved_division,
        validation=validation,
        prior_division=prior_division,
        prior_jurisdiction=prior_jurisdiction,
        organizations=legislature_records.organizations,
        posts=legislature_records.posts,
        state_names=state_names,
        website_checks=website_checks,
        state_websites=state_websites,
        jurisdiction_websites=jurisdiction_websites,
        division_names=division_names,
    )
    if canonical.jurisdiction.ocdid != legislature.jurisdiction_id:
        raise ValueError(
            f"Open States places the legislature in {legislature.jurisdiction_id}, "
            f"not the state government Jurisdiction {canonical.jurisdiction.ocdid}"
        )
    return StateModels(
        canonical=canonical,
        districts=build_legislative_district_divisions(
            legislature,
            matches,
            tiger_config=tiger_config,
            geometry_sources=geometry_sources,
            openstates_source=openstates_source,
            prior_divisions=prior_districts,
            division_names=division_names,
        ),
        matches=matches,
    )
