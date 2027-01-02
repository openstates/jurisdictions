---
id: census-pipeline-rework-plan
type: planning
owner: maintainers
status: active
last_updated: 2026-12-06
tags: [planning, rework, census, pipeline]
---

# Census GUS Pipeline Rework — Phased Plan

## Scope and Precedence

This plan governs the Census Government Units Survey (GUS) pipeline rework.
It is **subordinated to root `AGENTS.md`**, works alongside the task
instruction at `ai_tools/tasks/census-pipeline-rework.instruction.md`, and
tracks issue #131.

Authoritative design reference:
- `docs/rework/openstates-jurisdictions-data-pipeline.pdf`
- `docs/rework/openstates-jurisdictions-data-pipeline.md` (grep-friendly)

## Ticket Convention (Required)

**Every issue that tracks work under this plan MUST use the `[Rework]`
prefix in its title**, e.g.:

- `[Rework] Phase 1.1 — Map existing pipeline`
- `[Rework] Phase 2.1 — Stable UUID identity`
- `[Rework] Phase 3 — Golden sample integration harness`

The prefix tells collaborators the PR targets the rework branch
(`131-gus-pipeline-rework`), not `main`. Any PR under this plan must set the
rework branch as its base.

## Working Branch

`131-gus-pipeline-rework` (branched from `main`). Keep `main` available as a
reference implementation and behavioral baseline.

## Global Success Criteria

1. Pipeline runs from cached snapshots without normal network access.
2. Existing canonical OCDIDs remain stable.
3. Supported Census governments resolve deterministically.
4. TIGER-backed Divisions contain authoritative identifiers and GeoJSON references.
5. Unknown OCDIDs quarantine.
6. Existing exceptions are reused or intentionally migrated.
7. UUIDs remain stable when mutable facts change.
8. Temporal geometry and provenance are preserved.
9. Golden sample output regenerates deterministically.
10. CI fails on unexplained golden drift.
11. California pilot fully categorizes inputs.
12. National high-confidence generation is reproducible.
13. Graph state rebuilds entirely from YAML.

## Sample Output Change Control

`tests/sample_output/` is a **golden contract**, not permanently frozen
data. It changes rarely, only with explicit maintainer approval, and
the new files become the baseline every downstream phase tests against.
The lifecycle spans four of the phases below:

1. **Read-only baseline (every phase, every normal test run):** golden
   tests compare against these fixtures and never mutate them (see
   Task 3.3, Task 3.5; root `AGENTS.md` §"Testing Rules"). No phase
   edits YAML under `tests/sample_output/` as a side effect of doing
   its own work.
