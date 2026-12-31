"""Run the canonical path over every Government Units Survey record.

Each survey record ends in exactly one terminal state:

- ``written``: its Division and Jurisdiction are written as YAML, with any
  county it also governs and, for a state government, its legislative
  districts;
- ``quarantined``: the OCD ID generated for it is not in the Open Civic Data
  roster, and a quarantine record is written for review;
- ``unresolved``: no single Census geography was found for it, or its
  records could not be built, and an unresolved record is written with the
  reason;
- ``out_of_scope``: the canonical path does not build its kind of
  government (special districts, dependent school systems, public pension
  systems), and the run summary carries the reason.

The Government Units listing has no row for a state government; each one a
state unit names as its parent is a survey record of its own (see
``state_governments``). A row the listing could not parse is an unresolved
record with the parse error as its detail; it names no state, so it is part
of every run.

Every written Jurisdiction without a ``url`` is listed in ``missing_urls.csv``
with the survey's website for it and why that was not written, and with any
``.gov`` domain whose registered organization name matches its name, as a
candidate for review; the run summary counts them by state and
classification.

    uv run python -m src.survey_run --state TX --out build/survey
"""

from __future__ import annotations

import argparse
import csv
import io
import logging
import sys
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from enum import Enum
from logging import getLogger
from pathlib import Path

from pydantic import BaseModel, ConfigDict, computed_field
from rich.console import Console
from rich.table import Table

from src.build_canonical_models import CanonicalModels, build_canonical_models
from src.build_state_models import build_state_models
from src.governed_counties import verify_governed_counties
from src.jurisdiction_websites import survey_website_failure
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization
from src.normalize_government import (
    GovernmentRecord,
    GovernmentType,
    normalize_record,
    state_governments,
)
from src.ocdid_rule_engine import generate_candidate
from src.ocdid_validation import (
    OCDIDQuarantineRecord,
    OCDIDValidationResult,
    OCDIDValidationStatus,
    build_quarantine_record,
    validate_candidate,
)
from src.render_yaml import slugify, write_yaml, write_yaml_record
from src.resolve_government import (
    CensusDivisionRecord,
    ResolutionResult,
    ResolutionStatus,
    resolve_governed_counties,
    resolve_government,
)
from src.sources import openstates_metadata
from src.sources.census_tiger import TigerRecord
from src.sources.government_units import GovernmentKind
from src.sources.snapshot import DEFAULT_ROOT
from src.survey_inputs import (
    DEFAULT_GUS_YEAR,
    DEFAULT_TIGER_YEAR,
    SurveyInputs,
    load_survey_inputs,
    snapshot_paths,
)

logger = getLogger(__name__)

SUMMARY_FILENAME = "survey_run_summary.yaml"
OUTCOMES_FILENAME = "survey_run_outcomes.csv"
MISSING_URLS_FILENAME = "missing_urls.csv"
QUARANTINE = "quarantine"
UNRESOLVED = "unresolved"
ROW_ERRORS = "source_row_errors"
# The source sheet of a state government, which the listing names only as the
# parent of its state units.
PARENT_REFERENCE = "parent_reference"
# The government type of a row the listing could not parse.
UNKNOWN_TYPE = "unknown"


class TerminalState(str, Enum):
    """Where one survey record ends."""

    WRITTEN = "written"
    QUARANTINED = "quarantined"
    UNRESOLVED = "unresolved"
    OUT_OF_SCOPE = "out_of_scope"


