"""Golden-file harness for ``tests/sample_output/``.

Three jobs, all offline:

1. Regenerate the golden records from the hand-authored fixture objects in
   ``tests/fixtures/`` into a caller-supplied directory, using the same
   serializer and the same ``<kind>/test/<state>/local/<slug>_<id>.yaml``
   layout as the checked-in files.
2. Run the real generate stage (``GeneratePipeline``) over the OCDid roster
   in ``tests/fixtures/ocd_master/country-us.csv`` with the validation CSVs
   in ``tests/fixtures/sources/`` into a caller-supplied directory.
3. Diff two YAML trees structurally and report every difference as
   (file, dotted field path, expected, actual). A key present with ``null``
   is not the same as an absent key.

Nothing here writes under ``tests/sample_output/``; every writer refuses a
target inside it.
"""

from __future__ import annotations

import asyncio
import csv
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from civic_schemas.shared.ocdid import OCDIdParsed
from src.build_canonical_models import CanonicalModels, build_canonical_models
from src.build_state_models import build_state_models
from src.governed_counties import verify_governed_counties
from src.init_migration.generate_pipeline import GeneratePipeline
from src.init_migration.pipeline_models import (
    GeneratorReq,
    GeneratorResp,
    OCDidIngestResp,
)
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.shared.source import Source
from src.normalize_government import (
    GovernmentRecord,
    GovernmentType,
    NormalizationResult,
    normalize_records,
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
from src.render_yaml import (
    record_relative_path,
    write_yaml_record,
)
from src.render_yaml import (
    slugify as render_slugify,
)
from src.render_yaml import (
    state_segment as render_state_segment,
)
from src.resolve_government import (
    ResolutionResult,
    ResolutionStatus,
    resolve_governed_counties,
    resolve_government,
)
from src.sources import (
    census_gus,
    census_tiger,
    nces_lea_directory,
    openstates_metadata,
)
from src.sources.census_tiger import TigerRecord, load_tiger_config
from src.sources.consolidated_governments import load_consolidations
from src.sources.county_links import (
    CountyLookup,
    county_names_from_tiger,
    parse_place_by_county_snapshot,
)
from src.sources.division_relationships import load_division_relationships
from src.sources.government_units import GovernmentKind
from src.sources.nces_lea_directory import LeaDirectory
from src.sources.ocd_aliases import load_ocd_aliases
from src.sources.ocd_master import OCDMasterIndex
from src.sources.snapshot import load_snapshot, source_from_snapshot
from src.sources.website_checks import load_website_checks
from src.utils.deterministic_id import generate_id

REPO_ROOT = Path(__file__).resolve().parents[3]
GOLDEN_ROOT = REPO_ROOT / "tests" / "sample_output"
FIXTURES_ROOT = REPO_ROOT / "tests" / "fixtures"
ROSTER_CSV = FIXTURES_ROOT / "ocd_master" / "country-us.csv"
# The roster with the District of Columbia, whose government the canonical
# path builds but the per-roster pipeline does not run.
CANONICAL_ROSTER_CSV = FIXTURES_ROOT / "ocd_master" / "country-us-canonical.csv"
VALIDATION_CSVS = (
    FIXTURES_ROOT / "sources" / "civicdata_divisions.csv",
    FIXTURES_ROOT / "sources" / "civicdata_states.csv",
    FIXTURES_ROOT / "sources" / "civicdata_counties.csv",
)

DIVISIONS = "divisions"
JURISDICTIONS = "jurisdictions"
QUARANTINE = "quarantine"

# Field path used for whole-file differences (missing, unexpected, renamed).
FILE_PATH_FIELD = "<path>"


class _Absent:
    """Marker for a key or list index that exists on one side only."""

    def __repr__(self) -> str:
        return "<absent>"


ABSENT = _Absent()


@dataclass(frozen=True)
class Difference:
    """One structural difference between an expected and an actual record."""

    file: str
    field_path: str
    expected: Any
    actual: Any

    def __str__(self) -> str:
        return (
            f"{self.file}: {self.field_path}: expected {self.expected!r}, "
            f"got {self.actual!r}"
        )


@dataclass
class PipelineRun:
    """What one ``GeneratePipeline.run()`` produced for one OCDid."""

    ocdid: str
    response: GeneratorResp
    quarantine: list[dict] = field(default_factory=list)


# --------------------------------------------------------------------------- diff


def diff_structures(
    expected: Any, actual: Any, path: str = ""
) -> list[tuple[str, Any, Any]]:
    """Return ``(field_path, expected, actual)`` for every leaf that differs.

    Dicts are compared key by key, lists index by index. A value of a
    different type (``48`` vs ``"048"``) is a difference even when the two
    compare equal.
    """
    out: list[tuple[str, Any, Any]] = []
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            sub = f"{path}.{key}" if path else str(key)
            if key not in expected:
                out.append((sub, ABSENT, actual[key]))
            elif key not in actual:
                out.append((sub, expected[key], ABSENT))
            else:
                out.extend(diff_structures(expected[key], actual[key], sub))
        return out
    if isinstance(expected, list) and isinstance(actual, list):
        for index in range(max(len(expected), len(actual))):
            sub = f"{path}[{index}]"
            if index >= len(expected):
                out.append((sub, ABSENT, actual[index]))
            elif index >= len(actual):
                out.append((sub, expected[index], ABSENT))
            else:
                out.extend(diff_structures(expected[index], actual[index], sub))
        return out
    if type(expected) is not type(actual) or expected != actual:
        out.append((path, expected, actual))
    return out


def _strip_ignored(data: Any, ignore_fields: tuple[str, ...]) -> Any:
    if not ignore_fields or not isinstance(data, dict):
        return data
    return {k: v for k, v in data.items() if k not in ignore_fields}


def compare_records(
    expected_file: Path,
    actual_file: Path,
    *,
    label: str,
    ignore_fields: tuple[str, ...] = (),
) -> list[Difference]:
    """Diff two YAML files; ``ignore_fields`` drops top-level keys from both."""
    expected = _strip_ignored(yaml.safe_load(expected_file.read_text()), ignore_fields)
    actual = _strip_ignored(yaml.safe_load(actual_file.read_text()), ignore_fields)
    return [
        Difference(label, field_path, exp, act)
        for field_path, exp, act in diff_structures(expected, actual)
    ]


def load_yaml_tree(root: Path) -> dict[tuple[str, str], list[tuple[Path, dict]]]:
    """Index every ``*.yaml`` under ``root`` by ``(kind, ocdid)``.

    ``kind`` is the first path segment below ``root`` (``divisions``,
    ``jurisdictions``, ...). More than one file for a key is preserved so the
    caller can report it.
    """
    tree: dict[tuple[str, str], list[tuple[Path, dict]]] = {}
    for path in sorted(root.rglob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        relative = path.relative_to(root)
        key = (relative.parts[0], data["ocdid"])
        tree.setdefault(key, []).append((relative, data))
    return tree


def compare_trees(
    expected_root: Path,
    actual_root: Path,
    *,
    ignore_fields: tuple[str, ...] = (),
    kinds: tuple[str, ...] | None = None,
) -> list[Difference]:
    """Diff two output trees, pairing files by ``(kind, ocdid)``.

    The relative path is compared as the field ``<path>`` so a record whose
    id (and therefore filename) changed is reported once for the rename and
    then field by field for its content. ``kinds`` restricts the comparison
    to those top-level directories.
    """
    expected = load_yaml_tree(expected_root)
    actual = load_yaml_tree(actual_root)
    differences: list[Difference] = []

    keys = set(expected) | set(actual)
    if kinds is not None:
        keys = {key for key in keys if key[0] in kinds}
    for key in sorted(keys):
        exp_entries = expected.get(key, [])
        act_entries = actual.get(key, [])
        if not act_entries:
            for relative, _ in exp_entries:
                differences.append(
                    Difference(str(relative), FILE_PATH_FIELD, str(relative), ABSENT)
                )
            continue
        if not exp_entries:
            for relative, _ in act_entries:
                differences.append(
                    Difference(str(relative), FILE_PATH_FIELD, ABSENT, str(relative))
                )
            continue
        if len(exp_entries) > 1 or len(act_entries) > 1:
            differences.append(
                Difference(
                    str(exp_entries[0][0]),
                    FILE_PATH_FIELD,
                    [str(r) for r, _ in exp_entries],
                    [str(r) for r, _ in act_entries],
                )
            )
            continue

        (exp_rel, exp_data), (act_rel, act_data) = exp_entries[0], act_entries[0]
        label = str(exp_rel)
        if exp_rel != act_rel:
            differences.append(
                Difference(label, FILE_PATH_FIELD, str(exp_rel), str(act_rel))
            )
        for field_path, exp, act in diff_structures(
            _strip_ignored(exp_data, ignore_fields),
            _strip_ignored(act_data, ignore_fields),
        ):
            differences.append(Difference(label, field_path, exp, act))
    return differences


def format_differences(differences: list[Difference]) -> str:
    """Group differences by file for a readable failure message."""
    lines: list[str] = []
    current: str | None = None
    for diff in differences:
        if diff.file != current:
            current = diff.file
            lines.append(f"--- {current}")
        lines.append(
            f"    {diff.field_path}: expected {diff.expected!r}, got {diff.actual!r}"
        )
    return "\n".join(lines)


# ----------------------------------------------------------------- golden layout


def refuse_golden_root(path: Path) -> None:
    """Raise if ``path`` is ``tests/sample_output`` or anything inside it."""
    resolved = path.resolve()
    if resolved == GOLDEN_ROOT or GOLDEN_ROOT in resolved.parents:
        raise ValueError(
            f"refusing to write under {GOLDEN_ROOT}: regenerate into another "
            "directory and copy the result over deliberately"
        )


def slugify(name: str) -> str:
    """Filename slug used by controlled golden output."""
    return render_slugify(name)


def state_segment(ocdid: str) -> str:
    """Two-letter state directory for an OCDid (``district:dc`` counts)."""
    return render_state_segment(ocdid)


def golden_relative_path(record: Division | Jurisdiction) -> Path:
    """``<kind>/test/<state>/local/<slug>_<id>.yaml`` for a fixture object."""
    return record_relative_path(record, namespace="test")


def dump_golden_record(record: Division | Jurisdiction, root: Path) -> Path:
    """Write one fixture object through the Phase 10 deterministic renderer."""
    refuse_golden_root(root)
    return write_yaml_record(record, root, namespace="test")


# ------------------------------------------------------------------- fixtures


def load_division_fixtures() -> list[Division]:
    from tests.fixtures.divisions_sample import div_list

    return list(div_list)


def load_jurisdiction_fixtures() -> list[Jurisdiction]:
    """Return the jurisdiction fixtures loaded from golden sample output."""
    from tests.fixtures.jurisdictions_sample import jur_list

    return list(jur_list)


def regenerate_from_fixtures(root: Path) -> list[Path]:
    """Dump every constructible fixture object into ``root``."""
    refuse_golden_root(root)
    written = [dump_golden_record(d, root) for d in load_division_fixtures()]
    written += [dump_golden_record(j, root) for j in load_jurisdiction_fixtures()]
    return written


def load_roster() -> list[str]:
    """Division OCDids from the OCD master fixture, in file order."""
    with ROSTER_CSV.open(newline="") as handle:
        return [row["id"] for row in csv.DictReader(handle)]


def load_normalized_government_fixtures() -> NormalizationResult:
    """Run the Phase 5 normalizer over the controlled annual Census fixture."""
    snapshot = load_snapshot(
        FIXTURES_ROOT / "census_gus" / "gov_units_2026_general_purpose.csv"
    )
    parsed = census_gus.parse_sheet_snapshot(
        snapshot,
        GovernmentKind.GENERAL_PURPOSE,
    )
    if parsed.metadata is None:
        raise ValueError("Census fixture did not carry snapshot metadata")

    source = source_from_snapshot(
        parsed.metadata,
        source_description="Census government normalization input",
    )
    return normalize_records(
        parsed.records,
        source=source,
        source_errors=parsed.errors,
    )


def load_golden_county_lookup() -> CountyLookup:
    """County links for the fixture places, with TIGER county names."""
    county_snapshot = load_snapshot(FIXTURES_ROOT / "tiger" / "tl_2025_us_county.csv")
    counties = census_tiger.parse_csv_snapshot(
        county_snapshot, load_tiger_config(), "county"
    )
    if counties.metadata is None or counties.errors:
        raise ValueError(f"TIGER county fixture is unusable: {counties.errors}")
    places = parse_place_by_county_snapshot(
        load_snapshot(
            FIXTURES_ROOT / "census_codes" / "national_place_by_county2020.txt"
        )
    )
    if places.errors:
        raise ValueError(f"place-by-county fixture carried row errors: {places.errors}")
    return CountyLookup(
        places=places,
        names=county_names_from_tiger(
            counties.records,
            source=source_from_snapshot(
                counties.metadata,
                source_description="TIGER county names",
            ),
        ),
    )


TIGER_LAYER_FIXTURES = (
    ("place", "tl_2025_place.csv"),
    ("county", "tl_2025_us_county.csv"),
    ("consolidated_city", "tl_2025_concity.csv"),
)


def load_golden_tiger_records() -> tuple[list[TigerRecord], dict[str, Source]]:
    """TIGER place, county and consolidated city records, with each layer's source."""
    config = load_tiger_config()
    records: list[TigerRecord] = []
    layer_sources: dict[str, Source] = {}
    for layer, filename in TIGER_LAYER_FIXTURES:
        parsed = census_tiger.parse_csv_snapshot(
            load_snapshot(FIXTURES_ROOT / "tiger" / filename), config, layer
        )
        if parsed.metadata is None:
            raise ValueError(f"TIGER {layer} fixture did not carry snapshot metadata")
        if parsed.errors:
            raise ValueError(f"TIGER {layer} fixture carried row errors: {parsed.errors}")
        records.extend(parsed.records)
        layer_sources[layer] = source_from_snapshot(
            parsed.metadata,
            source_description="TIGER geography resolver input",
        )
    return records, layer_sources


def load_golden_canonical_index() -> OCDMasterIndex:
    """The canonical OCD roster fixture, with the configured local aliases."""
    return OCDMasterIndex.from_snapshots(
        load_snapshot(CANONICAL_ROSTER_CSV), aliases=load_ocd_aliases().aliases
    )


def resolve_golden_government_fixtures() -> dict[str, ResolutionResult]:
    """Run normalized municipal fixtures through the Phase 6 TIGER resolver."""
    normalized = load_normalized_government_fixtures()
    county_lookup = load_golden_county_lookup()
    records, layer_sources = load_golden_tiger_records()
    consolidations = load_consolidations()

    return {
        government.census_government_id: resolve_government(
            government,
            records,
            config=load_tiger_config(),
            tiger_source=layer_sources["place"],
            county_lookup=county_lookup,
            governments=normalized.records,
            consolidations=consolidations,
            layer_sources=layer_sources,
        )
        for government in normalized.records
        if government.government_type is GovernmentType.MUNICIPAL
    }



def validate_golden_government_fixtures() -> tuple[
    dict[str, OCDIDValidationResult],
    list[OCDIDQuarantineRecord],
]:
    """Run resolved municipal fixtures through Phase 7 and Phase 8."""
    normalized = load_normalized_government_fixtures()
    resolutions = resolve_golden_government_fixtures()
    canonical = load_golden_canonical_index()

    results: dict[str, OCDIDValidationResult] = {}
    quarantines: list[OCDIDQuarantineRecord] = []

    for government in normalized.records:
        if government.government_type is not GovernmentType.MUNICIPAL:
            continue

        resolution = resolutions[government.census_government_id]
        if (
            resolution.status is not ResolutionStatus.RESOLVED
            or resolution.division is None
        ):
            continue

        candidate = generate_candidate(government, resolution.division)
        validation = validate_candidate(candidate, canonical)
        results[government.census_government_id] = validation

        if validation.status is OCDIDValidationStatus.QUARANTINED:
            quarantines.append(
                build_quarantine_record(
                    government=government,
                    division=resolution.division,
                    validation=validation,
                )
            )

    return results, quarantines


def canonicalize_golden_government_fixtures() -> tuple[
    dict[str, CanonicalModels],
    list[OCDIDQuarantineRecord],
    list[str],
]:
    """Run the controlled fixture path through canonical model construction."""
    normalized = load_normalized_government_fixtures()
    governments = {
        government.census_government_id: government
        for government in normalized.records
        if government.government_type is GovernmentType.MUNICIPAL
    }
    resolutions = resolve_golden_government_fixtures()
    validations, quarantines = validate_golden_government_fixtures()
    records, layer_sources = load_golden_tiger_records()
    county_lookup = load_golden_county_lookup()
    consolidations = load_consolidations()
    canonical = load_golden_canonical_index()
    division_relationships = load_division_relationships()
    website_checks = load_website_checks(WEBSITE_CHECKS_CSV)
    lea_directory = load_lea_directory()
    state_counties = [record for record in records if record.geography == "county"]

    models: dict[str, CanonicalModels] = {}
    for census_id, validation in validations.items():
        if validation.status is not OCDIDValidationStatus.VERIFIED:
            continue

        resolution = resolutions[census_id]
        if resolution.division is None:
            raise ValueError(f"{census_id}: verified OCDID without resolved division")

        government = governments[census_id]
        governed = verify_governed_counties(
            government,
            resolve_governed_counties(
                government,
                records,
                governments=normalized.records,
                config=load_tiger_config(),
                tiger_source=layer_sources["place"],
                county_lookup=county_lookup,
                consolidations=consolidations,
                layer_sources=layer_sources,
            ),
            state_counties=state_counties,
            canonical=canonical,
            consolidations=consolidations,
        )
        quarantines.extend(governed.quarantines)
        models[census_id] = build_canonical_models(
            government=government,
            resolved_division=resolution.division,
            validation=validation,
            governed_counties=governed.counties,
            division_relationships=division_relationships,
            website_checks=website_checks,
            lea_directory=lea_directory,
        )

    unresolved = sorted(
        census_id
        for census_id, resolution in resolutions.items()
        if resolution.status is not ResolutionStatus.RESOLVED
    )
    return models, quarantines, unresolved


def render_canonical_golden_fixtures(
    root: Path,
) -> tuple[
    dict[str, CanonicalModels],
    list[OCDIDQuarantineRecord],
    list[str],
    list[Path],
]:
    """Render every verified canonical fixture using the Phase 10 renderer."""
    refuse_golden_root(root)
    models, quarantines, unresolved = canonicalize_golden_government_fixtures()

    written: list[Path] = []
    for census_id in sorted(models):
        pair = models[census_id]
        written.append(write_yaml_record(pair.division, root, namespace="test"))
        written.append(write_yaml_record(pair.jurisdiction, root, namespace="test"))
        written.extend(
            write_yaml_record(county, root, namespace="test") for county in pair.counties
        )

    return models, quarantines, unresolved, written


# ---------------------------------------------------------------------- texas

TEXAS_STATE = "TX"
# The date the installed Open States metadata release was read for the Texas
# golden records.
OPENSTATES_RETRIEVED_AT = datetime(2026, 12, 27, tzinfo=UTC)
TEXAS_GOVERNMENT_FIXTURES = (
    ("gov_units_2026_general_purpose.csv", GovernmentKind.GENERAL_PURPOSE),
    ("gov_units_2026_school_district.csv", GovernmentKind.SCHOOL_DISTRICT),
)
TEXAS_STATE_GOVERNMENT_FIXTURE = "gov_units_2026_public_pension_system.csv"
TEXAS_TIGER_LAYER_FIXTURES = (
    ("state", "tl_2025_us_state.csv"),
    ("county", "tl_2025_us_county.csv"),
    ("place", "tl_2025_place.csv"),
    ("school_district_unified", "tl_2025_unsd.csv"),
    ("state_legislative_district_upper", "tl_2025_sldu.csv"),
    ("state_legislative_district_lower", "tl_2025_sldl.csv"),
)
LEGISLATIVE_DISTRICT_LAYERS = frozenset(
    {"state_legislative_district_upper", "state_legislative_district_lower"}
)
SCHOOL_CROSSWALK_CSV = FIXTURES_ROOT / "census_school_finance" / "elsec24t_2024.csv"
LEA_DIRECTORY_CSV = FIXTURES_ROOT / "nces_ccd" / "ccd_lea_029_2425_w_1a_073025.csv"
WEBSITE_CHECKS_CSV = FIXTURES_ROOT / "website_checks" / "website_checks.csv"


def load_lea_directory() -> LeaDirectory:
    """The NCES LEA directory excerpt, cited to its snapshot."""
    return nces_lea_directory.parse_snapshot(load_snapshot(LEA_DIRECTORY_CSV))


def _gus_sheet(filename: str, kind: GovernmentKind):
    parsed = census_gus.parse_sheet_snapshot(
        load_snapshot(FIXTURES_ROOT / "census_gus" / filename), kind
    )
    if parsed.metadata is None:
        raise ValueError(f"Census fixture {filename} did not carry snapshot metadata")
    return parsed, source_from_snapshot(
        parsed.metadata,
        source_description="Census government normalization input",
    )


def load_texas_government_fixtures() -> list[GovernmentRecord]:
    """Every normalized government in the Census fixtures, the state governments included."""
    governments: list[GovernmentRecord] = []
    for filename, kind in TEXAS_GOVERNMENT_FIXTURES:
        parsed, source = _gus_sheet(filename, kind)
        governments += normalize_records(
            parsed.records, source=source, source_errors=parsed.errors
        ).records
    parsed, source = _gus_sheet(
        TEXAS_STATE_GOVERNMENT_FIXTURE, GovernmentKind.PUBLIC_PENSION_SYSTEM
    )
    governments += state_governments(parsed.records, source=source)
    return governments


def load_texas_tiger_records() -> tuple[list[TigerRecord], dict[str, Source]]:
    """TIGER records for every Texas golden level, with each layer's source."""
    config = load_tiger_config()
    records: list[TigerRecord] = []
    layer_sources: dict[str, Source] = {}
    for layer, filename in TEXAS_TIGER_LAYER_FIXTURES:
        parsed = census_tiger.parse_csv_snapshot(
            load_snapshot(FIXTURES_ROOT / "tiger" / filename), config, layer
        )
        if parsed.metadata is None:
            raise ValueError(f"TIGER {layer} fixture did not carry snapshot metadata")
        if parsed.errors:
            raise ValueError(f"TIGER {layer} fixture carried row errors: {parsed.errors}")
        records.extend(parsed.records)
        layer_sources[layer] = source_from_snapshot(
            parsed.metadata,
            source_description="TIGER geography resolver input",
        )
    return records, layer_sources


def load_school_crosswalk() -> dict[str, str]:
    """Census government id to NCES district id, from the school finance fixture."""
    rows = csv.DictReader(load_snapshot(SCHOOL_CROSSWALK_CSV).read_text().splitlines())
    return {row["PID6"]: row["NCESID"] for row in rows}


def canonicalize_texas_golden_fixtures() -> tuple[
    dict[str, list[Division | Jurisdiction]],
    list[OCDIDQuarantineRecord],
]:
    """Build the Texas state, county and school district records from the fixtures.

    The city of Austin is built by the municipal path.
    """
    governments = load_texas_government_fixtures()
    records, layer_sources = load_texas_tiger_records()
    geographies = [r for r in records if r.layer not in LEGISLATIVE_DISTRICT_LAYERS]
    districts = [r for r in records if r.layer in LEGISLATIVE_DISTRICT_LAYERS]
    config = load_tiger_config()
    county_lookup = load_golden_county_lookup()
    crosswalk = load_school_crosswalk()
    canonical = load_golden_canonical_index()
    division_relationships = load_division_relationships()
    website_checks = load_website_checks(WEBSITE_CHECKS_CSV)
    lea_directory = load_lea_directory()

    models: dict[str, list[Division | Jurisdiction]] = {}
    quarantines: list[OCDIDQuarantineRecord] = []
    for government in governments:
        if government.state != TEXAS_STATE or government.government_type not in (
            GovernmentType.STATE,
            GovernmentType.COUNTY,
            GovernmentType.SCHOOL_DISTRICT,
        ):
            continue
        resolution = resolve_government(
            government,
            geographies,
            config=config,
            tiger_source=layer_sources["place"],
            school_nces_ids=crosswalk,
            county_lookup=county_lookup,
            governments=governments,
            layer_sources=layer_sources,
        )
        if resolution.division is None:
            raise ValueError(
                f"{government.census_government_id}: {resolution.status.value}"
            )
        validation = validate_candidate(
            generate_candidate(government, resolution.division), canonical
        )
        if validation.status is OCDIDValidationStatus.QUARANTINED:
            quarantines.append(
                build_quarantine_record(
                    government=government,
                    division=resolution.division,
                    validation=validation,
                )
            )
            continue
        if government.government_type is GovernmentType.STATE:
            state = build_state_models(
                government=government,
                resolved_division=resolution.division,
                validation=validation,
                legislature=openstates_metadata.load_legislature(government.state),
                legislative_districts=districts,
                index=canonical,
                tiger_config=config,
                geometry_sources=layer_sources,
                openstates_source=openstates_metadata.source(
                    retrieved_at=OPENSTATES_RETRIEVED_AT
                ),
                website_checks=website_checks,
            )
            built = [state.canonical.division, state.canonical.jurisdiction]
            built += list(state.districts)
        else:
            pair = build_canonical_models(
                government=government,
                resolved_division=resolution.division,
                validation=validation,
                division_relationships=division_relationships,
                website_checks=website_checks,
                lea_directory=lea_directory,
            )
            built = [pair.division, pair.jurisdiction, *pair.counties]
        models[government.census_government_id] = built
    return models, quarantines


def render_texas_golden_fixtures(
    root: Path,
) -> tuple[
    dict[str, list[Division | Jurisdiction]],
    list[OCDIDQuarantineRecord],
    list[Path],
]:
    """Render the Texas state, county and school district records into ``root``."""
    refuse_golden_root(root)
    models, quarantines = canonicalize_texas_golden_fixtures()
    written = [
        write_yaml_record(record, root, namespace="test")
        for census_id in sorted(models)
        for record in models[census_id]
    ]
    return models, quarantines, written


# ------------------------------------------------------------------- pipeline


def build_request(
    ocdid: str,
    asof: datetime,
    validation_csvs: tuple[Path, Path, Path] = VALIDATION_CSVS,
) -> GeneratorReq:
    """A ``GeneratorReq`` for one OCDid against the fixture validation CSVs."""
    divisions, states, counties = validation_csvs
    return GeneratorReq(
        data=OCDidIngestResp(
            uuid=generate_id(ocdid),
            ocdid=OCDIdParsed.parse_ocdid(ocdid),
            raw_record={},
        ),
        validation_data_division_filepath=str(divisions),
        validation_data_states_filepath=str(states),
        validation_data_counties_filepath=str(counties),
        build_base_object=True,
        jurisdiction_ai_url=False,
        division_geo_req=False,
        asof_datetime=asof,
    )


def quarantine_record(run: PipelineRun) -> dict[str, Any]:
    """The structured outcome of a quarantined run, as stored in the golden tree.

    Combines the response status with the pipeline's own quarantine entry so
    the record is independent of the wall clock.
    """
    if len(run.quarantine) != 1:
        raise ValueError(
            f"{run.ocdid}: expected one quarantine entry, got {run.quarantine}"
        )
    entry = run.quarantine[0]
    return {
        "ocdid": run.ocdid,
        "status": run.response.status.status.value,
        "error": run.response.status.error,
        "reason": entry["reason"],
        "matched_records": entry["matched_records"],
    }


def quarantine_relative_path(ocdid: str, slug: str) -> Path:
    """``quarantine/test/<state>/local/<slug>.yaml``."""
    return Path(QUARANTINE) / "test" / state_segment(ocdid) / "local" / f"{slug}.yaml"


def run_pipeline(
    ocdids: list[str],
    root: Path,
    asof: datetime,
    validation_csvs: tuple[Path, Path, Path] = VALIDATION_CSVS,
) -> list[PipelineRun]:
    """Run ``GeneratePipeline`` for each OCDid, writing under ``root`` only.

    One pipeline instance per OCDid, as the CLI does. Every written record
    takes ``asof`` for its timestamps.
    """
    refuse_golden_root(root)
    root.mkdir(parents=True, exist_ok=True)
    runs: list[PipelineRun] = []
    for ocdid in ocdids:
        pipeline = GeneratePipeline(
            build_request(ocdid, asof, validation_csvs),
            division_output_dir=root,
            jurisdiction_output_dir=root,
        )
        response = asyncio.run(pipeline.run())
        runs.append(
            PipelineRun(
                ocdid=ocdid,
                response=response,
                quarantine=list(pipeline.quarantine.ocdid_no_validation_div),
            )
        )
    return runs
