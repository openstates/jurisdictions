"""The snapshot inputs of a Government Units Survey run.

A run reads every input from a snapshot already on disk (see
``src/sources/snapshot.py``); nothing here makes a request. ``snapshot_paths``
names the files in the snapshot store layout,
``<root>/<source>/<release>/<filename>``, from each source's snapshot spec,
and ``load_survey_inputs`` reads them into ``SurveyInputs``.

The Government Units Survey is read either as the whole annual workbook
(``gov_units_<year>.zip``) or as CSV excerpts of single sheets, each with its
own sheet kind. TIGER layers are read from TIGER/Line zips or from CSV
exports of their attribute tables. The Census state legislative district to
place relationship files are read one per state and chamber.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from datetime import datetime
from logging import getLogger
from pathlib import Path

from pydantic import BaseModel, ConfigDict, InstanceOf

from src.models.shared.source import Source
from src.sources import (
    census_gus,
    census_tiger,
    dotgov_registry,
    nces_lea_directory,
    usagov_state_governments,
)
from src.sources.census_tiger import TigerConfig, TigerRecord, load_tiger_config
from src.sources.consolidated_governments import (
    CONSOLIDATIONS_PATH,
    Consolidations,
    load_consolidations,
)
from src.sources.county_links import (
    CountyLookup,
    county_names_from_tiger,
    lea_county_spec,
    parse_lea_county_snapshot,
    parse_place_by_county_snapshot,
    place_by_county_spec,
)
from src.sources.division_names import (
    DIVISION_NAMES_PATH,
    DivisionNames,
    load_division_names,
)
from src.sources.division_relationships import (
    DIVISION_RELATIONSHIPS_PATH,
    DivisionRelationships,
    load_division_relationships,
)
from src.sources.dotgov_registry import DotgovRegistry, dotgov_spec
from src.sources.government_units import (
    CensusGovernmentRecord,
    CensusRowError,
    GovernmentKind,
    listing_slug,
)
from src.sources.jurisdiction_websites import (
    JURISDICTION_WEBSITES_PATH,
    JurisdictionWebsites,
    load_jurisdiction_websites,
)
from src.sources.nces_lea_directory import LeaDirectory, lea_directory_spec
from src.sources.ocd_aliases import OCD_ALIASES_PATH, load_ocd_aliases
from src.sources.ocd_master import OCDMasterIndex, corrections_spec, master_spec
from src.sources.ocd_master_overrides import OVERRIDES_PATH, load_overrides
from src.sources.place_legislative_districts import (
    Chamber,
    PlaceLegislativeDistricts,
    parse_place_districts_snapshot,
    place_districts_spec,
)
from src.sources.snapshot import (
    DEFAULT_ROOT,
    SnapshotMetadata,
    SnapshotSpec,
    load_snapshot,
    source_from_snapshot,
)
from src.sources.usagov_state_governments import StateWebsites, state_websites_spec
from src.sources.website_checks import WebsiteChecks, load_website_checks
from src.utils.state_lookup import load_state_code_lookup

logger = getLogger(__name__)

SURVEY_SOURCE_DESCRIPTION = "Census government normalization input"
TIGER_SOURCE_DESCRIPTION = "TIGER geography resolver input"
COUNTY_NAMES_SOURCE_DESCRIPTION = "TIGER county names"

LEGISLATIVE_DISTRICT_LAYERS = frozenset(
    {"state_legislative_district_upper", "state_legislative_district_lower"}
)
NATIONAL_TIGER_LAYERS = ("state", "county")
# Per-state TIGER layers, in load order. The PLACE file also holds census
# designated places, so the ``census_designated_place`` layer is not read
# separately.
STATE_TIGER_LAYERS = (
    "place",
    "consolidated_city",
    "county_subdivision",
    "school_district_unified",
    "school_district_secondary",
    "school_district_elementary",
    "state_legislative_district_upper",
    "state_legislative_district_lower",
)
# Layers the Census Bureau publishes only for the states that have them.
OPTIONAL_TIGER_LAYERS = frozenset(
    {
        "consolidated_city",
        "school_district_secondary",
        "school_district_elementary",
        "state_legislative_district_upper",
        "state_legislative_district_lower",
    }
)
DEFAULT_GUS_YEAR = 2026
DEFAULT_TIGER_YEAR = 2025
DEFAULT_PLACE_BY_COUNTY_RELEASE = "2020"
DEFAULT_OCD_RELEASE = "master"


class SurveySnapshot(BaseModel):
    """One Government Units Survey snapshot.

    ``kind`` is the sheet a CSV excerpt holds; it is ``None`` for the whole
    workbook (a ``.zip`` or ``.xlsx``), whose sheets name their own kinds.
    """

    model_config = ConfigDict(frozen=True)

    path: Path
    kind: GovernmentKind | None = None


class TigerSnapshot(BaseModel):
    """One TIGER layer snapshot: a TIGER/Line zip or a CSV attribute table."""

    model_config = ConfigDict(frozen=True)

    layer: str
    path: Path


class PlaceDistrictsSnapshot(BaseModel):
    """One state's Census state legislative district to place relationship file."""

    model_config = ConfigDict(frozen=True)

    chamber: Chamber
    path: Path


