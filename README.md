# OpenStates Jurisdictions

This repository stores and generates Division and Jurisdiction YAML data for U.S.local governments. 

It includes YAML files with metadata for every government entity in the United States, each referencing the geopolitical boundaries coextensive with that jurisdiction.  

[Open States](https://github.com/openstates) is a long-standing open-source project that provides state representative and legislative data for all U.S. state legislatures. We are working to extend that to counties, county subdivisions, municipalities, territories, school districts, and special districts. 

Our data is derived from Census Data and mapped to [Open Civic Data](https://github.com/opencivicdata/ocd-division-ids/tree/master/identifiers/country-us) Division identifiers (another long-standing open-source project).  

The OpenStates/Jurisdictions YAML files are intended for use by application builders. View sample files for [divisions](https://github.com/openstates/jurisdictions/tree/main/divisions/examples) and [jurisdictions](https://github.com/openstates/jurisdictions/tree/main/jurisdictions/examples).

Both `examples/` directories are generated — they mirror `tests/sample_output/` and are synced automatically whenever that output changes, so the samples always match what the models emit. To change an example, change the fixtures under `tests/fixtures/`; edits made directly to `examples/` are overwritten.

By providing comprehensive, accurate, stable and human-verified set of Jurisdiction data for local U.S. government entities, we are helping developers more easily and quickly provide their users with up-to-date representative information, ballot information, public notices, public meetings, and more. 

Become a contributor! Join [Civic Data](https://unified.me/organization/27721/posts?invite=civicdata) on Unified. 

## Quick Navigation

| Purpose | Start Here |
|---------|-----------|
| 🚀 **Getting Started** | [Quickstart](#quickstart-new-contributor) • [Requirements](#requirements) • [Installation](#installation) |
| 📚 **Understanding the Project** | [Core Concepts](#core-concepts) • [FAQ](FAQ.md) • [Schemas](SCHEMAS.md) • [Model Relationships](schemas/docs/model_relationships.md) |
| 🤝 **Contributing** | [CONTRIBUTING.md](CONTRIBUTING.md) • [Ways to Contribute](#ways-to-contribute) • [Making Code Changes](#making-code-changes) |
| 🔧 **Advanced Topics** | [Using DuckDB](#using-duckdb) • [Running Tests](#running-tests) • [Common Commands](#common-commands) • [Reviewing PRs](#pulling--reviewing-external-prs) |

## Core Concepts

**New to this project?** This repository works with two core concepts:
- **Divisions** = Geographic boundaries (the land areas)
- **Jurisdictions** = Governing entities (the organizations that have authority)

For complete conceptual explanations and FAQ, see **[FAQ.md](FAQ.md)**.

For technical details on data models and fields, see **[SCHEMAS.md](SCHEMAS.md)** and **[schemas/docs/model_relationships.md](schemas/docs/model_relationships.md)** for a visual overview.

## What This Repo Contains
- The data models as a standalone package, `civic_schemas`, under `schemas/` (see [schemas/README.md](schemas/README.md))
- Pipeline code under `src/`, including the stricter pipeline versions of the models in `src/models/`
- Output YAML under:
  - `divisions/<state>/local/`
  - `jurisdictions/<state>/local/`
- Tests under `tests/` (pipeline) and `schemas/tests/` (models)
- Human-facing docs under `docs/`

## Requirements

### System Requirements

| Component | Minimum | Recommended | Notes |
|-----------|---------|-------------|-------|
| **Python** | 3.12+ | 3.12+ | Required for all workflows |
| **uv** | Latest | Latest | Python package manager ([install](https://github.com/astral-sh/uv)) |

### Optional Dependencies

- **DuckDB** - Automatically instantiated in pipeline; can be used manually for data exploration
- **macOS** - `brew` for system package management

## Installation

### Prerequisites: Install `uv`

`uv` is a fast Python package manager. Install it first:

**macOS:**
```sh
brew install uv
```

**Linux:**
```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Windows (WSL2):**
```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Or visit [uv installation guide](https://github.com/astral-sh/uv).**

### Platform-Specific Setup

#### macOS

```sh
# 1. Clone the repository
git clone https://github.com/openstates/jurisdictions.git
cd jurisdictions

# 2. Create virtual environment
uv venv .venv

# 3. Activate virtual environment
source .venv/bin/activate

# 4. Install dependencies
uv sync --all-extras

# 5. Verify installation
uv run ruff check .
uv run pytest -m "not integration and not slow"
```

#### Linux (Ubuntu/Debian)

```sh
# 1. Install system dependencies (if needed)
sudo apt-get update
sudo apt-get install -y python3.12 python3.12-venv python3.12-dev

# 2. Clone and setup
git clone https://github.com/openstates/jurisdictions.git
cd jurisdictions

# 3. Create virtual environment
uv venv .venv

# 4. Activate virtual environment
source .venv/bin/activate

# 5. Install dependencies
uv sync --all-extras

# 6. Verify installation
uv run ruff check .
uv run pytest -m "not integration and not slow"
```

#### Windows (WSL2 Recommended)

```sh
# In WSL2 terminal, follow Linux instructions above

# Or on native Windows (cmd/PowerShell):
# 1. Clone repository
git clone https://github.com/openstates/jurisdictions.git
cd jurisdictions

# 2. Create virtual environment
uv venv .venv

# 3. Activate virtual environment (PowerShell)
.\.venv\Scripts\Activate.ps1

# 4. Install dependencies
uv sync --all-extras

# 5. Verify
uv run ruff check .
uv run pytest -m "not integration and not slow"
```

## Quickstart (New Contributor)
1. Fork this repo on GitHub -> Owner (you) -> Create fork

2. Clone and enter repo.
```sh
git clone <your-repo-url>
cd jurisdictions
```

3. Create virtual environment and install dependencies.
```sh
uv venv .venv
source .venv/bin/activate
uv sync --all-extras
```
The repository is a uv workspace: `uv sync` also installs the `civic-schemas` package from `schemas/` in editable mode, so model changes take effect without reinstalling.

4. Verify local setup.
```sh
uv run ruff check .
uv run pytest -m "not integration and not slow"
```

5. Make changes and push
```sh
git checkout -b <your-new-branch>
<make changes>
git add .
git commit -m "Information about your changes."
git push origin <your-new-branch>
```

6. Create pull request by going to https://github.com/<your-username>/jurisdictions/tree/<your-new-branch> -> Contribute -> Open Pull Request

## Running Tests

### Test Organization

Tests are organized by scope and execution time:

| Test Type | Command | Purpose | When to Use |
|-----------|---------|---------|-----------|
| **Fast Unit Tests** | `uv run pytest -m "not integration and not slow"` | Quick validation of code | Before commits, local development |
| **All Unit Tests** | `uv run pytest -m "not integration"` | Complete unit test coverage | Before PR, CI validation |
| **Integration Tests** | `uv run pytest -m "integration"` | End-to-end pipeline testing | After model changes, before merging |
| **Full Suite** | `uv run pytest` | Everything (includes slow tests) | Final validation, CI/CD |
| **Specific Test** | `uv run pytest tests/path/to/test_file.py::test_name` | Single test function | Debugging specific issues |

### Common Test Commands

```sh
# Fast local check (recommended before commits)
uv run pytest -m "not integration and not slow"

# All tests except slow ones
uv run pytest -m "not integration"

# Full test suite (takes longer)
uv run pytest

# Run tests with verbose output
uv run pytest -v

# Run tests and show output/print statements
uv run pytest -s

# Run only integration tests
uv run pytest -m "integration"

# Run tests matching a pattern
uv run pytest -k "test_division" -v

# Run with coverage report
uv run pytest --cov=src --cov-report=html
```

## Using DuckDB

DuckDB is used in the pipeline for data exploration and validation. It's automatically instantiated when the pipeline runs, but you can also use it manually.

### Automatic Instantiation

When you run the Stage 1 pipeline, DuckDB database is automatically created:

```sh
uv run python src/init_migration/main.py
```

This creates `data/ocdid_pipeline.duckdb` with OCD ID data.

### Manual Usage

**Explore the database:**

```python
import duckdb

# Connect to existing database
conn = duckdb.connect('data/ocdid_pipeline.duckdb')

# List all tables
print(conn.execute("SELECT * FROM information_schema.tables").fetchall())

# Query OCD ID data
result = conn.execute("""
    SELECT * FROM ocdid_data 
    WHERE state = 'ca' 
    LIMIT 5
""").fetchall()

for row in result:
    print(row)

conn.close()
```

**Create a new database for analysis:**

```python
import duckdb

# Create in-memory database for testing
conn = duckdb.connect(':memory:')

# Create a table
conn.execute("""
    CREATE TABLE jurisdictions AS
    SELECT 'ca' as state, 'Los Angeles' as name
    UNION ALL
    SELECT 'wa' as state, 'Seattle' as name
""")

# Query it
result = conn.execute("SELECT * FROM jurisdictions").fetchall()
print(result)

conn.close()
```

### DuckDB Resources

- [DuckDB Documentation](https://duckdb.org/docs/)
- [Python API Reference](https://duckdb.org/docs/api/python/overview)
- See `data/` directory for available databases

## Common Commands

### Development Workflow

```sh
# Create a new branch for your changes
git checkout -b feature/my-feature

# Install/update dependencies after pulling changes
uv sync --all-extras

# Run code quality checks
uv run ruff check .
uv run ruff format .

# Run tests before committing
uv run pytest -m "not integration and not slow"
```

### Data Pipeline

```sh
# Run full Stage 1 pipeline
uv run python src/init_migration/main.py

# Run pipeline for specific states
uv run python src/init_migration/main.py --state ca,wa,tx

# Force re-run (bypass cache)
uv run python src/init_migration/main.py --force

# Run with verbose output
uv run python src/init_migration/main.py --state ca --verbose
```

#### Government Units Survey run

`src.survey_run` runs the canonical path over every record of the Census
Government Units Survey, reading only snapshots already in the snapshot store
(`data/raw/<source>/<release>/<filename>`, see
[docs/init_research_pipeline.md](docs/init_research_pipeline.md#government-units-survey-run)):

```sh
# One state
uv run python -m src.survey_run --state TX --out build/survey

# Several states, with a recorded website check run for Jurisdiction urls
uv run python -m src.survey_run --state TX,CA --out build/survey \
  --website-checks path/to/website_checks.csv

# Every state
uv run python -m src.survey_run --out build/survey
```

It writes Division and Jurisdiction YAML, quarantine and unresolved records,
`survey_run_summary.yaml` (counts per government type, and of Jurisdictions
without a `url` by state and classification), `survey_run_outcomes.csv` (one
row per survey record) and `missing_urls.csv` under `--out`. It exits with
status 2, listing the files, when a required snapshot is missing.

`missing_urls.csv` lists each written Jurisdiction whose `url` is empty, with
its state, classification, name, the website the survey lists for it and why
that was not written (no website listed, not checked, a failed request, or a
server default page). When the CISA `.gov` registry snapshot is on disk, it
also lists `.gov` domains whose registered organization name matches the
Jurisdiction's name in the same state: name-based candidates to review, never
written to a record.

Website checks and the USA.gov state government directory are recorded
before a run:

```sh
# Check listed websites (or --recheck a recorded run) and record them as CSV
uv run python -m src.sources.website_checks --out path/to/website_checks.csv URL ...

# Snapshot the USA.gov state government directory into the snapshot store
uv run python -m src.sources.usagov_state_governments --snapshot-root data/raw
```

### Docker

The pipeline can run in a container. Pass the states as arguments and mount the output folders to keep the results:

```sh
docker build -t jurisdictions .
docker run --rm \
  -v "$PWD/divisions:/app/divisions" -v "$PWD/jurisdictions:/app/jurisdictions" \
  -v "$PWD/data:/app/data" -v "$PWD/logs:/app/logs" \
  jurisdictions --state wa,tx
```

The **Populate states** GitHub Action (`.github/workflows/populate-states.yml`) runs the same image for a comma-separated list of states and opens a PR with the generated YAML. Tick `include_data` to also commit `data/`.

### Maintenance & Troubleshooting

```sh
# Clean up Python cache files
find . -type d -name __pycache__ -exec rm -r {} +
find . -type f -name "*.pyc" -delete

# Update all dependencies
uv sync --all-extras --upgrade

# Verify environment setup
python --version
uv --version
```

## Ways to Contribute

### Update YAML data directly - No coding required
See [CONTRIBUTING.md](CONTRIBUTING.md#update-yaml-data-directly---no-coding-required) for step-by-step instructions.

### Pick up an existing issue - Coding required
See [CONTRIBUTING.md](CONTRIBUTING.md#pick-up-an-existing-issue---coding-required-python) for how to find and work on issues.

## Contributing Guidance
- **Getting started:** See [`CONTRIBUTING.md`](CONTRIBUTING.md) for how to contribute code, data, and improvements
- **Conceptual Q&A:** [`FAQ.md`](FAQ.md) - Understanding [divisions](FAQ.md#what-is-a-division), [jurisdictions](FAQ.md#what-is-a-jurisdiction), [places](FAQ.md#what-is-a-place), and governance
- **Schemas:** [`SCHEMAS.md`](SCHEMAS.md) - Technical details on [Division](SCHEMAS.md#division-model), [Jurisdiction](SCHEMAS.md#jurisdiction-model), [OCDID](schemas/docs/ocd_ids.md), and data structures
- **Model relationships:** [`schemas/docs/model_relationships.md`](schemas/docs/model_relationships.md) - Visual map and detailed connections
- Agent and semi-autonomous workflow rules: `AGENTS.md`
- Pre-commit checklist: `ai_tools/system/pre-commit-checks.instruction.md`
- UV setup details and migration notes: `docs/setup_uv.md`

## Questions?

- **"How do I...?"** Check the [FAQ](FAQ.md) for common questions
- **"What's the data model?"** See [SCHEMAS.md](SCHEMAS.md) for technical details
- **"How do I contribute?"** Read [CONTRIBUTING.md](CONTRIBUTING.md)
- **"Something's broken"** Check `docs/setup_uv.md` for troubleshooting, or open an [issue](https://github.com/openstates/jurisdictions/issues)

## 🚀 YAML-Only Changes & Auto-Merge

For pull requests containing **only YAML file changes** in `divisions/` or `jurisdictions/`:

- ✅ PR automatically merges after approval
- ✅ Branch automatically deletes
- ✅ No manual merge step needed

**How it works:**
1. Create PR with YAML-only changes
2. Workflow verifies files are in safe paths
3. Request reviewer approval
4. Auto-merge triggers automatically

**Learn more:**
- [YAML Auto-Merge Quick Reference](docs/YAML_AUTO_MERGE_QUICK_REFERENCE.md) — 2-minute overview
- [YAML Auto-Merge Workflow](docs/YAML_AUTO_MERGE_WORKFLOW.md) — Technical details & configuration

---

## Notes
- Use `src` package-root imports in code and tests (e.g., `from src.models.division import Division`); import models the pipeline does not tighten from `civic_schemas` (e.g., `from civic_schemas.person import Person`)
- Do not modify core model contracts in `schemas/src/civic_schemas/` or `src/models/` without maintainer approval
- See [CONTRIBUTING.md](CONTRIBUTING.md#documentation-expectations) for documentation expectations when making changes

## Pulling & Reviewing External PRs

If you need to review changes from a pull request created on a forked repository, you can pull them locally:

### Fetch a PR for Local Review

```sh
# Fetch the PR and create a local branch
git fetch origin pull/<PR_NUMBER>/head:<local-branch-name>

# Switch to that branch
git checkout <local-branch-name>

# Review the changes locally
# Run tests, lint, and other validations
uv run pytest -m "not integration and not slow"
uv run ruff check .

# Switch back when done
git checkout main
```

### Example

```sh
# Fetch PR #42 for local review
git fetch origin pull/42/head:review-pr-42
git checkout review-pr-42

# Test the changes
uv run pytest -m "not integration and not slow"

# Return to main
git checkout main
```
