"""Governing bodies on the canonical path, compared with their golden files.

The pipeline writes a Jurisdiction's governing body from
``config/governing_bodies.yaml`` as an Organization file of its own. Each
golden Organization below is compared with the pipeline's record of the
same id, field by field and by path.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from tests.integration.golden.harness import (
    FILE_PATH_FIELD,
    GOLDEN_ROOT,
    ORGANIZATIONS,
    Difference,
    diff_structures,
    format_differences,
    load_yaml_tree,
    record_key,
    render_canonical_golden_fixtures,
)

SAUSALITO_COUNCIL = (
    "organizations/test/ca/municipal/"
    "sausalito_city_council_371fd304-d888-5824-9898-d28dbc4e35b7.yaml"
)
TACOMA_COUNCIL = (
    "organizations/test/wa/municipal/"
    "tacoma_city_council_9ba7db55-e7b5-5989-8d83-32d4b849ff7f.yaml"
)


@pytest.fixture(scope="module")
def rendered_tree(tmp_path_factory):
    root = tmp_path_factory.mktemp("canonical")
    render_canonical_golden_fixtures(root)
    return load_yaml_tree(root)


@pytest.mark.integration
@pytest.mark.golden
@pytest.mark.parametrize(
    "relative",
    [
        pytest.param(SAUSALITO_COUNCIL, id="sausalito"),
        pytest.param(TACOMA_COUNCIL, id="tacoma"),
    ],
)
def test_golden_governing_body_matches_pipeline_organization(
    relative: str, rendered_tree
) -> None:
    expected = yaml.safe_load((GOLDEN_ROOT / relative).read_text())
    counterparts = rendered_tree.get((ORGANIZATIONS, record_key(expected)), [])
    assert len(counterparts) == 1, f"{relative}: expected one pipeline record"
    actual_relative, actual = counterparts[0]

    differences = []
    if actual_relative != Path(relative):
        differences.append(
            Difference(relative, FILE_PATH_FIELD, relative, str(actual_relative))
        )
    differences += [
        Difference(relative, path, exp, act)
        for path, exp, act in diff_structures(expected, actual)
    ]
    assert not differences, "\n" + format_differences(differences)