class SurveySnapshotPaths(BaseModel):
    """Where each input of a survey run is on disk.

    ``ocd_overrides`` and ``ocd_aliases`` are the repository's configuration
    files applied to the Open Civic Data roster; ``None`` applies none.
    ``website_checks`` is a recorded website check run (``WebsiteChecks.to_csv``);
    without it no listed address is written as a Jurisdiction ``url``.
    ``jurisdiction_websites`` is the repository's researched websites file,
    and ``division_names`` its researched Division names file.
    ``state_websites`` is the USA.gov state government directory snapshot,
    and ``dotgov`` the CISA ``.gov`` registry snapshot whose name-based
    candidates the missing-urls report lists. Without
    ``place_legislative_districts`` no place lists its state legislative
    districts.
    """

    model_config = ConfigDict(frozen=True)

    survey: list[SurveySnapshot]
    tiger: list[TigerSnapshot]
    ocd_master: Path
    ocd_corrections: Path | None = None
    ocd_overrides: Path | None = None
    ocd_aliases: Path | None = OCD_ALIASES_PATH
    place_by_county: Path | None = None
    lea_county: Path | None = None
    school_crosswalk: Path | None = None
    lea_directory: Path | None = None
    website_checks: Path | None = None
    state_websites: Path | None = None
    dotgov: Path | None = None
    jurisdiction_websites: Path = JURISDICTION_WEBSITES_PATH
    division_names: Path = DIVISION_NAMES_PATH
    consolidations: Path = CONSOLIDATIONS_PATH
    division_relationships: Path = DIVISION_RELATIONSHIPS_PATH
    place_legislative_districts: list[PlaceDistrictsSnapshot] = []

    def missing(self) -> list[Path]:
        """Every named file that is not on disk."""
        paths = [
            *(snapshot.path for snapshot in self.survey),
            *(snapshot.path for snapshot in self.tiger),
            *(snapshot.path for snapshot in self.place_legislative_districts),
            self.ocd_master,
            self.ocd_corrections,
            self.ocd_overrides,
            self.ocd_aliases,
            self.place_by_county,
            self.lea_county,
            self.school_crosswalk,
            self.lea_directory,
            self.website_checks,
            self.state_websites,
            self.dotgov,
            self.jurisdiction_websites,
            self.division_names,
            self.consolidations,
            self.division_relationships,
        ]
        return [path for path in paths if path is not None and not path.is_file()]


class SurveySheet(BaseModel):
    """Records and row errors read from one survey snapshot, with its source."""

    model_config = ConfigDict(frozen=True)

    records: list[InstanceOf[CensusGovernmentRecord]]
    errors: list[InstanceOf[CensusRowError]]
    source: Source


class TigerLayers(BaseModel):
    """TIGER records read from several layers, with each layer's snapshot and slug."""

    model_config = ConfigDict(frozen=True)

    records: list[InstanceOf[TigerRecord]] = []
    metadata: dict[str, InstanceOf[SnapshotMetadata]] = {}
    slugs: dict[str, str] = {}

    def sources(self) -> dict[str, Source]:
        """Each layer's source, cited as resolver input."""
        return {
            layer: source_from_snapshot(
                metadata,
                slug=self.slugs[layer],
                source_description=TIGER_SOURCE_DESCRIPTION,
            )
            for layer, metadata in self.metadata.items()
        }