2. **Phase 2 model changes (#133):** land alongside a documented
   structural migration in
   `docs/rework/sample_output_migration.md` (Task 2.7). The doc
   describes the intended change; the YAML files themselves stay
   untouched at this point.
3. **Phase 3 golden harness (#134):** regenerates output from
   controlled fixtures and diffs against the checked-in files. After
   Phase 2 those diffs are expected to be non-empty — that failure is
   the signal that Phase 11 work is due, **not** a fixture to patch
   to make the test pass.
4. **Phase 11 regeneration (#142, Task 11.3):** a maintainer runs the
   explicit regeneration command (Task 3.5), reviews the diff,
   classifies every change per §35 (`STRUCTURAL`, `SOURCE_CORRECTION`,
   `BUG_FIX`, `TEMPORAL_UPDATE`, `IDENTIFIER_MIGRATION`,
   `EXPECTED_NEW_FIELD`, `REGRESSION`), and approves the update.
   Agents do not run this command autonomously and never hand-edit
   the YAML. Once committed, the regenerated files are the new golden
   contract — Phases 12–20 test against them.
5. **Phase 12 CI (#143):** unexplained drift in `tests/sample_output/`
   fails PR CI. The only sanctioned path to drift is step 4.

Invariants every phase respects:

- **Never silently edit** `tests/sample_output/`. A failing golden
  test is a signal to file a Phase 11 work-item and stop — not a
  fixture to correct so the test passes. (Root `AGENTS.md`
  §"Testing Rules", "never fake-it"; task instruction §29,
  §33–§36.)
- **Reading is always fine.** Inventory, diff, and comparison
  activities never need approval.

Per-file observations, suspicious values, and coverage gaps against
this contract are catalogued in
`docs/rework/sample_output_inventory.md` §6.

Additional golden-file rules:

- The fixture objects in `tests/fixtures/*_sample.py` must generate the
  approved golden YAML. That is their only contract: they follow the
  approved files and are never a separate source of truth. Ordinary test
  code under `tests/` (outside `tests/integration/`) may be changed freely.
- When asking for approval, print the proposed file contents in the
  request itself; reviewers do not see tool output.
- No stable field in a golden record is left empty. Research the true
  value from an authoritative source and cite it; only if research fails,
  use the last known valid-as-of value and say so. Code cannot be tested
  against an empty field.
- Every fact in a new golden record is cited to a primary source
  (constitution, statute, official `.gov` site, OCD master list, current
  district maps), never to memory or AI output. Proposed records and their
  citations are presented for approval before any golden file is written.

## Standing Decisions

Maintainer decisions that apply across every phase. Do not re-open them in
proposals; raise a new issue if one needs to change.

### Development posture

- **Greenfield, no migrations.** While the initial pipeline is being built,
  model changes need no backward compatibility. Do not add legacy loaders,
  field aliases, or "older files still load" conversions. Change the model,
  drop the generated data, and rebuild. Existing shims (list-style
  sourcing, `census_government_id`, `valid_asof`/`valid_thru` aliases,
  legacy population/identifier/geometry/organization source lifts) are
  candidates for removal; ask before removing one. Golden-file and model
  approval rules still apply.
- **Model changes are approved one change at a time.** Approval of a goal
  ("make the sourcing change") is not approval of every model edit that
  follows. Any new or renamed field, new validator, or new model in
  `schemas/src/civic_schemas/` or `src/models/` is proposed on its own with
  the tests that pin it, then waits for an explicit OK. Tests may be written
  first.
- **Models live in the `civic_schemas` package (#246).** The published
  models are in `schemas/src/civic_schemas/` (distribution `civic-schemas`,
  a uv workspace member) and depend only on pydantic. Every published model builds on `CivicModel`, which
  sets `extra="allow"`, so unknown keys survive a round trip (decided
  2026-12-12, replacing "ignore"), and requires only identity plus a name.
  `src/models/` holds strict pipeline subclasses: `extra="forbid"` set in
  each subclass's own body (base configs merge left to right, so the
  published `allow` overrides a mixin), the pipeline's required fields,
  sourcing-path and citation checks, the one-geometry-series rule, and YAML
  load/dump. Models the pipeline does not tighten are imported straight
  from `civic_schemas`. Required-field decisions per model are pending from
  the maintainer; the pipeline follows them in `src/models/`.
- **New record types are Pydantic.** Records, messages, configs, and results
  under `src/` are Pydantic `BaseModel`s (frozen when immutable), serialized
  with `model_dump`/`model_validate`. Do not add `@dataclass` types;
  Phase 17 converts the remaining ones.

### Data scope

- **The pipeline fills stable structure only.** Stable means it changes with
  charters, statutes, or redistricting, not with elections or sessions. The
  pipeline fills Division (boundary, identifiers), Jurisdiction,
  Organization (charter/statute bodies), Post (label, role, `division_id`,
  `maximum_memberships`, validity window), and term rules (length, limits).
- **Dynamic data gets placeholders, never pipeline values.** Memberships,
  elections, meetings, sessions, and current-term dates keep their model
  fields (for example `Jurisdiction.legislative_sessions`,
  `TermDetail.last_known_term_end_date`) so others can populate them. Do not
  propose removing these fields, and do not have the pipeline fill them.
  Consumer-facing explanation lives in `docs/how_to_use_this_data.md`.
- **Relationships come from identifier links, not overlap** (decided
  2026-12-14). A relationship between divisions or governments, such as
  the counties a place lies in, comes only from a government source that
  links the two by identifier. Geospatial overlap never establishes one: it
  is a sanity check in tests. A link the source lists is kept however small
  the shared area (revised 2026-12-21, reversing the 2026-12-14 sliver
  ruling): the Census place-by-county file lists Austin in Bastrop County
  for about 11,200 m² (0.001% of its area), so Austin records Bastrop,
  Hays, Travis and Williamson. Application developers decide how to treat
  small parts; the pipeline applies no minimum share.

### Model shape

- **The governing link lives on the Division only.** `Jurisdiction` carries
  no list of Divisions. "Which Divisions does X govern" is answered by
  querying Divisions. Phase 15 `SERVES`/`OVERLAPS`/`CONTAINED_BY`
  relationships must not become a Jurisdiction-side list either. Whether
  the link stays a single `Division.jurisdiction_id` or becomes a list of
  `governing_authority` relationships on the Division is open under #225.
- **Divisions with no government are decided by `classification`.**
  Divisions whose classification has no government (CBSAs) carry no
  governing Jurisdiction, and validation fails one that names a
  Jurisdiction. Every other Division requires one, including
  census-designated places, which name the county or special district that
  governs them. A Division never names itself as its government.
- **One geometry per Division per run.** A run writes exactly one geometry
  for each Division, from that run's Census/TIGER series. A boundary that
  changes later (for example after redistricting) is captured by a later,
  separately versioned run, never by adding a second entry to the same
  record.
- **Geometry validity window.** `Geometry.valid_from` is the series'
  reference date (TIGER/Line 2025 → `2025-01-01`), with `source.release` set
  to the series year. `valid_to` stays `null` while the boundary is active
  and is set only when Census data says the area was redefined or
  redistricted. A same-day `valid_from == valid_to` pair is a bug.
- **No pipeline-internal markers on models.** Models carry data and plain
  field descriptions only. Facts about the pipeline (such as whether it
  populates a model) go in the class docstring and in
  `docs/how_to_use_this_data.md`, never as a class attribute, a
  `json_schema_extra` flag, or field-description text.
- **Every record shares one base.** Stored records subclass `Record`:
  `created_at`, `updated_at`, optional `deleted_at`, plus `identifiers`,
  `sourcing`, `reviews`, and `metadata`, which serialize last.
  `created_at` is required on pipeline records (`src/models/`).
- **Reviews record who reviewed.** Issues, warnings, and comments on a
  record are `Review` entries with a `reviewer` and a `reviewer_type`
  (human, AI, or programmatic). CivicPatch `issues`, `comments`,
  `generated_comments`, and `warnings` map to them.
- **Images use the shared `Image` model.** Every model field that holds an
  image is an `Image`, never a bare URL. `Image` follows schema.org
  `ImageObject`, has `hosted_url` for our hosted copy (CivicPatch
  `cdn_image`), and requires a `license` (SPDX identifier, or
  `public-domain`, `all-rights-reserved`, `unknown`), with
  `copyright_holder` and `credit`.
- **`wiki_url` is a standard metadata key** on Division, Jurisdiction,
  Organization, and Person: the record's Wikipedia page, filled by an
  AI-assisted web search and cited as `ai_generated` (#247).
- **One name per field.** Models do not carry aliases for other standards'
  names. Mappers translate to and from Open Civic Data, Popolo, Open States,
  CivicPatch, NIST, Google Civic Information, and schema.org, following
  `schemas/docs/schema_alignment/`.

### Sequencing

- **Schema alignment gates #142.** The alignment documents (#213) are
  finished before the sample output is regenerated, so the regenerated
  golden files reflect the agreed schema.
- **Mappers and exports are not rework.** Mappers to other schemas (#248)
  and the schema.org JSON-LD export (#229) are separate work outside this
  plan.

### Writing code, docs, and issues

- **No process references in code, documentation, or new issues.** Code
  comments, docstrings, `Field(description=...)` text, `/docs` (including
  `schemas/docs/`), `README.md`, `SCHEMAS.md`, `CONTRIBUTING.md`,
  and new GitHub issues describe the repository as it is, for someone who
  has never seen this plan: no phase/task numbers, plan section references,
  issue or PR numbers, commit SHAs, "Planned Changes" sections, "ahead of
  code" notes, or history of how something changed. Rationale and
  cross-references belong in this plan, `docs/rework/`, issues, PR
  descriptions, and commit messages. Pipeline stage labels in `main.py`
  ("Phase 3 generating YAML") and statute "§" citations in data are not
  process references. The rule is in root `AGENTS.md` §"Documentation
  Rules".
- **Agreed schema is documented as built.** While the schema is under
  review, `SCHEMAS.md` and the alignment documents describe agreed but
  unbuilt fields as current schema, with no "planned" markers, so the
  documents can be reviewed and agreed as a whole. The issues track the
  code that still has to catch up.
- **Commit with an explicit file list.** Never `git add -A`. Generated output
  (`data/`, `divisions/<state>/`, `jurisdictions/<state>/` written by local
  runs) never goes into a rework commit.
- **No attribution trailers.** Commits and PRs carry no `Co-Authored-By` or
  other AI attribution lines.

### Model rework sequence

Agreed order for the model rework (2026-11-14); do not start a step until
the previous one is confirmed:

1. **Re-approve every model**, one at a time (Person, Membership, election,
   proceedings, Post, Division, Jurisdiction, Organization, Source, …). Only
   model files change in this step.
2. **Align existing sample output and tests (TDD):** regenerate
   `tests/sample_output/` (with approval), then fix unit and integration
   tests and pipeline code to match.
3. **Add Texas state-level samples:** the `state:tx` government with the
   Texas Legislature (Senate upper, House lower, one Austin `sldu` and one
   `sldl` Post), the Railroad Commission of Texas, and the Supreme Court of
   Texas; the Travis County government with the District Attorney. Sourced
   per the golden-file citation rule above. Filed 2026-12-26 as #298 (one
   golden record per level around Austin, from approved pipeline output;
   part of the #142 gate) and #299 (government sources for congressional
   districts, statewide commissions, state supreme courts, and county
   offices: research, golden files first, failing tests, pipeline, then a
   full run).

## Phase 0 — Establish Rework Environment

### Task 0.1 — Rework branch
Target: `131-gus-pipeline-rework`. **Done** (this branch).

### Task 0.2 — Preserve existing AGENTS.md baseline
Inspect: `git show main:AGENTS.md`, `git log -- AGENTS.md`.
Root `AGENTS.md` is **not replaced**; this rework's guidance lives in
`ai_tools/tasks/census-pipeline-rework.instruction.md` and defers to root
for engineering conventions.

Success:
- Existing root policy read in full.
- Meaningful rules captured or explicitly deferred to root.
- No rule silently discarded.

### Task 0.3 — Documentation area
Create as needed:
- `docs/rework/current_pipeline.md`
- `docs/rework/reuse_inventory.md`
- `docs/rework/sample_output_migration.md`
- `docs/rework/architecture_decisions.md`
- `docs/rework/comparison_reports/`

## Phase 1 — Repository Archaeology

### Task 1.1 — Map existing pipeline
Document source → intermediate state → matching → models → YAML.

Targets: CLI, DuckDB/state, source acquisition, Census/TIGER, OCDID
generation, rendering, validation.

### Task 1.2 — Reuse inventory
Classify modules: `REUSE`, `ADAPT`, `REPLACE`, `UNDECIDED`. Every major
subsystem gets a disposition and associated tests.

### Task 1.3 — OCDID inventory
Document parsers, slug rules, path builders, matching, exception logic,
legacy IDs. Root `AGENTS.md` requires `OCDIdParsed.parse_ocdid()` — the
inventory must record every place we currently use string splits or regex.

### Task 1.4 — Model inventory
Field matrix for Division, Jurisdiction, Geometry, Source, identifiers, URL
models, relationships, temporal fields, UUID logic. Identify model
migration risks.

### Task 1.5 — Sample-output inventory
Inventory every `tests/sample_output/` file and its semantics. Per root
`AGENTS.md`, this data is read-only; the inventory documents intent, not
edits.

### Phase 1 Gate
Required deliverables:
- `docs/rework/current_pipeline.md`
- `docs/rework/reuse_inventory.md`
- Sample inventory
- OCD inventory

No major subsystem replacement before this gate.

## Phase 2 — Domain Model Stabilization

Per root `AGENTS.md`, changes to Pydantic model contracts in `src/models/`
require explicit maintainer approval. Every task here needs sign-off before
merge.

### Task 2.1 — Stable UUID identity
UUID derived from stable OCD identity, not mutable timestamps.
Tests: website change, source release change, geometry change, retrieval
date change all retain UUID.

### Task 2.2 — Source/Sourcing
Represent: source name, dataset, release/vintage/version, URL, publication
date, retrieval date. Different releases distinguishable; release metadata
does not change entity identity.

### Task 2.3 — Geometry representation
Support `valid_from`, `valid_to`, Source, external identifier, geometry
URL, provider neutrality. One geometry per Division per run; a changed
boundary is a later versioned run (see Standing Decisions).

### Task 2.4 — External identifiers
Preserve GEOIDs/FIPS/LEA and leading zeros. Serialization round-trip exact.

### Task 2.6 — Nullable website
Valid Jurisdiction can serialize with no website.

### Task 2.7 — Document model migration
Update `docs/rework/sample_output_migration.md` with fixture-affecting
structural changes.

## Phase 3 — Golden Sample Integration Harness

Per root `AGENTS.md`, `tests/sample_output/` is immutable and
`tests/integration/` changes require approval. Design the harness so tests
never mutate expected sample output.

**Done** (issue #134): `55524c2` (3.1–3.2), `76a044d` (3.3–3.5),
`ecbb938` (3.6–3.8). Harness: `tests/integration/golden/`; regeneration
command: `scripts/regenerate_sample_output.py`; docs:
`docs/rework/golden_input_mapping.md`, `docs/rework/golden_harness.md`.
The 12 golden comparisons are `xfail(strict=True)` until Phase 11
regenerates the files.

### Task 3.1 — Controlled fixture layout
Create:
- `tests/fixtures/census_governments/`
- `tests/fixtures/tiger/`
- `tests/fixtures/ocd_master/`
- `tests/fixtures/sources/`

### Task 3.2 — Map golden output to inputs
Every golden record has a controlled input where feasible.

### Task 3.3 — Temporary output runner
Tests never mutate golden files.

### Task 3.4 — Semantic/YAML comparison
Failures identify changed file and field.

### Task 3.5 — Explicit fixture regeneration command
Expected output updates require an explicit maintainer command.

### Task 3.6 — Quarantine fixture
Unknown OCD candidate deterministically quarantines.

### Task 3.7 — Stable identity golden test
Mutable fact changes retain identity.

### Task 3.8 — Temporal geometry golden test
A Division's geometry serializes its validity window correctly with source
provenance.

Scope note: a run writes one geometry per Division, from that run's Census
series; a changed boundary is a later, separately versioned run. The golden
test therefore covers one geometry's validity window (`valid_from` = series
as-of date, `valid_to` null while active) and source release.

## Phase 4 — Source Snapshot Layer

The government universe comes from two Census Bureau listings. The Census
of Governments: Organization benchmark (years ending in 2 and 7) is what
the pipeline builds from; the annual Government Units listing (2024 on,
other years) updates it in between. The two are fetched and parsed by
independent modules so a benchmark year can be re-run alone; a merge step
diffs them by Census ID and writes the current universe plus a change
report under `data/cache/`.

**Done** (issue #135): `e12a000` (4.4), `5c36bc6` (4.3), `663881f` (4.1),
`bfaade7` (4.2), `21ac381` (4.5), `fcccc3a` (4.6). Adapters:
`src/sources/`; layer config: `config/tiger_layers.yaml`; fixtures:
`tests/fixtures/{census_governments,census_gus,tiger,ocd_master}/`; docs:
`docs/rework/source_snapshots.md`. The adapters are not yet wired into
`GeneratePipeline`; Phase 5.5 and 6.9 integrate them.

### Task 4.1 — Census Government adapter
Separate: fetch, verify, cache, parse. Fixture parse offline; malformed
rows handled structurally. Reads the Census of Governments benchmark
(`govt_units_<year>.ZIP`).

### Task 4.2 — TIGER adapter
Initial coverage: state, county, place, county subdivision, school district.
Metadata resolves offline without PostGIS.

### Task 4.3 — OCD master adapter
Exact membership lookup; optional nearest suggestions for review. Exact
positive/negative tests pass offline.

### Task 4.4 — Snapshot metadata
Retain URL, release/version, download date, checksum where practical.

### Task 4.5 — Annual Government Units listing adapter
Independent of the benchmark adapter: own fetch, layout, parse, fixtures
(`gov_units_<year>.zip`). Public pension systems are parsed and exported
to `data/cache/` as their own dataset; the pipeline does not read them.

### Task 4.6 — Benchmark/annual merge
Diff by Census ID: `unchanged`, `filled`, `changed`, `added`, `removed`.
Annual values win; benchmark-only fields carried forward; benchmark
records missing from the annual listing kept and flagged, never dropped.
Merged dataset and field-level change report written under `data/cache/`
with sidecars naming both releases.

## Phase 5 — Normalized Government Layer

### Task 5.1 — `GovernmentRecord`
Census ID, raw/normalized name, type, subtype, state/county identifiers,
website if present, population and population year (see Task 9.5), Source.

### Task 5.2 — Name normalization
Deterministic; source name preserved.

### Task 5.3 — Government type classification
Initial categories: `STATE`, `COUNTY`, `MUNICIPAL`, `TOWNSHIP/MCD`,
`SCHOOL_DISTRICT`, `SPECIAL_DISTRICT`, `OTHER/UNKNOWN`. Every fixture gets
a deterministic class or `UNKNOWN`.

### Task 5.4 — Structured source errors
No silent parser drops.

### Task 5.5 — Integrate normalization into golden harness

## Phase 6 — Government-to-Geography Resolver

### Task 6.1 — Common resolver interface
Typed outcomes: `RESOLVED`, `NO_GEOGRAPHY`, `DIVISION_NOT_FOUND`, `AMBIGUOUS`.

### Task 6.2 — State resolver — target 100% fixture resolution.
### Task 6.3 — County resolver — target 100% ordinary fixture resolution.
### Task 6.4 — Municipal resolver
Tests: same name across states; county implications; cross-county place
where relevant. No wrong-state or wrong-type matches.

### Task 6.5 — MCD resolver
Governmental MCD resolves; statistical-only geography not misclassified.

### Task 6.6 — School resolver
Prefer state + LEA/district IDs. Fixture districts resolve without
fuzzy-only matching.

### Task 6.7 — Special district routing
No fabricated Census geography.

### Task 6.8 — TIGERweb GeoJSON URL builder
Inputs: geography type, GEOID, configured service/layer. Correct URL with
`f=geojson`, no request required in unit tests.

### Task 6.9 — Integrate resolver into golden harness

## Phase 7 — OCDID Rule Engine

### Task 7.1 — Candidate structure
Retain candidate, rule, version, transformations, hierarchy, exception.

### Task 7.2 — Salvage parser/slug code
Existing behavior/tests preserved or explicitly documented.

### Task 7.3 — General hierarchy rules
Initial: state, county, municipality/place, MCD, school district. Ordinary
fixtures generate expected paths.

### Task 7.4 — Migrate exceptions
Known exception fixtures retain canonical OCDIDs.

### Task 7.5 — Exception precedence tests
### Task 7.6 — Candidate provenance tests

## Phase 8 — OCD Validation and Quarantine

### Task 8.1 — Exact canonical match — known paths `VERIFIED`.
### Task 8.2 — Unknown quarantine — 100% unknown fixture IDs quarantine.
### Task 8.3 — Review suggestions — never auto-canonicalize.
### Task 8.4 — Quarantine serialization
Reviewer can understand record without rerun.
### Task 8.5 — Golden quarantine integration

## Phase 9 — Canonical Model Construction

### Task 9.1 — Build Division
Stable UUID, canonical OCDID, names, classification, external identifiers,
temporal geometry reference, Source, relationships.

### Task 9.2 — Build Jurisdiction
Stable UUID, OCD identity, official name, class, Census government ID,
Division relationship, website if known, Source.

### Task 9.3 — Offline model validation — zero network calls.

### Task 9.4 — Feature flag baseline
`feature_flags` lists the populated top-level Jurisdiction fields, sorted.
When a prior record exists, its flags carry forward (prior ∪ new); flags are
never removed automatically. A flagged field that is now empty is written
as-is, so validation fails it instead of the data silently regressing.
Excluded: `id`, `ocdid`, `name`, `classification`, `accurate_asof` (to be
made required separately), `last_updated`, `feature_flags`. Tests: compute,
exclusions, carry forward, determinism, missing-field detection.

### Task 9.5 — Division population from Census government units
Populate `Division.metadata.population` from the Census population figures
the pipeline already reads: the `POPULATION` and `POPULATION_YEAR` columns
of the Census of Governments benchmark (Task 4.1) and the annual Government
Units listing (Task 4.5), after the Task 4.6 merge picks the current figure.

- `GovernmentRecord` (Task 5.1) carries `population` and `population_year`
  through normalization; today they are parsed and then dropped.
- `build_division` sets `metadata.population.value` from `population` and
  `metadata.population.as_of` from `population_year`, for the Division the
  government governs.
- Provenance is cited in the Division's `sourcing` under
  `metadata.population`, to the government-units snapshot the figure came
  from.
- A Census place with no government-units record (e.g. a statistical CDP)
  takes its population from the 2020 decennial census count (`POP100` in
  the Census 2020 place layers), with `as_of` 2020-04-01 (Census Day),
  cited to that dataset. Other Divisions with no government-units record
  or no reported population keep `metadata.population` empty.
- Open: a population source for representation subdivisions — city council
  districts (e.g. Austin District 8, Seattle District 1) and D.C. single
  member districts (e.g. ANC 1A SMD 1A01, which the DC Code sizes at
  "approximately 2,000 people" from census blocks). Method used for the
  Austin District 8 golden record: sum `POP100` over the 2020 census blocks
  (TIGERweb Census 2020, Census Blocks) whose internal point lies inside the
  district's current official boundary; `as_of` 2020-04-01; cite both the
  block layer and the boundary. Prefer a figure the governing body publishes
  for the current boundary when one exists. Check that a governing body's
  block-to-district tables reflect current boundaries before using them:
  Austin's published 2020 block table is tagged with pre-2021 districts.
- Remove the unused `division_population_req` request flag.

Tests: Sausalito fixture → 7199 as of 2021 from the benchmark, 7075 as of
2024 when the annual listing is merged; Marin City CDP fixture → 2993 as of
2020-04-01 from the 2020 census; missing population → empty;
`metadata.population` cited to its source; no network calls.

## Phase 10 — YAML Rendering

### Task 10.1 — Deterministic serializer
Byte-identical output on two unchanged runs.

### Task 10.2 — Stable file naming/path policy
### Task 10.3 — Renderer has no resolution logic
### Task 10.4 — Complete golden end-to-end path
Fixture source → parse → normalize → resolve → OCD candidate → canonical
validation → models → YAML → compare. 100% expected success and quarantine
fixtures pass.

### Task 10.5 — Run source manifest
Every run records the source data it consumed, in two places:

- `source_manifest.yaml` at the top level of the run's output directory
  (sibling of `divisions/` and `jurisdictions/`).
- A `source_manifest` table in the pipeline DuckDB database.

One entry per snapshot the run actually read (not the whole cache), built
from its Task 4.4 sidecar: `source`, `source_name`, `dataset`, `release`,
`filename`, `url`, `sha256`, `size_bytes`, `retrieved_at`,
`publication_date`. Derived datasets (the Task 4.6 merge) list the
`sha256` of each input they were built from. The manifest also records the
pipeline code commit and a `run_id` derived from a hash of the sorted
entries plus that commit.

The YAML is deterministic: entries sorted by `(source, dataset, release,
filename)`, no wall-clock fields, so Task 10.1 and Task 14.2 byte-identity
hold. The DuckDB table is append-only, keyed by `(run_id, source,
filename)`, and adds the run's start/finish timestamps and output
directory so past runs stay queryable. Manifest record types are Pydantic
models.

A run fails, rather than writing output, if any consumed snapshot lacks
sidecar metadata or its checksum no longer matches. Adding
`source_manifest.yaml` to `tests/sample_output/` follows Sample Output
Change Control; until approved, the golden comparison ignores that file.

Tests: fixture snapshots → expected manifest entries; two runs on the same
inputs → identical YAML and `run_id`; missing sidecar or checksum mismatch
→ run fails; DuckDB rows match the YAML entries.

## Phase 11 — Existing Sample Output Migration

### Task 11.1 — Diff new vs main
Classify all changes: `STRUCTURAL`, `SOURCE_CORRECTION`, `BUG_FIX`,
`TEMPORAL_UPDATE`, `IDENTIFIER_MIGRATION`, `EXPECTED_NEW_FIELD`,
`REGRESSION`. Zero unexplained material differences.

Done 2026-12-26: `docs/rework/sample_output_diff.md`. main → branch has
no unexplained difference. The pipeline renders only Sausalito, Tacoma,
and DC from the controlled fixtures; against the golden files it shows
seven `REGRESSION`s or decisions (place display name, `sldust`/`sldlst`,
Jurisdiction name and URL from the Government Units Survey, organizations,
`metadata.urls`, filename slug). Maintainer decision (2026-12-26): the
golden files stay the target and are not regenerated from pipeline output;
the regressions are filed as #293 (Jurisdiction name), #294 (Jurisdiction
url), #295 (governing-body Organization), #296 (`metadata.urls`), and #297
(state legislative district links). The place display name and filename
slug remain open.

### Task 11.2 — Verify changed facts
Use authoritative source per field. 100% factual changes verified.

### Task 11.3 — Explicitly regenerate approved golden files
Requires maintainer approval per root `AGENTS.md`.

**Gate:** do not regenerate until #225 (Division-to-Jurisdiction link),
#226 (record timestamps and shared validity model), #227 (deterministic
UUID5 ids for every record type) are decided, and #231 (every county a
Division intersects as `countyfp` identifiers), #232 (state-level `cdp:`
OCD IDs for census-designated places), #234 (Division OCD IDs follow Open
Civic Data's rules), #236 (Jurisdiction administrative levels as a list), #240 (Open Civic Data `sameAs` and
corrected Division IDs), #210 (Jurisdiction `feature_flags` baseline), #215
(Division population), #266 (consolidated city-counties and
independent cities resolve to the city's Jurisdiction) and #273 (each
state's Jurisdiction, legislature, and House and Senate district
Divisions) are done. Each changes the
models, the Division identifiers or the populated fields, and so the
golden files. #238 (ordering from broadest to narrowest government) is
done: a Jurisdiction's organizations and their posts are written in
display order (2026-12-22). `resolve_organizations` returns none yet, so
no golden file changes until a charter source is connected. #240 is done
(2026-12-22): aliases are `ocd` / `alias` identifiers on the canonical
Division, and corrected ids validate as their correct id without being
stored. A `sameAs` between a House (`sldl`) and Senate (`sldu`) district
marks coterminous districts: each validates as itself and the result lists
the other as `coterminous`. Writing those as `equals` relationships is
part of #273 (added to this gate 2026-12-24), which generates state
legislative districts in the rework pipeline; #249 and #250 are the legacy
bugs it replaces. The golden harness does not load the corrections file,
so no golden file changes.

#273 is implemented on the branch (2026-12-25):
`build_state_models` builds the state Jurisdiction holding its legislature
(chambers under it, a Post per seat) and a Division per paired district
(`equals` between coterminous districts; Nebraska's `sldl` ids as aliases;
Idaho's designated seats from `config/legislative_seats.yaml`). Nationwide,
6,823 districts pair and build. Not written: New Hampshire's 39 floterial
districts (no source lists their base districts), Maine's 4 tribal seats
(wait on #274, a Division for every Census tribal area), and the
territories and DC wards. The golden harness builds municipal governments
only, so no golden file changes until the Texas state-level samples (model
rework sequence step 3).

#244 (capital on Jurisdictions) and #153 (Division time zone) are
deferred and out of this gate (2026-12-25). If added, the capital is
`capital_division_ids: list`, and the time zone is one `timezone` per
Division from timezonefinder, falling back to the parent Division.

#213 (schema alignment documents for Wikidata, VIP, Legistar, W3C ORG,
DCAT, Open Referral HSDS, and identifier schemes) is the next ticket and
must also be done first: it settles the models against those standards,
and any model change it finds is filed and added to this gate. The
mappers that follow those documents (#248) are not part of the rework.
Wikidata and VIP are written (2026-12-26). From them: #276 (land and water
area on each Division's geometry, filled from TIGER) joins this gate; #277
(Jurisdiction `image` for its seal) is optional and unfilled, so it is out
of the gate. VIP's polling places, precincts, and election offices are
#239, also out of the gate. New Hampshire's floterial districts are #275,
outside the rework. From DCAT: #281 (`license`, `license_url`, and `credit`
on every Source, `license` required in pipeline output, filled from a
registry of the sources the pipeline reads) joins this gate. The maintainer
approved adding `license`, `license_url`, and `credit` to every source in
the golden sample output (2026-12-26): federal sources `public-domain`,
Open Civic Data and OpenANC `CC0-1.0`, DCGIS `CC-BY-4.0` (its ArcGIS item's
license), the DC Code, Austin Code of Ordinances, and Tacoma City Charter
`public-domain` (law text), and every other source `unknown`. #282 (review the repository's code,
schema, and data licenses) is outside the gate. Open Referral HSDS is
written and adds nothing to the gate: what HSDS has and these models lack
(services, opening hours, a field-level change log) is outside the models'
scope. Identifier schemes (GNIS, FEC, ISO 3166-2) are written, which
completes #213's documents. They need no model change. The pipeline does
not yet record GNIS ids (`usgs` / `gnis`), which TIGER/Line carries as the
`*NS` codes for states, counties, county subdivisions, places, and
consolidated cities. #286 records them, as 8-digit zero-padded text as
TIGER/Line publishes them (maintainer decision, 2026-12-26), and joins this gate, since it adds
an identifier to golden Divisions. #213 is closed (2026-12-26).

#276 is implemented (2026-12-26): `Geometry` has `land_area_m2` and
`water_area_m2` (whole square meters, optional in the package and in
pipeline output), filled from TIGER/Line `ALAND` / `AWATER` and covered by
the `geometries` citation. Each geometry part carries its own area; no
total is stored. The maintainer approved adding the values to the golden
Divisions: the eight with TIGER geometries take their TIGER/Line 2025
values, and the three DC geometries from DCGIS are null.

#286 is implemented in the pipeline (2026-12-26): the TIGER parser reads the
one `*NS` column a file has into `TigerRecord.gnis` as 8-digit text, pads a
value that lost its leading zeros, and reports a malformed one as a row
error; `build_division` writes `usgs` / `gnis` cited to the geometry's
TIGER source. The maintainer approved adding the entry to the golden
Divisions: seven take a value (Sausalito `02411834`, Marin City `02628816`,
Marin County `00277285`, Austin TX `02409761`, Seattle `02411856`, Austin MN
`02394037`, Austin township MN `00663483`), cited to their TIGER source; the
school district and the three DC Divisions have none. The older-format
Tacoma and Seattle council district 1 golden files (no geometry) were left
for the #142 regeneration. With #286 done, the #142 gate is clear.

## Phase 12 — CI

**Gate:** do not start until these are decided, since each may change the
models and the golden sample output:
- #225: whether a Division links to its governing Jurisdiction through the
  single `jurisdiction_id` field or through a list of `governing_authority`
  relationships.
- #226: one definition of `accurate_asof` / `last_updated` on every record,
  and a shared optional `valid_from` / `valid_to` model.

### Task 12.1 — Offline unit CI
### Task 12.2 — Golden integration CI — unexplained drift fails CI.
### Task 12.3 — Separate live-source refresh tests
Normal PR CI does not depend on fragile live services.

**Done** (issue #143):
- 12.1: `.github/workflows/ci.yml` runs on PRs to `main`,
  `131-gus-pipeline-rework` and `rework/**`. `tests/conftest.py` blocks
  outbound network access for every test not marked `live`.
- 12.2: a separate `golden` CI job runs `-m "integration or golden"`.
  Known drift is `xfail(strict=True)` with a reason linking its issue
  (#218 for the drift from `f86763b`). `.github/workflows/golden-drift.yml`
  fails a PR that changes `tests/sample_output/` without the
  `golden-approved` label.
- 12.3: `tests/live/` (marker `live`, flag `--run-live`) checks the real
  Census, OCD master and TIGER sources against the fixtures;
  `.github/workflows/live-sources.yml` runs it weekly and on demand.

## Phase 13 — California Pilot

### Task 13.1 — Snapshot California-relevant sources
### Task 13.2 — Normalize all government records
Metrics: input, normalized, errors, classification counts. No silent drops.

### Task 13.3 — Geography resolution
Track by type. Targets: state 100%; counties 100%; municipalities near-total
with inspectable misses; supported school districts near-total deterministic
resolution.

### Task 13.4 — OCD validation
Track canonical, new, ambiguous, exception usage. Zero unknown silently
accepted.

### Task 13.5 — Compare with main
Create `docs/rework/comparison_reports/california.md`.

### Task 13.6 — California gate
Requires: golden suite green; no silent loss; every input has terminal
status; unresolved records categorized; second run reproducible.

## Phase 14 — National High-Confidence Run

### Task 14.1 — Run supported classes nationally
Track per-state and national counts.
### Task 14.2 — Reproducibility run — zero output diff.
### Task 14.3 — Coverage report
Create `docs/rework/comparison_reports/national_high_confidence.md`. 100%
inputs in documented terminal state.

## Phase 15 — Special District Strategy

### Task 15.1 — Taxonomy of unresolved special governments
### Task 15.2 — Provider-neutral official geometry discovery framework
### Task 15.3 — Multi-Division relationships (`SERVES`/`OVERLAPS`/`CONTAINED_BY`)
### Task 15.4 — Representative special-district adapter
Official source; no fake GEOID; provenance preserved; golden fixture added.

## Phase 16 — Graph Projection

### Task 16.1 — Graph schema
### Task 16.2 — OCD hierarchy projection
### Task 16.3 — Jurisdiction↔Division projection
### Task 16.4 — Temporal geometry projection
### Task 16.5 — Disposable graph test
Delete graph, rebuild from YAML, compare expected facts. No graph-only
canonical state.

## Phase 17 — Code Refinement

The repository standard for record and message types is Pydantic
(`src/models/`, `src/init_migration/pipeline_models.py`). The source
layer built in Phase 4 used `dataclasses` for its snapshot metadata,
adapter records, parse results and merge results, and earlier utilities
(`src/utils/deterministic_id.py`, `src/utils/parquet.py`, `src/clients/`)
did the same. This phase brings every type onto one model infrastructure
before legacy code is deleted, without changing behaviour or output bytes.

### Task 17.1 — Standardize model infrastructure on Pydantic
Convert every `@dataclass` record type under `src/` to a Pydantic
`BaseModel` (frozen where the dataclass was frozen): `SnapshotSpec`,
`SnapshotMetadata`, `Snapshot`; `CensusGovernmentRecord`,
`CensusRowError`, `ParseResult`, `Layout`; `TigerRecord`,
`TigerRowError`, `TigerConfig` and its layer types; `OCDMasterEntry`,
`OCDRowError`, `Suggestion`; `MergedRecord`, `FieldChange`,
`MergeResult`; and the utility and client types. Sidecar JSON goes
through `model_dump`/`model_validate`. Success: unit and integration
suites unchanged and green; fixture sidecars and the CSV exports under
`data/cache/` are byte-identical before and after.

### Task 17.2 — Shared validation primitives
One module of `Annotated` string types for Census identifiers (six-digit
Census ID, two-digit state FIPS, three-digit county FIPS, five-digit place
and LEA codes, GEOID by layer length) replacing the per-module regexes in
`government_units.py` and `census_tiger.py`. Leading zeros preserved;
malformed values still become structured row errors, never exceptions.

### Task 17.3 — Consistent module conventions
`from src...` imports everywhere; no duplicated helpers (CSV writers,
cell coercion, checksum helpers) across adapters; structured logging
extras named consistently; every public function typed. Record any
deliberate exceptions in `docs/rework/architecture_decisions.md`.

### Task 17.4 — Static typing gate
Add a type checker run (`mypy` or `pyright`) to the pre-commit checklist
and CI over `src/` and `tests/`, clean on the converted modules.

### Task 17.5 — In-container secret vault
API keys (`GITHUB_TOKEN`, `GEMINI_API_KEY`, `OPENAI_API_KEY`,
`BRAVE_API_KEY`) currently reach the app as environment variables via
`.env`/`docker run -e`, where they are visible in `docker inspect`,
`/proc/<pid>/environ`, child processes and crash dumps. Replace this with a
secret vault process running inside the container that serves secrets to
the application on request.

- **Vault**: an open-source, self-hosted secret store (e.g. OpenBao or
  HashiCorp Vault agent; choice recorded in
  `docs/rework/architecture_decisions.md`). The entrypoint starts it
  before the app; it listens on a Unix socket or `127.0.0.1` only and
  keeps secrets in memory or on an encrypted volume, never in an image
  layer.
- **Bootstrap**: the one credential that unseals/authenticates to the
  vault is mounted as a file (Docker secret under `/run/secrets/`), never
  passed as an environment variable or build arg.
- **Application**: `src/clients/config.py` `get_settings()` reads secrets
  from the vault client instead of `os.getenv`; the direct
  `os.getenv("GITHUB_TOKEN")` in `src/init_migration/downloader.py` goes
  through settings. Secret fields are Pydantic `SecretStr`, so `repr`,
  `model_dump` and logs mask them. Non-secret config (`OLLAMA_HOST`) may
  stay in the environment.
- **Fail closed**: in container mode, the app refuses to start if any
  secret key is present in its environment, and a missing secret raises
  `MissingAPIKeyError` naming the key, not its value. `.env` remains for
  local development outside the container only.

Tests: unit tests with a mocked vault client cover settings loading,
masking in `repr`/logs, and the fail-closed check; an integration test
(`tests/integration/`, marked `integration`) builds the image, runs it
with a mounted bootstrap secret, and asserts no secret value appears in
`docker inspect`, the app process environment, or log output. Update
`README.md` run instructions, `.env.sample`, and `CHANGELOG.md` (breaking:
`docker run -e <KEY>` no longer supplies secrets).

## Phase 18 — Cleanup

### Task 18.1 — Identify dead legacy modules
### Task 18.2 — Verify behavior coverage before deletion
### Task 18.3 — Remove obsolete hidden state dependencies
Fresh checkout + snapshots can regenerate outputs.

## Phase 19 — Final Documentation

Create/update runbooks for:
- Architecture
- Source refresh
- Quarantine review
- Golden fixture update
- Redistricting/temporal updates

## Phase 20 — Final Acceptance Suite

**Functional**: GUS loads; TIGER loads; OCD master loads; supported
governments resolve; unknown IDs quarantine; YAML deterministic; every
run writes a source manifest (YAML + DuckDB) covering all consumed
snapshots.

**Model**: stable UUID; provenance preserved; temporal geometry preserved;
website nullable; no fake GEOIDs.

**Testing**: unit green; golden green; quarantine golden green; fixtures
immutable during tests; offline suite passes.

**Pilot**: California fully categorized.

**National**: supported run complete; all records terminally categorized;
second run zero diff.

**Graph**: fully reconstructable from YAML.

## Recommended Sub-Agent / Owner Assignment

- **A — Models and Temporality** — Phase 2, canonical model construction
- **B — Golden Integration** — Phase 3, sample migration, golden CI
- **C — Census Government** — Government source adapter and normalization
- **D — TIGER and Geometry** — TIGER adapter and geometry URL builder
- **E — Resolution** — Government-to-Division resolvers
- **F — OCDID** — OCD master, candidate engine, exceptions, validation, quarantine
- **G — Rendering/CLI** — Deterministic YAML and command wiring
- **H — Evaluation** — California/national runs and reports
- **I — Special Districts** — Special-district strategy
- **J — Graph** — Graph projection

## Final Metrics

- Golden sample reproduction: 100%
- Unexplained golden differences: 0
- Uncategorized source governments: 0
- Silent record drops: 0
- Unknown OCDIDs silently accepted: 0
- Fabricated Census GEOIDs: 0
- Normal processing requiring PostGIS: 0
- Normal fixture integration requiring network: 0
- Second-run generated YAML differences: 0
- Graph-only canonical facts: 0
- Secret values in the container's runtime environment: 0

The system is correct when every record is processed deterministically,
every decision is explainable, every unresolved case is explicit, every
canonical output is reproducible, and the repository's established
engineering rules (per root `AGENTS.md`) remain preserved.
