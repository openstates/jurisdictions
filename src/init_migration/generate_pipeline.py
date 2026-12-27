"""
Orchestrator pipeline that coordinates division and jurisdiction generation.

This module accepts a `GeneratorReq` (single record) and delegates
generation work to `generate_division` and `generate_jurisdiction` modules.

Responsibilities:
- Load and cache validation CSV (singleton pattern)
- Implement fuzzy matching logic
- Orchestrate Division and Jurisdiction generation
- Handle three match outcomes (0, 1, 2+ matches)
- Track quarantine data and Jurisdiction deduplication
"""

import logging
import time
from pathlib import Path

import polars as pl
from pydantic import BaseModel

from src.init_migration.generate_division import DivGenerator
from src.init_migration.generate_jurisdiction import JurGenerator
from src.init_migration.generate_recursive import ensure_ancestor_stubs
from src.init_migration.jurisdiction_seed import (
    derive_jurisdiction_ocdid,
    infer_jurisdiction_seed,
    state_legislature_ocdid,
)
from src.init_migration.pipeline_models import (
    GeneratorReq,
    GeneratorResp,
    GeneratorStatus,
    Status,
)
from src.models.division import Division, find_identifier
from src.models.jurisdiction import Jurisdiction
from src.utils.ocdid import ocdid_parser
from src.utils.place_name import namelsad_to_display_name

# Try to import rapidfuzz, fall back to difflib if not available
try:
    from rapidfuzz import fuzz

    HAS_RAPIDFUZZ = True
except ImportError:
    import difflib

    HAS_RAPIDFUZZ = False

logger = logging.getLogger(__name__)


def _similarity(a: str, b: str) -> float:
    """Score two normalized place names on a 0-1 scale.

    token_sort_ratio, not token_set_ratio: token_set discards the tokens the two
    strings do not share, so "spokane" scores 1.0 against "spokane valley" and
    against every "* CCD" county subdivision. Sorting instead of set-differencing
    keeps multi-word names comparable without collapsing distinct places.
    """
    if HAS_RAPIDFUZZ:
        return fuzz.token_sort_ratio(a, b) / 100
    return difflib.SequenceMatcher(
        None, " ".join(sorted(a.split())), " ".join(sorted(b.split()))
    ).ratio()


_LEGISLATIVE_DISTRICT_LABELS = {
    "sldl": "State House District",
    "sldu": "State Senate District",
    "cd": "Congressional District",
}


def _district_number_label(value: str) -> str:
    """Show ``010`` as ``10`` and ``at-large`` as ``At-Large``."""
    text = str(value).strip()
    if text.isdigit():
        return str(int(text))
    return text.replace("_", " ").title()


def _state_name_for_parsed(parsed: dict) -> str:
    code = (
        parsed.get("state") or parsed.get("district") or parsed.get("territory") or ""
    ).upper()
    from src.utils.state_lookup import load_state_code_lookup

    for item in load_state_code_lookup():
        abbr = (item.get("stateusps") or item.get("stusps") or "").upper()
        if abbr == code and item.get("name"):
            return str(item["name"]).strip()
    return code.title() or "Unknown"


def legislative_district_display_name(ocdid: str) -> str | None:
    """Name an sldl, sldu, or cd division from its OCD ID.

    These ids have no validation row of their own. Returning None means the
    caller should keep using the validation lookup.
    """
    parsed = ocdid_parser(ocdid)
    kind = next(
        (key for key in _LEGISLATIVE_DISTRICT_LABELS if parsed.get(key)), None
    )
    if kind is None:
        return None
    return (
        f"{_state_name_for_parsed(parsed)} "
        f"{_LEGISLATIVE_DISTRICT_LABELS[kind]} "
        f"{_district_number_label(parsed[kind])}"
    )