class SurveyInputs(BaseModel):
    """Everything the canonical path reads for a survey run.

    ``geographies`` are the TIGER records governments resolve to, and
    ``legislative_districts`` the state legislative district records a state
    government's districts are built from. ``layer_sources`` cite each TIGER
    layer. ``school_nces_ids`` maps a school district's Census government id
    to its NCES id. ``openstates_retrieved_at`` is when the installed Open
    States metadata release was read. ``jurisdiction_websites`` are the
    researched websites (``None`` reads the repository file when a
    Jurisdiction is built), ``state_websites`` the USA.gov directory, and
    ``dotgov`` the ``.gov`` registry. ``place_legislative_districts`` are
    the state legislative districts each Census place lies in.
    ``division_names`` are the researched Division names (``None`` reads the
    repository file when a Division is built).
    """

    model_config = ConfigDict(frozen=True)

    survey: list[SurveySheet]
    tiger_config: InstanceOf[TigerConfig]
    geographies: list[InstanceOf[TigerRecord]]
    legislative_districts: list[InstanceOf[TigerRecord]]
    layer_sources: dict[str, Source]
    canonical: InstanceOf[OCDMasterIndex]
    openstates_retrieved_at: datetime
    county_lookup: CountyLookup = CountyLookup()
    school_nces_ids: dict[str, str] = {}
    consolidations: Consolidations = Consolidations()
    division_relationships: DivisionRelationships = DivisionRelationships()
    website_checks: WebsiteChecks | None = None
    lea_directory: LeaDirectory | None = None
    place_legislative_districts: PlaceLegislativeDistricts = PlaceLegislativeDistricts()
    jurisdiction_websites: JurisdictionWebsites | None = None
    state_websites: StateWebsites | None = None
    dotgov: DotgovRegistry | None = None
    division_names: DivisionNames | None = None


def load_survey_sheet(snapshot: SurveySnapshot) -> SurveySheet:
    """Read one survey snapshot: a sheet's CSV excerpt or the whole workbook."""
    loaded = load_snapshot(snapshot.path)
    if snapshot.path.suffix.lower() == ".csv":
        if snapshot.kind is None:
            raise ValueError(
                f"{snapshot.path.name}: a CSV excerpt holds one sheet; give its kind"
            )
        parsed = census_gus.parse_sheet_snapshot(loaded, snapshot.kind)
    else:
        parsed = census_gus.parse_snapshot(loaded)
    if parsed.metadata is None:
        raise ValueError(f"{snapshot.path.name} did not carry snapshot metadata")
    return SurveySheet(
        records=parsed.records,
        errors=parsed.errors,
        source=source_from_snapshot(
            parsed.metadata,
            slug=listing_slug(parsed.metadata, snapshot.kind),
            source_description=SURVEY_SOURCE_DESCRIPTION,
        ),
    )


def load_tiger_layers(
    snapshots: Iterable[TigerSnapshot], config: TigerConfig
) -> TigerLayers:
    """Read every TIGER snapshot. Row errors are logged and the rows left out.

    Snapshots of one layer from several states share the layer's citation,
    taken from the first snapshot read.
    """
    records: list[TigerRecord] = []
    metadata: dict[str, SnapshotMetadata] = {}
    for snapshot in snapshots:
        loaded = load_snapshot(snapshot.path)
        if snapshot.path.suffix.lower() == ".csv":
            parsed = census_tiger.parse_csv_snapshot(loaded, config, snapshot.layer)
        else:
            parsed = census_tiger.parse_snapshot(loaded, config, snapshot.layer)
        if parsed.errors:
            logger.warning(
                "tiger rows left out",
                extra={
                    "snapshot_file": snapshot.path.name,
                    "layer": snapshot.layer,
                    "row_errors": len(parsed.errors),
                },
            )
        records.extend(parsed.records)
        metadata.setdefault(snapshot.layer, loaded.metadata)
    slugs = {
        layer: census_tiger.tiger_slug(config, layer, layer_metadata.release)
        for layer, layer_metadata in metadata.items()
    }
    return TigerLayers(records=records, metadata=metadata, slugs=slugs)