# Sheets whose records the canonical path does not build, with the reason.
OUT_OF_SCOPE_SHEETS: dict[GovernmentKind, str] = {
    GovernmentKind.SPECIAL_DISTRICT: (
        "The Government Units Survey names a special district's state and "
        "county but no Census geography of the district's own area, so no "
        "Division can be linked to it by identifier."
    ),
    GovernmentKind.DEPENDENT_SCHOOL_SYSTEM: (
        "A dependent school system is part of the government it depends on, "
        "not a government of its own."
    ),
    GovernmentKind.PUBLIC_PENSION_SYSTEM: (
        "A public pension system is a dependent agency, not a government."
    ),
}
BUILT_TYPES = frozenset(
    {
        GovernmentType.STATE,
        GovernmentType.COUNTY,
        GovernmentType.MUNICIPAL,
        GovernmentType.TOWNSHIP_MCD,
        GovernmentType.SCHOOL_DISTRICT,
    }
)
UNHANDLED_TYPE = "unhandled_government_type"
SOURCE_ROW_ERROR = "source_row_error"
OCDID_GENERATION_FAILED = "ocdid_generation_failed"
BUILD_FAILED = "build_failed"
RESOLUTION_DETAILS = {
    ResolutionStatus.NO_GEOGRAPHY: (
        "The canonical path resolves no Census geography for this government type."
    ),
    ResolutionStatus.DIVISION_NOT_FOUND: (
        "No TIGER geography matches the government's Census codes."
    ),
    ResolutionStatus.AMBIGUOUS: (
        "More than one TIGER geography matches the government's Census codes."
    ),
}


class RecordOutcome(BaseModel):
    """The terminal state of one survey record.

    ``government_type`` is the normalized government type, or the sheet kind
    for a sheet the path does not build. ``source_sheet`` is the sheet kind
    the record was listed in (``parent_reference`` for a state government).
    ``ocdid`` is the Division OCD ID written, or the candidate quarantined.
    ``paths`` are the files written for the record, relative to the output
    directory. ``line`` is set for a row the listing could not parse.
    """

    model_config = ConfigDict(frozen=True)

    census_government_id: str
    name: str | None = None
    state: str | None = None
    government_type: str
    source_sheet: str
    terminal_state: TerminalState
    reason: str | None = None
    detail: str | None = None
    ocdid: str | None = None
    line: int | None = None
    paths: list[str] = []


class TerminalCounts(BaseModel):
    """Survey records in, and how many ended in each terminal state."""

    model_config = ConfigDict(frozen=True)

    input: int = 0
    written: int = 0
    quarantined: int = 0
    unresolved: int = 0
    out_of_scope: int = 0

    @computed_field
    @property
    def accounted(self) -> int:
        """Records that ended in a terminal state."""
        return self.written + self.quarantined + self.unresolved + self.out_of_scope


class MissingUrl(BaseModel):
    """A written Jurisdiction without a ``url``, and why.

    ``survey_website`` is the address the Government Units Survey lists for
    the government, and ``reason`` why it was not written: ``no website
    listed``, ``not checked``, or the check's failure (an error such as
    ``ConnectError``, ``HTTP 403``, or the placeholder page it served).
    ``dotgov_name_candidates`` are the ``.gov`` domains registered in the
    government's state whose organization name matches the Jurisdiction's
    name: name-based candidates for a person to review, never written to a
    record.
    """

    model_config = ConfigDict(frozen=True)

    state: str
    classification: str
    name: str
    ocdid: str
    census_government_id: str
    survey_website: str | None = None
    reason: str
    dotgov_name_candidates: list[str] = []


class SurveyRunSummary(BaseModel):
    """What one survey run did with every survey record.

    ``states`` are the postal codes the run covered (empty for every state).
    ``by_type`` counts records per government type; ``input`` counts the
    records read and the other counts the terminal states reached.
    ``governed_county_quarantines`` counts the counties a written government
    governs whose OCD ID did not verify; each has a quarantine record.
    ``missing_urls`` lists the written Jurisdictions without a ``url``, and
    ``missing_url_counts`` counts them by state and classification.
    """

    model_config = ConfigDict(frozen=True)

    states: list[str]
    by_type: dict[str, TerminalCounts]
    total: TerminalCounts
    files_written: int
    governed_county_quarantines: int
    outcomes: list[RecordOutcome]
    missing_urls: list[MissingUrl] = []

    @computed_field
    @property
    def balanced(self) -> bool:
        """Whether every record read reached exactly one terminal state."""
        return self.total.input == self.total.accounted and all(
            counts.input == counts.accounted for counts in self.by_type.values()
        )

    @computed_field
    @property
    def missing_url_counts(self) -> dict[str, dict[str, int]]:
        """Written Jurisdictions without a ``url``, by state and then classification."""
        counts: dict[str, dict[str, int]] = {}
        for row in self.missing_urls:
            by_class = counts.setdefault(row.state, {})
            by_class[row.classification] = by_class.get(row.classification, 0) + 1
        return {
            state: dict(sorted(counts[state].items())) for state in sorted(counts)
        }


