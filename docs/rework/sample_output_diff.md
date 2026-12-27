---
id: sample-output-diff
type: rework-guide
owner: rework
status: active
last_updated: 2026-12-26
tags: [rework, phase-11, golden, diff]
task: "Phase 11 — Task 11.1 (issue #142)"
scope: "Every difference between the golden files on main, the golden files on rework/142-sample-output-migration, and what the canonical pipeline renders from the controlled fixtures, classified."
---

# Sample Output Diff (Task 11.1)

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
| Jurisdiction `name` `CITY OF SAUSALITO` / `CITY OF TACOMA` | `REGRESSION` | Raw Government Units Survey casing. Golden: `Sausalito City Government`, `Tacoma City Government`. |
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
