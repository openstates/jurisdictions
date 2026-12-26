"""Install and benchmark the local model named in config/local_llm.yaml.

    uv run python scripts/local_llm.py setup [--cache-dir DIR]
    uv run python scripts/local_llm.py benchmark [--json PATH] [--markdown PATH]

``setup`` downloads the model's GGUF file into the cache directory unless a
copy with the manifest's sha256 is already there, then registers it with the
running Ollama daemon under the manifest's name. ``benchmark`` sends each case
in config/local_llm_benchmark.yaml to that model and reports, per case,
whether the answer contains the expected text, how many tokens it generated,
and how fast. Both need the Ollama daemon (``ollama serve``) and the
``local`` extra (``uv sync --extra local``).
"""

import argparse
import asyncio
import hashlib
import logging
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

MANIFEST = REPO_ROOT / "config" / "local_llm.yaml"
CASES = REPO_ROOT / "config" / "local_llm_benchmark.yaml"
DEFAULT_CACHE = Path.home() / ".cache" / "jurisdictions-llm"
CHUNK = 1 << 20

logger = logging.getLogger(__name__)


class RuntimeSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    ollama_version: str
    linux_amd64_sha256: str


class ModelSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    source: str
    url: str
    sha256: str
    size_bytes: int
    license: str
    think: bool | None = None
    num_ctx: int | None = None


class Manifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    runtime: RuntimeSpec
    model: ModelSpec


class BenchmarkCase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    task: str
    prompt: str
    expect: list[str]


class CaseResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    passed: bool
    output: str
    output_tokens: int
    seconds: float
    tokens_per_second: float


def _load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def load_manifest(path: Path = MANIFEST) -> Manifest:
    return Manifest.model_validate(_load_yaml(path))


def load_cases(path: Path = CASES) -> list[BenchmarkCase]:
    return [BenchmarkCase.model_validate(case) for case in _load_yaml(path)["cases"]]


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def download(spec: ModelSpec, cache_dir: Path) -> Path:
    """The model's GGUF file in ``cache_dir``, fetched only when missing or changed."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / spec.url.rsplit("/", 1)[-1]
    if dest.exists() and sha256_of(dest) == spec.sha256:
        logger.info("using cached model file", extra={"path": str(dest)})
        return dest
    partial = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    logger.info("downloading model file", extra={"url": spec.url})
    with (
        httpx.stream("GET", spec.url, follow_redirects=True, timeout=60) as response,
        partial.open("wb") as out,
    ):
        response.raise_for_status()
        for chunk in response.iter_bytes(CHUNK):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != spec.sha256:
        partial.unlink()
        raise ValueError(
            f"sha256 of {spec.url} is {digest.hexdigest()}, manifest expects {spec.sha256}"
        )
    partial.replace(dest)
    return dest


def modelfile(spec: ModelSpec, gguf: Path) -> str:
    lines = [f"FROM {gguf}"]
    if spec.num_ctx is not None:
        lines.append(f"PARAMETER num_ctx {spec.num_ctx}")
    return "\n".join(lines) + "\n"


def register(spec: ModelSpec, gguf: Path) -> None:
    """Create (or replace) the Ollama model ``spec.name`` from ``gguf``."""
    with tempfile.TemporaryDirectory() as workdir:
        path = Path(workdir) / "Modelfile"
        path.write_text(modelfile(spec, gguf), encoding="utf-8")
        subprocess.run(["ollama", "create", spec.name, "-f", str(path)], check=True)


def passes(case: BenchmarkCase, output: str) -> bool:
    text = output.lower()
    return all(expected.lower() in text for expected in case.expect)


def tokens_per_second(count: int, duration_ns: int) -> float:
    return count / (duration_ns / 1e9) if duration_ns else 0.0


async def run_case(client: Any, spec: ModelSpec, case: BenchmarkCase) -> CaseResult:
    started = time.monotonic()
    response = await client.generate(
        model=spec.name,
        prompt=case.prompt,
        think=spec.think,
        options={"temperature": 0},
    )
    output = (response.response or "").strip()
    count = response.eval_count or 0
    total = response.total_duration
    return CaseResult(
        name=case.name,
        passed=passes(case, output),
        output=output,
        output_tokens=count,
        seconds=total / 1e9 if total else time.monotonic() - started,
        tokens_per_second=tokens_per_second(count, response.eval_duration or 0),
    )


async def benchmark(spec: ModelSpec, cases: list[BenchmarkCase]) -> list[CaseResult]:
    from src.clients.ollama import make_ollama_client

    client = make_ollama_client()
    return [await run_case(client, spec, case) for case in cases]


def render_markdown(spec: ModelSpec, results: list[CaseResult]) -> str:
    passed = sum(result.passed for result in results)
    lines = [
        f"## Local model benchmark: {spec.name}",
        "",
        f"[{spec.source}]({spec.source}) ({spec.license})",
        "",
        "| case | result | tokens | tokens/s | seconds |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {r.name} | {'pass' if r.passed else 'fail'} | {r.output_tokens} "
        f"| {r.tokens_per_second:.1f} | {r.seconds:.1f} |"
        for r in results
    ]
    lines += ["", f"{passed} of {len(results)} cases passed", ""]
    for r in results:
        lines += [f"### {r.name}", "", "```text", r.output, "```", ""]
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup", help="download and register the model")
    setup.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    bench = commands.add_parser("benchmark", help="run the benchmark cases")
    bench.add_argument("--json", type=Path, help="write the results as JSON")
    bench.add_argument("--markdown", type=Path, help="append a markdown report")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args(argv)
    spec = load_manifest().model
    if args.command == "setup":
        register(spec, download(spec, args.cache_dir))
        return 0
    results = asyncio.run(benchmark(spec, load_cases()))
    report = render_markdown(spec, results)
    print(report)
    if args.markdown:
        with args.markdown.open("a", encoding="utf-8") as handle:
            handle.write(report)
    if args.json:
        args.json.write_bytes(TypeAdapter(list[CaseResult]).dump_json(results, indent=2))
    logger.info(
        "benchmark finished",
        extra={"model": spec.name, "passed": sum(r.passed for r in results)},
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
