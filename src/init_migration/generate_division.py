"""
This module handles Division object generation and serialization.

Responsibilities:
- Generate full Division objects from validation records
- Generate stub Division objects when no validation match exists
- Map validation record fields to Division model fields
- Check Division idempotency/deduplication
- Serialize Division objects to YAML files
"""

import logging
from pathlib import Path
from uuid import UUID

import yaml

from civic_schemas.shared.identifiers import find_identifier
from civic_schemas.shared.source import SourceType
from src.admin_levels import resolve_area_root, resolve_output_dir
from src.init_migration.jurisdiction_seed import division_jurisdiction_id
from src.init_migration.pipeline_models import GeneratorReq
from src.models.division import Division
from src.models.shared.identifiers import Identifier
from src.models.shared.source import (
    Source,
    Sourcing,
)
from src.sources.licenses import CC0, UNKNOWN
from src.utils.ocdid import ocdid_parser
from src.utils.place_name import coerce_lsad_code, namelsad_to_display_name
from src.utils.record_timestamps import carry_timestamps
from src.utils.state_lookup import load_state_code_lookup
from src.utils.yaml_manager import find_ocdid_paths

logging.basicConfig()
logger = logging.getLogger(__name__)


def _build_census_identifiers(
    *,
    namelsad: str,
    statefp: str,
    lsad: str,
    geoid: str,
    sldust: list[str] | None = None,
    sldlst: list[str] | None = None,
    countyfp: list[str] | None = None,
    county_names: list[str] | None = None,
    cousubfp: str | None = None,
    placefp: str | None = None,
) -> list[Identifier]:
    """Assemble ``Identifier`` records for the Census authority from CSV fields.

    Empty scalar strings and empty lists produce no entry, so downstream YAML
    stays compact.
    """
    identifiers: list[Identifier] = []

    def _add(id_type: str, value: str) -> None:
        if value:
            identifiers.append(
                Identifier(authority="census", id_type=id_type, value=value)
            )

    _add("namelsad", namelsad)
    _add("statefp", statefp)
    _add("lsad", lsad)
    _add("geoid", geoid)
    _add("cousubfp", cousubfp or "")
    _add("placefp", placefp or "")
    for value in sldust or []:
        _add("sldust", value)
    for value in sldlst or []:
        _add("sldlst", value)
    for value in countyfp or []:
        _add("countyfp", value)
    for value in county_names or []:
        _add("county_names", value)

    return identifiers


def get_division_filename(display_name: str, geoid: str, uuid: UUID) -> str:
    """Generate Division YAML filename from components.

    Args:
        display_name: Human-readable name (e.g., 'Sausalito')
        geoid: Census GEOID (e.g., '0670364')
        uuid: UUID from GeneratorReq

    Returns:
        Filename string (e.g., 'sausalito_0670364_3fa85f64-5717-4562-b3fc-2c963f66afa6.yaml')
    """
    safe_display_name = display_name.lower().replace(" ", "_")
    return f"{safe_display_name}_{geoid}_{uuid}.yaml"


def _leaf_segment_display_name(parsed_ocdid: dict[str, str]) -> str | None:
    """Return the display name for a council_district or ward division, or None if not applicable.

    For ``place/council_district`` OCD IDs:   "{Place} Council District {N}"
    For ``place/ward`` OCD IDs:   "{Place} Ward {N}"
    For ``anc/council_district`` OCD IDs:     "ANC {ANC_ID} District {N}"

    ``county/council_district`` OCD IDs return None here: the county's entity
    word varies by state ("County", "Parish", "Borough"), so the caller builds
    that name from the validation record's NAMELSAD instead of the slug.
    """

    council_district_value = parsed_ocdid.get("council_district")
    if council_district_value:
        label = "Council District"
        value = council_district_value

    ward_value = parsed_ocdid.get("ward")
    if ward_value:
        label = "Ward"
        value = ward_value

    if not (council_district_value or ward_value):
        return None

    # ref: https://en.wikipedia.org/wiki/Advisory_Neighborhood_Commission
    # ref: https://github.com/opencivicdata/ocd-division-ids/blob/master/identifiers/country-us/state-dc-local_gov.csv
    anc_value = parsed_ocdid.get("anc")
    if anc_value:
        label = "District"
        return f"ANC {anc_value.upper()} {label} {value}"

    place = parsed_ocdid.get("place")
    if place:
        city_name = place.replace("_", " ").title()
        return f"{city_name} {label} {value}"

    return None


def _county_council_district_display_name(
    parsed_ocdid: dict, namelsad: str
) -> str | None:
    """Return the display name for a council district under a county.

    A `county:` OCDid matches its county's row on the Counties tab, so without
    this every council district in the county would be named after the bare
    county ("Blount") and collide in the filename, which is keyed on the display
    name and the GEOID.

    The county's NAMELSAD is used verbatim because the entity word is not always
    "County" — Louisiana has parishes and Alaska has boroughs.
    """
    council_district = parsed_ocdid.get("council_district")
    if not council_district or not parsed_ocdid.get("county"):
        return None
    if not namelsad:
        return None
    return f"{namelsad} Council District {council_district}"


