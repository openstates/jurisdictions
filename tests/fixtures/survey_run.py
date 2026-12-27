"""Snapshot paths of the controlled Government Units Survey fixtures.

The fixtures hold governments in Texas, California, Washington, Minnesota and
the District of Columbia, with the Census, Open Civic Data, NCES, website
check, USA.gov and .gov registry files the canonical path reads for them. The
Census state legislative district to place relationship files cover
California, Texas and Washington.
"""

from datetime import UTC, datetime
from pathlib import Path

from src.sources.government_units import GovernmentKind
from src.sources.place_legislative_districts import Chamber, place_districts_spec
from src.survey_inputs import (
    PlaceDistrictsSnapshot,
    SurveySnapshot,
    SurveySnapshotPaths,
    TigerSnapshot,
)

FIXTURES_ROOT = Path(__file__).resolve().parent

SURVEY_SHEETS = (
    ("gov_units_2026_general_purpose.csv", GovernmentKind.GENERAL_PURPOSE),
    ("gov_units_2026_school_district.csv", GovernmentKind.SCHOOL_DISTRICT),
    ("gov_units_2026_special_district.csv", GovernmentKind.SPECIAL_DISTRICT),
    (
        "gov_units_2026_dependent_school_system.csv",
        GovernmentKind.DEPENDENT_SCHOOL_SYSTEM,
    ),
    (
        "gov_units_2026_public_pension_system.csv",
        GovernmentKind.PUBLIC_PENSION_SYSTEM,
    ),
)

TIGER_LAYERS = (
    ("state", "tl_2025_us_state.csv"),
    ("county", "tl_2025_us_county.csv"),
    ("place", "tl_2025_place.csv"),
    ("consolidated_city", "tl_2025_concity.csv"),
    ("county_subdivision", "tl_2025_cousub.csv"),
    ("school_district_unified", "tl_2025_unsd.csv"),
    ("school_district_secondary", "tl_2025_scsd.csv"),
    ("school_district_elementary", "tl_2025_elsd.csv"),
    ("state_legislative_district_upper", "tl_2025_sldu.csv"),
    ("state_legislative_district_lower", "tl_2025_sldl.csv"),
)

CONTROLLED_SURVEY_PATHS = SurveySnapshotPaths(
    survey=[
        SurveySnapshot(path=FIXTURES_ROOT / "census_gus" / filename, kind=kind)
        for filename, kind in SURVEY_SHEETS
    ],
    tiger=[
        TigerSnapshot(layer=layer, path=FIXTURES_ROOT / "tiger" / filename)
        for layer, filename in TIGER_LAYERS
    ],
    ocd_master=FIXTURES_ROOT / "ocd_master" / "country-us-canonical.csv",
    place_by_county=FIXTURES_ROOT / "census_codes" / "national_place_by_county2020.txt",
    school_crosswalk=FIXTURES_ROOT / "census_school_finance" / "elsec24t_2024.csv",
    lea_directory=FIXTURES_ROOT / "nces_ccd" / "ccd_lea_029_2425_w_1a_073025.csv",
    website_checks=FIXTURES_ROOT / "website_checks" / "website_checks.csv",
    place_legislative_districts=[
        PlaceDistrictsSnapshot(
            chamber=chamber,
            path=FIXTURES_ROOT
            / "census_rel2020"
            / place_districts_spec(chamber, state_fips).filename,
        )
        for chamber in Chamber
        for state_fips in ("06", "48", "53")
    ],
    state_websites=FIXTURES_ROOT / "usagov" / "state_government_websites.csv",
    dotgov=FIXTURES_ROOT / "cisa_dotgov" / "current-full.csv",
)

# The date the installed Open States metadata release was read for the Texas
# golden records.
OPENSTATES_RETRIEVED_AT = datetime(2026, 12, 27, tzinfo=UTC)

# Rows in the five survey sheets, plus the Texas state government that the
# pension sheet names as a parent.
SURVEY_ROWS = 11 + 4 + 2 + 2 + 11
STATE_GOVERNMENTS = 1
SURVEY_RECORDS = SURVEY_ROWS + STATE_GOVERNMENTS
