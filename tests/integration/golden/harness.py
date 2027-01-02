"""Golden-file harness for ``tests/sample_output/``.

Three jobs, all offline:

1. Regenerate the golden records from the hand-authored fixture objects in
   ``tests/fixtures/`` into a caller-supplied directory, using the same
   serializer and the same ``<kind>/test/<area>/<folder>/<slug>_<id>.yaml``
   layout as the checked-in files (see ``src.render_yaml``).
2. Run the canonical path over the controlled source snapshot fixtures and
   render what it writes into a caller-supplied directory.
3. Diff two YAML trees structurally and report every difference as
   (file, dotted field path, expected, actual). A key present with ``null``
   is not the same as an absent key.

Nothing here writes under ``tests/sample_output/``; every writer refuses a
target inside it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from src.build_canonical_models import CanonicalModels
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization
from src.models.post import Post
from src.normalize_government import (
    GovernmentRecord,
    GovernmentType,
    NormalizationResult,
    normalize_records,
    state_governments,
)
from src.ocdid_validation import (
    OCDIDQuarantineRecord,
    OCDIDValidationResult,
)
from src.render_yaml import (
    CanonicalRecord,
    record_relative_path,
    write_yaml,
    write_yaml_records,
)
from src.render_yaml import (
    slugify as render_slugify,
)
from src.render_yaml import (
    state_segment as render_state_segment,
)
from src.resolve_government import ResolutionResult, ResolutionStatus
from src.sources import census_gus
from src.sources.government_units import GovernmentKind, listing_slug
from src.sources.snapshot import load_snapshot, source_from_snapshot
from src.survey_inputs import SurveyInputs, load_survey_inputs
from src.survey_run import GovernmentBuild, TerminalState, build_government
from tests.fixtures.survey_run import CONTROLLED_SURVEY_PATHS, OPENSTATES_RETRIEVED_AT

REPO_ROOT = Path(__file__).resolve().parents[3]
GOLDEN_ROOT = REPO_ROOT / "tests" / "sample_output"
FIXTURES_ROOT = REPO_ROOT / "tests" / "fixtures"

DIVISIONS = "divisions"
JURISDICTIONS = "jurisdictions"
ORGANIZATIONS = "organizations"
POSTS = "posts"
RECORD_KINDS = (DIVISIONS, JURISDICTIONS, ORGANIZATIONS, POSTS)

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


def record_key(data: dict) -> str:
    """A record's key: its OCD ID, or its id when it has none (a Post)."""
    return data.get("ocdid") or str(data["id"])


