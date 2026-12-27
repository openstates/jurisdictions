import importlib.util
import json
from pathlib import Path

import httpx
import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "source_watcher.py"
_spec = importlib.util.spec_from_file_location("source_watcher", _SCRIPT)
assert _spec is not None and _spec.loader is not None
source_watcher = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(source_watcher)

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_SHA = "a" * 40
NEW_SHA = "b" * 40


def _source(watch: dict, release: str = "2025", **overrides) -> "source_watcher.Source":
    fields = {
        "id": "example",
        "name": "Example listing",
        "publisher": "Example Bureau",
        "url": "https://data.example.gov/2025.zip",
        "release": release,
        "cadence": "Yearly",
        "module": "src/sources/example.py",
        "watch": watch,
    }
    fields.update(overrides)
    return source_watcher.Source.model_validate(fields)


def _template_source(**watch) -> "source_watcher.Source":
    return _source(
        {
            "kind": "url_template",
            "template": "https://data.example.gov/{year}/units_{yy}.zip",
            **watch,
        }
    )


def _commit_source() -> "source_watcher.Source":
    return _source(
        {"kind": "github_commit", "repo": "org/repo", "path": "data/list.csv"},
        release=OLD_SHA,
        id="upstream",
        name="Upstream list",
    )


def _client(handler) -> httpx.Client:
    return source_watcher.make_client(httpx.MockTransport(handler))


def test_repository_registry_loads_with_unique_ids() -> None:
    registry = source_watcher.load_registry(REPO_ROOT / "config" / "sources.yaml")

    assert registry.sources
    assert len({s.id for s in registry.sources}) == len(registry.sources)
    for source in registry.sources:
        if isinstance(source.watch, source_watcher.UrlTemplateWatch):
            assert source_watcher.candidate_urls(source.watch, source.release)


def test_duplicate_source_ids_are_rejected(tmp_path: Path) -> None:
    entry = _source({"kind": "none", "reason": "test"}).model_dump()
    path = tmp_path / "sources.yaml"
    path.write_text(json.dumps({"sources": [entry, entry]}), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate source ids"):
        source_watcher.load_registry(path)


def test_candidate_urls_step_ahead_and_fill_two_digit_year() -> None:
    watch = source_watcher.UrlTemplateWatch(
        kind="url_template",
        template="https://x.gov/{year}/GRF{yy}.zip",
        step=5,
        lookahead=2,
    )

    assert source_watcher.candidate_urls(watch, "2022") == [
        ("2027", "https://x.gov/2027/GRF27.zip"),
        ("2032", "https://x.gov/2032/GRF32.zip"),
    ]


def test_url_template_reports_the_newest_release_that_answers() -> None:
    live = {
        "https://data.example.gov/2026/units_26.zip",
        "https://data.example.gov/2027/units_27.zip",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200 if str(request.url) in live else 404)

    with _client(handler) as client:
        finding = source_watcher.check_source(client, _template_source(lookahead=3))

    assert finding.status == "newer"
    assert finding.latest == "2027"
    assert finding.link == "https://data.example.gov/2027/units_27.zip"


def test_url_template_is_current_when_later_releases_are_missing() -> None:
    with _client(lambda request: httpx.Response(404)) as client:
        finding = source_watcher.check_source(client, _template_source())

    assert finding.status == "current"
    assert finding.latest is None


def test_url_template_falls_back_to_get_when_head_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(405 if request.method == "HEAD" else 200)

    with _client(handler) as client:
        finding = source_watcher.check_source(client, _template_source())

    assert finding.status == "newer"


def test_unreachable_source_is_reported_not_raised() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with _client(handler) as client:
        finding = source_watcher.check_source(client, _template_source())

    assert finding.status == "unreachable"
    assert "units_26.zip" in (finding.detail or "")


def test_github_commit_reports_a_new_sha_with_compare_link() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/org/repo/commits"
        assert request.url.params["path"] == "data/list.csv"
        return httpx.Response(200, json=[{"sha": NEW_SHA}])

    with _client(handler) as client:
        finding = source_watcher.check_source(client, _commit_source())

    assert finding.status == "newer"
    assert finding.latest == NEW_SHA
    assert finding.link == f"https://github.com/org/repo/compare/{OLD_SHA}...{NEW_SHA}"


def test_github_commit_is_current_when_sha_matches() -> None:
    with _client(lambda request: httpx.Response(200, json=[{"sha": OLD_SHA}])) as client:
        finding = source_watcher.check_source(client, _commit_source())

    assert finding.status == "current"


def test_github_token_is_sent_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json=[{"sha": OLD_SHA}])

    with _client(handler) as client:
        source_watcher.check_source(client, _commit_source())

    assert seen["auth"] == "Bearer secret"


