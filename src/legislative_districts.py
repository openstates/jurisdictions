"""Pair each Open States legislative district with its Census district.

Open States lists every chamber's districts with their OCD division IDs and
seat counts; Census publishes each district's boundary and GEOID. A district
is paired with the Census district of the same chamber whose name matches
exactly, or failing that, whose name key matches (``district_name_key``). The
key is used only to compare: both names are kept as published. Each paired
district's OCD ID is then validated against the Open Civic Data roster.

A Senate district is in the upper layer and a House district in the lower
one; a unicameral legislature's districts are in the upper layer, as
Nebraska's are. In a chamber listed in ``config/legislative_seats.yaml``,
Open States lists each seat as its own district (Idaho's ``1A`` and ``1B``);
the seats of one district are paired together with its Census district, and
its OCD ID is generated from the Census district's name, because Open Civic
Data lists the district, not its seats.

What cannot be paired is reported, never guessed: a district
Census does not publish (New Hampshire's floterial districts, Maine's tribal
seats), a Census district Open States does not list, and a paired district
whose OCD ID the roster does not verify.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from enum import Enum
from logging import getLogger

from pydantic import BaseModel, ConfigDict

from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.relationship import RelationshipType
from src.build_canonical_models import build_division, governed_by, related
from src.errors import OCDIdParsingError
from src.models.division import Division
from src.models.shared.identifiers import Identifier
from src.models.shared.source import Source
from src.ocdid_rule_engine import RULE_VERSION, OCDIDCandidate, slug_segment
from src.ocdid_validation import (
    OCDIDValidationResult,
    OCDIDValidationStatus,
    validate_candidate,
)
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import TigerConfig, TigerRecord, geometry_url
from src.sources.division_names import DivisionNames, load_division_names
from src.sources.legislative_seats import LegislativeSeats, SeatedDistricts
from src.sources.ocd_master import OCDMasterIndex
from src.sources.openstates_metadata import (
    OpenStatesChamber,
    OpenStatesDistrict,
    OpenStatesLegislature,
)
from src.utils.record_timestamps import carry_timestamps

logger = getLogger(__name__)

UPPER_LAYER = "state_legislative_district_upper"
LOWER_LAYER = "state_legislative_district_lower"
CHAMBER_LAYERS = {
    "upper": UPPER_LAYER,
    "lower": LOWER_LAYER,
    "unicameral": UPPER_LAYER,
}
DISTRICT_SEGMENTS = {
    "upper": "sldu",
    "lower": "sldl",
    "unicameral": "sldu",
}
CANDIDATE_RULE = "openstates_metadata.division_id"
SEATED_CANDIDATE_RULE = "legislative_seats.district"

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
    """A district's Open States entries, its Census district, and its OCD ID.

    ``districts`` holds the one Open States district, or in a seated chamber
    one entry per seat, in the order the seats are listed in
    ``config/legislative_seats.yaml``.
    """

    model_config = ConfigDict(frozen=True)

    chamber_type: str
    districts: tuple[OpenStatesDistrict, ...]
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


def _seated_candidate(state: str, chamber_type: str, census_name: str) -> OCDIDCandidate:
    hierarchy = (
        "country:us",
        f"state:{state}",
        f"{DISTRICT_SEGMENTS[chamber_type]}:{slug_segment(census_name)}",
    )
    value = "ocd-division/" + "/".join(hierarchy)
    OCDIdParsed.parse_ocdid(value)
    return OCDIDCandidate(
        value=value,
        rule=SEATED_CANDIDATE_RULE,
        rule_version=RULE_VERSION,
        transformations=("state_code.lower", "census_name.slug"),
        hierarchy=hierarchy,
    )


class _District(BaseModel):
    """The Open States entries of one district: one, or one per seat."""

    model_config = ConfigDict(frozen=True)

    name: str
    districts: tuple[OpenStatesDistrict, ...]
    seated: bool


def _districts(
    chamber: OpenStatesChamber, seated: SeatedDistricts | None
) -> list[_District]:
    if seated is None:
        return [
            _District(name=district.name, districts=(district,), seated=False)
            for district in chamber.districts
        ]
    by_name: dict[str, dict[str, OpenStatesDistrict]] = {}
    for district in chamber.districts:
        seat = next(
            (
                seat
                for seat in seated.seats
                if district.name.endswith(seat) and district.name != seat
            ),
            None,
        )
        if seat is None:
            raise ValueError(
                f"district {district.name!r} of a seated chamber ends in none of "
                f"the seats {list(seated.seats)}"
            )
        by_name.setdefault(district.name.removesuffix(seat), {})[seat] = district
    return [
        _District(
            name=name,
            districts=tuple(seats[seat] for seat in seated.seats if seat in seats),
            seated=True,
        )
        for name, seats in by_name.items()
    ]


def _unmatched(
    chamber_type: str,
    district: _District,
    reason: UnmatchedReason,
    census: TigerRecord | None = None,
) -> list[UnmatchedOpenStatesDistrict]:
    return [
        UnmatchedOpenStatesDistrict(
            chamber_type=chamber_type, district=entry, reason=reason, census=census
        )
        for entry in district.districts
    ]


def _match_chamber(
    state: str,
    chamber: OpenStatesChamber,
    seated: SeatedDistricts | None,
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
    for district in _districts(chamber, seated):
        method = MatchMethod.EXACT
        record = exact.get(district.name)
        if record is None:
            method = MatchMethod.NORMALIZED
            record = keyed.get(district_name_key(district.name))
        if record is None:
            unmatched.extend(
                _unmatched(
                    chamber.chamber_type, district, UnmatchedReason.NO_CENSUS_DISTRICT
                )
            )
            continue
        used.add(record.geoid)
        (entry, *_) = district.districts
        if district.seated:
            candidate = _seated_candidate(state, chamber.chamber_type, record.name)
        else:
            candidate = _candidate(entry.division_id) if entry.division_id else None
        validation = validate_candidate(candidate, index) if candidate else None
        if validation is None or validation.status is not OCDIDValidationStatus.VERIFIED:
            reason = (
                UnmatchedReason.NO_OCD_ID
                if candidate is None and entry.division_id is None
                else UnmatchedReason.OCD_ID_NOT_VERIFIED
            )
            unmatched.extend(_unmatched(chamber.chamber_type, district, reason, record))
            continue
        matched.append(
            LegislativeDistrictMatch(
                chamber_type=chamber.chamber_type,
                districts=district.districts,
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
    seated: LegislativeSeats | None = None,
) -> LegislativeDistrictMatches:
    """Pair the districts of ``legislature`` with one state's Census districts.

    ``census`` holds the state's upper and lower legislative district records.
    ``seated`` lists the chambers whose districts Open States lists by seat.
    """
    seated = seated or LegislativeSeats()
    by_layer: dict[str, list[TigerRecord]] = {UPPER_LAYER: [], LOWER_LAYER: []}
    for record in census:
        by_layer.setdefault(record.layer, []).append(record)
    matched: list[LegislativeDistrictMatch] = []
    unmatched: list[UnmatchedOpenStatesDistrict] = []
    used: set[tuple[str, str]] = set()
    for chamber in legislature.chambers:
        layer = CHAMBER_LAYERS[chamber.chamber_type]
        chamber_matched, chamber_unmatched, chamber_used = _match_chamber(
            legislature.state,
            chamber,
            seated.for_chamber(legislature.state, chamber.chamber_type),
            by_layer[layer],
            index,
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


def _census_division(
    record: TigerRecord, *, tiger_config: TigerConfig, geometry_source: Source
) -> CensusDivisionRecord:
    return CensusDivisionRecord(
        layer=record.layer,
        geography_type=record.geography,
        geoid=record.geoid,
        geoidfq=record.geoidfq,
        name=record.name,
        namelsad=record.namelsad,
        state_fips=record.statefp,
        lsad=record.lsad,
        mtfcc=record.mtfcc,
        funcstat=record.funcstat,
        geometry_source=geometry_source,
        geometry_url=geometry_url(tiger_config, record),
        land_area_m2=record.aland,
        water_area_m2=record.awater,
        gnis=record.gnis,
    )


def _with_aliases(
    division: Division, aliases: Sequence[str], sources: Sequence[Source]
) -> Division:
    listed = {
        identifier.value
        for identifier in division.identifiers
        if (identifier.authority, identifier.id_type) == ("ocd", "alias")
    }
    added = [
        Identifier(authority="ocd", id_type="alias", value=alias)
        for alias in aliases
        if alias not in listed
    ]
    if not added or not sources:
        return division
    sourcing = division.sourcing.model_copy(deep=True)
    for source in sources:
        sourcing.add("identifiers.ocd.alias", source)
    identifiers = type(division.identifiers).model_validate([*division.identifiers, *added])
    return division.model_copy(update={"identifiers": identifiers, "sourcing": sourcing})


def build_legislative_district_divisions(
    legislature: OpenStatesLegislature,
    matches: LegislativeDistrictMatches,
    *,
    tiger_config: TigerConfig,
    geometry_sources: Mapping[str, Source],
    openstates_source: Source,
    prior_divisions: Sequence[Division] = (),
    division_names: DivisionNames | None = None,
) -> list[Division]:
    """One Division for each paired district of ``legislature``.

    Each Division's boundary is its Census district's, cited to
    ``geometry_sources`` for its layer. The state governs the district, so
    its ``jurisdiction_id`` is the legislature's Jurisdiction, cited to
    ``openstates_source``. Districts of the two chambers that Open Civic Data
    lists as coterminous each ``equal`` the other when both are written,
    cited to the roster. A unicameral legislature has no lower chamber, so
    the lower-chamber id Open Civic Data lists for one of its districts is
    an alias of that district.

    ``prior_divisions`` are the records already on disk; each new Division
    keeps its prior's ``created_at``, and its ``updated_at`` when unchanged.
    ``division_names`` are researched other names of Divisions, defaulting to
    ``config/division_names.yaml``.
    """
    division_names = division_names if division_names is not None else load_division_names()
    divisions: list[Division] = []
    for match in matches.matched:
        division = build_division(
            division=_census_division(
                match.census,
                tiger_config=tiger_config,
                geometry_source=geometry_sources[match.census.layer],
            ),
            validation=match.validation,
            division_names=division_names,
        )
        division = governed_by(division, legislature.jurisdiction_id, [openstates_source])
        if legislature.unicameral:
            division = _with_aliases(
                division, match.validation.coterminous, match.validation.coterminous_sources
            )
        divisions.append(division)

    if not legislature.unicameral:
        written = {division.ocdid: index for index, division in enumerate(divisions)}
        for index, match in enumerate(matches.matched):
            sources = match.validation.coterminous_sources
            for partner in match.validation.coterminous:
                other = written.get(partner)
                if other is None or not sources:
                    continue
                divisions[index] = related(
                    divisions[index], RelationshipType.EQUALS, divisions[other], *sources
                )

    priors = {prior.ocdid: prior for prior in prior_divisions}
    return [
        carry_timestamps(
            Division.model_validate(division.model_dump()), priors.get(division.ocdid)
        )
        for division in divisions
    ]