class UnresolvedRecord(BaseModel):
    """A survey record that reached no Division, with the reason.

    ``government`` is the normalized record (absent for a row the listing
    could not parse), and ``candidates`` the geographies that matched when
    more than one did.
    """

    model_config = ConfigDict(frozen=True)

    census_government_id: str
    name: str | None = None
    state: str | None = None
    government_type: str
    source_sheet: str
    reason: str
    detail: str | None = None
    line: int | None = None
    government: GovernmentRecord | None = None
    candidates: list[CensusDivisionRecord] = []


class GovernmentBuild(BaseModel):
    """What the canonical path built for one government.

    A ``written`` build carries ``canonical`` (and ``districts`` for a state
    government); a ``quarantined`` one its ``quarantine`` record; an
    ``unresolved`` one its ``reason`` and ``detail``. ``county_quarantines``
    are the counties it governs whose OCD ID did not verify.
    """

    model_config = ConfigDict(frozen=True)

    government: GovernmentRecord
    terminal_state: TerminalState
    reason: str | None = None
    detail: str | None = None
    resolution: ResolutionResult | None = None
    validation: OCDIDValidationResult | None = None
    quarantine: OCDIDQuarantineRecord | None = None
    canonical: CanonicalModels | None = None
    districts: list[Division] = []
    county_quarantines: list[OCDIDQuarantineRecord] = []

    @property
    def records(self) -> list[Division | Jurisdiction | Organization]:
        """The records to write: Division, Jurisdiction, its Organizations, governed counties, districts."""
        if self.canonical is None:
            return []
        return [
            self.canonical.division,
            self.canonical.jurisdiction,
            *self.canonical.organizations,
            *self.canonical.counties,
            *self.districts,
        ]


def _message(error: Exception) -> str:
    if isinstance(error, KeyError) and error.args:
        return str(error.args[0])
    return str(error)


