---
id: sample-output-diff
type: rework-guide
owner: rework
status: active
last_updated: 2027-01-01
tags: [rework, phase-11, golden, diff]
task: "Phase 11 — Tasks 11.1–11.3 (issue #142)"
scope: "Every difference between the golden files on main, the golden files on rework/142-sample-output-migration, and what the canonical pipeline renders from the controlled fixtures, classified; the facts checked; how the golden files were produced."
---

# Sample Output Diff (Task 11.1)

## Status on 2027-01-01

**A. main → branch, rerun at 127ca0a** (`compare_trees`, records paired by
kind and `record_key`; `quarantine/` and `updated_output_for_review/` left
out):

| | main | branch |
| --- | --- | --- |
| Divisions | 6 | 20 |
| Jurisdictions | 6 | 14 |
| Organizations | 0 (nested in Jurisdictions) | 12 |
| Posts | 0 (nested in Organizations) | 21 |

283 differences: 10 records are paired, with 214 field differences, and 69
files exist on one side only. The two files only on `main` are the Marin
City Division and Jurisdiction under their old `county:marin/cdp:marin_city`
ids (#232). The 67 only on the branch are the new records listed in the
sections below, the Texas set (#298), and the records that were nested on
`main` and are now files of their own. Every paired field difference is a
row of §A or of a dated section below. No difference is unexplained.

**B. branch → pipeline.** §B below describes the pipeline as it was on
2026-12-26 and is kept as history. Since 425fa4a,
`tests/integration/golden/test_golden_pipeline_output.py` compares every
golden file with the record the survey run writes from the controlled
fixtures, field by field. Every golden record the survey run produces
matches it exactly. What it does not produce is registered in
`tests/integration/golden/gaps.py`, each entry naming the ticket of the
pipeline that will:

| Gap | Records or fields | Ticket |
| --- | --- | --- |
| ANC 1A Division, its District 1 and District 11, Jurisdiction, Organization and its 1A01 Post | 6 records | #305 (DC GIS) |
| Austin Council District 8, Seattle Council District 1 | 2 records | #304 (city GIS) |
| Marin City CDP Division | 1 record | #261 |
| Marin City CSD Jurisdiction, Board of Directors and its Director Post | 3 records | #307 (special districts) |
| Sausalito school district `identifiers.cde.cds_code` | field | #308 |
| Sausalito school district `identifiers.census.countyfp`, `county_names` | fields | #289 |
| Sausalito school district `relationships` | field | #309 |

The open decisions in §"Result" are settled: place Divisions take the
TIGER/Line `NAME` as `display_name` (98d9ef8), and file names follow the
path policy in `src/render_yaml.py` (slug of the Division `display_name`,
Jurisdiction or Organization `name`, or Organization and Post label). The
five regressions filed on 2026-12-26 (#293–#297) are implemented on this
branch; the issues stay open until it merges.

**Task 11.2** is recorded in §"Facts checked (2027-01-01)" and **Task 11.3**
in §"How the golden files were produced (2027-01-01)".

Two comparisons, both run with `compare_trees` from
`tests/integration/golden/harness.py` (records paired by kind and ocdid):

- **A. main → branch:** `tests/sample_output/` on `main` against the same
  tree on `rework/142-sample-output-migration` at the commit that adds GNIS
  ids (#286). 223 differences in 23 files.
- **B. branch → pipeline:** the branch's golden files against what
  `render_canonical_golden_fixtures` writes (Census and OCD fixture path,
  `build_canonical_models`, `write_yaml_record`). 167 differences in 22
  files.

`scripts/regenerate_sample_output.py` (dry run) reports no differences,
because its fixture objects load the checked-in YAML. It cannot show drift
between the golden files and the pipeline; comparison B does.

Classes: `STRUCTURAL`, `SOURCE_CORRECTION`, `BUG_FIX`, `TEMPORAL_UPDATE`,
`IDENTIFIER_MIGRATION`, `EXPECTED_NEW_FIELD`, `REGRESSION`.

## A. main → branch

Every difference is explained. Most are logged in
`sample_output_migration.md` §"Golden files migrated to the current
models" (2026-12-12); the rest come from gate tickets merged later, which
the plan's Phase 11 gate notes record.

| Change | Files | Class | Recorded in |
| --- | --- | --- | --- |
| `id` and filename from the current UUID5 derivation | 10 paired | `IDENTIFIER_MIGRATION` | migration §Mapping |
| Marin City Division `county:marin/cdp:marin_city` → state-level `cdp:marin_city`; the Marin City CSD Jurisdiction ocdid follows (shows as one file removed and one added for each) | 2 + 2 | `IDENTIFIER_MIGRATION` | #232 |
| Marin City Division `jurisdiction_id` `…/governing_board` → `…/special_purpose_district` | 1 | `BUG_FIX` | migration D02 |
| `last_updated` → `created_at` + `updated_at`; `deleted_at: null` added | 10 paired | `STRUCTURAL` | migration §Mapping, #226 |
| `government_identifiers` (each with `source`) → `identifiers` + per-identifier citations | 5 paired Divisions | `STRUCTURAL` | migration §Mapping |
| `sourcing` list → `{sources, fields}`; `source_url` map → scalar | 10 paired | `STRUCTURAL` | migration §Mapping |
| Source `license`, `license_url`, `credit` | 10 paired | `EXPECTED_NEW_FIELD` | #281 |
| Division `children` removed; `classification`, `relationships: []`, `reviews: []` added | 5 paired Divisions | `STRUCTURAL` | migration §Mapping |
| `valid_asof` / `valid_thru` → `valid_from` / `valid_to` | 5 paired Divisions | `STRUCTURAL` | migration §Mapping |
| Geometry `identifiers` and `source` removed; `valid_from` = series as-of date, `valid_to: null` | Sausalito, ANC 1A District 1 | `STRUCTURAL`, `BUG_FIX` | migration §"TIGER 2025 geometry validity window and release" |
| Geometry `land_area_m2` / `water_area_m2` | Sausalito (TIGER values), ANC 1A District 1 (null) | `EXPECTED_NEW_FIELD` | #276 |
| `usgs` / `gnis` identifier | Sausalito | `EXPECTED_NEW_FIELD` | #286 |
| `census` / `placefp` added | Sausalito, Tacoma | `EXPECTED_NEW_FIELD` | migration §"Follow-up value fixes" |
| Austin Council District 8: CCD `geoid`, `lsad`, `namelsad` removed; `city_of_austin` / `council_district` `8` added | 1 | `SOURCE_CORRECTION` | migration D10 |
| Jurisdiction `term` → one Organization (`total_seats`, `term_rules`, cited in its own sourcing); `legislative_sessions: {}` removed | 5 Jurisdictions | `STRUCTURAL`, `EXPECTED_NEW_FIELD` | migration §Mapping, §"Values added" |
| Jurisdiction `administrative_levels: [locality]` | 5 | `EXPECTED_NEW_FIELD` | #236 |
| Jurisdiction `contact_details`, `display_name`, `governing_charter`, `identifiers`, `other_names`, `relationships`, `reviews`, `valid_from`, `valid_to` written empty or null | 5 | `STRUCTURAL` | current Jurisdiction model |
| `metadata.urls[].description: null` | 5 | `STRUCTURAL` | current model |
| ANC 1A `metadata.mailing_address` / `official_website` → the Organization's address contact and `url` | 1 | `STRUCTURAL` | migration §"Values added" |
| Austin Jurisdiction `url` gains a trailing slash | 1 | `STRUCTURAL` | migration §"Austin Jurisdiction url trailing slash" |
| New Divisions: Austin TX, Seattle, ANC 1A, Marin County, Austin MN, Austin township MN, the school district, ANC 1A District 11 | 8 | `EXPECTED_NEW_FIELD` (new records) | migration §"Golden Divisions added for disambiguation" |
| New quarantine record `quarantine/test/dc/local/anc_1a_district_1.yaml` | 1 | `EXPECTED_NEW_FIELD` (new record) | `golden_harness.md` §1 |

## B. branch → pipeline

The pipeline renders six records: Sausalito, Tacoma, and the District of
Columbia (a Division and a Jurisdiction each). It quarantines Austin TX
(176394) and Seattle (184255) and resolves everything else. The other
golden records come from no pipeline path today.

### Records the pipeline does not produce

| Golden record | Why |
| --- | --- |
| Austin TX and Seattle Divisions and Jurisdictions | Quarantined `not_in_canonical_corpus`: `tests/fixtures/ocd_master/country-us.csv` has no `place:austin` or `place:seattle` row, only their council districts. A fixture gap; the real OCD roster has both. `test_golden_canonical_path.py` pins the quarantine. |
| Marin City Division and Marin City CSD Jurisdiction | The fixture path builds municipal governments only; the CSD is a special district. |
| Marin County, the school district, Austin MN, Austin township MN | Not in the government fixtures. |
| Austin Council District 8, Seattle Council District 1 | No council-district path; the golden files were researched by hand. |
| ANC 1A, its District 1 and District 11, ANC 1A Jurisdiction | DCGIS and DC sources; not a Census pipeline path. |

The pipeline's District of Columbia Division (`district:dc`) and
Jurisdiction (`district:dc/government`, name `CITY OF WASHINGTON DC`) have
no golden counterpart.

### Sausalito and Tacoma, field by field

| Difference | Class | Note |
| --- | --- | --- |
| Filename slug: `sausalito_city_…`, `city_of_sausalito_…`, `tacoma_city_…`, `city_of_tacoma_…` against `sausalito_…`, `sausalito_city_government_…` | `STRUCTURAL` | `write_yaml_record` slugs the Division `display_name` and Jurisdiction `name`; the golden names were chosen by hand. Ids match. Inventory §3.9–§3.10 left the canonical slug to Phase 11. |
| `accurate_asof`, `created_at`, `updated_at` = snapshot retrieval dates (2026-09-19, 2026-09-23) | `TEMPORAL_UPDATE` | Golden dates are the original research dates. |
| Division `display_name` `Sausalito city` / `Tacoma city`; the short name moves to `other_names` | `SOURCE_CORRECTION` (decision) | The pipeline uses the OCD roster name, which is `Sausalito city`. The golden files use the short name. |
| Division identifiers `geoidfq`, `classfp`, `mtfcc`, `funcstat` added | `EXPECTED_NEW_FIELD` | From TIGER/Line. |
| Division identifier `namelsad` absent; its value is in `other_names` | `STRUCTURAL` | The pipeline does not write `namelsad` as an identifier. |
| Division `sldust` / `sldlst` absent | `REGRESSION` (decision) | Golden values come from the civicdata.tech validation sheet. The pipeline writes no state legislative district codes on a place. Whether they belong on the Division or as relationships to the district Divisions (#273) is undecided. |
| Identifier order (`geoid` first in the pipeline, `namelsad` first in the golden files) | `STRUCTURAL` | Lists compare by position, so every entry after the first reports. |
| Tacoma `usgs` / `gnis` `02412025` | `EXPECTED_NEW_FIELD` | The Tacoma golden file is in the older format and was not given GNIS. |
| Tacoma geometry (TIGER place, area, window) | `BUG_FIX` | The golden Tacoma has `geometries: []`. |
| Division `metadata.population` (Government Units Survey 2024: 7,075 and 228,202) | `EXPECTED_NEW_FIELD` | #215. |
| Census identifiers cited to the TIGER/Line, FIPS place-by-county, and TIGER county snapshots instead of civicdata.tech | `SOURCE_CORRECTION` | Snapshot sources carry dataset, release, and dates. Their sourcing keys are long (`census_tiger_line_tiger_line_shapefiles_place_attribute_table_excerpt_of_…`): a readability finding. |
| `jurisdiction_id` cited to the Government Units Survey | `EXPECTED_NEW_FIELD` | |
| Jurisdiction `name` `CITY OF SAUSALITO` / `CITY OF TACOMA` | `REGRESSION` | Raw Government Units Survey casing. Golden at the time: `Sausalito City Government`, `Tacoma City Government`; both are `City of …` since #293. |
| Jurisdiction `url` `http://www.ci.sausalito.ca.us/`, `http://www.cityoftacoma.org/` | `REGRESSION` | The survey's website field is out of date; golden values are the current official sites. Austin's survey value `http://www.w.austintexas.gov` is malformed. |
| Jurisdiction `organizations` empty | `REGRESSION` | `resolve_organizations` returns none yet (plan Phase 11 gate note). |
| Jurisdiction `metadata.urls` absent | `REGRESSION` | No pipeline source for people and meeting pages. |
| Jurisdiction `feature_flags: [identifiers, sourcing, url]` | `EXPECTED_NEW_FIELD` | #210 baseline; the golden files carry none. |
| Jurisdiction `census` / `gus_pid` | `EXPECTED_NEW_FIELD` | |
| `name`, `classification`, `administrative_levels`, `url` cited to the Government Units Survey | `SOURCE_CORRECTION` | |

## Result

- **A:** zero unexplained differences.
- **B:** every difference is explained. Seven are `REGRESSION`s or need a
  decision: the place display name, `sldust` / `sldlst`, the Jurisdiction
  name, the Jurisdiction URL, organizations, `metadata.urls`, and the
  filename slug. Regenerating the golden files from pipeline output today
  would drop researched content (organizations, official URLs, readable
  names) and leave sixteen of the twenty golden Division and Jurisdiction records with no producer.

## Decision (2026-12-26)

The maintainer kept the golden files as the target: pipeline output must
converge on them, and they are not regenerated from it. The regressions
are filed:

| Difference | Issue |
| --- | --- |
| Jurisdiction `name` in survey capitals | #293 |
| Jurisdiction `url` from the survey's out-of-date website field | #294 |
| No governing-body Organization | #295 |
| No `metadata.urls` | #296 |
| No `sldust` / `sldlst` on place Divisions | #297 |

The place display name and the filename slug stay open as decisions.

## Texas golden set (2026-12-26, #298)

Eight records were added, one per government level around Austin. Each is
the canonical path's output from the controlled fixtures, with the
researched corrections below, and the maintainer approved them before they
were written. `tests/integration/golden/test_golden_texas.py` compares each
one with the pipeline's record. A comparison expected to fail is marked
`xfail(strict=True)` and names its issue.

Fixture additions: the Texas rows in
`tests/fixtures/ocd_master/country-us-canonical.csv` (state, Travis County,
Austin ISD, Austin, `sldu:14`, `sldl:49`); TIGER SLDU and SLDL excerpts
(`tl_2025_sldu.csv`, `tl_2025_sldl.csv`); and the Employees Retirement
System row in the pension-system sheet, which names the State of Texas
(227541) as its parent. The Government Units Survey has no state government
rows, so the state record is built from that parent reference.

Austin TX (176394) now verifies on the canonical path, because the roster
fixture has its `place:austin` row. Seattle (184255) is still quarantined.
The Austin city Division and Jurisdiction differ from their golden files
only as recorded in §B and the Decision table above.

| Golden record | Pipeline | Corrected in the golden file (source) | Comparison |
| --- | --- | --- | --- |
| `state:tx` Division | state path (`state_governments`, `build_state_models`) | none | passes |
| `state:tx/government` Jurisdiction, with the Texas Legislature, Senate, House and the SD 14 / HD 49 Posts (Open States) | state path | `name` `TEXAS` → `State of Texas` (texas.gov; the pipeline writes it since #293); `url` empty but cited → `https://www.texas.gov/` (texas.gov); since #294 the pipeline leaves it empty and uncited | xfail #303 |
| `sldu:14` Division | state path, TIGER SLDU | none | passes |
| `sldl:49` Division | state path, TIGER SLDL | none | passes |
| `county:travis` Division | county path | none | passes |
| `county:travis/government` Jurisdiction | county path | `name` `COUNTY OF TRAVIS` → `Travis County` (TIGER county `NAMELSAD`; the survey name in `other_names`; the pipeline writes both since #293); `url` `http://www.co.travis.tx.us/` (redirects) → `https://www.traviscountytx.gov/` (the pipeline writes it since #294, cited to the survey and the website check) | passes |
| `county:travis/school_district:austin_isd` Division | school district path; verified by the roster's `census_geoid` (#300) | `display_name` `austin isd` → `Austin Independent School District` (TIGER UNSD `NAME`); the pipeline writes it since #301 | passes |
| `…/school_district:austin_isd/school_system` Jurisdiction | school district path | `name` `AUSTIN IND SCH DIST 901` → `Austin Independent School District` (TIGER UNSD `NAME`; the survey name in `other_names`; the pipeline writes both since #293); `url` `http://www.austin.isd.tenet.edu/` (does not resolve) → `https://www.austinisd.org/` (the pipeline writes it since #294 from the NCES LEA directory, cited to the directory and the website check) | passes |

The school district Division and Jurisdiction were first previewed by
matching the roster's `census_geoid` (4808940) to the TIGER GEOID by hand.
Since #300 the pipeline makes that match. Since #301 the Division matches its
golden file. Since #293 the three Texas Jurisdictions, and their file paths,
match their golden files except for `url` (#294). Since #294 the Travis
County and Austin ISD Jurisdictions match in full; the state Jurisdiction
differs only in `url` (#303).

### Jurisdiction names (2026-12-26, #293)

The maintainer approved the readable-name rule (`src/jurisdiction_names.py`,
`docs/modeling_conventions.md`) and these golden changes: the Travis County
and Austin ISD Jurisdictions cite `name` to TIGER and keep the survey name in
`other_names`; Sausalito, Tacoma and Seattle are renamed `City of …`; and the
Marin City Jurisdiction is renamed from `… Governing Board` (the governing
body is an Organization) to `Marin City Community Services District`, the
name on the district's own site. Each renamed file's path follows its name.

### Jurisdiction websites (2026-12-27, #294)

The maintainer approved writing `url` only from a website check that loads
(`src/sources/website_checks.py`, `src/jurisdiction_websites.py`), with a
school district's listed address taken from the NCES LEA directory
(`src/sources/nces_lea_directory.py`). Fixtures: a three-row excerpt of the
2024-25 LEA directory (`tests/fixtures/nces_ccd/`) and one recorded check run
of the eight listed addresses in the fixtures, made 2026-12-27 06:09:52 UTC
(`tests/fixtures/website_checks/website_checks.csv`). The Travis County and
Austin ISD golden Jurisdictions keep their `url` values; each is now cited to
the source that listed the address and to the check, and the hand-researched
website sources nothing cited any longer were removed.

The recorded run: Travis County's survey address redirects to
`https://www.traviscountytx.gov/`; Austin ISD's NCES address to
`https://www.austinisd.org/`; Tacoma's to `https://tacoma.gov/` (a second run
timed out); Sausalito's old domain still loads at `http://www.ci.sausalito.ca.us/`;
Seattle's returns 403; Austin city's and Austin ISD's survey hosts do not
resolve. These are recorded on #303.

Not in this set: the Commissioners Court and the Board of Trustees (#295);
the congressional district, Railroad Commission, Supreme Court and District
Attorney (#299).

Gaps found: no `src` loader for the school finance crosswalk (PID6 → NCES
id), which the harness reads from `elsec24t_2024.csv`, and no `src` caller of
`build_state_models`; the harness is the only one.

### Governing bodies (2026-12-27, #295)

The Government Units Survey has no governing-body columns. The maintainer
approved a curated source, `config/governing_bodies.yaml`
(`src/sources/governing_bodies.py`, written by `src/organizations.py`): one
entry per body, each source with a retrieval date, every written field cited
to every source of the entry, and the Organization dated by its latest
source. Entries: the Sausalito and Tacoma city councils.
`tests/integration/golden/test_golden_governing_bodies.py` compares the
pipeline's `organizations` with each golden Jurisdiction's; both pass.

Sources read 2026-12-27:

- Tacoma: the City Charter (revised 11/2024) §2.1, "the Mayor and eight (8)
  Council Members … for like terms of four years", and §2.3.5, "No person
  shall be allowed to serve on the Council for more than ten (10) consecutive
  years"; the council page, "a Mayor and eight Council Members (five
  Councilmanic districts and three at-large) elected to serve four-year
  terms". The golden `term_rules` stand.
- Sausalito: the golden source (`/city-government`) does not state the
  council's makeup. The council page (`/government/city_council/index.php`)
  does: "consisting of five members", "elected at-large on a non-partisan
  basis for a four-year term", "staggered", and "the Council elects one of
  the councilmembers to serve as mayor and one councilmember to serve as vice
  mayor". No Sausalito page read says "general law city" or "council-manager",
  so `term_rules` was rewritten from the council page.

Golden changes (approved; `organizations` only): both Organizations cite
`name`, `classification` and `jurisdiction_id` as well as `total_seats` and
`term_rules`; their sources carry `retrieval_date` 2026-12-27, and their
`accurate_asof`, `created_at` and `updated_at` are that date. Sausalito's
source is the council page and its `term_rules` the rewritten text.

Not yet listed: Austin City Council, ANC 1A, the Marin City CSD Board of
Directors, the Travis County Commissioners Court and the Austin ISD Board of
Trustees. Each needs a researched entry; the Travis County and Austin ISD
golden files would change with theirs.

### People and meetings pages (2026-12-27, #296)

No published list ties a government's roster or meeting calendar to an
identifier the pipeline holds (Legistar and Civic Band list clients by name).
The maintainer approved a curated source, `config/jurisdiction_urls.yaml`
(`src/sources/jurisdiction_urls.py`): each page cited to its own source with
a retrieval date, written to `metadata.urls` in file order and cited under
`metadata.urls` only. Entries: Sausalito and Tacoma.
`tests/integration/golden/test_golden_jurisdiction_urls.py` compares
`metadata` and the sources cited for `metadata.urls`; both pass.

Checked 2026-12-27: Tacoma's golden pages are live (the council page lists the
Mayor and Council Members; the Legistar calendar lists council meetings).
Sausalito's golden pages (`/city-government/city-council/…`) return 200 but
serve an empty placeholder ("No pagebuilder data."); the current pages are
`/government/city_council/index.php` and `…/meetings_and_agendas.php`.

Golden changes (approved; `metadata` and its citations only): Sausalito's two
URLs move to the current pages, cited to two dated page sources, and the
`metadata` citation is dropped; Tacoma's URLs are unchanged and are now cited
to the council page and the Legistar calendar.

Not yet listed: Austin, Seattle, ANC 1A, Marin City. A page that turns into a
placeholder still returns 200, so re-checking listed pages needs a content
check, not only a website check.

Superseded on 2026-12-30: the pages moved from the Jurisdiction to its
Organization (see below), and `config/jurisdiction_urls.yaml` was replaced by
the `urls` of each entry in `config/governing_bodies.yaml`.

## Changes from 2026-12-27 to 2027-01-01

Each change below was approved by the maintainer before the golden files
were written, and each is covered by a passing golden comparison.

| Change | Records | Class | Commit or issue |
| --- | --- | --- | --- |
| Governing bodies listed for Austin, Seattle, Travis County, Austin ISD, Marin City CSD and the DC Council | 6 Organizations | `EXPECTED_NEW_FIELD` (new records) | e070592, #295 |
| The survey run writes the Seattle, Marin County, Sausalito school district and Minnesota records; Seattle and Austin MN verify | 8 Divisions and Jurisdictions | `EXPECTED_NEW_FIELD` (new records) | 2e126ea, 62cff4f |
| Place Divisions named by TIGER/Line `NAME` ("Sausalito", not "Sausalito city"), the Census legal name in `other_names` | every place Division | `SOURCE_CORRECTION` | 98d9ef8 |
| Places list their state legislative districts (`census` / `sldust`, `sldlst`), cited to the Census relationship files | place Divisions | `EXPECTED_NEW_FIELD` | 98d9ef8, #297 |
| Jurisdiction `url` from researched, USA.gov and checked sources; a researched website the survey already lists is skipped | Jurisdictions | `SOURCE_CORRECTION` | e59d0a6, bf08d3d, #294 |
| Every Source keyed by a required `slug` | every record | `STRUCTURAL` | 0a9bb2f, 83ea3ed |
| Researched Division names (`config/division_names.yaml`) listed after the TIGER names in `other_names` | Sausalito school district | `EXPECTED_NEW_FIELD` | 46d0bf9 |
| School districts record the seven-digit NCES `LEAID` (`nces` / `lea`) and the state district id (`nces` / `st_leaid`) | school district Divisions | `EXPECTED_NEW_FIELD` | c47becd |
| Jurisdictions record `census` / `gus_unit_type` alongside `gus_pid` | every survey Jurisdiction | `EXPECTED_NEW_FIELD` | 317c2e4 |
| The init_migration pipeline removed; records are written only from source files | none (code) | `STRUCTURAL` | 94f5310 |
| Organizations written as their own files under `organizations/`; `Jurisdiction.organizations` removed | 12 Organizations | `STRUCTURAL` | 317c2e4, #222 |
| Member roster and meeting pages moved from `Jurisdiction.metadata.urls` to the Organization's `metadata.urls`, each cited to its own source | Organizations, Jurisdictions | `STRUCTURAL` | 317c2e4 |
| A school district whose NCES directory name differs from TIGER/Line is named by NCES: abbreviations (ISD, CISD, USD, SD, Dist) spelled out, the Arizona state code dropped, title case when NCES writes capitals; the TIGER name moves to `other_names` | Sausalito school district Division ("Sausalito Marin City") | `SOURCE_CORRECTION` | 317c2e4, #310 |
| Records carry an OCD id `ocd-<type>/<uuid>` (Organization, Post); links name OCD ids (`Post.organization_id`, `Organization.parent_id`, `Relationship.target_id`) | every Organization and Post; the Sausalito school district's relationship targets | `IDENTIFIER_MIGRATION` | a7c21ab |
| Posts written as their own files under `posts/`, from the `posts` list of each body in `config/governing_bodies.yaml`: every at-large seat, and a district seat when its Division is golden | 19 new Posts (with the two Texas Posts, 21) | `EXPECTED_NEW_FIELD` (new records) | a7c21ab |
| Output folders: `<kind>/<area>/` for an area's own records, then a folder per TIGER/Line layer (Divisions) or Government Units Survey type (Jurisdictions, Organizations, Posts), replacing `local/` | every golden file (path only) | `STRUCTURAL` | a7c21ab |
| ANC 1A Organization rebuilt from `config/governing_bodies.yaml`: cited to D.C. Code § 1-309.06 and the Office of ANCs profile; `url` https://anc1a.org/; contact details from anc1a.org; seats 1A01–1A10 | ANC 1A Organization, 1A01 Post | `SOURCE_CORRECTION` | a7c21ab |
| Austin ISD trustee district OCD ids added as overrides (`…/school_district:austin_isd/district:1`–`7`), for the district seats | config only | `EXPECTED_NEW_FIELD` | #315 |
| `JurisdictionMetadata.urls` removed; Marin City CSD no longer writes `urls: []` | Marin City CSD Jurisdiction | `STRUCTURAL` | 4aede6a |
| A school district Jurisdiction takes the same NCES name rule: "Sausalito Marin City", with the TIGER name and then the survey name in `other_names`; the file is renamed to follow the name | Sausalito school district Jurisdiction | `SOURCE_CORRECTION` | 127ca0a, #310 |

Filed while doing this work: #314 (source the Texas Legislature records from
`.gov` records instead of Open States metadata), #315 (propose the Austin ISD
trustee district ids to Open Civic Data), #316 (propose `county_subdivision`
ids for Minnesota townships to Open Civic Data; Austin township is
`county:mower/place:austin` upstream).

## Facts checked (2027-01-01)

Task 11.2: each factual value added or changed in the golden files, and the
government source it was checked against. Seat lists are cited in the golden
files to every source of their entry in `config/governing_bodies.yaml`.

| Fact | Checked against |
| --- | --- |
| Tacoma council: Mayor, Positions 1–5 by district, 6–8 at large | City Charter §2.1; the council page ("five Councilmanic districts and three at-large") |
| Sausalito council: five members at large, a mayor and vice mayor chosen from them | the council page (`/government/city_council/index.php`), read 2026-12-27 |
| Austin ISD board: District 1–7, At-Large Position 8 and 9 | austinisd.org board members page; TASB policy BBB |
| Travis County Commissioners Court: County Judge, Precinct 1–4 | Texas Constitution Art. V §§15, 18; Local Government Code ch. 81; the Commissioners Court page |
| Seattle council: Positions 1–7 by district, 8 and 9 at large | the 2013 charter amendment (King County Elections copy); seattle.gov's council district page; seattle.gov refused automated reads on 2027-01-01 (403) |
| Austin council: Mayor, District 1–10 | the City Charter (austintexas.gov); the council page, read 2026-12-27 |
| DC Council: Chairman, four at-large members, Ward 1–8 | D.C. Code § 1-204.01; dccouncil.gov councilmembers page, read 2026-12-27 |
| Marin City CSD Board of Directors: five directors | Marin LAFCO's district profile; AB 2455 (2014) and SB 135 (2005); the district's board page, read 2026-12-27 |
| ANC 1A: ten single-member districts 1A01–1A10, two-year terms | oanc.dc.gov ANC 1A profile; D.C. Code § 1-309.06 |
| ANC 1A address 1380 Harvard St NW, phone, email, website | anc1a.org (the OANC profile still lists the older 3400 11th St address) |
| Sausalito school district name | NCES CCD 2024-25 directory ("Sausalito Marin City"); the district's site ("Sausalito Marin City School District") |
| Austin ISD, Travis County, State of Texas names and websites | TIGER/Line, texas.gov, the recorded website check run (see §"Jurisdiction websites") |
| Austin township, MN is a county subdivision (TIGER `2709902926`, MTFCC G4040) | TIGER/Line 2025 county subdivisions; the OCD roster |

Facts the pipeline derives from Census, NCES and OCD files (geoids, FIPS
codes, areas, populations, LEAIDs, legislative district links) are checked by
the golden comparison against the controlled fixtures, which are excerpts of
those files.

## How the golden files were produced (2027-01-01)

Task 11.3. The maintainer's 2026-12-26 decision stands: the golden files are
the target, and the pipeline converges on them. Each golden change was shown
to the maintainer and approved before it was written, in one of two ways:

- **Records the survey run produces:** written from the survey run's output
  for the controlled fixtures, with approved corrections made in code, so
  that `test_golden_pipeline_output.py` passes with no difference. For these
  records the checked-in file is exactly what the pipeline writes, so
  regenerating them reproduces the same files.
- **Records no pipeline produces yet:** written from `config/` entries
  (governing bodies and seats) rendered by the pipeline's own models and
  writer, or researched by hand, and registered in `gaps.py` with the
  ticket that will produce them.

No separate regeneration command was added. `scripts/regenerate_sample_output.py`
still loads the checked-in YAML, so it cannot show drift; the survey-run
comparison does.
