# Agent Suite Plan

Automation roles that keep the data set validated, sourced, tested, fresh and
announced, run on free GitHub services only (public-repo Actions runners,
Issues, Labels, Releases, Discussions, Pages).

## Ground rules

- **Plain scripts first.** Every check that can be a script is a script. No
  free open model reviews PRs reliably, so models never gate a merge.
- **One open-weight model, on CPU.** Model tasks run on the model pinned in
  `config/local_llm.yaml` (Qwen3-4B, Q4_K_M GGUF, Apache-2.0) through Ollama,
  on the Actions runner or a laptop. No hosted inference, no subscription.
  The local model only summarizes, classifies and drafts; it never decides.
- **Escalate, don't stretch.** A task that needs judgment beyond the local
  model goes to a human, or to a commercial model that a contributor runs
  with their own key (`src/clients/gemini.py`, `src/clients/openai.py`).
  Every such task is listed in the register below.
- **People keep control.** Merging, `golden-approved`, model contracts,
  `tests/integration` and `.github/` changes stay with maintainers, enforced
  with CODEOWNERS and branch protection rather than prompts.
- **GitHub is how agents hand off work.** Issues, labels and PRs.
  No separate orchestrator.

## Roster

| # | Agent | Trigger | Scripted work | Local model work |
|---|---|---|---|---|
| 1 | Steward | PR opened, issue opened | Policy checks: golden or model paths changed, `ai_tools/` changed without `catalog.yaml`, issue numbers or "planned" wording in docs, CHANGELOG present for releases. Labels by path. | One-paragraph plain-language PR summary; first-pass issue label. |
| 2 | Validator | Every PR; nightly on `main` | Pydantic load of every YAML, `check_duplicate_ids.py`, `ocdid_validation.py`, `graph_integrity.py`, jurisdiction id format. | None. |
| 3 | Provenance auditor | PRs touching records, `config/`, `src/sources/`; weekly | Every populated field cited; every source locatable with release and retrieval date; no uncited sources. Builds the source registry and a Sources page on Pages. | None. |
| 4 | Test triage | CI, golden or live-sources failure | Collects the full failing output. | Names the failing test and likely cause in an issue or PR comment. |
| 5 | Source watcher | Weekly | Checks each registry source for a new release (ETag / Last-Modified, Census directory listings, OCD repo head) and opens a `source-update` issue naming affected states. | None. |
| 6 | Refresh runner | `refresh-approved` label on a `source-update` issue | Runs `populate-states` as a per-state matrix and opens a PR with record counts added, changed, removed. | None. |
| 7 | Release and notifications | Data PR merged to `main` | Dated GitHub Release, Discussions post, comments on per-state subscription issues, `changes.json` on Pages. | Release-note summary. |
| 8 | Local LLM maintainer | Weekly; PRs touching the model files | See below. | None (it measures the model; it does not use it). |
| 9 | Exceptions agent | Quarantined governments, unpaired districts, integrity issues, failing use-case tests, refresh-PR surprises, `exception` issues | Collects, classifies against the special-case taxonomy, builds a case file from the full graph, tests candidate resolutions against consumer use cases, ranks by impact. See below. | Plain-language summary of the case file. |

## Local LLM maintainer

Owns `config/local_llm.yaml`, `config/local_llm_benchmark.yaml`,
`scripts/local_llm.py`, `.github/workflows/local-llm.yml`, and the LLM and
search clients in `src/clients/` (Gemini, OpenAI, Ollama, DuckDuckGo, Brave).

Built:

- Pinned manifest: Ollama build and GGUF file, both checked by sha256.
- `scripts/local_llm.py setup` installs the model; `benchmark` runs the cases
  and reports pass/fail, tokens and tokens/s per case.
- `local-llm.yml` runs both on the runner's CPU for every PR that changes the
  model, the cases or the script, and on demand.

To build:

1. **Weekly watch (scripted).** New Ollama release; new revision of the
   pinned model repo; new releases from a watchlist of open-weight model
   families, filtered to OSI-approved licenses (Apache-2.0, MIT); live smoke
   of the DuckDuckGo and Brave clients. Anything new opens a
   `local-llm-candidate` issue with the manifest change it implies.
