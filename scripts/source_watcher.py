"""Check each upstream source in config/sources.yaml for a release newer than the one in use.

    uv run python scripts/source_watcher.py check [--json PATH] [--markdown PATH]
        [--open-issues --repo OWNER/NAME]

For a ``url_template`` source the watcher requests the template's URL for each
later release (``step`` years apart, up to ``lookahead`` of them); one that
answers 200 is a newer release. For a ``github_commit`` source it asks the
GitHub API for the latest commit touching the watched path; a SHA other than
``release`` is an upstream change. Sources watched as ``none`` are listed with
their reason. A source that cannot be reached is reported, not treated as an
error, so the command exits 0 whenever the registry itself is valid.

With ``--open-issues`` it opens one ``source-update`` issue per source that
has a newer release, unless an open issue for that source already exists.
GitHub requests use ``GITHUB_TOKEN`` when it is set.
"""

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]
REGISTRY = REPO_ROOT / "config" / "sources.yaml"
GITHUB_API = "https://api.github.com"
LABEL = "source-update"
TITLE_PREFIX = "Source update: "
TIMEOUT = httpx.Timeout(30.0)
USER_AGENT = "jurisdictions-source-watcher"

logger = logging.getLogger(__name__)

Status = Literal["newer", "current", "unwatched", "unreachable"]