def load_county_lookup(
    tiger: TigerLayers,
    *,
    place_by_county: Path | None = None,
    lea_county: Path | None = None,
) -> CountyLookup:
    """County links for places and school districts, named from the TIGER counties."""
    county_metadata = tiger.metadata.get("county")
    return CountyLookup(
        places=(
            parse_place_by_county_snapshot(load_snapshot(place_by_county))
            if place_by_county is not None
            else None
        ),
        school_districts=(
            parse_lea_county_snapshot(load_snapshot(lea_county))
            if lea_county is not None
            else None
        ),
        names=county_names_from_tiger(
            tiger.records,
            source=(
                source_from_snapshot(
                    county_metadata,
                    slug=tiger.slugs["county"],
                    source_description=COUNTY_NAMES_SOURCE_DESCRIPTION,
                )
                if county_metadata is not None
                else None
            ),
        ),
    )


def load_school_crosswalk(path: Path) -> dict[str, str]:
    """Census government id (``PID6``) to NCES district id (``NCESID``)."""
    rows = csv.DictReader(load_snapshot(path).read_text().splitlines())
    return {row["PID6"]: row["NCESID"] for row in rows}


def load_place_legislative_districts(
    snapshots: Iterable[PlaceDistrictsSnapshot],
) -> PlaceLegislativeDistricts:
    """Read every relationship file. Row errors are logged and the rows left out."""
    files = []
    for snapshot in snapshots:
        parsed = parse_place_districts_snapshot(
            load_snapshot(snapshot.path), snapshot.chamber
        )
        if parsed.errors:
            logger.warning(
                "place legislative district rows left out",
                extra={
                    "snapshot_file": snapshot.path.name,
                    "chamber": snapshot.chamber.value,
                    "row_errors": len(parsed.errors),
                },
            )
        files.append(parsed)
    return PlaceLegislativeDistricts.from_files(files)


def load_canonical_index(paths: SurveySnapshotPaths) -> OCDMasterIndex:
    """The Open Civic Data roster with the configured overrides, aliases and corrections."""
    return OCDMasterIndex.from_snapshots(
        load_snapshot(paths.ocd_master),
        overrides=load_overrides(paths.ocd_overrides) if paths.ocd_overrides else (),
        aliases=load_ocd_aliases(paths.ocd_aliases).aliases if paths.ocd_aliases else (),
        corrections=(
            load_snapshot(paths.ocd_corrections) if paths.ocd_corrections else None
        ),
    )


def load_survey_inputs(
    paths: SurveySnapshotPaths, *, openstates_retrieved_at: datetime
) -> SurveyInputs:
    """Read every input of a survey run from its snapshot."""
    config = load_tiger_config()
    tiger = load_tiger_layers(paths.tiger, config)
    return SurveyInputs(
        survey=[load_survey_sheet(snapshot) for snapshot in paths.survey],
        tiger_config=config,
        geographies=[
            r for r in tiger.records if r.layer not in LEGISLATIVE_DISTRICT_LAYERS
        ],
        legislative_districts=[
            r for r in tiger.records if r.layer in LEGISLATIVE_DISTRICT_LAYERS
        ],
        layer_sources=tiger.sources(),
        canonical=load_canonical_index(paths),
        openstates_retrieved_at=openstates_retrieved_at,
        county_lookup=load_county_lookup(
            tiger, place_by_county=paths.place_by_county, lea_county=paths.lea_county
        ),
        school_nces_ids=(
            load_school_crosswalk(paths.school_crosswalk)
            if paths.school_crosswalk is not None
            else {}
        ),
        consolidations=load_consolidations(paths.consolidations),
        division_relationships=load_division_relationships(paths.division_relationships),
        website_checks=(
            load_website_checks(paths.website_checks)
            if paths.website_checks is not None
            else None
        ),
        lea_directory=(
            nces_lea_directory.parse_snapshot(load_snapshot(paths.lea_directory))
            if paths.lea_directory is not None
            else None
        ),
        place_legislative_districts=load_place_legislative_districts(
            paths.place_legislative_districts
        ),
        jurisdiction_websites=load_jurisdiction_websites(paths.jurisdiction_websites),
        division_names=load_division_names(paths.division_names),
        state_websites=(
            usagov_state_governments.parse_snapshot(load_snapshot(paths.state_websites))
            if paths.state_websites is not None
            else None
        ),
        dotgov=(
            dotgov_registry.parse_snapshot(load_snapshot(paths.dotgov))
            if paths.dotgov is not None
            else None
        ),
    )


