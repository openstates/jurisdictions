"""Resolve normalized Census governments to TIGER geography.

Resolution is deterministic and identifier-first. This stage does not
generate OCDIDs or canonical Division/Jurisdiction models.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import Enum

from pydantic import BaseModel, ConfigDict

from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.sources.census_tiger import (
    CITY_GOVERNED_COUNTY_CLASS_CODES,
    CONSOLIDATED_CITY_BALANCE_CLASS_CODE,
    TigerConfig,
    TigerRecord,
    place_layer_key,
)
from src.sources.census_tiger import (
    geometry_url as tiger_geometry_url,
)
from src.sources.consolidated_governments import Consolidation, Consolidations
from src.sources.county_links import CountyLookup
from src.sources.government_units import CONSOLIDATED_POLITICAL_CODES


class ResolutionStatus(str, Enum):
    RESOLVED = "resolved"
    NO_GEOGRAPHY = "no_geography"
    DIVISION_NOT_FOUND = "division_not_found"
    AMBIGUOUS = "ambiguous"


class DivisionCounties(BaseModel):
    """The counties a geography lies in, sorted by county FIPS code.

    A county lists itself. ``names`` holds the names found for those codes,
    in the same order; a county lists no name for itself.
    """

    model_config = ConfigDict(frozen=True)

    countyfp: list[str]
    names: list[str] = []
    countyfp_source: Source
    names_source: Source | None = None


class CensusDivisionRecord(BaseModel):
    """A TIGER geography selected for a normalized government."""

    model_config = ConfigDict(frozen=True)

    layer: str
    geography_type: str

    geoid: str
    geoidfq: str | None = None

    name: str
    namelsad: str | None = None

    state_fips: str
    counties: DivisionCounties | None = None
    place_fips: str | None = None
    cousub_fips: str | None = None
    concity_fips: str | None = None
    lea: str | None = None

    lsad: str | None = None
    classfp: str | None = None
    mtfcc: str | None = None
    funcstat: str | None = None

    geometry_source: Source
    geometry_url: str
    land_area_m2: int | None = None
    water_area_m2: int | None = None
    gnis: str | None = None


class ResolutionResult(BaseModel):
    """Terminal result of one government-to-geography resolution attempt."""

    model_config = ConfigDict(frozen=True)

    status: ResolutionStatus
    division: CensusDivisionRecord | None = None
    candidates: list[CensusDivisionRecord] = []


def _matches_state(
    government: GovernmentRecord,
    record: TigerRecord,
) -> bool:
    return (
        record.geography == "state"
        and record.statefp == government.state_fips
        and record.geoid == government.state_fips
    )


def _matches_county(
    government: GovernmentRecord,
    record: TigerRecord,
) -> bool:
    if government.county_fips is None:
        return False

    return (
        record.geography == "county"
        and record.statefp == government.state_fips
        and record.countyfp == government.county_fips
    )


_ACTIVE_GOVERNMENT_FUNCSTATS = frozenset({"A", "B", "C", "G"})


def _matches_mcd(
    government: GovernmentRecord,
    record: TigerRecord,
) -> bool:
    if government.county_fips is None or government.place_fips is None:
        return False

    return (
        record.geography == "county_subdivision"
        and record.statefp == government.state_fips
        and record.countyfp == government.county_fips
        and record.cousubfp == government.place_fips
        and (record.funcstat or "").upper() in _ACTIVE_GOVERNMENT_FUNCSTATS
    )


def _matches_school(
    government: GovernmentRecord,
    record: TigerRecord,
    school_nces_ids: Mapping[str, str],
) -> bool:
    nces_id = school_nces_ids.get(government.census_government_id)
    if nces_id is None:
        return False

    return (
        record.geography == "school_district"
        and record.statefp == government.state_fips
        and record.geoid == nces_id
    )


def _matches_municipality(
    government: GovernmentRecord,
    record: TigerRecord,
) -> bool:
    if government.place_fips is None:
        return False

    return (
        record.geography == "place"
        and record.statefp == government.state_fips
        and record.placefp == government.place_fips
        and place_layer_key(record) == "place"
        and (record.funcstat or "").upper() in _ACTIVE_GOVERNMENT_FUNCSTATS
    )


def _candidate_records(
    government: GovernmentRecord,
    records: Iterable[TigerRecord],
    *,
    school_nces_ids: Mapping[str, str],
) -> list[TigerRecord]:
    if government.government_type is GovernmentType.STATE:
        return [
            record
            for record in records
            if _matches_state(government, record)
        ]

    if government.government_type is GovernmentType.COUNTY:
        return [
            record
            for record in records
            if _matches_county(government, record)
        ]

    if government.government_type is GovernmentType.MUNICIPAL:
        return [
            record
            for record in records
            if _matches_municipality(government, record)
        ]

    if government.government_type is GovernmentType.TOWNSHIP_MCD:
        return [
            record
            for record in records
            if _matches_mcd(government, record)
        ]

    if government.government_type is GovernmentType.SCHOOL_DISTRICT:
        return [
            record
            for record in records
            if _matches_school(government, record, school_nces_ids)
        ]

    return []


def _counties(
    record: TigerRecord,
    *,
    tiger_source: Source,
    county_lookup: CountyLookup,
) -> DivisionCounties | None:
    if record.geography == "county" and record.countyfp:
        return DivisionCounties(countyfp=[record.countyfp], countyfp_source=tiger_source)

    if record.geography == "county_subdivision" and record.countyfp:
        codes, source = [record.countyfp], tiger_source
    elif record.geography == "place" and county_lookup.places is not None:
        codes = county_lookup.places.counties_for(record.geoid)
        source = county_lookup.places.source
    elif (
        record.geography == "school_district"
        and county_lookup.school_districts is not None
    ):
        codes = county_lookup.school_districts.counties_for(record.geoid)
        source = county_lookup.school_districts.source
    else:
        return None

    if not codes or source is None:
        return None
    return _named_counties(record.statefp, codes, source, county_lookup)


def _named_counties(
    state_fips: str, codes: list[str], source: Source, county_lookup: CountyLookup
) -> DivisionCounties:
    names: list[str] = []
    if county_lookup.names is not None:
        names = [
            name
            for code in codes
            if (name := county_lookup.names.name_for(state_fips, code))
        ]
    return DivisionCounties(
        countyfp=codes,
        names=names,
        countyfp_source=source,
        names_source=county_lookup.names.source if names else None,
    )


def _division(
    record: TigerRecord,
    *,
    config: TigerConfig,
    tiger_source: Source,
    county_lookup: CountyLookup,
    counties: DivisionCounties | None = None,
    layer_sources: Mapping[str, Source] | None = None,
) -> CensusDivisionRecord:
    tiger_source = (layer_sources or {}).get(record.layer, tiger_source)
    return CensusDivisionRecord(
        layer=record.layer,
        geography_type=record.geography,
        geoid=record.geoid,
        geoidfq=record.geoidfq,
        name=record.name,
        namelsad=record.namelsad,
        state_fips=record.statefp,
        counties=counties
        or _counties(record, tiger_source=tiger_source, county_lookup=county_lookup),
        place_fips=record.placefp,
        cousub_fips=record.cousubfp,
        concity_fips=record.concityfp,
        lea=record.lea,
        lsad=record.lsad,
        classfp=record.classfp,
        mtfcc=record.mtfcc,
        funcstat=record.funcstat,
        geometry_source=tiger_source,
        geometry_url=tiger_geometry_url(config, record),
        land_area_m2=record.aland,
        water_area_m2=record.awater,
        gnis=record.gnis,
    )


class _ConsolidationSignals(BaseModel):
    """What marks one of several cities as the government of its county."""

    model_config = ConfigDict(frozen=True)

    balance_places: frozenset[tuple[str, str]] = frozenset()
    consolidations: Consolidations = Consolidations()

    @classmethod
    def from_records(
        cls, records: list[TigerRecord], consolidations: Consolidations | None
    ) -> _ConsolidationSignals:
        return cls(
            balance_places=frozenset(
                (record.statefp, record.placefp)
                for record in records
                if record.geography == "place"
                and record.placefp
                and record.classfp == CONSOLIDATED_CITY_BALANCE_CLASS_CODE
            ),
            consolidations=consolidations or Consolidations(),
        )

    def is_consolidated(self, government: GovernmentRecord) -> bool:
        return (
            (government.political_code or "").strip().upper()
            in CONSOLIDATED_POLITICAL_CODES
            or (government.state_fips, government.place_fips) in self.balance_places
        )


def _governs_city_governed_county(
    government: GovernmentRecord,
    county: TigerRecord,
    governments: list[GovernmentRecord],
    signals: _ConsolidationSignals,
) -> bool:
    """Whether ``government`` is the one government of the city-governed ``county``.

    A Census ``H6`` county's government functions are part of a municipal
    government, and a ``C7`` county equivalent is an independent city. The
    Government Units listing names each government's county by FIPS code; the
    city governs the county when the listing has no county government there
    and this city is the only municipal government naming it. When several
    municipal governments name the county, the city governs it when a listed
    consolidation names it, or else when it is the only one marked as
    consolidated: by its political code, or by a place that is a consolidated
    city's balance.
    """
    if (
        county.geography != "county"
        or county.classfp not in CITY_GOVERNED_COUNTY_CLASS_CODES
        or county.statefp != government.state_fips
        or county.countyfp != government.county_fips
    ):
        return False

    in_county = [
        other
        for other in governments
        if other.state_fips == county.statefp and other.county_fips == county.countyfp
    ]
    if any(other.government_type is GovernmentType.COUNTY for other in in_county):
        return False
    municipal = [
        other
        for other in in_county
        if other.government_type is GovernmentType.MUNICIPAL
    ]
    listed = signals.consolidations.government_for(county.geoid)
    if listed is not None:
        return government.census_government_id == listed.census_government_id
    if len(municipal) > 1:
        municipal = [other for other in municipal if signals.is_consolidated(other)]
    return [other.census_government_id for other in municipal] == [
        government.census_government_id
    ]


def _governs_unlisted_county(
    government: GovernmentRecord,
    county: TigerRecord,
    governments: list[GovernmentRecord],
    records: list[TigerRecord],
    county_lookup: CountyLookup,
) -> bool:
    """Whether ``government`` governs a city-governed county no government names.

    The Government Units listing names one county for each government, so a
    city that spans several counties, such as New York City, names only one.
    A city-governed county that no government names is governed by the city
    whose place the Census place-by-county links put in it, when that is the
    only active incorporated place there.
    """
    links = county_lookup.places
    if (
        links is None
        or government.place_fips is None
        or county.geography != "county"
        or county.classfp not in CITY_GOVERNED_COUNTY_CLASS_CODES
        or county.statefp != government.state_fips
        or county.countyfp == government.county_fips
    ):
        return False
    if any(
        other.state_fips == county.statefp and other.county_fips == county.countyfp
        for other in governments
    ):
        return False
    places = [
        record.placefp
        for record in records
        if record.geography == "place"
        and record.statefp == county.statefp
        and place_layer_key(record) == "place"
        and (record.funcstat or "").upper() in _ACTIVE_GOVERNMENT_FUNCSTATS
        and county.countyfp in links.counties_for(record.geoid)
    ]
    return places == [government.place_fips]


def resolve_governed_counties(
    government: GovernmentRecord,
    records: Iterable[TigerRecord],
    *,
    governments: Iterable[GovernmentRecord],
    config: TigerConfig,
    tiger_source: Source,
    county_lookup: CountyLookup | None = None,
    consolidations: Consolidations | None = None,
    layer_sources: Mapping[str, Source] | None = None,
) -> list[CensusDivisionRecord]:
    """The counties a municipal government governs, sorted by GEOID.

    Each is a consolidated city-county or an independent city. Each county's
    TIGER record is cited to ``layer_sources`` for its layer, when given, and
    otherwise to ``tiger_source``.
    ``governments`` is the full Government Units listing for the state or
    nation, used to confirm that a county has no government of its own and
    that no other city governs it. ``county_lookup`` links places to the
    counties they lie in; with it, a city also governs the city-governed
    counties its place alone lies in that no government names.
    ``consolidations`` names the government of a county that several cities
    name when no Census code marks one of them.
    """
    if government.government_type is not GovernmentType.MUNICIPAL:
        return []

    lookup = county_lookup or CountyLookup()
    records = list(records)
    listing = list(governments)
    signals = _ConsolidationSignals.from_records(records, consolidations)
    matches = [
        record
        for record in records
        if _governs_city_governed_county(government, record, listing, signals)
        or _governs_unlisted_county(government, record, listing, records, lookup)
    ]
    return [
        _division(
            record,
            config=config,
            tiger_source=tiger_source,
            county_lookup=lookup,
            layer_sources=layer_sources,
        )
        for record in sorted(matches, key=lambda record: record.geoid)
    ]


def resolve_government(
    government: GovernmentRecord,
    records: Iterable[TigerRecord],
    *,
    config: TigerConfig,
    tiger_source: Source,
    school_nces_ids: Mapping[str, str] | None = None,
    county_lookup: CountyLookup | None = None,
    governments: Iterable[GovernmentRecord] | None = None,
    consolidations: Consolidations | None = None,
    layer_sources: Mapping[str, Source] | None = None,
) -> ResolutionResult:
    """Resolve one government to TIGER geography without fuzzy matching.

    The resolved TIGER record is cited to ``layer_sources`` for its layer,
    when given, and otherwise to ``tiger_source``.

    ``county_lookup`` lists the counties a place or school district lies in;
    without it, only counties and county subdivisions list a county.

    ``governments`` is the full Government Units listing. With it, a municipal
    government whose own place does not resolve, such as a consolidated city
    whose place code has no active TIGER place, resolves to the county it
    governs (see ``resolve_governed_counties``, which also describes
    ``consolidations``).

    A municipal government that ``consolidations`` holds on a TIGER
    consolidated city resolves to that consolidated city, which lies in the
    county the consolidation names, and to nothing else.
    """

    if government.government_type is GovernmentType.SPECIAL_DISTRICT:
        return ResolutionResult(status=ResolutionStatus.NO_GEOGRAPHY)

    records = list(records)
    lookup = county_lookup or CountyLookup()
    listed_city = (
        (consolidations or Consolidations()).consolidated_city_of(
            government.census_government_id
        )
        if government.government_type is GovernmentType.MUNICIPAL
        else None
    )
    if listed_city is not None:
        return _resolve_consolidated_city(
            government,
            records,
            listed_city,
            config=config,
            tiger_source=tiger_source,
            county_lookup=lookup,
            layer_sources=layer_sources,
        )

    matches = _candidate_records(
        government,
        records,
        school_nces_ids=school_nces_ids or {},
    )
    if (
        not matches
        and government.government_type is GovernmentType.MUNICIPAL
        and governments is not None
    ):
        listing = list(governments)
        signals = _ConsolidationSignals.from_records(records, consolidations)
        matches = [
            record
            for record in records
            if _governs_city_governed_county(government, record, listing, signals)
        ]

    return _result(
        [
            _division(
                record,
                config=config,
                tiger_source=tiger_source,
                county_lookup=lookup,
                layer_sources=layer_sources,
            )
            for record in matches
        ]
    )


def _resolve_consolidated_city(
    government: GovernmentRecord,
    records: list[TigerRecord],
    consolidation: Consolidation,
    *,
    config: TigerConfig,
    tiger_source: Source,
    county_lookup: CountyLookup,
    layer_sources: Mapping[str, Source] | None,
) -> ResolutionResult:
    county_geoid = consolidation.county_geoid
    counties = _named_counties(
        county_geoid[:2], [county_geoid[2:]], consolidation.source, county_lookup
    )
    return _result(
        [
            _division(
                record,
                config=config,
                tiger_source=tiger_source,
                county_lookup=county_lookup,
                counties=counties,
                layer_sources=layer_sources,
            )
            for record in records
            if record.geography == "consolidated_city"
            and record.statefp == government.state_fips
            and record.geoid == consolidation.consolidated_city_geoid
        ]
    )


def _result(candidates: list[CensusDivisionRecord]) -> ResolutionResult:
    if not candidates:
        return ResolutionResult(status=ResolutionStatus.DIVISION_NOT_FOUND)

    if len(candidates) > 1:
        return ResolutionResult(
            status=ResolutionStatus.AMBIGUOUS,
            candidates=candidates,
        )

    return ResolutionResult(
        status=ResolutionStatus.RESOLVED,
        division=candidates[0],
        candidates=candidates,
    )
