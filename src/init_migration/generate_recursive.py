"""
Recursively ensure ancestor Divisions and Jurisdictions exist for a given OCDid.

When the pipeline processes a local-government OCDid (e.g. place:seattle under
state:wa), this module guarantees that each ancestor level (state, county, etc.)
has at least a placeholder Division and Jurisdiction YAML file on disk.

Ancestors are stub quality — a separate enrichment pipeline is responsible for
filling in their full data.  The only contract enforced here is:
  - The `ocdid` field is correct and matches the OCD hierarchy.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

import yaml

from src.init_migration.pipeline_models import REPO_URL
from src.models.division import Division, Identifier
from src.models.jurisdiction import ClassificationEnum, Jurisdiction
from src.models.ocdid import OCDIdParsed
from src.models.source import SourceObj, SourceType
from src.utils.admin_levels import (
    UNIT_SEGMENTS,
    US_SEGMENT_LEVELS,
    AdministrativeLevel,
    classify_level,
    resolve_area_root,
    resolve_output_dir,
)
from src.utils.state_lookup import load_state_code_lookup
from src.utils.yaml_manager import find_ocdid_paths

logger = logging.getLogger(__name__)

_OCD_REPO_URL = REPO_URL


def _ancestor_segment(ancestor: OCDIdParsed) -> str | None:
    """Return the ancestor's terminal segment key, if it names a unit.

    Ancestors are governmental units, so a terminal segment that only
    subdivides one (a council district, say) has no stub to write.
    """
    terminal = ancestor.raw_ocdid.rsplit("/", 1)[-1]
    segment, sep, _value = terminal.partition(":")
    if not sep or segment not in UNIT_SEGMENTS:
        return None
    return segment


def stub_exists(ocdid: str, search_dir: Path) -> bool:
    """Return True if a YAML file in `search_dir` has a matching `ocdid`.

    Scans only the immediate contents of ``search_dir`` (non-recursive).

    Args:
        ocdid: The OCD ID string to search for.
        search_dir: Directory to scan for YAML files.

    Returns:
        True if a matching file is found, False otherwise.
    """
    if not search_dir.exists():
        return False
    for yaml_path in search_dir.glob("*.yaml"):
        try:
            data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("ocdid") == ocdid:
                return True
        except Exception:  # noqa: BLE001
            logger.debug("Could not read %s during stub check", yaml_path)
    return False


def _resolve_state_info(state_code: str, state_lookup: list[dict]) -> tuple[str, str]:
    """Return `(state_fips_2digit, full_name)` for a lower-case state abbreviation."""
    for item in state_lookup:
        abbr = (item.get("stusps") or item.get("stateusps") or "").lower()
        if abbr == state_code:
            fips = str(item.get("statefp") or item.get("statefps") or "").zfill(2)
            name = item.get("name") or state_code.upper()
            return fips, name
    return "", state_code.upper()


def _ancestor_dirs(
    ancestor_ocdid: str,
    division_output_dir: Path,
    jurisdiction_output_dir: Path,
) -> tuple[Path, Path]:
    """Return `(div_dir, jur_dir)` for an ancestor, by administrative level.

    Both paths come from the same resolver the generators use, so a stub and
    the record that later replaces it always land in the same directory.
    """
    return (
        resolve_output_dir(ancestor_ocdid, "divisions", division_output_dir),
        resolve_output_dir(ancestor_ocdid, "jurisdictions", jurisdiction_output_dir),
    )


def _write_stub_division(
    ancestor: OCDIdParsed,
    display_name: str,
    state_fips: str,
    div_dir: Path,
) -> Path:
    """Write a placeholder Division YAML and return the file path."""
    jur_part = ancestor.raw_ocdid.replace("ocd-division/", "")
    now = datetime.now(UTC)
    stub_source = SourceObj(
        field=["ocdid"],
        source_name="ocdid_recursive_stub",
        source_url={"ocd_repo": _OCD_REPO_URL},
        source_type=SourceType.SCRAPED,
        source_description="Placeholder stub — created by recursive ancestor traversal",
    )
    identifiers: list[Identifier] = []
    if display_name:
        identifiers.append(
            Identifier(
                authority="census",
                id_type="namelsad",
                value=display_name,
                source=stub_source,
            )
        )
    if state_fips:
        identifiers.append(
            Identifier(
                authority="census",
                id_type="statefp",
                value=state_fips,
                source=stub_source,
            )
        )
        # The state FIPS is the state's own GEOID, so it only belongs on a
        # state-level division — a place would carry its own place GEOID.
        if (
            classify_level(ancestor.raw_ocdid)
            == AdministrativeLevel.ADMINISTRATIVE_AREA_1
        ):
            identifiers.append(
                Identifier(
                    authority="census",
                    id_type="geoid",
                    value=state_fips,
                    source=stub_source,
                )
            )
    division = Division(
        ocdid=ancestor.raw_ocdid,
        country="us",
        display_name=display_name,
        geometries=[],
        other_names=[],
        jurisdiction_id=f"ocd-jurisdiction/{jur_part}/government",
        government_identifiers=identifiers or None,
        sourcing=[stub_source],
        accurate_asof=now,
        last_updated=now,
    )
    data = division.model_dump(exclude_none=False, mode="json")
    div_dir.mkdir(parents=True, exist_ok=True)
    safe_name = display_name.lower().replace(" ", "_")
    path = div_dir / f"{safe_name}_{division.id}.yaml"
    path.write_text(
        yaml.dump(data, default_flow_style=False, sort_keys=False), encoding="utf-8"
    )
    return path


def _write_stub_jurisdiction(
    ancestor: OCDIdParsed,
    display_name: str,
    jur_dir: Path,
) -> Path:
    """Build a stub Jurisdiction via the Jurisdiction model and write it as YAML.

    Args:
        ancestor: OCDIdParsed for this ancestor level.
        display_name: Human-readable name derived from the ancestor.
        jur_dir: Target directory for the YAML file.

    Returns:
        Path to the written file.
    """
    div_ocdid = ancestor.raw_ocdid
    div_part = div_ocdid.replace("ocd-division/", "")
    jur_ocdid = f"ocd-jurisdiction/{div_part}/government"

    jur_source = SourceObj(
        field=["ocdid", "name", "classification"],
        source_name="ocdid_recursive_stub",
        source_url={"ocd_repo": _OCD_REPO_URL},
        source_type=SourceType.HUMAN,
        source_description="Placeholder stub — created by recursive ancestor traversal",
    )

    now = datetime.now(UTC)
    jurisdiction = Jurisdiction(
        ocdid=jur_ocdid,
        name=f"{display_name} Government",
        url=f"https://github.com/openstates/jurisdictions/blob/main/divisions/{div_ocdid}",
        classification=ClassificationEnum.GOVERNMENT,
        legislative_sessions={},
        feature_flags=[],
        metadata={"urls": []},
        sourcing=[jur_source],
        accurate_asof=now,
        last_updated=now,
    )

    data = jurisdiction.model_dump(mode="json", exclude_none=True)
    jur_dir.mkdir(parents=True, exist_ok=True)
    safe_name = display_name.lower().replace(" ", "_")
    path = jur_dir / f"{safe_name}_{jurisdiction.id}.yaml"
    path.write_text(
        yaml.dump(data, default_flow_style=False, sort_keys=False), encoding="utf-8"
    )
    return path


def ensure_ancestor_stubs(
    parsed_ocdid: OCDIdParsed,
    division_output_dir: Path,
    jurisdiction_output_dir: Path,
    checked_ancestors: set[str] | None = None,
) -> list[dict]:
    """Walk the OCD ID hierarchy and write stubs for any missing ancestor.

    Calls `parsed_ocdid.build_ancestors()` to obtain the list of ancestor
    OCDIdParsed objects, then for each one checks whether Division and
    Jurisdiction YAML files already exist on disk.

    Args:
        parsed_ocdid: OCIdParsed for the leaf OCD ID being processed by the
            main pipeline (i.e. `self.parsed_ocdid` from GeneratePipeline).
        division_output_dir: Same `self.division_output_dir` used by
            GeneratePipeline.
        jurisdiction_output_dir: Same `self.jurisdiction_output_dir` used by
            GeneratePipeline.
        checked_ancestors: Optional set of ancestor OCD IDs already ensured in
            this run. Ancestors in the set are skipped without touching disk and
            left out of the results; ancestors checked here are added to it.

    Returns:
        Ordered list of result dicts, one per ancestor::

            {
                "ocdid": "ocd-division/country:us/state:wa",
                "level": "state",
                "action": "created" | "skipped",
                "division_path": "/path/to/div.yaml" | None,
                "jurisdiction_path": "/path/to/jur.yaml" | None,
            }
    """
    state_lookup = load_state_code_lookup()
    ancestors: list[OCDIdParsed] = OCDIdParsed.build_ancestor_ocdids(parsed_ocdid)
    results: list[dict] = []

    for ancestor in ancestors:
        ancestor_ocdid = ancestor.raw_ocdid
        if checked_ancestors is not None and ancestor_ocdid in checked_ancestors:
            continue
        segment = _ancestor_segment(ancestor)
        if not segment:
            logger.debug(
                "No governmental unit in ancestor %s — skipping", ancestor_ocdid
            )
            continue

        state_code = (
            ancestor.state or getattr(ancestor, "district", None) or ""
        ).lower()
        if not state_code:
            logger.debug("No state code in ancestor %s — skipping", ancestor.raw_ocdid)
            continue

        state_fips, state_full = _resolve_state_info(state_code, state_lookup)
        segment_value: str = getattr(ancestor, segment, "") or ""

        level = US_SEGMENT_LEVELS[segment]
        if level == AdministrativeLevel.ADMINISTRATIVE_AREA_1:
            display_name = state_full
        elif level == AdministrativeLevel.ADMINISTRATIVE_AREA_2:
            display_name = f"{segment_value.replace('_', ' ').title()} County"
        else:
            display_name = segment_value.replace("_", " ").title()

        div_dir, jur_dir = _ancestor_dirs(
            ancestor_ocdid, division_output_dir, jurisdiction_output_dir
        )

        jur_ocdid = (
            f"ocd-jurisdiction/{ancestor_ocdid.replace('ocd-division/', '')}/government"
        )
        div_root = resolve_area_root(ancestor_ocdid, "divisions", division_output_dir)
        jur_root = resolve_area_root(
            ancestor_ocdid, "jurisdictions", jurisdiction_output_dir
        )

        div_matches = find_ocdid_paths(ancestor_ocdid, div_root)
        jur_matches = find_ocdid_paths(jur_ocdid, jur_root)

        if len(div_matches) > 1:
            raise ValueError(
                f"Duplicate ancestor Division OCDID {ancestor_ocdid}: "
                f"{[str(path) for path in div_matches]}"
            )

        if len(jur_matches) > 1:
            raise ValueError(
                f"Duplicate ancestor Jurisdiction OCDID {jur_ocdid}: "
                f"{[str(path) for path in jur_matches]}"
            )

        div_exists = bool(div_matches)
        jur_exists = bool(jur_matches)

        if div_exists and jur_exists:
            logger.debug("Ancestor stubs already exist for %s", ancestor.raw_ocdid)
            results.append(
                {
                    "ocdid": ancestor_ocdid,
                    "level": segment,
                    "admin_level": level.civic_name,
                    "action": "skipped",
                    "division_path": None,
                    "jurisdiction_path": None,
                }
            )
            if checked_ancestors is not None:
                checked_ancestors.add(ancestor_ocdid)
            continue

        div_path: Path | None = None
        jur_path: Path | None = None

        if not div_exists:
            div_path = _write_stub_division(ancestor, display_name, state_fips, div_dir)
            logger.info(
                "Stub Division created for ancestor %s",
                ancestor_ocdid,
                extra={"path": str(div_path)},
            )

        if not jur_exists:
            jur_path = _write_stub_jurisdiction(ancestor, display_name, jur_dir)
            logger.info(
                "Stub Jurisdiction created for ancestor %s",
                ancestor_ocdid,
                extra={"path": str(jur_path)},
            )

        results.append(
            {
                "ocdid": ancestor.raw_ocdid,
                "level": segment,
                "admin_level": level.civic_name,
                "action": "created",
                "division_path": str(div_path) if div_path else None,
                "jurisdiction_path": str(jur_path) if jur_path else None,
            }
        )
        if checked_ancestors is not None:
            checked_ancestors.add(ancestor_ocdid)

    return results