2. **Candidate comparison.** A PR that edits the manifest runs the
   benchmark; a script compares its JSON with the latest `main` result and
   comments with the pass-rate and speed difference. A maintainer decides.
3. **Benchmark growth.** Every time a human or commercial model corrects a
   local-model output (register below), the corrected example becomes a new
   case in `config/local_llm_benchmark.yaml`. The benchmark tracks the work
   the model actually does.
4. **Client alignment.** `src/clients/ollama.py` defaults to `llama3.1:8b`;
   it should read the manifest's model name so the pipeline and the agents
   use the same model. `src/clients/config.py` `Settings` is a dataclass and
   should become a frozen Pydantic model.

Measurement to record once `local-llm.yml` has run: runner tokens/s and
wall time per case, cold (no cache) and warm. On an Apple-silicon laptop the
three cases pass at about 110 tokens/s; the runner's CPU will be slower, and
that number sets how much text per run the agents can afford.

## Exceptions agent

Special cases (consolidated governments, independent cities, aliases,
CDPs missing upstream, unpaired legislative districts, and the rest of
`docs/special_cases.md`) come up constantly and need judgment: which
consumer use cases a case breaks, how much it matters, and whether to
extend a rule, add a cited list entry, or write a new rule. The agent does
everything up to that judgment and hands a person a ranked recommendation.
It builds on `docs/special_cases.md`, `src/ocdid_validation.py`,
`src/graph_integrity.py`, `src/legislative_districts.py` and
`src/sources/census_2020_population.py`, which reach `main` with the rework.

1. **Collect (scripted).** Each exception becomes one `exception` issue,
   deduplicated by a fingerprint (kind, OCD id or GEOID, source). Inputs:
   quarantined governments (`ocdid_validation.py`), unpaired legislative
   districts (`match_legislative_districts`), `check_integrity()` issues,
   failing use-case tests, unexpected changes in refresh PRs, and issues
   contributors open with the `exception` label.
2. **Classify (scripted).** `docs/special_cases.md`'s table becomes
   `config/special_cases.yaml`: each kind, the codes that recognize it (TIGER
   class `C7` / `H6` / `C8`, LSAD, Government Units political code, state),
   the rule or list that handles it, and examples. A match to a known kind
   usually means a list entry; no match means a new kind, which always goes
   to a person.
3. **Case file from the full graph (scripted).** The record's neighborhood
   (counties, governing Jurisdiction, aliases, relationships), its Census
   codes, every source row that cites it, other records with the same codes
   ("12 other `C8` places look like this"), and how earlier cases of the kind
   were resolved. Boundary overlap appears only as a sanity check: a
   relationship comes from a government source that links by identifier,
   never from overlap, so the agent never proposes one from geometry.
4. **Use-case tests (scripted).** A suite of the questions civic
   applications ask of the data: which governments cover this place, which
   counties a city lies in, which Division a Jurisdiction governs, whether
   an alias resolves to its canonical id, whether a legislature's seat counts
   add up. Each candidate resolution (a config entry, an extended rule, a new
   rule) is applied in a scratch run and checked against the integrity
   checks, the use-case suite and the golden diff; the case file reports what
   each candidate fixes, breaks and changes.
5. **Impact (scripted).** Population affected (Census 2020), use cases
   broken, and records touched give each case a score that orders the queue.
   A person confirms the priority.
6. **Recommend and hand off.** The issue lists candidates ranked by how well
   they generalize: extend an existing rule, then a cited list entry in
   `config/`, then a new rule. The local model writes a plain-language
   summary of the case file only. Choosing is `needs:human`; a new kind may
   also be `needs:commercial-model` for a contributor who wants a stronger
   model's analysis.
7. **Close the loop.** The chosen resolution lands with its cited config
   entry or rule, a regression test, a `docs/special_cases.md` row and a
   `config/special_cases.yaml` entry, so the next case of the same shape
   classifies itself.