def apply_legislative_district_identity(division: Division) -> None:
    """Keep a legislative district from inheriting the state's census identity.

    Census GEOIDs for SLDL/SLDU are not wired up yet. Leaving the state's
    geoid, statefp, and name on the district is worse than omitting them.
    """
    name = legislative_district_display_name(division.ocdid)
    if name is None:
        return
    division.display_name = name
    division.government_identifiers = []


def _ocdid_slug_to_name(slug: str) -> str:
    """Turn an OCDid path segment back into a place name.

    OCDid segments are slugs ("oak_harbor"); validation names are plain text
    ("oak harbor").
    """
    return slug.replace("_", " ").strip().lower()


# Fuzzy matching threshold (0-1 scale, 0.85 = 85% match required). Only reached
# when no exact normalized-name match exists, so it never decides a common case.
FUZZY_MATCH_THRESHOLD = 0.85

# Filename pattern constants
DIVISION_FILENAME_PATTERN = "{display_name}_{uuid}.yaml"
JURISDICTION_FILENAME_PATTERN = "{name}_{uuid}.yaml"

# Output directory constants — base dir only. dump_division()/dump_jurisdiction()
# append the "divisions"/"jurisdictions" segment themselves, so do NOT repeat it
# here or the path becomes divisions/divisions/<state>/local.
DIVISION_OUTPUT_DIR = "."
JURISDICTION_OUTPUT_DIR = "."


class NoMatch(BaseModel):
    """Tracks records that did not match during pipeline processing."""

    model_config = {"arbitrary_types_allowed": True}
    validation_no_ocdid_div: pl.DataFrame = (
        pl.DataFrame()
    )  # Validation records with no matching OCD ID
    ocdid_no_validation_div: list[
        dict
    ] = []  # OCDids with no matching validation record or multiple matches