def build_government(
    government: GovernmentRecord,
    inputs: SurveyInputs,
    *,
    geographies: Sequence[TigerRecord] | None = None,
    legislative_districts: Sequence[TigerRecord] | None = None,
    governments: Sequence[GovernmentRecord] = (),
) -> GovernmentBuild:
    """Resolve, identify and build one government's canonical records.

    ``geographies`` and ``legislative_districts`` default to every record in
    ``inputs``; a caller may pass only the government's state. ``governments``
    is the Government Units listing of the state, used to find the counties
    a city governs (see ``resolve_government``).
    """
    geographies = inputs.geographies if geographies is None else geographies
    districts = (
        inputs.legislative_districts
        if legislative_districts is None
        else legislative_districts
    )
    tiger_source = inputs.layer_sources["place"]
    resolution = resolve_government(
        government,
        geographies,
        config=inputs.tiger_config,
        tiger_source=tiger_source,
        school_nces_ids=inputs.school_nces_ids,
        county_lookup=inputs.county_lookup,
        governments=governments,
        consolidations=inputs.consolidations,
        layer_sources=inputs.layer_sources,
    )
    division = resolution.division
    if resolution.status is not ResolutionStatus.RESOLVED or division is None:
        return GovernmentBuild(
            government=government,
            terminal_state=TerminalState.UNRESOLVED,
            reason=resolution.status.value,
            detail=RESOLUTION_DETAILS.get(resolution.status),
            resolution=resolution,
        )

    try:
        candidate = generate_candidate(government, division)
    except ValueError as error:
        return GovernmentBuild(
            government=government,
            terminal_state=TerminalState.UNRESOLVED,
            reason=OCDID_GENERATION_FAILED,
            detail=_message(error),
            resolution=resolution,
        )
    validation = validate_candidate(candidate, inputs.canonical)
    if validation.status is OCDIDValidationStatus.QUARANTINED:
        return GovernmentBuild(
            government=government,
            terminal_state=TerminalState.QUARANTINED,
            reason=validation.reason,
            resolution=resolution,
            validation=validation,
            quarantine=build_quarantine_record(
                government=government, division=division, validation=validation
            ),
        )

    try:
        if government.government_type is GovernmentType.STATE:
            state = build_state_models(
                government=government,
                resolved_division=division,
                validation=validation,
                legislature=openstates_metadata.load_legislature(government.state),
                legislative_districts=districts,
                index=inputs.canonical,
                tiger_config=inputs.tiger_config,
                geometry_sources=inputs.layer_sources,
                openstates_source=openstates_metadata.source(
                    retrieved_at=inputs.openstates_retrieved_at
                ),
                website_checks=inputs.website_checks,
                state_websites=inputs.state_websites,
                jurisdiction_websites=inputs.jurisdiction_websites,
                division_names=inputs.division_names,
            )
            return GovernmentBuild(
                government=government,
                terminal_state=TerminalState.WRITTEN,
                resolution=resolution,
                validation=validation,
                canonical=state.canonical,
                districts=state.districts,
            )

        governed = verify_governed_counties(
            government,
            resolve_governed_counties(
                government,
                geographies,
                governments=governments,
                config=inputs.tiger_config,
                tiger_source=tiger_source,
                county_lookup=inputs.county_lookup,
                consolidations=inputs.consolidations,
                layer_sources=inputs.layer_sources,
            ),
            state_counties=[r for r in geographies if r.geography == "county"],
            canonical=inputs.canonical,
            consolidations=inputs.consolidations,
        )
        canonical = build_canonical_models(
            government=government,
            resolved_division=division,
            validation=validation,
            governed_counties=governed.counties,
            division_relationships=inputs.division_relationships,
            website_checks=inputs.website_checks,
            lea_directory=inputs.lea_directory,
            place_legislative_districts=inputs.place_legislative_districts,
            jurisdiction_websites=inputs.jurisdiction_websites,
            state_websites=inputs.state_websites,
            division_names=inputs.division_names,
        )
    except (ValueError, KeyError) as error:
        logger.warning(
            "canonical build failed",
            extra={
                "census_government_id": government.census_government_id,
                "ocdid": validation.canonical_ocdid,
                "error": _message(error),
            },
            exc_info=True,
        )
        return GovernmentBuild(
            government=government,
            terminal_state=TerminalState.UNRESOLVED,
            reason=BUILD_FAILED,
            detail=_message(error),
            resolution=resolution,
            validation=validation,
        )
    return GovernmentBuild(
        government=government,
        terminal_state=TerminalState.WRITTEN,
        resolution=resolution,
        validation=validation,
        canonical=canonical,
        county_quarantines=governed.quarantines,
    )


class _Entry(BaseModel):
    """One survey record as read, before its terminal state is known."""

    model_config = ConfigDict(frozen=True)

    census_government_id: str
    government_type: str
    source_sheet: str
    government: GovernmentRecord | None = None
    out_of_scope: str | None = None
    unresolved: str | None = None
    detail: str | None = None
    line: int | None = None


