"""Pair each Open States legislative district with its Census district.

Open States lists every chamber's districts with their OCD division IDs and
seat counts; Census publishes each district's boundary and GEOID. A district
is paired with the Census district of the same chamber whose name matches
exactly, or failing that, whose name key matches (``district_name_key``). The
key is used only to compare: both names are kept as published. Each paired
district's OCD ID is then validated against the Open Civic Data roster.

A Senate district is in the upper layer and a House district in the lower
one; a unicameral legislature's districts are in the upper layer, as
Nebraska's are. What cannot be paired is reported, never guessed: a district
Census does not publish (New Hampshire's floterial districts, Maine's tribal
seats), a Census district Open States does not list, and a paired district
whose OCD ID the roster does not verify.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from enum import Enum
from logging import getLogger

from pydantic import BaseModel, ConfigDict

from civic_schemas.shared.ocdid import OCDIdParsed
from src.errors import OCDIdParsingError
from src.ocdid_rule_engine import RULE_VERSION, OCDIDCandidate
from src.ocdid_validation import (
    OCDIDValidationResult,
    OCDIDValidationStatus,
    validate_candidate,
)
from src.sources.census_tiger import TigerRecord
from src.sources.ocd_master import OCDMasterIndex
from src.sources.openstates_metadata import (
    OpenStatesChamber,
    OpenStatesDistrict,
    OpenStatesLegislature,
)

logger = getLogger(__name__)

UPPER_LAYER = "state_legislative_district_upper"
LOWER_LAYER = "state_legislative_district_lower"
CHAMBER_LAYERS = {
    "upper": UPPER_LAYER,
    "lower": LOWER_LAYER,
    "unicameral": UPPER_LAYER,
}
CANDIDATE_RULE = "openstates_metadata.division_id"

_SEPARATORS = re.compile(r",\s*and\s+|,\s*|\s+and\s+")
_DIGIT_RUN = re.compile(r"\d+")
_SPACE = re.compile(r"\s+")


class MatchMethod(str, Enum):
    EXACT = "exact"
    NORMALIZED = "normalized"


class UnmatchedReason(str, Enum):
    NO_CENSUS_DISTRICT = "no_census_district"
    NO_OPEN_STATES_DISTRICT = "no_open_states_district"
    NO_OCD_ID = "no_ocd_id"
    OCD_ID_NOT_VERIFIED = "ocd_id_not_verified"


class LegislativeDistrictMatch(BaseModel):
    """An Open States district, its Census district, and its validated OCD ID."""

    model_config = ConfigDict(frozen=True)

    chamber_type: str
    district: OpenStatesDistrict
    census: TigerRecord
    method: MatchMethod
    validation: OCDIDValidationResult


class UnmatchedOpenStatesDistrict(BaseModel):
    """An Open States district that was not paired, and why.

    ``census`` is the Census district it was paired with when only its OCD
    ID failed.
    """

    model_config = ConfigDict(frozen=True)

    chamber_type: str
    district: OpenStatesDistrict
    reason: UnmatchedReason
    census: TigerRecord | None = None


class UnmatchedCensusDistrict(BaseModel):
    """A Census district no Open States district was paired with."""

    model_config = ConfigDict(frozen=True)

    census: TigerRecord
    reason: UnmatchedReason = UnmatchedReason.NO_OPEN_STATES_DISTRICT


class LegislativeDistrictMatches(BaseModel):
    """Every district of one state's legislature, paired or reported."""

    model_config = ConfigDict(frozen=True)

    state: str
    matched: tuple[LegislativeDistrictMatch, ...]
    unmatched_openstates: tuple[UnmatchedOpenStatesDistrict, ...]
    unmatched_census: tuple[UnmatchedCensusDistrict, ...]


def district_name_key(name: str) -> str:
    """The key two spellings of one district name share.

    Commas and ``and`` between place names become hyphens, leading zeros are
    dropped from each run of digits, and spaces and case are ignored:
    ``Barnstable, Dukes and Nantucket`` and ``Barnstable-Dukes-Nantucket``
    share a key, as do ``Belknap 1`` and ``Belknap 01``. The key is only for
    comparing names; it is never stored.
    """
    key = _SEPARATORS.sub("-", name)
    key = _DIGIT_RUN.sub(lambda digits: digits.group(0).lstrip("0") or "0", key)
    return _SPACE.sub("", key).lower()


