# Upstream sources and the source watcher

The pipeline builds its data from public datasets published by the U.S.
Census Bureau, the National Center for Education Statistics (NCES), Open
Civic Data and Open States. [`config/sources.yaml`](../config/sources.yaml)
lists each of these datasets and the release the pipeline uses. Once a week,
the source watcher checks every dataset for a newer release and opens an issue
when it finds one, so the data never falls behind its sources without anyone
noticing.

## The source registry

Each entry in `config/sources.yaml` describes one dataset:

| Field | Meaning |
|---|---|
| `id` | Short, unique name for the source. |
| `name`, `publisher` | What the dataset is and who publishes it. |
| `url`, `page` | The file or service the pipeline reads, and the publisher's page about it. |
| `release` | The release the pipeline uses: a year, an Open Civic Data commit, or a pointer to where the version is pinned. |
| `cadence` | How often the publisher releases a new version. |
| `module` | The pipeline code that reads the source. |
| `watch` | How the watcher detects a newer release (see below). |

## How a newer release is detected

The `watch` field selects one of three ways to detect a newer release:

- **`url_template`**: for datasets published at a predictable address with
  the year in it, such as the Census Government Units listing, the TIGER/Line
  shapefiles and the NCES school district relationship files. The watcher
  fills in each later year (`step` years apart, up to `lookahead` releases
  ahead) and requests the address. If an address answers, that release is
  out.
- **`github_commit`**: for Open Civic Data, which the pipeline reads from the
  `master` branch. The watcher asks GitHub for the latest commit that changed
  the watched file or folder. A commit other than the one in `release` is an
  upstream change to review.
- **`none`**: for sources the watcher does not check, with the reason. For
  example, the 2020 census population counts do not change until the 2030
  census, and the Open States metadata package is updated by Dependabot.

A source that cannot be reached is listed as unreachable in the report.
It does not make the check fail.

## When a newer release appears

The **Source watcher** GitHub Actions workflow runs every Monday at 07:23
UTC; a maintainer can also start it by hand from the Actions tab. For each
source with a newer release, it opens an issue labelled `source-update` with
the release in use, the release found and its link, the source's cadence,
and the module that reads it. A source that already has an open
`source-update` issue does not get a second one. The job summary lists every
source and its status.

To adopt a new release:

1. Review what changed in the new release.
2. Update the reading module and any test fixtures as needed.
3. In the same pull request, set the source's `release` in
   `config/sources.yaml` to the new value.

Closing the issue then lets the watcher report the next release.

## Running it locally

```bash
uv run python scripts/source_watcher.py check
```

This prints the report as a markdown table. `--markdown PATH` appends it to
a file and `--json PATH` writes the findings as JSON. `--open-issues` opens
issues as the workflow does; it needs `--repo OWNER/NAME` and a
`GITHUB_TOKEN` that can write issues.

## Adding a source

When the pipeline starts reading a new dataset, add an entry for it to
`config/sources.yaml` in the same pull request. The unit tests check that
the registry loads and that every `id` is unique. Any pull request that
changes the registry also runs the watcher, and its job summary shows what
the new entry reports.