def _survey_entries(inputs: SurveyInputs, states: set[str] | None) -> list[_Entry]:
    """Every survey record of ``states``, the state governments and row errors included."""
    entries: list[_Entry] = []
    listed: set[str] = set()
    for sheet in inputs.survey:
        for record in sheet.records:
            if states is not None and record.state not in states:
                continue
            government = normalize_record(record, source=sheet.source)
            listed.add(record.census_id)
            if record.kind in OUT_OF_SCOPE_SHEETS:
                entries.append(
                    _Entry(
                        census_government_id=record.census_id,
                        government_type=record.kind.value,
                        source_sheet=record.kind.value,
                        government=government,
                        out_of_scope=record.kind.value,
                        detail=OUT_OF_SCOPE_SHEETS[record.kind],
                    )
                )
                continue
            kind = government.government_type
            entries.append(
                _Entry(
                    census_government_id=record.census_id,
                    government_type=kind.value,
                    source_sheet=record.kind.value,
                    government=government,
                    out_of_scope=None if kind in BUILT_TYPES else UNHANDLED_TYPE,
                    detail=(
                        None
                        if kind in BUILT_TYPES
                        else f"The canonical path does not build {kind.value} "
                        f"governments (UNIT_TYPE {government.government_subtype!r})."
                    ),
                )
            )
        for error in sheet.errors:
            entries.append(
                _Entry(
                    census_government_id=error.census_id,
                    government_type=UNKNOWN_TYPE,
                    source_sheet=error.sheet,
                    unresolved=SOURCE_ROW_ERROR,
                    detail=error.reason,
                    line=error.line,
                )
            )

    parents: dict[str, GovernmentRecord] = {}
    for sheet in inputs.survey:
        units = [r for r in sheet.records if states is None or r.state in states]
        for government in state_governments(units, source=sheet.source):
            parents.setdefault(government.census_government_id, government)
    for census_id in sorted(parents):
        if census_id in listed:
            continue
        entries.append(
            _Entry(
                census_government_id=census_id,
                government_type=GovernmentType.STATE.value,
                source_sheet=PARENT_REFERENCE,
                government=parents[census_id],
            )
        )
    return entries


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _namespaced(kind: str, namespace: str | None, *parts: str) -> Path:
    return Path(kind, *([namespace] if namespace else []), *parts)


def _quarantine_path(record: OCDIDQuarantineRecord, namespace: str | None) -> Path:
    government = record.government
    return _namespaced(
        QUARANTINE,
        namespace,
        government.state.lower(),
        "local",
        f"{slugify(government.name)}_{government.census_government_id}"
        f"_{record.division.geoid}.yaml",
    )


def _unresolved_path(record: UnresolvedRecord, namespace: str | None) -> Path:
    if record.state is None:
        return _namespaced(
            UNRESOLVED,
            namespace,
            ROW_ERRORS,
            f"{slugify(record.source_sheet)}_line_{record.line}.yaml",
        )
    return _namespaced(
        UNRESOLVED,
        namespace,
        record.state.lower(),
        "local",
        f"{slugify(record.name or '')}_{record.census_government_id}.yaml",
    )


def _missing_url(build: GovernmentBuild, inputs: SurveyInputs) -> MissingUrl | None:
    """The report row of a written Jurisdiction without a ``url``; ``None`` when it has one."""
    if build.canonical is None or build.canonical.jurisdiction.url is not None:
        return None
    jurisdiction = build.canonical.jurisdiction
    government = build.government
    classification = jurisdiction.classification
    return MissingUrl(
        state=government.state,
        classification=getattr(classification, "value", str(classification)),
        name=jurisdiction.name,
        ocdid=str(jurisdiction.ocdid),
        census_government_id=government.census_government_id,
        survey_website=government.website,
        reason=survey_website_failure(government, inputs.website_checks),
        dotgov_name_candidates=(
            inputs.dotgov.candidates(
                government.state, [jurisdiction.name, *jurisdiction.other_names]
            )
            if inputs.dotgov is not None
            else []
        ),
    )