def load_yaml_tree(root: Path) -> dict[tuple[str, str], list[tuple[Path, dict]]]:
    """Index every ``*.yaml`` under ``root`` by ``(kind, record_key)``.

    ``kind`` is the first path segment below ``root`` (``divisions``,
    ``jurisdictions``, ``organizations``, ...). More than one file for a key
    is preserved so the caller can report it.
    """
    tree: dict[tuple[str, str], list[tuple[Path, dict]]] = {}
    for path in sorted(root.rglob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        relative = path.relative_to(root)
        key = (relative.parts[0], record_key(data))
        tree.setdefault(key, []).append((relative, data))
    return tree


def compare_trees(
    expected_root: Path,
    actual_root: Path,
    *,
    ignore_fields: tuple[str, ...] = (),
    kinds: tuple[str, ...] | None = None,
) -> list[Difference]:
    """Diff two output trees, pairing files by ``(kind, record_key)``.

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


def golden_relative_path(
    record: CanonicalRecord, related: tuple[CanonicalRecord, ...] | list[CanonicalRecord] = ()
) -> Path:
    """``<kind>/test/<area>/<folder>/<slug>_<id>.yaml`` for a fixture object.

    ``related`` holds the Jurisdiction an Organization needs, and the
    Organization (and its Jurisdiction) a Post needs.
    """
    return record_relative_path(record, namespace="test", related=related)


def dump_golden_record(
    record: CanonicalRecord, root: Path, related: tuple[CanonicalRecord, ...] = ()
) -> Path:
    """Write one fixture object; ``related`` as in ``golden_relative_path``."""
    refuse_golden_root(root)
    return write_yaml(root / golden_relative_path(record, related), record)


def dump_golden_records(records: list[CanonicalRecord], root: Path) -> list[Path]:
    """Write records through the deterministic renderer, placing each by the others."""
    refuse_golden_root(root)
    return write_yaml_records(records, root, namespace="test")


# ------------------------------------------------------------------- fixtures


def load_division_fixtures() -> list[Division]:
    from tests.fixtures.divisions_sample import div_list

    return list(div_list)


def load_jurisdiction_fixtures() -> list[Jurisdiction]:
    """Return the jurisdiction fixtures loaded from golden sample output."""
    from tests.fixtures.jurisdictions_sample import jur_list

    return list(jur_list)


def load_organization_fixtures() -> list[Organization]:
    """Return the organization fixtures loaded from golden sample output."""
    from tests.fixtures.organizations_sample import org_list

    return list(org_list)


def load_post_fixtures() -> list[Post]:
    """Return the post fixtures loaded from golden sample output."""
    from tests.fixtures.posts_sample import post_list

    return list(post_list)


def load_record_fixtures() -> list[CanonicalRecord]:
    """Every fixture record: Divisions, Jurisdictions, Organizations, then Posts."""
    return [
        *load_division_fixtures(),
        *load_jurisdiction_fixtures(),
        *load_organization_fixtures(),
        *load_post_fixtures(),
    ]


def regenerate_from_fixtures(root: Path) -> list[Path]:
    """Dump every constructible fixture object into ``root``."""
    return dump_golden_records(load_record_fixtures(), root)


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
        slug=listing_slug(parsed.metadata, GovernmentKind.GENERAL_PURPOSE),
        source_description="Census government normalization input",
    )
    return normalize_records(
        parsed.records,
        source=source,
        source_errors=parsed.errors,
    )


def load_survey_fixture_inputs() -> SurveyInputs:
    """Every snapshot input of the canonical path over the controlled fixtures."""
    return load_survey_inputs(
        CONTROLLED_SURVEY_PATHS, openstates_retrieved_at=OPENSTATES_RETRIEVED_AT
    )


def build_golden_government_fixtures() -> dict[str, GovernmentBuild]:
    """Run each municipal fixture government through the canonical path."""
    inputs = load_survey_fixture_inputs()
    governments = load_normalized_government_fixtures().records
    return {
        government.census_government_id: build_government(
            government, inputs, governments=governments
        )
        for government in governments
        if government.government_type is GovernmentType.MUNICIPAL
    }


def resolve_golden_government_fixtures() -> dict[str, ResolutionResult]:
    """Run normalized municipal fixtures through the Phase 6 TIGER resolver."""
    resolutions: dict[str, ResolutionResult] = {}
    for census_id, build in build_golden_government_fixtures().items():
        if build.resolution is None:
            raise ValueError(f"{census_id}: build carries no resolution")
        resolutions[census_id] = build.resolution
    return resolutions


def validate_golden_government_fixtures() -> tuple[
    dict[str, OCDIDValidationResult],
    list[OCDIDQuarantineRecord],
]:
    """Run resolved municipal fixtures through Phase 7 and Phase 8."""
    builds = build_golden_government_fixtures()
    results = {
        census_id: build.validation
        for census_id, build in builds.items()
        if build.validation is not None
    }
    quarantines = [
        build.quarantine for build in builds.values() if build.quarantine is not None
    ]
    return results, quarantines


def canonicalize_golden_government_fixtures() -> tuple[
    dict[str, CanonicalModels],
    list[OCDIDQuarantineRecord],
    list[str],
]:
    """Run the controlled fixture path through canonical model construction."""
    builds = build_golden_government_fixtures()
    models: dict[str, CanonicalModels] = {}
    quarantines = [
        build.quarantine for build in builds.values() if build.quarantine is not None
    ]
    for census_id, build in builds.items():
        if build.terminal_state is TerminalState.WRITTEN and build.canonical is not None:
            models[census_id] = build.canonical
            quarantines.extend(build.county_quarantines)
        elif build.terminal_state is TerminalState.UNRESOLVED and build.validation:
            raise ValueError(f"{census_id}: {build.reason}: {build.detail}")

    unresolved = sorted(
        census_id
        for census_id, build in builds.items()
        if build.resolution is not None
        and build.resolution.status is not ResolutionStatus.RESOLVED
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
        written += dump_golden_records(
            [
                pair.division,
                pair.jurisdiction,
                *pair.organizations,
                *pair.posts,
                *pair.counties,
            ],
            root,
        )

    return models, quarantines, unresolved, written


# ---------------------------------------------------------------------- texas

TEXAS_STATE = "TX"
TEXAS_GOVERNMENT_FIXTURES = (
    ("gov_units_2026_general_purpose.csv", GovernmentKind.GENERAL_PURPOSE),
    ("gov_units_2026_school_district.csv", GovernmentKind.SCHOOL_DISTRICT),
)
TEXAS_STATE_GOVERNMENT_FIXTURE = "gov_units_2026_public_pension_system.csv"


def _gus_sheet(filename: str, kind: GovernmentKind):
    parsed = census_gus.parse_sheet_snapshot(
        load_snapshot(FIXTURES_ROOT / "census_gus" / filename), kind
    )
    if parsed.metadata is None:
        raise ValueError(f"Census fixture {filename} did not carry snapshot metadata")
    return parsed, source_from_snapshot(
        parsed.metadata,
        slug=listing_slug(parsed.metadata, kind),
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


def _on_texas_path(government: GovernmentRecord) -> bool:
    return government.state == TEXAS_STATE and government.government_type in (
        GovernmentType.STATE,
        GovernmentType.COUNTY,
        GovernmentType.SCHOOL_DISTRICT,
    )


def canonicalize_texas_golden_fixtures() -> tuple[
    dict[str, list[CanonicalRecord]],
    list[OCDIDQuarantineRecord],
]:
    """Build the Texas state, county and school district records from the fixtures.

    The city of Austin is built by the municipal path.
    """
    governments = load_texas_government_fixtures()
    inputs = load_survey_fixture_inputs()

    models: dict[str, list[CanonicalRecord]] = {}
    quarantines: list[OCDIDQuarantineRecord] = []
    for government in governments:
        if not _on_texas_path(government):
            continue
        build = build_government(government, inputs, governments=governments)
        if build.terminal_state is TerminalState.UNRESOLVED:
            raise ValueError(f"{government.census_government_id}: {build.reason}")
        if build.quarantine is not None:
            quarantines.append(build.quarantine)
            continue
        models[government.census_government_id] = build.records
    return models, quarantines


def render_texas_golden_fixtures(
    root: Path,
) -> tuple[
    dict[str, list[CanonicalRecord]],
    list[OCDIDQuarantineRecord],
    list[Path],
]:
    """Render the Texas state, county and school district records into ``root``."""
    refuse_golden_root(root)
    models, quarantines = canonicalize_texas_golden_fixtures()
    written = [
        path for census_id in sorted(models) for path in dump_golden_records(models[census_id], root)
    ]
    return models, quarantines, written


def canonicalize_other_golden_fixtures() -> dict[str, list[CanonicalRecord]]:
    """Build every written government outside the municipal and Texas paths.

    These are the remaining counties, school districts and townships the
    survey run writes from the fixtures.
    """
    governments = load_texas_government_fixtures()
    inputs = load_survey_fixture_inputs()
    models: dict[str, list[CanonicalRecord]] = {}
    for government in governments:
        if government.government_type is GovernmentType.MUNICIPAL or _on_texas_path(
            government
        ):
            continue
        build = build_government(government, inputs, governments=governments)
        if build.terminal_state is TerminalState.WRITTEN:
            models[government.census_government_id] = build.records
    return models


def render_other_golden_fixtures(
    root: Path,
) -> tuple[dict[str, list[CanonicalRecord]], list[Path]]:
    """Render every written government outside the municipal and Texas paths."""
    refuse_golden_root(root)
    models = canonicalize_other_golden_fixtures()
    written = [
        path for census_id in sorted(models) for path in dump_golden_records(models[census_id], root)
    ]
    return models, written