def _unique[T](items: Iterable[T], key: Callable[[T], str], what: str) -> dict[str, T]:
    by_key: dict[str, T] = {}
    for item in items:
        value = key(item)
        if value in by_key:
            raise ValueError(f"two {what} have the same name key {value!r}")
        by_key[value] = item
    return by_key


def _candidate(division_id: str) -> OCDIDCandidate | None:
    try:
        parsed = OCDIdParsed.parse_ocdid(division_id)
    except OCDIdParsingError:
        return None
    hierarchy = tuple(
        f"{segment}:{value}"
        for segment, value in (("country", parsed.country), ("state", parsed.state))
        if value
    ) + tuple(f"{segment}:{value}" for segment, value in (parsed.model_extra or {}).items())
    return OCDIDCandidate(
        value=division_id,
        rule=CANDIDATE_RULE,
        rule_version=RULE_VERSION,
        transformations=(),
        hierarchy=hierarchy,
    )


def _match_chamber(
    chamber: OpenStatesChamber,
    census: list[TigerRecord],
    index: OCDMasterIndex,
) -> tuple[
    list[LegislativeDistrictMatch], list[UnmatchedOpenStatesDistrict], set[str]
]:
    exact = _unique(census, lambda record: record.name, "Census districts")
    keyed = _unique(census, lambda record: district_name_key(record.name), "Census districts")
    _unique(chamber.districts, lambda district: district_name_key(district.name), "districts")
    matched: list[LegislativeDistrictMatch] = []
    unmatched: list[UnmatchedOpenStatesDistrict] = []
    used: set[str] = set()
    for district in chamber.districts:
        method = MatchMethod.EXACT
        record = exact.get(district.name)
        if record is None:
            method = MatchMethod.NORMALIZED
            record = keyed.get(district_name_key(district.name))
        if record is None:
            unmatched.append(
                UnmatchedOpenStatesDistrict(
                    chamber_type=chamber.chamber_type,
                    district=district,
                    reason=UnmatchedReason.NO_CENSUS_DISTRICT,
                )
            )
            continue
        used.add(record.geoid)
        candidate = _candidate(district.division_id) if district.division_id else None
        validation = validate_candidate(candidate, index) if candidate else None
        if validation is None or validation.status is not OCDIDValidationStatus.VERIFIED:
            unmatched.append(
                UnmatchedOpenStatesDistrict(
                    chamber_type=chamber.chamber_type,
                    district=district,
                    reason=(
                        UnmatchedReason.NO_OCD_ID
                        if district.division_id is None
                        else UnmatchedReason.OCD_ID_NOT_VERIFIED
                    ),
                    census=record,
                )
            )
            continue
        matched.append(
            LegislativeDistrictMatch(
                chamber_type=chamber.chamber_type,
                district=district,
                census=record,
                method=method,
                validation=validation,
            )
        )
    return matched, unmatched, used


def match_legislative_districts(
    legislature: OpenStatesLegislature,
    census: Iterable[TigerRecord],
    index: OCDMasterIndex,
) -> LegislativeDistrictMatches:
    """Pair the districts of ``legislature`` with one state's Census districts.

    ``census`` holds the state's upper and lower legislative district records.
    """
    by_layer: dict[str, list[TigerRecord]] = {UPPER_LAYER: [], LOWER_LAYER: []}
    for record in census:
        by_layer.setdefault(record.layer, []).append(record)
    matched: list[LegislativeDistrictMatch] = []
    unmatched: list[UnmatchedOpenStatesDistrict] = []
    used: set[tuple[str, str]] = set()
    for chamber in legislature.chambers:
        layer = CHAMBER_LAYERS[chamber.chamber_type]
        chamber_matched, chamber_unmatched, chamber_used = _match_chamber(
            chamber, by_layer[layer], index
        )
        matched.extend(chamber_matched)
        unmatched.extend(chamber_unmatched)
        used.update((layer, geoid) for geoid in chamber_used)
    unmatched_census = [
        UnmatchedCensusDistrict(census=record)
        for layer, records in by_layer.items()
        for record in records
        if (layer, record.geoid) not in used
    ]
    logger.info(
        "legislative districts matched",
        extra={
            "state": legislature.state,
            "matched": len(matched),
            "normalized": sum(m.method is MatchMethod.NORMALIZED for m in matched),
            "unmatched_openstates": len(unmatched),
            "unmatched_census": len(unmatched_census),
        },
    )
    return LegislativeDistrictMatches(
        state=legislature.state,
        matched=tuple(matched),
        unmatched_openstates=tuple(unmatched),
        unmatched_census=tuple(unmatched_census),
    )