def _state_fips(states: Iterable[str] | None) -> dict[str, str]:
    """Postal code to state FIPS code for ``states``, or for every listed state."""
    lookup: Mapping[str, str] = {
        entry["stusps"]: entry["statefp"] for entry in load_state_code_lookup()
    }
    if states is None:
        return dict(sorted(lookup.items(), key=lambda item: item[1]))
    unknown = sorted({state for state in states if state not in lookup})
    if unknown:
        raise ValueError(f"unknown state postal codes: {', '.join(unknown)}")
    return {state: lookup[state] for state in states}


def _store_path(root: Path, spec: SnapshotSpec) -> Path:
    return root / spec.source / spec.release / spec.filename


def _optional(path: Path, what: str) -> Path | None:
    if path.is_file():
        return path
    logger.warning("optional snapshot not found", extra={"input": what, "path": str(path)})
    return None


def snapshot_paths(
    root: Path = DEFAULT_ROOT,
    *,
    states: list[str] | None,
    gus_year: int = DEFAULT_GUS_YEAR,
    tiger_year: int = DEFAULT_TIGER_YEAR,
    place_by_county_release: str = DEFAULT_PLACE_BY_COUNTY_RELEASE,
    ocd_release: str = DEFAULT_OCD_RELEASE,
    school_crosswalk: Path | None = None,
    website_checks: Path | None = None,
) -> SurveySnapshotPaths:
    """The snapshot store paths of a run over ``states`` (postal codes; ``None`` for all).

    Each path comes from its source's snapshot spec. The Government Units
    Survey workbook, the national and per-state TIGER layers, and the Open
    Civic Data roster are always named; ``missing`` reports those not on
    disk. A TIGER layer the Census Bureau publishes only for some states,
    the optional place-by-county, LEA-to-county, LEA directory, roster
    corrections, USA.gov directory and ``.gov`` registry snapshots, and each
    state's state legislative district to place relationship files, are named
    only when on disk.
    ``school_crosswalk`` and ``website_checks`` are given by path.
    """
    config = load_tiger_config()
    tiger = [
        TigerSnapshot(
            layer=layer,
            path=_store_path(root, census_tiger.tiger_line_spec(config, layer, tiger_year)),
        )
        for layer in NATIONAL_TIGER_LAYERS
    ]
    place_districts: list[PlaceDistrictsSnapshot] = []
    for fips in _state_fips(states).values():
        for layer in STATE_TIGER_LAYERS:
            path = _store_path(
                root, census_tiger.tiger_line_spec(config, layer, tiger_year, fips)
            )
            if layer in OPTIONAL_TIGER_LAYERS and not path.is_file():
                continue
            tiger.append(TigerSnapshot(layer=layer, path=path))
        for chamber in Chamber:
            path = _optional(
                _store_path(root, place_districts_spec(chamber, fips)),
                "place_legislative_districts",
            )
            if path is not None:
                place_districts.append(PlaceDistrictsSnapshot(chamber=chamber, path=path))

    return SurveySnapshotPaths(
        survey=[
            SurveySnapshot(
                path=_store_path(root, census_gus.government_units_spec(gus_year))
            )
        ],
        tiger=tiger,
        ocd_master=_store_path(root, master_spec(ocd_release)),
        ocd_corrections=_optional(
            _store_path(root, corrections_spec(ocd_release)), "ocd_corrections"
        ),
        ocd_overrides=OVERRIDES_PATH,
        place_by_county=_optional(
            _store_path(root, place_by_county_spec(place_by_county_release)),
            "place_by_county",
        ),
        lea_county=_optional(
            _store_path(root, lea_county_spec(tiger_year)), "lea_county"
        ),
        lea_directory=_optional(
            _store_path(root, lea_directory_spec()), "lea_directory"
        ),
        state_websites=_optional(
            _store_path(root, state_websites_spec()), "state_websites"
        ),
        dotgov=_optional(_store_path(root, dotgov_spec()), "dotgov"),
        school_crosswalk=school_crosswalk,
        website_checks=website_checks,
        place_legislative_districts=place_districts,
    )
