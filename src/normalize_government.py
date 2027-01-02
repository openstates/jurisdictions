"""Normalize Census government records into a deterministic internal layer.

This stage preserves authoritative Census values while adding normalized
matching fields and a deterministic government classification. It does not
resolve geography, generate OCDIDs, or build canonical YAML models.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import Enum

from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.sources.government_units import (
    CensusGovernmentRecord,
    CensusRowError,
    GovernmentKind,
    listing_slug,
)
from src.sources.government_units_merge import MergeResult, MergeStatus
from src.sources.snapshot import source_from_snapshot


class GovernmentType(str, Enum):
    STATE = "state"
    COUNTY = "county"
    MUNICIPAL = "municipal"
    TOWNSHIP_MCD = "township_mcd"
    SCHOOL_DISTRICT = "school_district"
    SPECIAL_DISTRICT = "special_district"
    OTHER = "other"
    UNKNOWN = "unknown"


class GovernmentRecord(BaseModel):
    """Normalized representation of one Census government record.

    ``unit_type_code`` is the number that leads the listing's ``UNIT_TYPE``
    (``2`` for ``2 - MUNICIPAL``); a state government, which the listing names
    only as a parent, has ``0``.
    """

    model_config = ConfigDict(frozen=True)

    census_government_id: str

    name: str
    normalized_name: str

    government_type: GovernmentType
    government_subtype: str | None = None
    unit_type_code: str | None = None
    political_code: str | None = None

    state_fips: str
    county_fips: str | None = None
    place_fips: str | None = None

    state: str
    county_name: str | None = None

    website: str | None = None
    is_active: bool

    population: int | None = None
    population_year: int | None = None

    parent_census_government_id: str | None = None
    parent_name: str | None = None

    source: Source


class NormalizationResult(BaseModel):
    """Normalized records plus all structured source errors from ingestion."""

    model_config = ConfigDict(frozen=True)

    records: list[GovernmentRecord]
    source_errors: list[CensusRowError]


_WHITESPACE_RE = re.compile(r"\s+")
_UNIT_TYPE_RE = re.compile(r"^\s*(\d+)\s*-")


def normalize_name(name: str) -> str:
    """Normalize a source name for matching without changing its semantics."""
    return _WHITESPACE_RE.sub(" ", name.strip()).casefold()


def _unit_type_code(unit_type: str | None) -> str | None:
    if not unit_type:
        return None

    match = _UNIT_TYPE_RE.match(unit_type)
    return match.group(1) if match else None


def _classification(
    record: CensusGovernmentRecord,
) -> tuple[GovernmentType, str | None]:
    """Classify a Census record without performing geography resolution."""

    if record.kind is GovernmentKind.DEPENDENT_SCHOOL_SYSTEM:
        return GovernmentType.OTHER, GovernmentKind.DEPENDENT_SCHOOL_SYSTEM.value

    if record.kind is GovernmentKind.SPECIAL_DISTRICT:
        return GovernmentType.SPECIAL_DISTRICT, record.function_name or record.unit_type

    if record.kind is GovernmentKind.SCHOOL_DISTRICT:
        return GovernmentType.SCHOOL_DISTRICT, record.school_level or record.unit_type

    if record.kind is not GovernmentKind.GENERAL_PURPOSE:
        return GovernmentType.UNKNOWN, record.unit_type

    code = _unit_type_code(record.unit_type)
    government_type = {
        "0": GovernmentType.STATE,
        "1": GovernmentType.COUNTY,
        "2": GovernmentType.MUNICIPAL,
        "3": GovernmentType.TOWNSHIP_MCD,
    }.get(code, GovernmentType.UNKNOWN)

    return government_type, record.unit_type


def normalize_record(
    record: CensusGovernmentRecord,
    *,
    source: Source,
) -> GovernmentRecord:
    """Normalize one validated Census government record."""

    government_type, government_subtype = _classification(record)

    return GovernmentRecord(
        census_government_id=record.census_id,
        name=record.name,
        normalized_name=normalize_name(record.name),
        government_type=government_type,
        government_subtype=government_subtype,
        unit_type_code=_unit_type_code(record.unit_type),
        political_code=record.political_code,
        state_fips=record.fips_state,
        county_fips=record.fips_county,
        place_fips=record.fips_place,
        state=record.state,
        county_name=record.county_area_name,
        website=record.web_address,
        is_active=record.is_active,
        population=record.population,
        population_year=record.population_year,
        parent_census_government_id=record.parent_census_id,
        parent_name=record.parent_name,
        source=source,
    )


STATE_UNIT_TYPE_CODE = "0"
STATE_UNIT_TYPE = "0 - STATE"


def state_governments(
    records: Iterable[CensusGovernmentRecord],
    *,
    source: Source,
) -> list[GovernmentRecord]:
    """The state governments the listing names as parents of state units.

    The Government Units listing has no row for a state government. A unit
    whose ``UNIT_TYPE`` is ``0 - STATE`` (a state charter school or pension
    system) names its state government in ``PARENT_CENSUS_ID_PID6`` and
    ``PARENT_UNIT_NAME``. Each parent becomes one record in the units'
    state, active while any of its units is. A parent id given two names or
    two states raises ``ValueError``.
    """
    units: dict[str, list[CensusGovernmentRecord]] = {}
    for record in records:
        if (
            _unit_type_code(record.unit_type) == STATE_UNIT_TYPE_CODE
            and record.parent_census_id
            and record.parent_name
        ):
            units.setdefault(record.parent_census_id, []).append(record)

    governments: list[GovernmentRecord] = []
    for census_id in sorted(units):
        listed = units[census_id]
        identities = {(u.parent_name, u.state, u.fips_state) for u in listed}
        if len(identities) > 1:
            raise ValueError(
                f"state government {census_id} is named {sorted(identities)}"
            )
        [(name, state, fips_state)] = identities
        governments.append(
            GovernmentRecord(
                census_government_id=census_id,
                name=name,
                normalized_name=normalize_name(name),
                government_type=GovernmentType.STATE,
                government_subtype=STATE_UNIT_TYPE,
                unit_type_code=STATE_UNIT_TYPE_CODE,
                state_fips=fips_state,
                state=state,
                is_active=any(u.is_active for u in listed),
                source=source,
            )
        )
    return governments


def normalize_records(
    records: Iterable[CensusGovernmentRecord],
    *,
    source: Source,
    source_errors: Iterable[CensusRowError] = (),
) -> NormalizationResult:
    """Normalize every supplied record and preserve all source errors."""

    return NormalizationResult(
        records=[normalize_record(record, source=source) for record in records],
        source_errors=list(source_errors),
    )


def normalize_merge(
    result: MergeResult,
    *,
    source_description: str | None = "Census government normalization input",
) -> NormalizationResult:
    """Normalize a benchmark/annual merge, citing each record's own listing.

    A government in the annual listing takes its values, population included,
    from that listing, so it cites the annual snapshot. A government only in
    the benchmark cites the benchmark snapshot.
    """

    annual = source_from_snapshot(
        result.annual,
        slug=listing_slug(result.annual),
        source_description=source_description,
    )
    benchmark = source_from_snapshot(
        result.benchmark,
        slug=listing_slug(result.benchmark),
        source_description=source_description,
    )
    return NormalizationResult(
        records=[
            normalize_record(
                merged.record,
                source=benchmark if merged.status is MergeStatus.REMOVED else annual,
            )
            for merged in result.records
        ],
        source_errors=[],
    )