def _counts(entries: Iterable[_Entry], outcomes: Iterable[RecordOutcome]):
    inputs: dict[str, int] = {}
    for entry in entries:
        inputs[entry.government_type] = inputs.get(entry.government_type, 0) + 1
    reached: dict[str, dict[str, int]] = {}
    for outcome in outcomes:
        row = reached.setdefault(outcome.government_type, {})
        state = outcome.terminal_state.value
        row[state] = row.get(state, 0) + 1
    by_type = {
        kind: TerminalCounts(input=inputs.get(kind, 0), **reached.get(kind, {}))
        for kind in sorted(set(inputs) | set(reached))
    }
    total = TerminalCounts(
        input=sum(c.input for c in by_type.values()),
        written=sum(c.written for c in by_type.values()),
        quarantined=sum(c.quarantined for c in by_type.values()),
        unresolved=sum(c.unresolved for c in by_type.values()),
        out_of_scope=sum(c.out_of_scope for c in by_type.values()),
    )
    return by_type, total


def run_survey(
    inputs: SurveyInputs,
    out: Path,
    *,
    states: Iterable[str] | None = None,
    namespace: str | None = None,
) -> SurveyRunSummary:
    """Run every survey record of ``states`` (postal codes; ``None`` for all).

    Records are written under ``out``: ``divisions/``, ``jurisdictions/`` and
    ``organizations/`` by the deterministic renderer, ``quarantine/`` and ``unresolved/`` as
    YAML, each in ``<state>/local/``. ``namespace``, when given, is inserted
    after the top directory. Each state is run against its own TIGER records
    and Government Units listing.
    """
    out = Path(out)
    wanted = {state.upper() for state in states} if states is not None else None
    entries = _survey_entries(inputs, wanted)

    listing: dict[str, list[GovernmentRecord]] = {}
    for entry in entries:
        if entry.government is not None and entry.source_sheet != (
            GovernmentKind.PUBLIC_PENSION_SYSTEM.value
        ):
            listing.setdefault(entry.government.state_fips, []).append(entry.government)
    geographies: dict[str, list[TigerRecord]] = {}
    for record in inputs.geographies:
        geographies.setdefault(record.statefp, []).append(record)
    districts: dict[str, list[TigerRecord]] = {}
    for record in inputs.legislative_districts:
        districts.setdefault(record.statefp, []).append(record)

    outcomes: list[RecordOutcome] = []
    missing_urls: list[MissingUrl] = []
    written: dict[Path, str] = {}
    county_quarantines = 0
    for entry in entries:
        government = entry.government
        base = {
            "census_government_id": entry.census_government_id,
            "name": government.name if government else None,
            "state": government.state if government else None,
            "government_type": entry.government_type,
            "source_sheet": entry.source_sheet,
            "line": entry.line,
        }
        if entry.out_of_scope is not None:
            outcomes.append(
                RecordOutcome(
                    **base,
                    terminal_state=TerminalState.OUT_OF_SCOPE,
                    reason=entry.out_of_scope,
                    detail=entry.detail,
                )
            )
            continue
        if government is None:
            unresolved = UnresolvedRecord(
                **base, reason=entry.unresolved or SOURCE_ROW_ERROR, detail=entry.detail
            )
            path = write_yaml(out / _unresolved_path(unresolved, namespace), unresolved)
            outcomes.append(
                RecordOutcome(
                    **base,
                    terminal_state=TerminalState.UNRESOLVED,
                    reason=unresolved.reason,
                    detail=unresolved.detail,
                    paths=[_relative(path, out)],
                )
            )
            continue

        build = build_government(
            government,
            inputs,
            geographies=geographies.get(government.state_fips, []),
            legislative_districts=districts.get(government.state_fips, []),
            governments=listing.get(government.state_fips, []),
        )
        paths: list[Path] = []
        if build.terminal_state is TerminalState.WRITTEN:
            for record in build.records:
                path = write_yaml_record(record, out, namespace=namespace)
                previous = written.setdefault(path, entry.census_government_id)
                if previous != entry.census_government_id:
                    logger.warning(
                        "record written by two governments",
                        extra={
                            "path": str(path),
                            "census_government_id": entry.census_government_id,
                            "previous_census_government_id": previous,
                        },
                    )
                paths.append(path)
            for quarantine in build.county_quarantines:
                paths.append(
                    write_yaml(out / _quarantine_path(quarantine, namespace), quarantine)
                )
            county_quarantines += len(build.county_quarantines)
            ocdid = str(build.canonical.division.ocdid) if build.canonical else None
            missing = _missing_url(build, inputs)
            if missing is not None:
                missing_urls.append(missing)
        elif build.terminal_state is TerminalState.QUARANTINED and build.quarantine:
            quarantine_path = out / _quarantine_path(build.quarantine, namespace)
            paths.append(write_yaml(quarantine_path, build.quarantine))
            ocdid = build.quarantine.candidate.value
        else:
            unresolved = UnresolvedRecord(
                **base,
                reason=build.reason or BUILD_FAILED,
                detail=build.detail,
                government=government,
                candidates=build.resolution.candidates if build.resolution else [],
            )
            paths.append(write_yaml(out / _unresolved_path(unresolved, namespace), unresolved))
            ocdid = build.validation.canonical_ocdid if build.validation else None
        outcomes.append(
            RecordOutcome(
                **base,
                terminal_state=build.terminal_state,
                reason=build.reason,
                detail=build.detail,
                ocdid=ocdid,
                paths=[_relative(path, out) for path in paths],
            )
        )

    by_type, total = _counts(entries, outcomes)
    summary = SurveyRunSummary(
        states=sorted(wanted) if wanted is not None else [],
        by_type=by_type,
        total=total,
        files_written=len(written),
        governed_county_quarantines=county_quarantines,
        outcomes=outcomes,
        missing_urls=missing_urls,
    )
    log = logger.info if summary.balanced else logger.error
    log(
        "survey run complete",
        extra={
            "states": summary.states,
            "input": total.input,
            "written": total.written,
            "quarantined": total.quarantined,
            "unresolved": total.unresolved,
            "out_of_scope": total.out_of_scope,
            "missing_urls": len(missing_urls),
            "balanced": summary.balanced,
        },
    )
    return summary