def test_github_api_error_is_reported_as_unreachable() -> None:
    with _client(lambda request: httpx.Response(403, json={})) as client:
        finding = source_watcher.check_source(client, _commit_source())

    assert finding.status == "unreachable"


def test_unwatched_source_carries_its_reason() -> None:
    source = _source({"kind": "none", "reason": "Decennial"})

    with _client(lambda request: httpx.Response(500)) as client:
        finding = source_watcher.check_source(client, source)

    assert finding.status == "unwatched"
    assert finding.detail == "Decennial"


def _registry(*sources) -> "source_watcher.Registry":
    return source_watcher.Registry(sources=list(sources))


def _newer(source, latest: str) -> "source_watcher.Finding":
    return source_watcher.Finding(
        source_id=source.id,
        name=source.name,
        status="newer",
        release=source.release,
        latest=latest,
        link="https://example.gov/new",
    )


def test_open_issues_skips_sources_that_already_have_one() -> None:
    template = _template_source()
    commit = _commit_source()
    posted = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            assert request.url.params["labels"] == "source-update"
            return httpx.Response(
                200, json=[{"title": f"Source update: Upstream list {'c' * 12}"}]
            )
        posted.append(json.loads(request.content))
        return httpx.Response(201, json={"html_url": "https://github.com/o/r/issues/1"})

    findings = [_newer(template, "2026"), _newer(commit, NEW_SHA)]
    with _client(handler) as client:
        opened = source_watcher.open_issues(
            client, "o/r", _registry(template, commit), findings
        )

    assert opened == ["Source update: Example listing 2026"]
    assert len(posted) == 1
    assert posted[0]["labels"] == ["source-update"]
    assert "config/sources.yaml" in posted[0]["body"]
    assert "`example`" in posted[0]["body"]


def test_issue_title_shortens_commit_shas() -> None:
    finding = _newer(_commit_source(), NEW_SHA)

    assert source_watcher.issue_title(finding) == f"Source update: Upstream list {'b' * 12}"


def test_markdown_lists_every_source_and_counts_newer() -> None:
    template = _template_source()
    unwatched = _source({"kind": "none", "reason": "Rare"}, id="rare", name="Rare list")
    findings = [
        _newer(template, "2026"),
        source_watcher.Finding(
            source_id="rare",
            name=unwatched.name,
            status="unwatched",
            release="2025",
            detail="Rare",
        ),
    ]

    report = source_watcher.render_markdown(findings)

    assert "| Example listing | `2025` | 2026 | newer | [link](https://example.gov/new) |" in report
    assert "| Rare list | `2025` |  | unwatched | Rare |" in report
    assert "1 of 2 sources have a newer release" in report


def test_main_writes_reports_and_exits_zero_with_findings(tmp_path: Path) -> None:
    registry = tmp_path / "sources.yaml"
    entry = _template_source().model_dump()
    registry.write_text(json.dumps({"sources": [entry]}), encoding="utf-8")
    markdown = tmp_path / "summary.md"
    out = tmp_path / "findings.json"

    code = source_watcher.main(
        [
            "check",
            "--registry",
            str(registry),
            "--markdown",
            str(markdown),
            "--json",
            str(out),
        ],
        client=_client(lambda request: httpx.Response(200)),
    )

    assert code == 0
    assert "newer" in markdown.read_text(encoding="utf-8")
    assert json.loads(out.read_text(encoding="utf-8"))[0]["latest"] == "2026"


def test_open_issues_without_repo_is_a_usage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)

    with pytest.raises(SystemExit):
        source_watcher.parse_args(["check", "--open-issues"])