class UrlTemplateWatch(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["url_template"]
    template: str
    step: int = Field(default=1, ge=1)
    lookahead: int = Field(default=1, ge=1)


class GithubCommitWatch(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["github_commit"]
    repo: str
    path: str
    branch: str | None = None


class NoWatch(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["none"]
    reason: str


Watch = Annotated[
    UrlTemplateWatch | GithubCommitWatch | NoWatch, Field(discriminator="kind")
]


class Source(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    publisher: str
    url: str
    page: str | None = None
    release: str
    cadence: str
    module: str
    watch: Watch


class Registry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sources: list[Source]


class Finding(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    name: str
    status: Status
    release: str
    latest: str | None = None
    link: str | None = None
    detail: str | None = None


def load_registry(path: Path = REGISTRY) -> Registry:
    with path.open(encoding="utf-8") as handle:
        registry = Registry.model_validate(yaml.safe_load(handle))
    ids = [source.id for source in registry.sources]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate source ids in {path}: {duplicates}")
    return registry


def candidate_urls(watch: UrlTemplateWatch, release: str) -> list[tuple[str, str]]:
    """``(year, url)`` for each later release the template could hold, nearest first."""
    year = int(release)
    years = [year + watch.step * n for n in range(1, watch.lookahead + 1)]
    return [
        (str(y), watch.template.format(year=y, yy=f"{y % 100:02d}")) for y in years
    ]


def probe(client: httpx.Client, url: str) -> int | None:
    """The status ``url`` answers with, or None when it cannot be reached."""
    try:
        response = client.head(url, follow_redirects=True)
        if response.status_code in (403, 405, 501):
            with client.stream("GET", url, follow_redirects=True) as streamed:
                return streamed.status_code
        return response.status_code
    except httpx.HTTPError as exc:
        logger.warning("probe failed", extra={"url": url, "error": str(exc)})
        return None


def check_url_template(
    client: httpx.Client, source: Source, watch: UrlTemplateWatch
) -> Finding:
    newest: tuple[str, str] | None = None
    unreachable: list[str] = []
    for year, url in candidate_urls(watch, source.release):
        status = probe(client, url)
        if status is None:
            unreachable.append(url)
        elif status == 200:
            newest = (year, url)
    if newest:
        return Finding(
            source_id=source.id,
            name=source.name,
            status="newer",
            release=source.release,
            latest=newest[0],
            link=newest[1],
        )
    if unreachable:
        return Finding(
            source_id=source.id,
            name=source.name,
            status="unreachable",
            release=source.release,
            detail="no answer from " + ", ".join(unreachable),
        )
    return Finding(
        source_id=source.id, name=source.name, status="current", release=source.release
    )


def github_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def check_github_commit(
    client: httpx.Client, source: Source, watch: GithubCommitWatch
) -> Finding:
    params = {"path": watch.path, "per_page": "1"}
    if watch.branch:
        params["sha"] = watch.branch
    try:
        response = client.get(
            f"{GITHUB_API}/repos/{watch.repo}/commits",
            params=params,
            headers=github_headers(),
        )
        response.raise_for_status()
        commits = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning(
            "github commit lookup failed",
            extra={"repo": watch.repo, "path": watch.path, "error": str(exc)},
        )
        return Finding(
            source_id=source.id,
            name=source.name,
            status="unreachable",
            release=source.release,
            detail=f"GitHub API: {exc}",
        )
    if not commits:
        return Finding(
            source_id=source.id,
            name=source.name,
            status="unreachable",
            release=source.release,
            detail=f"no commits touch {watch.path}",
        )
    latest = commits[0]["sha"]
    if latest == source.release:
        return Finding(
            source_id=source.id,
            name=source.name,
            status="current",
            release=source.release,
        )
    return Finding(
        source_id=source.id,
        name=source.name,
        status="newer",
        release=source.release,
        latest=latest,
        link=f"https://github.com/{watch.repo}/compare/{source.release}...{latest}",
    )


def check_source(client: httpx.Client, source: Source) -> Finding:
    watch = source.watch
    if isinstance(watch, UrlTemplateWatch):
        return check_url_template(client, source, watch)
    if isinstance(watch, GithubCommitWatch):
        return check_github_commit(client, source, watch)
    return Finding(
        source_id=source.id,
        name=source.name,
        status="unwatched",
        release=source.release,
        detail=watch.reason,
    )


def check_all(client: httpx.Client, registry: Registry) -> list[Finding]:
    findings = [check_source(client, source) for source in registry.sources]
    for finding in findings:
        logger.debug(
            "source checked",
            extra={"source": finding.source_id, "status": finding.status},
        )
    return findings


def short(release: str | None) -> str:
    if release and len(release) == 40 and all(c in "0123456789abcdef" for c in release):
        return release[:12]
    return release or ""


def issue_title(finding: Finding) -> str:
    return f"{TITLE_PREFIX}{finding.name} {short(finding.latest)}"


def issue_body(source: Source, finding: Finding) -> str:
    lines = [
        (
            f"The source watcher found a newer release of **{source.name}** "
            f"({source.publisher})."
        ),
        "",
        "| | |",
        "|---|---|",
        f"| In use | `{finding.release}` |",
        f"| Found | `{finding.latest}` |",
        f"| Link | {finding.link} |",
        f"| Cadence | {source.cadence} |",
        f"| Module | `{source.module}` |",
    ]
    if source.page:
        lines.append(f"| Publisher page | {source.page} |")
    lines += [
        "",
        (
            "To adopt it, review what changed and bring the module and any "
            f"fixtures in line; the same change moves `release` for `{source.id}` "
            "in `config/sources.yaml` to the new value."
        ),
    ]
    return "\n".join(lines) + "\n"


def open_issue_titles(client: httpx.Client, repo: str) -> list[str]:
    response = client.get(
        f"{GITHUB_API}/repos/{repo}/issues",
        params={"labels": LABEL, "state": "open", "per_page": "100"},
        headers=github_headers(),
    )
    response.raise_for_status()
    return [issue["title"] for issue in response.json()]


def open_issues(
    client: httpx.Client, repo: str, registry: Registry, findings: list[Finding]
) -> list[str]:
    """Open an issue for each newer release without one; the titles opened."""
    sources = {source.id: source for source in registry.sources}
    existing = open_issue_titles(client, repo)
    opened = []
    for finding in findings:
        if finding.status != "newer":
            continue
        prefix = f"{TITLE_PREFIX}{finding.name} "
        if any(title.startswith(prefix) for title in existing):
            logger.info("issue already open", extra={"source": finding.source_id})
            continue
        title = issue_title(finding)
        response = client.post(
            f"{GITHUB_API}/repos/{repo}/issues",
            json={
                "title": title,
                "body": issue_body(sources[finding.source_id], finding),
                "labels": [LABEL],
            },
            headers=github_headers(),
        )
        response.raise_for_status()
        logger.info(
            "issue opened",
            extra={"source": finding.source_id, "url": response.json()["html_url"]},
        )
        opened.append(title)
    return opened


def render_markdown(findings: list[Finding]) -> str:
    newer = sum(f.status == "newer" for f in findings)
    lines = [
        "## Upstream sources",
        "",
        "| source | in use | latest | status | details |",
        "|---|---|---|---|---|",
    ]
    for f in findings:
        details = f"[link]({f.link})" if f.link else (f.detail or "")
        lines.append(
            f"| {f.name} | `{short(f.release)}` | {short(f.latest)} "
            f"| {f.status} | {details} |"
        )
    lines += ["", f"{newer} of {len(findings)} sources have a newer release", ""]
    return "\n".join(lines)


def make_client(transport: httpx.BaseTransport | None = None) -> httpx.Client:
    return httpx.Client(
        timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}, transport=transport
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check every source for a newer release")
    check.add_argument("--registry", type=Path, default=REGISTRY)
    check.add_argument("--json", type=Path, help="write the findings as JSON")
    check.add_argument("--markdown", type=Path, help="append a markdown report")
    check.add_argument(
        "--open-issues",
        action="store_true",
        help="open a source-update issue for each newer release",
    )
    check.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY"),
        help="OWNER/NAME for --open-issues (default: $GITHUB_REPOSITORY)",
    )
    args = parser.parse_args(argv)
    if args.open_issues and not args.repo:
        parser.error("--open-issues needs --repo or GITHUB_REPOSITORY")
    return args


def main(argv: list[str] | None = None, client: Any = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args(argv)
    registry = load_registry(args.registry)
    with client or make_client() as http:
        findings = check_all(http, registry)
        report = render_markdown(findings)
        print(report)
        if args.markdown:
            with args.markdown.open("a", encoding="utf-8") as handle:
                handle.write(report)
        if args.json:
            args.json.write_bytes(
                TypeAdapter(list[Finding]).dump_json(findings, indent=2)
            )
        if args.open_issues:
            open_issues(http, args.repo, registry, findings)
    return 0


if __name__ == "__main__":
    sys.exit(main())