OUTCOME_COLUMNS = (
    "census_government_id",
    "name",
    "state",
    "government_type",
    "source_sheet",
    "terminal_state",
    "reason",
    "detail",
    "ocdid",
    "line",
    "paths",
)


def outcomes_csv(summary: SurveyRunSummary) -> str:
    """One row per survey record, in run order; ``paths`` are space-separated."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=OUTCOME_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for outcome in summary.outcomes:
        row = outcome.model_dump(mode="json")
        row["paths"] = " ".join(outcome.paths)
        writer.writerow(
            {
                column: "" if row[column] is None else row[column]
                for column in OUTCOME_COLUMNS
            }
        )
    return buffer.getvalue()


MISSING_URL_COLUMNS = (
    "state",
    "classification",
    "name",
    "ocdid",
    "census_government_id",
    "survey_website",
    "reason",
    "dotgov_name_candidates",
)


def missing_urls_csv(summary: SurveyRunSummary) -> str:
    """One row per written Jurisdiction without a ``url``, in run order.

    ``dotgov_name_candidates`` are space-separated.
    """
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=MISSING_URL_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for missing in summary.missing_urls:
        row = missing.model_dump(mode="json")
        row["dotgov_name_candidates"] = " ".join(missing.dotgov_name_candidates)
        writer.writerow(
            {
                column: "" if row[column] is None else row[column]
                for column in MISSING_URL_COLUMNS
            }
        )
    return buffer.getvalue()


def write_run_report(summary: SurveyRunSummary, out: Path) -> list[Path]:
    """Write the run's counts as YAML, and its per-record outcomes and missing urls as CSV."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    summary_path = write_yaml(
        out / SUMMARY_FILENAME,
        summary.model_dump(mode="json", exclude={"outcomes", "missing_urls"}),
    )
    outcomes_path = out / OUTCOMES_FILENAME
    outcomes_path.write_text(outcomes_csv(summary), encoding="utf-8")
    missing_path = out / MISSING_URLS_FILENAME
    missing_path.write_text(missing_urls_csv(summary), encoding="utf-8")
    return [summary_path, outcomes_path, missing_path]


