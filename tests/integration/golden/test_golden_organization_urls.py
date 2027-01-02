"""People and meetings pages on the canonical path, compared with their golden files.

A governing body's roster and meeting pages are its Organization's
``metadata.urls``, written from ``config/governing_bodies.yaml``. Each golden
Organization that lists them is compared with the pipeline's record on
``metadata`` and the sources cited for ``metadata.urls``; no golden
Jurisdiction carries them.
"""

from __future__ import annotations

import pytest
import yaml

from tests.integration.golden.gaps import record_gap
from tests.integration.golden.harness import (
    GOLDEN_ROOT,
    JURISDICTIONS,
    ORGANIZATIONS,
    Difference,
    diff_structures,
    format_differences,
    load_yaml_tree,
    record_key,
    render_canonical_golden_fixtures,
    render_other_golden_fixtures,
    render_texas_golden_fixtures,
)

URLS = "metadata.urls"


def _golden(kind: str) -> list[tuple[str, dict]]:
    return [
        (str(path.relative_to(GOLDEN_ROOT)), yaml.safe_load(path.read_text()))
        for path in sorted((GOLDEN_ROOT / kind).rglob("*.yaml"))
    ]


def _listing_urls(record: dict) -> bool:
    return bool((record.get("metadata") or {}).get("urls"))


BODIES_WITH_PAGES = [
    relative
    for relative, record in _golden(ORGANIZATIONS)
    if _listing_urls(record) and record_gap(relative) is None
]


def _urls_and_citations(record: dict) -> dict:
    sourcing = record["sourcing"]
    keys = sourcing["fields"].get(URLS, [])
    return {
        "metadata": record["metadata"],
        f"{URLS} sources": [sourcing["sources"][key] for key in keys],
    }


@pytest.fixture(scope="module")
def rendered_tree(tmp_path_factory):
    root = tmp_path_factory.mktemp("canonical")
    render_canonical_golden_fixtures(root)
    render_texas_golden_fixtures(root)
    render_other_golden_fixtures(root)
    return load_yaml_tree(root)


def test_the_golden_output_lists_pages_on_governing_bodies() -> None:
    assert len(BODIES_WITH_PAGES) >= 7


@pytest.mark.parametrize("relative", BODIES_WITH_PAGES)
def test_a_golden_governing_body_cites_each_listed_page(relative: str) -> None:
    record = yaml.safe_load((GOLDEN_ROOT / relative).read_text())

    assert record["sourcing"]["fields"][URLS]
    assert all(page["url_type"] in ("people", "meetings") for page in record["metadata"]["urls"])


@pytest.mark.parametrize("relative", [relative for relative, _ in _golden(JURISDICTIONS)])
def test_a_golden_jurisdiction_lists_no_body_pages(relative: str) -> None:
    record = yaml.safe_load((GOLDEN_ROOT / relative).read_text())

    assert not (record.get("metadata") or {}).get("urls")
    assert URLS not in record["sourcing"]["fields"]


@pytest.mark.integration
@pytest.mark.golden
@pytest.mark.parametrize("relative", BODIES_WITH_PAGES)
def test_golden_metadata_urls_match_pipeline_record(relative: str, rendered_tree) -> None:
    expected = yaml.safe_load((GOLDEN_ROOT / relative).read_text())
    counterparts = rendered_tree.get((ORGANIZATIONS, record_key(expected)), [])
    assert len(counterparts) == 1, f"{relative}: expected one pipeline record"
    _, actual = counterparts[0]

    differences = [
        Difference(relative, path, exp, act)
        for path, exp, act in diff_structures(
            _urls_and_citations(expected), _urls_and_citations(actual)
        )
    ]
    assert not differences, "\n" + format_differences(differences)
