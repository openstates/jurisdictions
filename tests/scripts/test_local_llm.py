import asyncio
import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "local_llm.py"
_spec = importlib.util.spec_from_file_location("local_llm", _SCRIPT)
assert _spec is not None and _spec.loader is not None
local_llm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(local_llm)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _spec_for(**overrides) -> "local_llm.ModelSpec":
    fields = {
        "name": "tiny",
        "source": "https://example.org/tiny",
        "url": "https://example.org/tiny.gguf",
        "sha256": "0" * 64,
        "size_bytes": 1,
        "license": "apache-2.0",
    }
    fields.update(overrides)
    return local_llm.ModelSpec(**fields)


def test_repository_manifest_and_cases_load() -> None:
    manifest = local_llm.load_manifest(REPO_ROOT / "config" / "local_llm.yaml")
    cases = local_llm.load_cases(REPO_ROOT / "config" / "local_llm_benchmark.yaml")

    assert manifest.model.url.endswith(".gguf")
    assert len(manifest.model.sha256) == 64
    assert cases and all(case.expect for case in cases)


def test_answer_passes_only_with_every_expected_string_in_any_case() -> None:
    case = local_llm.BenchmarkCase(
        name="c", task="t", prompt="p", expect=["Texas", "12"]
    )

    assert local_llm.passes(case, "In TEXAS, 12 divisions were added.")
    assert not local_llm.passes(case, "In Texas, divisions were added.")


def test_tokens_per_second_from_ollama_nanoseconds() -> None:
    assert local_llm.tokens_per_second(50, 10_000_000_000) == 5.0
    assert local_llm.tokens_per_second(50, 0) == 0.0


def test_modelfile_points_at_the_gguf_and_sets_context() -> None:
    text = local_llm.modelfile(_spec_for(num_ctx=8192), Path("/cache/tiny.gguf"))

    assert text == "FROM /cache/tiny.gguf\nPARAMETER num_ctx 8192\n"


def test_download_keeps_a_cached_file_whose_checksum_matches(
    tmp_path: Path, monkeypatch
) -> None:
    body = b"gguf bytes"
    dest = tmp_path / "tiny.gguf"
    dest.write_bytes(body)
    spec = _spec_for(sha256=hashlib.sha256(body).hexdigest())

    def _no_network(*args, **kwargs):
        raise AssertionError("a matching cached file must not be downloaded again")

    monkeypatch.setattr(local_llm.httpx, "stream", _no_network)

    assert local_llm.download(spec, tmp_path) == dest


def test_download_rejects_a_file_whose_checksum_differs(
    tmp_path: Path, monkeypatch
) -> None:
    class _Response:
        def raise_for_status(self) -> None:
            return None

        def iter_bytes(self, size: int):
            yield b"tampered"

        def __enter__(self):
            return self

        def __exit__(self, *exc) -> None:
            return None

    monkeypatch.setattr(local_llm.httpx, "stream", lambda *a, **k: _Response())
    spec = _spec_for(sha256=hashlib.sha256(b"expected").hexdigest())

    with pytest.raises(ValueError, match="sha256"):
        local_llm.download(spec, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_run_case_reports_pass_tokens_and_speed() -> None:
    calls: list[dict] = []

    class _Client:
        async def generate(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(
                response="data",
                eval_count=4,
                eval_duration=2_000_000_000,
                total_duration=3_000_000_000,
            )

    case = local_llm.BenchmarkCase(name="label", task="t", prompt="p", expect=["data"])
    result = asyncio.run(local_llm.run_case(_Client(), _spec_for(think=False), case))

    assert result.passed
    assert result.output_tokens == 4
    assert result.tokens_per_second == 2.0
    assert result.seconds == 3.0
    assert calls[0]["model"] == "tiny"
    assert calls[0]["think"] is False
    assert calls[0]["options"] == {"temperature": 0}


def test_markdown_report_lists_each_case() -> None:
    results = [
        local_llm.CaseResult(
            name="label",
            passed=True,
            output="data",
            output_tokens=4,
            seconds=3.0,
            tokens_per_second=2.0,
        )
    ]

    report = local_llm.render_markdown(_spec_for(), results)

    assert "tiny" in report
    assert "| label | pass | 4 | 2.0 | 3.0 |" in report
    assert "1 of 1 cases passed" in report