The taxonomy file and the use-case suite are useful on their own, before
the rest of the agent exists.

## Register: tasks that need a human or a commercial model

Agents apply `needs:human` or `needs:commercial-model` when they escalate,
so actual frequency is queryable with
`gh issue list --label needs:human --state all`. Review the expected
frequencies below against those counts each quarter.

| Task | Agent | Needs | Why the local model is not enough | Expected frequency |
|---|---|---|---|---|
| Merge a PR | all | human | Policy: humans merge. | Every PR. |
| Approve golden drift (`golden-approved`) | Steward | human | Golden files are the test contract. | Per PR touching `tests/sample_output/`; several a month during the rework, rare after. |
| Approve a model-contract change | Steward | human | AGENTS.md requires maintainer approval. | Per proposal; monthly or less. |
| Approve a `tests/integration` change | Steward | human | AGENTS.md requires approval. | Per proposal; monthly or less. |
| Review `.github/` workflow changes | Steward | human | Secrets and token permissions. | Per change; monthly or less. |
| Substantive review of code or data semantics | Steward | human, or commercial model run by a contributor | Multi-file reasoning beyond a 4B model. | Every non-YAML PR. |
| Approve a data refresh (`refresh-approved`) | Source watcher | human | Decides when to spend a pipeline run and accept changes. | Per upstream release: GUS listing yearly; Census of Governments in years ending 2 and 7 (next: 2027); TIGER yearly; OCD master as it changes (check weekly, refresh monthly at most). |
| Review a refresh PR's data changes | Refresh runner | human | Judges whether large changes are real. | Per refresh PR; follows the line above. |
| Hand-research data the sources lack (consolidated governments from Census state descriptions, OCD overrides, CDPs missing upstream, special cases) | Provenance auditor | human, or commercial model with web search | Needs reading PDFs and official sites and citing them; a small model invents. | Per new state and per discrepancy found; several a month while states are added. |
| Submit missing CDPs and ids upstream to OCD | Steward | human | Outward-facing PR to another project. | Batched quarterly. |
| Diagnose a failure the triage summary does not explain | Test triage | human, or commercial model | Root cause spans code and data. | Per unexplained failure; expect a few a month. |
| Explain a live-sources failure (upstream moved or changed) | Test triage | human | Needs checking the provider's site. | Per weekly live-sources failure; a few a year. |
| Accept or reject AI-researched field values (wiki URLs, government websites) | Provenance auditor | human | Values the model proposes need a person to confirm. | Per enrichment PR, one per YAML. |
| Accept a local-model upgrade | Local LLM maintainer | human | Weighs benchmark gains against speed and license. | Per candidate; quarterly at most. |
| Accept new benchmark cases | Local LLM maintainer | human | Cases define what "good" means. | Per escalation that corrected the model. |
| Choose a resolution for an exception of a known kind | Exceptions agent | human | Weighs use cases and generalization; the case file makes it quick. | Several a week while states are added. |
| Decide how to handle a new kind of exception | Exceptions agent | human, or commercial model run by a contributor | Needs a view of the whole data structure and of consumer needs. | A few a month while states are added; rarer after. |
| Approve a new use-case test | Exceptions agent | human | Use-case tests define what consumers can rely on. | Per proposal; monthly or less. |
| Answer contributor questions and set project direction | Steward | human | Community judgment. | Ongoing; weekly check of open issues and Discussions. |

## Rollout

1. Validator and provenance CI jobs; source registry (`config/sources.yaml`
   from `docs/project_sourcing_asof_2026-09-25.csv`); source watcher;
   CODEOWNERS. No model needed.
2. Exceptions agent foundations, once the rework is on `main`:
   `config/special_cases.yaml`, the use-case test suite, then collect,
   classify and case files. No model needed.
3. Local LLM maintainer: watch, candidate comparison, `ollama.py` reads the
   manifest. Measure runner speed first; it bounds the model work in steps 4
   and 5.
4. Steward policy checks; exception candidate testing and impact ranking;
   local-model summaries for PRs, test failures and exception case files.
5. Refresh matrix, releases, Sources page, per-state notifications.