class GeneratePipeline:
    """Orchestrator that coordinates Division and Jurisdiction generation.

    Responsibilities:
    - Load and normalize validation CSV (singleton pattern per instance)
    - Implement fuzzy matching between OCDids and validation records
    - Orchestrate Division and Jurisdiction generation
    - Handle three match outcomes (0 matches, 1 match, 2+ matches)
    - Track quarantine data for researcher review
    - Deduplicate Jurisdictions across multiple Divisions
    """

    def __init__(
        self,
        req: GeneratorReq,
        division_output_dir: str | Path = DIVISION_OUTPUT_DIR,
        jurisdiction_output_dir: str | Path = JURISDICTION_OUTPUT_DIR,
        validation_df: pl.DataFrame | None = None,
        checked_ancestors: set[str] | None = None,
    ) -> None:
        """Initialize the Pipeline with request data and load validation CSV.

        Args:
            req: GeneratorReq object containing OCDid, UUID, flags, and validation data filepath
            division_output_dir: Directory for generated Division YAML files
            jurisdiction_output_dir: Directory for generated Jurisdiction YAML files
            validation_df: Frame from load_validation_data(). When None, the
                validation CSVs named in req are loaded and normalized here.
            checked_ancestors: Run-wide set of ancestor OCD IDs whose stubs were
                already ensured, shared across pipelines so each is checked once.
        """
        self.req = req
        self.data = req.data
        self.uuid = self.data.uuid
        self.validation_data_division_filepath = req.validation_data_division_filepath
        self.validation_data_states_filepath = req.validation_data_states_filepath
        self.validation_data_counties_filepath = req.validation_data_counties_filepath
        self.asof_datetime = req.asof_datetime
        self.division_output_dir = Path(division_output_dir)
        self.jurisdiction_output_dir = Path(jurisdiction_output_dir)

        # OCDid is already parsed as OCDIdParsed from Stage 1
        self.parsed_ocdid = self.data.ocdid

        # Initialize generated objects
        self.division: Division | None = None
        self.jurisdiction: Jurisdiction | None = None

        # Initialize quarantine and tracking
        self.quarantine = NoMatch()
        self.created_jurisdictions: set[str] = (
            set()
        )  # Track jurisdiction ocd_ids already created

        self.checked_ancestors = checked_ancestors

        # A multi-record run loads the validation frame once and passes it in.
        if validation_df is None:
            validation_df = load_validation_data(
                self.validation_data_division_filepath,
                self.validation_data_states_filepath,
                self.validation_data_counties_filepath,
            )
        self.validation_df: pl.DataFrame = validation_df

        logger.info(
            f"Pipeline initialized for OCDid: {self.data.ocdid.raw_ocdid}",
            extra={"uuid": str(self.uuid)},
        )

    @staticmethod
    def _load_validation_csv(
        division_filepath: str, states_filepath: str, counties_filepath: str
    ) -> pl.DataFrame:
        """Load the Divisions, States, and Counties validation tabs into one frame.

        The three tabs share a schema, so concatenating them yields a single frame
        covering the place, state, and county layers.

        Returns:
            Polars DataFrame with all validation records from all three tabs

        Raises:
            ValueError: If any CSV cannot be loaded
        """
        frames = []
        for label, filepath in (
            ("divisions", division_filepath),
            ("states", states_filepath),
            ("counties", counties_filepath),
        ):
            try:
                df = pl.read_csv(filepath, infer_schema_length=0)
            except Exception as e:
                raise ValueError(
                    f"Cannot load {label} validation CSV: {filepath}"
                ) from e
            logger.info(f"Loaded {label} validation CSV: {df.shape[0]} rows")
            frames.append(df)

        unified_df = pl.concat(frames)
        logger.info(f"Unified validation data: {unified_df.shape[0]} rows")
        return unified_df

    @staticmethod
    def _normalize_validation_data(validation_df: pl.DataFrame) -> pl.DataFrame:
        """Normalize validation data by adding normalized place names.

        Uses place_name.py to strip LSAD from NAMELSAD, adds lowercase normalized column
        for fuzzy matching.

        Returns:
            Updated Polars DataFrame with normalized place name column
        """
        try:
            # Add normalized place name column (lowercase, LSAD stripped). The LSAD
            # column drives affix removal by table lookup; fall back to regex-only
            # stripping when the source CSV omits it.
            if "LSAD" in validation_df.columns:
                name_expr = pl.struct(["NAMELSAD", "LSAD"]).map_elements(
                    lambda row: (
                        namelsad_to_display_name(row["NAMELSAD"], row["LSAD"]).lower()
                        if row["NAMELSAD"]
                        else ""
                    ),
                    return_dtype=pl.Utf8,
                )
            else:
                name_expr = pl.col("NAMELSAD").map_elements(
                    lambda x: namelsad_to_display_name(x).lower() if x else "",
                    return_dtype=pl.Utf8,
                )

            df = validation_df.with_columns(name_expr.alias("normalized_place_name"))
            logger.info("Normalized validation data with place names")
            return df
        except Exception:
            logger.exception("Failed to normalize validation data")
            raise ValueError("Cannot normalize validation data")

    def find_matches(self, ocdid: str) -> pl.DataFrame:
        """Find matching validation records for a given OCDid using fuzzy matching.

        Args:
            ocdid: The OCD division ID to match (e.g., 'ocd-division/country:us/state:ca/place:sausalito')

        Returns:
            Polars DataFrame with 0, 1, or 2+ matching validation records
        """
        try:
            # Parse the OCDid. The deepest segment present decides which Census
            # layer the record has to come from, and which name to match on.
            parsed = ocdid_parser(ocdid)  # Returns dict
            # sldl/sldu/cd have no validation rows. Falling through matches the
            # state row and copies the state's name, GEOID, and statefp.
            district_name = legislative_district_display_name(ocdid)
            if district_name:
                logger.info(
                    f"No census row for legislative district {ocdid}; "
                    f"using {district_name!r}"
                )
                return pl.DataFrame({"NAMELSAD": [district_name]})

            state = parsed.get("state")
            place = parsed.get("place")
            county = parsed.get("county")

            if not state:
                state = parsed.get("district") or parsed.get("territory")
            if not place:
                anc = parsed.get("anc")
                council_district = parsed.get("council_district")
                if anc and council_district:
                    place = f"anc {anc} district {council_district}"
                elif anc:
                    place = f"anc {anc}"

            if not state:
                logger.debug(f"Missing state in OCDid: {ocdid}")
                return pl.DataFrame()

            state_upper = state.upper()

            # Look up the state's FIPS code and full name
            from src.utils.state_lookup import load_state_code_lookup

            state_lookup = load_state_code_lookup()
            state_records = [
                item
                for item in state_lookup
                if (item.get("stateusps") or item.get("stusps") or "").upper()
                == state_upper
            ]

            if not state_records:
                logger.warning(f"State code not found: {state_upper}")
                return pl.DataFrame()

            state_record = state_records[0]
            state_fips = str(
                state_record.get("statefps") or state_record.get("statefp") or ""
            ).zfill(2)

            # Route by segment: a `place:` id can only match a Census place row,
            # a `county:` id only a county row, and a bare state id only that
            # state's own row. A state-level id matches on the state's full name
            # because that is what the States tab carries in NAMELSAD.
            if place:
                target_layer = "place"
                target_name = _ocdid_slug_to_name(place)
            elif county:
                target_layer = "county"
                target_name = _ocdid_slug_to_name(county)
            else:
                target_layer = "state"
                target_name = (state_record.get("name") or "").strip().lower()

            if not target_name:
                logger.debug(f"No name to match against for OCDid: {ocdid}")
                return pl.DataFrame()

            # Filter validation data by state
            state_df = self.validation_df.filter(
                pl.col("STATEFP").cast(pl.Utf8).str.zfill(2) == state_fips
            )

            if state_df.is_empty():
                logger.debug(
                    f"No validation records found for state: {state_upper} (FIPS: {state_fips})"
                )
                return pl.DataFrame()

            state_df = self._filter_to_layer(state_df, target_layer)
            if state_df.is_empty():
                logger.debug(
                    f"No {target_layer}-layer records for state: {state_upper}"
                )
                return pl.DataFrame()

            candidates = [
                row
                for row in state_df.iter_rows(named=True)
                if row.get("normalized_place_name")
            ]

            # Exact normalized-name match wins outright. ~97% of names resolve here,
            # which keeps the fuzzy threshold away from near-miss pairs it gets
            # wrong (token_sort_ratio("alto", "alton") is 0.89).
            matches = [
                (row, 1.0)
                for row in candidates
                if row["normalized_place_name"] == target_name
            ]

            # Exact normalized names can collide across Census place types
            # (for example, an active city and a statistical CDP with the
            # same name). If exactly one candidate is an active
            # legal/government geography, use it. Otherwise preserve the
            # ambiguity so the caller can quarantine it.
            if len(matches) > 1 and target_layer == "place":
                active_funcstats = {"A", "B", "C", "G"}
                active_matches = [
                    match
                    for match in matches
                    if str(match[0].get("FUNCSTAT") or "").strip().upper()
                    in active_funcstats
                ]
                if len(active_matches) == 1:
                    matches = active_matches

            if not matches:
                matches = [
                    (row, score)
                    for row, score in (
                        (row, _similarity(target_name, row["normalized_place_name"]))
                        for row in candidates
                    )
                    if score >= FUZZY_MATCH_THRESHOLD
                ]

            if not matches:
                logger.debug(
                    f"No matches found for {target_layer}: {target_name} "
                    f"in state {state_upper}"
                )
                return pl.DataFrame()

            # Convert matches to DataFrame, sorted by score descending
            match_dicts = [
                m[0] for m in sorted(matches, key=lambda x: x[1], reverse=True)
            ]
            result_df = pl.DataFrame(match_dicts)
            logger.info(f"Found {len(match_dicts)} match(es) for {ocdid}")

            return result_df

        except Exception:
            logger.exception(f"Error in find_matches for {ocdid}")
            return pl.DataFrame()

    @staticmethod
    def _filter_to_layer(df: pl.DataFrame, layer: str) -> pl.DataFrame:
        """Keep only the rows belonging to one Census layer.

        The `layer` column holds the TIGER file stem the row came from, e.g.
        "tl_2025_53_place", "tl_2025_53_cousub", "tl_2025_53_county",
        "tl_2025_us_state", so the suffix names the layer.

        A CSV without a `layer` column falls back to the older PLACEFP
        heuristic for the place layer: place rows carry a PLACEFP, county
        subdivision rows leave it blank. Any other layer is passed through
        unfiltered, since there is nothing to key on.
        """
        if "layer" in df.columns:
            return df.filter(
                pl.col("layer")
                .cast(pl.Utf8)
                .fill_null("")
                .str.strip_chars()
                .str.ends_with(f"_{layer}")
            )
        if layer == "place" and "PLACEFP" in df.columns:
            return df.filter(
                pl.col("PLACEFP").cast(pl.Utf8).fill_null("").str.strip_chars() != ""
            )
        return df

    def _state_display_name(self, ocdid: str) -> str:
        """Full state name for a division OCD ID, from the state code lookup."""
        parsed = ocdid_parser(ocdid)
        code = (
            parsed.get("state")
            or parsed.get("district")
            or parsed.get("territory")
            or ""
        ).upper()
        from src.utils.state_lookup import load_state_code_lookup

        for item in load_state_code_lookup():
            abbr = (item.get("stateusps") or item.get("stusps") or "").upper()
            if abbr == code and item.get("name"):
                return str(item["name"]).strip()
        return code.title() or "Unknown"

    def _ensure_state_legislature(self, division: Division) -> str | None:
        """Write the one legislature Jurisdiction for this division's state.

        The jurisdiction hangs off the state division
        (``ocd-jurisdiction/country:us/state:wy/legislature``), not off an
        ``sldl``, ``sldu``, or ``cd`` division. Congressional districts and
        local divisions ensure nothing. An existing legislature, on disk or
        already recorded in this run, is left as it is.
        """
        jur_ocdid = state_legislature_ocdid(division.ocdid)
        if not jur_ocdid or self.jurisdiction_exists(jur_ocdid):
            return None

        state_division_ocdid = jur_ocdid.replace(
            "ocd-jurisdiction/", "ocd-division/", 1
        ).rsplit("/", 1)[0]
        if division.ocdid == state_division_ocdid:
            source_division = division
        else:
            source_division = Division(
                ocdid=state_division_ocdid,
                country="us",
                display_name=self._state_display_name(division.ocdid),
                jurisdiction_id=jur_ocdid,
            )

        jur_gen = JurGenerator(
            self.req,
            division=source_division,
            output_root=self.jurisdiction_output_dir,
        )
        created = jur_gen.generate_jurisdiction(
            division=source_division,
            uuid=self.uuid,
            classification="legislature",
        )
        if created is None:
            return None
        path = str(
            jur_gen.dump_jurisdiction(output_dir=self.jurisdiction_output_dir)
        )
        self.created_jurisdictions.add(jur_ocdid)
        if jur_gen.existing_path is None:
            logger.info(f"State legislature ensured: {jur_ocdid}")
        return path

    def jurisdiction_exists(self, jurisdiction_ocdid: str) -> bool:
        """Check if a Jurisdiction with this ocd_id has already been created.

        Args:
            jurisdiction_ocdid: The derived jurisdiction ocd_id

        Returns:
            True if Jurisdiction already exists, False otherwise
        """
        return jurisdiction_ocdid in self.created_jurisdictions

    async def run(self) -> GeneratorResp:
        """Run the pipeline: find matches, generate Division, then Jurisdiction.

        Returns:
            GeneratorResp with Division/Jurisdiction objects, status, and file paths
        """
        response = GeneratorResp(
            data=self.data,
            status=GeneratorStatus(status=Status.SUCCESS),
            division_path=None,
            jurisdiction_path=None,
        )

        try:
            matches_df = self.find_matches(self.data.ocdid.raw_ocdid)
            match_count = len(matches_df)
            logger.info(
                f"Matching result for {self.data.ocdid.raw_ocdid}: {match_count} match(es)"
            )
            # Handle match outcomes
            if matches_df.is_empty():
                logger.info(
                    f"No matches found for {self.data.ocdid.raw_ocdid}, creating stub Division"
                )
                div_gen = DivGenerator(self.req, output_root=self.division_output_dir)
                self.division = div_gen.generate_division_stub(uuid=self.uuid)
                if self.division:
                    response.division_path = str(
                        div_gen.dump_division(output_dir=self.division_output_dir)
                    )
                self.quarantine.ocdid_no_validation_div.append(
                    {
                        "ocdid": self.data.ocdid.raw_ocdid,
                        "reason": "no_validation_match",
                        "matched_records": [],
                    }
                )
                response.status = GeneratorStatus(
                    status=Status.PARTIAL, error="No validation match found"
                )
                return response

            if match_count > 1:
                logger.warning(
                    f"Multiple matches found for {self.data.ocdid.raw_ocdid}, flagging for review"
                )
                div_gen = DivGenerator(self.req, output_root=self.division_output_dir)
                self.division = div_gen.generate_division_stub(uuid=self.uuid)
                if self.division and self.division.ocdid:
                    response.division_path = str(
                        div_gen.dump_division(output_dir=self.division_output_dir)
                    )
                matched_records = [
                    dict(row) for row in matches_df.iter_rows(named=True)
                ]
                self.quarantine.ocdid_no_validation_div.append(
                    {
                        "ocdid": self.data.ocdid.raw_ocdid,
                        "reason": "multiple_matches",
                        "matched_records": matched_records,
                        "match_count": match_count,
                    }
                )
                response.status = GeneratorStatus(
                    status=Status.PARTIAL,
                    error=f"Multiple matches ({match_count}) found, flagged for review",
                )
                return response

            # Handle successful match (exact or fuzzy)
            matched_row = matches_df.row(0, named=True)

            # Generate full Division from the matched validation record
            div_gen = DivGenerator(self.req, output_root=self.division_output_dir)
            self.division = div_gen.generate_division(
                val_rec=matched_row, uuid=self.uuid
            )
            if self.division is not None:
                apply_legislative_district_identity(self.division)
            if self.division:
                response.division_path = str(
                    div_gen.dump_division(output_dir=self.division_output_dir)
                )
            # Determine whether and what kind of Jurisdiction to create (issue #41)
            if self.division:
                seed = infer_jurisdiction_seed(
                    ocdid=self.division.ocdid,
                    lsad_code=find_identifier(
                        self.division.government_identifiers, "lsad"
                    ),
                )
                if seed.has_jurisdiction:
                    classification = seed.classification or "government"
                    jurisdiction_ocdid = derive_jurisdiction_ocdid(
                        self.division.ocdid, classification
                    )
                    if not self.jurisdiction_exists(jurisdiction_ocdid):
                        jur_gen = JurGenerator(
                            self.req,
                            division=self.division,
                            output_root=self.jurisdiction_output_dir,
                        )
                        self.jurisdiction = jur_gen.generate_jurisdiction(
                            division=self.division,
                            uuid=self.uuid,
                            classification=classification,
                        )
                        if self.jurisdiction:
                            response.jurisdiction_path = str(
                                jur_gen.dump_jurisdiction(
                                    output_dir=self.jurisdiction_output_dir
                                )
                            )
                            self.created_jurisdictions.add(jurisdiction_ocdid)
                            logger.info(f"Jurisdiction created: {jurisdiction_ocdid}")
                    else:
                        logger.info(
                            f"Jurisdiction already exists: {jurisdiction_ocdid}"
                        )
                else:
                    logger.info(
                        f"No jurisdiction created for {self.division.ocdid}: {seed.reason}"
                    )

                legislature_path = self._ensure_state_legislature(self.division)
                if response.jurisdiction_path is None and legislature_path:
                    response.jurisdiction_path = legislature_path

            response.status = GeneratorStatus(status=Status.SUCCESS)

            # Ensure placeholder stubs exist for every ancestor level (state, county,
            # etc.) before processing the leaf.  Failures here are non-fatal so that
            # a transient I/O error does not abort the main generation work.
            ancestor_start = time.perf_counter()
            ancestor_results = ensure_ancestor_stubs(
                self.data.ocdid,
                self.division_output_dir,
                self.jurisdiction_output_dir,
                checked_ancestors=self.checked_ancestors,
            )
            logger.info(
                "Ancestor stub check complete",
                extra={
                    "elapsed_sec": round(time.perf_counter() - ancestor_start, 3),
                    "ocdid": self.data.ocdid.raw_ocdid,
                    "ancestor_count": len(ancestor_results),
                    "generated": sum(
                        1 for r in ancestor_results if r["action"] == "created"
                    ),
                },
            )
            return response

        except Exception as e:
            logger.exception(f"Pipeline failed for {self.data.ocdid.raw_ocdid}")
            response.status = GeneratorStatus(status=Status.FAILED, error=str(e))
            return response

    def save_quarantine_data(self, output_dir: Path | None = None) -> None:
        """Save quarantine data to CSV files for researcher review.

        Args:
            output_dir: Directory to save quarantine files (default: current directory)
        """
        if output_dir is None:
            output_dir = Path(".")

        try:
            # Filename with timestamp
            timestamp = self.asof_datetime.isoformat()

            # Save validation records with no OCD ID match
            if not self.quarantine.validation_no_ocdid_div.is_empty():
                filepath = output_dir / f"validation_no_ocdid_asof_{timestamp}.csv"
                self.quarantine.validation_no_ocdid_div.write_csv(filepath)
                logger.info(f"Saved validation_no_ocdid records to {filepath}")

            # Save OCDids with no validation match or multiple matches
            if self.quarantine.ocdid_no_validation_div:
                # Denormalize to separate rows for researcher-friendly CSV
                ocdid_records = []
                for entry in self.quarantine.ocdid_no_validation_div:
                    ocdid = entry["ocdid"]
                    reason = entry["reason"]
                    matched_records = entry.get("matched_records", [])

                    if reason == "no_validation_match":
                        ocdid_records.append(
                            {"ocdid": ocdid, "reason": reason, "matched_count": 0}
                        )
                    else:  # multiple_matches
                        match_count = entry.get("match_count", len(matched_records))
                        if matched_records:
                            for i, record in enumerate(matched_records):
                                ocdid_records.append(
                                    {
                                        "ocdid": ocdid,
                                        "reason": reason,
                                        "matched_count": match_count,
                                        "match_number": i + 1,
                                        "matched_ocdid": record.get(
                                            "division_ocdid", ""
                                        ),
                                        "matched_name": record.get("NAMELSAD", ""),
                                        "matched_geoid": record.get("GEOID_Census", ""),
                                    }
                                )
                        else:
                            ocdid_records.append(
                                {
                                    "ocdid": ocdid,
                                    "reason": reason,
                                    "matched_count": match_count,
                                }
                            )

                ocdid_df = pl.DataFrame(ocdid_records)
                filepath = output_dir / f"ocdid_no_validation_asof_{timestamp}.csv"
                ocdid_df.write_csv(filepath)
                logger.info(f"Saved ocdid_no_validation records to {filepath}")

        except Exception:
            logger.exception("Failed to save quarantine data")


def load_validation_data(
    division_filepath: str, states_filepath: str, counties_filepath: str
) -> pl.DataFrame:
    """Load the three validation CSVs and normalize them into one frame.

    The frame depends only on the file paths, so a run over many records
    builds it once and passes it to every GeneratePipeline.
    """
    return GeneratePipeline._normalize_validation_data(
        GeneratePipeline._load_validation_csv(
            division_filepath, states_filepath, counties_filepath
        )
    )
