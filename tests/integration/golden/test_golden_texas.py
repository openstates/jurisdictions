"""The Texas path builds the state, county and school district from the controlled fixtures.

``test_golden_pipeline_output`` compares the records it writes with the golden files.
"""

from __future__ import annotations

import pytest

from src.render_yaml import render_yaml
from tests.integration.golden.harness import (
    DIVISIONS,
    JURISDICTIONS,
    compare_trees,
    render_texas_golden_fixtures,
)

STATE_CENSUS_ID = "227541"
TRAVIS_COUNTY_CENSUS_ID = "191593"
AUSTIN_ISD_CENSUS_ID = "213227"


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    root = tmp_path_factory.mktemp("texas")
    models, quarantines, written = render_texas_golden_fixtures(root)
    return root, models, quarantines, written


@pytest.mark.integration
@pytest.mark.golden
def test_texas_path_builds_the_state_county_and_school_district(rendered) -> None:
    _, models, quarantines, written = rendered

    assert set(models) == {STATE_CENSUS_ID, TRAVIS_COUNTY_CENSUS_ID, AUSTIN_ISD_CENSUS_ID}
    assert [str(record.ocdid) for record in models[STATE_CENSUS_ID]] == [
        "ocd-division/country:us/state:tx",
        "ocd-jurisdiction/country:us/state:tx/government",
        "ocd-division/country:us/state:tx/sldu:14",
        "ocd-division/country:us/state:tx/sldl:49",
    ]
    assert [str(record.ocdid) for record in models[AUSTIN_ISD_CENSUS_ID]] == [
        "ocd-division/country:us/state:tx/county:travis/school_district:austin_isd",
        (
            "ocd-jurisdiction/country:us/state:tx/county:travis/school_district:austin_isd"
            "/school_system"
        ),
    ]
    assert len(written) == 8
    assert quarantines == []


@pytest.mark.integration
@pytest.mark.golden
def test_texas_path_renders_deterministically(rendered, tmp_path) -> None:
    first_root, _, first_quarantines, _ = rendered
    _, second_quarantines, _ = render_texas_golden_fixtures(tmp_path)

    assert compare_trees(first_root, tmp_path, kinds=(DIVISIONS, JURISDICTIONS)) == []
    assert [render_yaml(record) for record in first_quarantines] == [
        render_yaml(record) for record in second_quarantines
    ]
