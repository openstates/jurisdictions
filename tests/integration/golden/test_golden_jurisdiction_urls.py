"""People and meetings pages on the canonical path, compared with their golden files.

The pipeline writes a Jurisdiction's ``metadata.urls`` from
``config/jurisdiction_urls.yaml``. Each golden Jurisdiction below is compared
with the pipeline's record on ``metadata`` and the sources cited for
``metadata.urls``.
"""

from __future__ import annotations

import pytest
import yaml

from tests.integration.golden.harness import (
    GOLDEN_ROOT,
    JURISDICTIONS,
    Difference,
    diff_structures,
    format_differences,
    load_yaml_tree,
    render_canonical_golden_fixtures,
)

SAUSALITO = (
    "jurisdictions/test/ca/local/city_of_sausalito_7539e65b-3a49-5e24-82b4-3a5bc6f72aad.yaml"
)
TACOMA = "jurisdictions/test/wa/local/city_of_tacoma_104f8f72-25fb-56ae-9a22-b4f1e0ac8ccf.yaml"


def _urls_and_citations(record: dict) -> dict:
    sourcing = record["sourcing"]
    keys = sourcing["fields"].get("metadata.urls", [])
    return {
        "metadata": record["metadata"],
        "metadata.urls sources": [sourcing["sources"][key] for key in keys],
    }


@pytest.fixture(scope="module")
def rendered_tree(tmp_path_factory):
    root = tmp_path_factory.mktemp("canonical")
    render_canonical_golden_fixtures(root)
    return load_yaml_tree(root)


@pytest.mark.integration
@pytest.mark.golden
@pytest.mark.parametrize(
    "relative",
    [pytest.param(SAUSALITO, id="sausalito"), pytest.param(TACOMA, id="tacoma")],
)
def test_golden_metadata_urls_match_pipeline_record(relative: str, rendered_tree) -> None:
    expected = yaml.safe_load((GOLDEN_ROOT / relative).read_text())
    counterparts = rendered_tree.get((JURISDICTIONS, expected["ocdid"]), [])
    assert len(counterparts) == 1, f"{relative}: expected one pipeline record"
    _, actual = counterparts[0]

    differences = [
        Difference(relative, path, exp, act)
        for path, exp, act in diff_structures(
            _urls_and_citations(expected), _urls_and_citations(actual)
        )
    ]
    assert not differences, "\n" + format_differences(differences)