def print_summary(summary: SurveyRunSummary, console: Console | None = None) -> None:
    """Print the counts per government type as a table."""
    table = Table(title="Government Units Survey run")
    table.add_column("Government type")
    for column in ("Input", "Written", "Quarantined", "Unresolved", "Out of scope"):
        table.add_column(column, justify="right")

    def row(label: str, counts: TerminalCounts) -> list[str]:
        return [
            label,
            str(counts.input),
            str(counts.written),
            str(counts.quarantined),
            str(counts.unresolved),
            str(counts.out_of_scope),
        ]

    for government_type, counts in summary.by_type.items():
        table.add_row(*row(government_type, counts))
    table.add_section()
    table.add_row(*row("total", summary.total))
    console = console or Console()
    console.print(table)
    if summary.missing_url_counts:
        missing = Table(title="Written Jurisdictions without a url")
        missing.add_column("State")
        missing.add_column("Classification")
        missing.add_column("Count", justify="right")
        for state, by_class in summary.missing_url_counts.items():
            for classification, count in by_class.items():
                missing.add_row(state, classification, str(count))
        console.print(missing)


def _retrieved_at(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the canonical path over every Government Units Survey record "
            "from snapshots and account for each one."
        )
    )
    parser.add_argument(
        "--state",
        default=None,
        help="comma-separated state postal codes (e.g. TX,CA); default: every state",
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="directory to write the records into"
    )
    parser.add_argument(
        "--snapshot-root",
        type=Path,
        default=DEFAULT_ROOT,
        help=f"snapshot store root (default: {DEFAULT_ROOT})",
    )
    parser.add_argument(
        "--gus-year",
        type=int,
        default=DEFAULT_GUS_YEAR,
        help=f"Government Units Survey release (default: {DEFAULT_GUS_YEAR})",
    )
    parser.add_argument(
        "--tiger-year",
        type=int,
        default=DEFAULT_TIGER_YEAR,
        help=f"TIGER/Line release (default: {DEFAULT_TIGER_YEAR})",
    )
    parser.add_argument(
        "--school-crosswalk",
        type=Path,
        default=None,
        help="snapshot CSV mapping Census government ids (PID6) to NCES ids (NCESID)",
    )
    parser.add_argument(
        "--website-checks",
        type=Path,
        default=None,
        help="recorded website check run (CSV); without it no Jurisdiction url is written",
    )
    parser.add_argument(
        "--namespace",
        default=None,
        help=(
            "directory inserted after divisions/, jurisdictions/, quarantine/ "
            "and unresolved/"
        ),
    )
    parser.add_argument(
        "--openstates-retrieved-at",
        type=_retrieved_at,
        default=None,
        help="ISO date the installed Open States metadata was read (default: today, UTC)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the survey; 0 when every record is accounted for, 2 when inputs are missing."""
    args = parse_args(argv)
    states = (
        [state.strip().upper() for state in args.state.split(",") if state.strip()]
        if args.state
        else None
    )
    try:
        paths = snapshot_paths(
            args.snapshot_root,
            states=states,
            gus_year=args.gus_year,
            tiger_year=args.tiger_year,
            school_crosswalk=args.school_crosswalk,
            website_checks=args.website_checks,
        )
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    missing = paths.missing()
    if missing:
        print(
            "missing snapshots:\n" + "\n".join(f"  {path}" for path in missing),
            file=sys.stderr,
        )
        return 2

    retrieved_at = args.openstates_retrieved_at or datetime.now(tz=UTC).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    inputs = load_survey_inputs(paths, openstates_retrieved_at=retrieved_at)
    summary = run_survey(inputs, args.out, states=states, namespace=args.namespace)
    write_run_report(summary, args.out)
    print_summary(summary)
    return 0 if summary.balanced else 1


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    sys.exit(main())
