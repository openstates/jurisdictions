"""The Texas golden records built by the pipeline from the controlled fixtures.

Each Texas state, legislative district, county, and school district golden file
is compared field by field with the record the pipeline renders. A comparison
expected to fail names the open issue that tracks the difference.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from src.render_yaml import render_yaml
from tests.integration.golden.harness import (
    DIVISIONS,
    FILE_PATH_FIELD,
    GOLDEN_ROOT,
    JURISDICTIONS,
    Difference,
    compare_trees,
    diff_structures,
    format_differences,
    load_yaml_tree,
    render_texas_golden_fixtures,
)

STATE_CENSUS_ID = "227541"
TRAVIS_COUNTY_CENSUS_ID = "191593"
AUSTIN_ISD_CENSUS_ID = "213227"

TEXAS = "divisions/test/tx/local/texas_cd6ee460-f1d4-5a7d-9359-d589febbd469.yaml"
SENATE_14 = (
    "divisions/test/tx/local/"
    "texas_state_senate_district_14_1e802966-e86b-5c0b-a077-0dac33a13ab2.yaml"
)
HOUSE_49 = (
    "divisions/test/tx/local/"
    "texas_state_house_district_49_25d11420-8039-5f5a-a1fe-1fb5a47de8bd.yaml"
)
TRAVIS = "divisions/test/tx/local/travis_county_bcaf5406-8cb9-5a04-bb66-6ae1980c570c.yaml"
AUSTIN_ISD = (
    "divisions/test/tx/local/"
    "austin_independent_school_district_1ed44a74-73c4-58ef-8c19-8c030b6e8381.yaml"
)
TEXAS_GOVERNMENT = (
    "jurisdictions/test/tx/local/state_of_texas_83a70ed3-09ae-5982-837f-0d74d72ab6ec.yaml"
)
TRAVIS_GOVERNMENT = (
    "jurisdictions/test/tx/local/travis_county_86e20401-49da-5559-ab31-650fb4507aa3.yaml"
)
AUSTIN_ISD_SCHOOL_SYSTEM = (
    "jurisdictions/test/tx/local/"
    "austin_independent_school_district_d21540a3-85d9-5ce8-b58d-967ccf123f33.yaml"
)


def _expected_failure(reason: str):
    return pytest.mark.xfail(reason=reason, strict=True)


SCHOOL_DISTRICT_ID = (
    "#300: the school district id is built from its TIGER name, not matched "
    "to the roster by Census GEOID"
)
TEXAS_GOLDEN_FILES = [
    pytest.param(TEXAS, id="state"),
    pytest.param(SENATE_14, id="sldu-14"),
    pytest.param(HOUSE_49, id="sldl-49"),
    pytest.param(TRAVIS, id="travis-county"),
    pytest.param(
        AUSTIN_ISD,
        id="austin-isd",
        marks=_expected_failure(
            f"{SCHOOL_DISTRICT_ID}; #301: display_name is the roster's lowercase name"
        ),
    ),
    pytest.param(
        TEXAS_GOVERNMENT,
        id="state-government",
        marks=_expected_failure(
            "#293: name in survey capitals; #294: url empty but cited"
        ),
    ),
    pytest.param(
        TRAVIS_GOVERNMENT,
        id="travis-county-government",
        marks=_expected_failure(
            "#293: name in survey capitals; #294: url from the survey"
        ),
    ),
    pytest.param(
        AUSTIN_ISD_SCHOOL_SYSTEM,
        id="austin-isd-school-system",
        marks=_expected_failure(
            f"{SCHOOL_DISTRICT_ID}; #293: name in survey capitals; "
            "#294: url from the survey"
        ),
    ),
]


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    root = tmp_path_factory.mktemp("texas")
    models, quarantines, written = render_texas_golden_fixtures(root)
    return root, models, quarantines, written


@pytest.mark.integration
@pytest.mark.golden
def test_texas_path_builds_the_state_and_county_and_quarantines_the_school_district(
    rendered,
) -> None:
    _, models, quarantines, written = rendered

    assert set(models) == {STATE_CENSUS_ID, TRAVIS_COUNTY_CENSUS_ID}
    assert [str(record.ocdid) for record in models[STATE_CENSUS_ID]] == [
        "ocd-division/country:us/state:tx",
        "ocd-jurisdiction/country:us/state:tx/government",
        "ocd-division/country:us/state:tx/sldu:14",
        "ocd-division/country:us/state:tx/sldl:49",
    ]
    assert len(written) == 6
    assert [record.government.census_government_id for record in quarantines] == [
        AUSTIN_ISD_CENSUS_ID
    ]


@pytest.mark.integration
@pytest.mark.golden
def test_texas_path_renders_deterministically(rendered, tmp_path) -> None:
    first_root, _, first_quarantines, _ = rendered
    _, second_quarantines, _ = render_texas_golden_fixtures(tmp_path)

    assert compare_trees(first_root, tmp_path, kinds=(DIVISIONS, JURISDICTIONS)) == []
    assert [render_yaml(record) for record in first_quarantines] == [
        render_yaml(record) for record in second_quarantines
    ]


@pytest.mark.integration
@pytest.mark.golden
@pytest.mark.parametrize("relative", TEXAS_GOLDEN_FILES)
def test_texas_golden_file_matches_pipeline_record(relative: str, rendered) -> None:
    root, *_ = rendered
    relative_path = Path(relative)
    expected = yaml.safe_load((GOLDEN_ROOT / relative_path).read_text())
    counterparts = load_yaml_tree(root).get(
        (relative_path.parts[0], expected["ocdid"]), []
    )
    assert counterparts, f"{relative}: no pipeline record for {expected['ocdid']}"
    assert len(counterparts) == 1, f"{relative}: more than one pipeline record"

    actual_relative, actual = counterparts[0]
    differences: list[Difference] = []
    if actual_relative != relative_path:
        differences.append(
            Difference(relative, FILE_PATH_FIELD, relative, str(actual_relative))
        )
    differences += [
        Difference(relative, path, exp, act)
        for path, exp, act in diff_structures(expected, actual)
    ]
    assert not differences, "\n" + format_differences(differences)