class DivGenerator:
    """Factory for generating Division objects with full/stub logic and persistence."""

    def __init__(self, req: GeneratorReq, output_root: str | Path | None = None):
        self.req = req
        self.data = req.data
        self.uuid = self.data.uuid
        self.parsed_ocdid = ocdid_parser(self.data.ocdid.raw_ocdid)
        self.state_lookup = load_state_code_lookup()
        self.division: Division | None = None
        self.output_root = Path(output_root) if output_root is not None else Path(".")
        self.existing_path: Path | None = None
        self.promoted_stub_path: Path | None = None
        self.promoted_stub_id: UUID | None = None
        self.promoted_stub: Division | None = None

    def generate_division(self, val_rec: dict, uuid: UUID) -> Division:
        """Generate a full Division object from a matched validation record."""
        try:
            namelsad = val_rec.get("NAMELSAD", "")
            geoid_raw = val_rec.get("GEOID_Census", "") or ""
            geoid = "" if geoid_raw in ("None", "null") else geoid_raw
            statefp = str(val_rec.get("STATEFP", "")).zfill(2)

            if not namelsad:
                raise ValueError(
                    f"Missing required NAMELSAD in validation record: {val_rec}"
                )

            # Normalise lsad — handle "None" strings and Python list reprs from CSV
            lsad = coerce_lsad_code(val_rec.get("LSAD", ""))

            # leaf segment override takes precedence over NAMELSAD-derived name
            leaf_name = _leaf_segment_display_name(self.parsed_ocdid)
            if not leaf_name:
                leaf_name = _county_council_district_display_name(
                    self.parsed_ocdid, namelsad
                )
            display_name = (
                leaf_name if leaf_name else namelsad_to_display_name(namelsad, lsad)
            )

            raw_ocdid = self.data.ocdid.raw_ocdid
            existing_path = self._find_existing_division_path(raw_ocdid)

            if existing_path is not None:
                existing = self._load_existing_division(raw_ocdid)
                existing_geoid = find_identifier(
                    existing.identifiers, "geoid", "census"
                )
                is_ingest_stub = (
                    not existing_geoid
                    and any(
                        source.source_name == "ocdid_ingest"
                        for source in existing.sourcing.sources.values()
                    )
                )

                if not is_ingest_stub:
                    logger.info(
                        f"Division already exists for {raw_ocdid}, returning existing"
                    )
                    return existing

                # A prior no-match run may have emitted an OCDID-only stub.
                # Now that authoritative validation exists, regenerate the full
                # Division rather than allowing the stub to block enrichment.
                logger.info(
                    f"Promoting existing stub Division for {raw_ocdid}"
                )
                self.promoted_stub_path = existing_path
                self.promoted_stub_id = existing.id
                self.promoted_stub = existing
                self.existing_path = None

            civicdata_source = Source(
                slug="civicdata_tech",
                source_name="civicdata.tech",
                source_url="https://docs.google.com/spreadsheets/d/139NETp-iofSoHtl_-IdSSph6xf_ePFVtR8l6KWYadSI/",
                dataset="civicdata.tech validation spreadsheet",
                source_type=SourceType.HUMAN,
                source_description="Human-researched validation data from civicdata.tech",
                **UNKNOWN.source_fields(),
            )
            identifiers = _build_census_identifiers(
                namelsad=namelsad,
                statefp=statefp,
                lsad=lsad,
                geoid=geoid,
                sldust=[
                    v.strip()
                    for v in (val_rec.get("SLDUST_list", "") or "").split("|")
                    if v.strip()
                ],
                sldlst=[
                    v.strip()
                    for v in (val_rec.get("SLDLST_list", "") or "").split("|")
                    if v.strip()
                ],
                countyfp=[
                    v.strip()
                    for v in (val_rec.get("COUNTYFP_list", "") or "").split("|")
                    if v.strip()
                ],
                county_names=[
                    v.strip()
                    for v in (val_rec.get("COUNTY_NAMES", "") or "").split("|")
                    if v.strip()
                ],
            )

            sourcing = Sourcing()
            sourcing.add("identifiers", civicdata_source)

            asof = self.req.asof_datetime
            division = Division(
                id=self.promoted_stub_id,
                ocdid=raw_ocdid,
                country="us",
                display_name=display_name,
                geometries=[],
                other_names=[],
                jurisdiction_id=division_jurisdiction_id(
                    raw_ocdid, lsad_code=lsad or None
                ),
                identifiers=identifiers,
                sourcing=sourcing,
                accurate_asof=asof,
                created_at=asof,
                updated_at=asof,
            )
            self.division = carry_timestamps(division, self.promoted_stub)

            logger.info(f"Division generated for {raw_ocdid}")
            return self.division

        except Exception:
            logger.exception(
                f"Failed to generate Division for {self.data.ocdid.raw_ocdid}",
            )
            raise

    def generate_division_stub(self, uuid: UUID) -> Division:
        """Generate a minimal stub Division when no validation match exists."""
        try:
            raw_ocdid = self.data.ocdid.raw_ocdid
            parsed = ocdid_parser(raw_ocdid)

            leaf_name = _leaf_segment_display_name(parsed)
            if leaf_name:
                display_name = leaf_name
            else:
                place = parsed.get("place", "")
                display_name = place.replace("_", " ").title() if place else "Unknown"

            if self._division_exists(raw_ocdid):
                logger.info(
                    f"Stub Division already exists for {raw_ocdid}, returning existing"
                )
                return self._load_existing_division(raw_ocdid)

            state_code = parsed.get("state", "")
            state_fips = ""
            if state_code:
                fips_list = [
                    item.get("statefps")
                    for item in self.state_lookup
                    if item.get("stateusps", "").upper() == state_code.upper()
                ]
                state_fips = str(fips_list[0]).zfill(2) if fips_list else ""

            place = parsed.get("place", "")

            stub_source = Source(
                slug="ocd_division_ids",
                source_name="ocdid_ingest",
                source_url="https://raw.githubusercontent.com/opencivicdata/ocd-division-ids/master/identifiers/country-us.csv",
                dataset="ocd-division-ids/identifiers/country-us.csv",
                source_type=SourceType.HUMAN,
                source_description="Open Civic Data Master repo",
                **CC0.source_fields(),
            )
            stub_geoid = (
                f"{state_fips}{place.zfill(5)}" if state_fips and place else ""
            )
            identifiers = _build_census_identifiers(
                namelsad=display_name,
                statefp=state_fips,
                lsad="",
                geoid=stub_geoid,
            )

            sourcing = Sourcing()
            sourcing.add("ocdid", stub_source)

            asof = self.req.asof_datetime
            self.division = Division(
                ocdid=raw_ocdid,
                country="us",
                display_name=display_name,
                geometries=[],
                other_names=[],
                jurisdiction_id=division_jurisdiction_id(raw_ocdid),
                identifiers=identifiers,
                sourcing=sourcing,
                accurate_asof=asof,
                created_at=asof,
                updated_at=asof,
            )

            logger.info(f"Stub Division generated for {raw_ocdid}")
            return self.division

        except Exception:
            logger.exception(
                f"Failed to generate stub Division for {self.data.ocdid.raw_ocdid}",
            )
            raise

    def _division_search_root(self, ocdid: str) -> Path:
        """The area tree this generator reads and writes Divisions under."""
        return resolve_area_root(ocdid, "divisions", self.output_root)

    def _find_existing_division_path(self, ocdid: str) -> Path | None:
        """Find an existing Division YAML by canonical OCD ID."""
        try:
            matches = find_ocdid_paths(ocdid, self._division_search_root(ocdid))

            if len(matches) > 1:
                raise ValueError(
                    f"Duplicate Division OCDID {ocdid}: "
                    f"{[str(path) for path in matches]}"
                )

            return matches[0] if matches else None
        except ValueError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"Error locating existing Division {ocdid}: {exc}")
            return None

    def _division_exists(self, ocdid: str) -> bool:
        return self._find_existing_division_path(ocdid) is not None

    def _load_existing_division(self, ocdid: str) -> Division:
        filepath = self._find_existing_division_path(ocdid)
        if filepath is None:
            raise FileNotFoundError(f"No existing Division found for {ocdid}")

        data = yaml.safe_load(filepath.read_text())
        division = Division.model_validate(data)
        self.division = division
        self.existing_path = filepath
        return division

    def dump_division(self, output_dir: Path | None = None) -> Path:
        """Serialize and save Division object to YAML file.

        Excludes ``metadata`` when None.
        """
        if not self.division:
            raise ValueError("Division object does not exist")

        if self.existing_path is not None:
            return self.existing_path

        geoid = find_identifier(self.division.identifiers, "geoid", "census") or ""

        try:
            filename = get_division_filename(
                self.division.display_name,
                geoid,
                self.division.id,
            )

            if output_dir is None:
                output_dir = self.output_root

            div_dir = resolve_output_dir(self.division.ocdid, "divisions", output_dir)
            div_dir.mkdir(parents=True, exist_ok=True)

            data = self.division.model_dump(mode="json", exclude_none=False)

            if data.get("metadata") is None:
                data.pop("metadata", None)

            filepath = div_dir / filename
            with open(filepath, "w") as f:
                yaml.dump(data, f, default_flow_style=False, sort_keys=False)

            # Remove an obsolete ingest-only stub, but only when the replacement
            # landed in the same tree the stub was found in. A caller that dumps
            # somewhere other than its configured output root is writing a copy,
            # and must not delete the original.
            if self.promoted_stub_path is not None:
                stub = self.promoted_stub_path.resolve()
                written_path = filepath.resolve()
                written_area_tree = resolve_area_root(
                    self.division.ocdid, "divisions", output_dir
                ).resolve()
                if stub != written_path and stub.is_relative_to(written_area_tree):
                    stub.unlink(missing_ok=True)
                    logger.info(
                        "Removed promoted stub Division",
                        extra={"path": str(stub)},
                    )

            logger.info(f"Division saved to {filepath}")
            return filepath

        except Exception:
            logger.exception("Failed to save Division to YAML")
            raise


if __name__ == "__main__":
    pass
