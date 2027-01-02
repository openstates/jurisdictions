# Overview
`jurisdictions` is an open source repository that generates and maintains Division and Jurisdiction YAML for US local governments.

Primary goals:
1. Keep model contracts stable and valid.
2. Make contributor workflows predictable.
3. Make agentic workflows discoverable, repeatable, and safe.

## Instruction Precedence
Use this order of precedence for agent behavior:
1. `AGENTS.md` (authoritative repo policy)
2. `ai_tools/system/*.instruction.md` (always-on reusable guidance)
3. `ai_tools/tasks/*.instruction.md` (task/workflow-specific guidance)
4. `ai_tools/prompts/**/*.prompt.md` (invocation templates)

If there is any conflict, follow `AGENTS.md`.

## Canonical Instruction Index
Treat this file as a policy index. Detailed operational guidance lives in:
- Repository execution baseline: `ai_tools/system/repo-agent-system.instruction.md`
- Safety and approval boundaries: `ai_tools/system/agent-permissions.instruction.md`
- Validation checklist: `ai_tools/system/pre-commit-checks.instruction.md`
- Contributor process: `ai_tools/system/contributor-workflows.instruction.md`
- Feature implementation workflow: `ai_tools/tasks/feature-delivery.instruction.md`
- Planning guides: `ai_tools/planning/`
- Prompt templates: `ai_tools/prompts/`
- Asset index: `ai_tools/catalog.yaml`

## Required Instruction Routing
- Before implementation, review `ai_tools/catalog.yaml` and load relevant task/planning assets.
- If a direct task guide exists, use it first.
- If multiple assets match, choose the closest fit and state assumptions (or ask one focused clarifying question).
- If a request maps to prompt-driven planning/review, load the relevant prompt from `ai_tools/prompts/`.

## Repository Scope
- Data contracts: the `civic_schemas` package in `schemas/src/civic_schemas/` (published models; depends only on pydantic), and the strict pipeline subclasses in `src/models/` (`division.py`, `jurisdiction.py`, `organization.py`, `post.py`, `shared/`)
- Output directories: `divisions/<area>/`, `jurisdictions/<area>/`, `organizations/<area>/`, `posts/<area>/`, with a folder per TIGER/Line layer or Government Units Survey type below the area (path policy: `src/render_yaml.py`)

## Documentation Rules
- `/docs`: human-facing project documentation (purpose, Open Civic Data context, data provenance, domain explanations).
- `README.md`: setup, install, run, and repository requirements.
- `CONTRIBUTING.md`: contributor process, PR expectations, and workflow guidance.
- `CHANGELOG.md`: release notes and breaking changes.
- `AGENTS.md` + `ai_tools/`: agent-facing operational instructions for semi-autonomous work.
- `ai_tools/planning/`: feature-specific planning, design, and implementation instructions.
- Keep human docs out of `ai_tools/`, and keep agent instruction assets out of `/docs`.
- Documentation describes the repository as it is. This covers `/docs`, `README.md`, `SCHEMAS.md`, `CONTRIBUTING.md`, `FAQ.md`, code comments, docstrings, and model field descriptions. Never put process or work narrative in them: no issue or PR numbers, phase or task names, plans, "planned", "to do", or "ahead of code" notes, and no history of how something came to be.
- Process and work narrative belongs only in issues, PR descriptions, commit messages, and feature planning markdown (`ai_tools/planning/`, `docs/rework/`). `CHANGELOG.md` records released changes.
- A decision appears in documentation only once it is implemented, and is documented in the same change as the code that implements it, as a description of current behavior.

### Open Source Best Practices
- Keep docs close to the workflow they support and update them in the same PR as behavior changes.
- Prefer short, stable docs that link to detailed references instead of duplicating content.
- Record breaking changes and migrations clearly in `CHANGELOG.md`.

## Git Safety and Change Control
- Do not run any remote push command (for example, `git push`, `git push --force`, or `git push --tags`) unless the user has explicitly authorized that push action.
- Read-only git operations are allowed.
- Never use destructive commands unless explicitly requested.

## Commands and Environment
- Use `uv run ...` for Python commands.
- Common commands:
  - `uv sync --all-extras`
  - `uv run pytest`
  - `uv run pytest -m "not integration and not slow"`
  - `uv run ruff check .`

## Testing Rules
- CRITICAL: `tests/sample_output/` is a golden test contract. Changes
  require explicit maintainer approval — never silently edit these files,
  never autonomously regenerate them, and never patch a fixture to make a
  failing golden test pass. A failing golden test is a signal to file a
  work-item, not a fixture to correct. Reading (inventory, diff, comparison)
  never needs approval. The rework's regeneration workflow lives in
  `ai_tools/planning/census-pipeline-rework-plan.md` §"Sample Output
  Change Control"; per-file observations live in
  `docs/rework/sample_output_inventory.md` §6.
- We use test-driven development (TDD). Never ""fake-it". If a test fails, do
  not attempt to force it to pass by changing fixtures or code. Notify of the
  test failure and why it is failing instead.
- You must ask permission and request approval for any changes to tests in  to
  change tests in `tests/integration`
- Do not hide test output (`2>&1`, tail-only logs, etc.).
- Unit test files should mirror source paths.
- Integration test files should be stored in `tests/integration`
- Prefer mocked network boundaries where possible.
- When debugging tests, run with one worker and no retries.

## Data and Model Rules
- Do not modify core Pydantic model contracts in `schemas/src/civic_schemas/` or `src/models/` without explicit maintainer approval.
- `civic_schemas` never imports from `src`. Model shape, relaxed rules, and model tests (`schemas/tests/`) go in the package; pipeline strictness (`extra="forbid"`, extra required fields, sourcing and citation checks, YAML load/dump) goes in `src/models/` subclasses.
- Every `civic_schemas` model builds on `CivicModel` (`shared/base.py`), which sets `extra="allow"` and provides `list_fields()`; new models subclass it, not `BaseModel`. Every `src/models/` subclass sets `extra="forbid"` in its own class body; a mixin's config is overridden by the published model's.
- Models use one name per field. Do not add field aliases for other standards' names (for example `founding_date` / `dissolution_date` or `start_date` / `end_date` for `valid_from` / `valid_to`). Build schema mapping utilities that translate our fields to and from each standard (Open Civic Data, Popolo, Open States, CivicPatch, NIST, Google Civic Information, schema.org, Wikidata, Voting Information Project, Legistar, Civic Band, CityGML, W3C ORG, DCAT, Open Referral HSDS) and identifier scheme (GNIS, FEC, ISO 3166-2), following the mappings in `schemas/docs/schema_alignment/`.
- Relationships between divisions or governments (for example, the counties a place lies in) come from government sources that link the two by identifier. Geospatial overlap is a sanity check for tests; it never establishes a relationship. A link the government source lists is kept however small the shared area is (Austin is listed in Bastrop County for about 0.001% of its area); consumers decide how to treat small parts.
- Division OCD IDs must align with official OCD sources.
- Jurisdiction OCD ID format must remain:
  - `ocd-jurisdiction/<division_id_without_prefix>/<classification>`
- Use `src` package-root imports (for example `from src.models.division import Division`). Import models that `src/models/` does not tighten from `civic_schemas` (for example `from civic_schemas.person import Person`).

## OCD ID Parsing Rules
- Always use `OCDIdParsed.parse_ocdid()` to parse raw OCDID strings:
  ```python
  from civic_schemas.shared.ocdid import OCDIdParsed
  
  parsed = OCDIdParsed.parse_ocdid("ocd-division/country:us/state:ca/county:los_angeles")
  # Access components: parsed.state, parsed.county, parsed.place, parsed.type, etc.
  ```
- `OCDIdParsed` provides structured access to OCD ID components (type, country, state, county, place, subdivision)
- Never parse OCD IDs with string splits or regex—use the parser for consistency and validation
- The parser validates format and populates the `type` field automatically
- Reference: `schemas/src/civic_schemas/shared/ocdid.py` and `schemas/docs/ocd_ids.md` for field documentation
- OCD IDs are optional in `civic_schemas` and required on every Division and Jurisdiction the pipeline writes (`src/models/`).

## Logging Rules
- Use standard Python logging.
- Prefer structured, contextual logs.
- Do not interpolate dynamic values into log message strings.
- Include dynamic fields as structured logging extras.
- Prefer exception-aware logging patterns for failures.

## Code Style Rules
- Do not import modules in __init__.py 
- Prefer minimal, targeted changes over broad refactors.
- Reuse existing modules/utilities before adding new abstractions.
- Keep comments minimal and purposeful.
- Do not modify `__init__.py` unless explicitly requested.
- Use modern typing (`|`, `Type | None`, typed list/dict annotations).
- Record, message, configuration, and result types are Pydantic `BaseModel`s (frozen when immutable), matching `civic_schemas` and `src/models/`. Do not introduce `@dataclass` types; serialize with `model_dump` / `model_validate`.

## Contributor Workflow Rules
1. Check for an existing issue before implementation.
2. If no issue exists, create one.
3. If using an existing issue, use an issue-linked branch and keep status updated.
4. For full workflow details, follow `ai_tools/system/contributor-workflows.instruction.md`.

## References
- `docs/init_research_pipeline.md`
- `ai_tools/system/contributor-workflows.instruction.md`
- `ai_tools/system/pre-commit-checks.instruction.md`

## Maintenance
If any instruction appears inaccurate or outdated, flag it and propose a specific update.
- Whenever instructions are added or changed under `ai_tools/`, update `ai_tools/catalog.yaml` in the same change.
- Treat catalog and documentation updates as part of the pre-commit checklist
  (including `CONTRIBUTING.md` when contributor workflow guidance changes and
  README.md changes when project requirements or installation instructions
  should change.)