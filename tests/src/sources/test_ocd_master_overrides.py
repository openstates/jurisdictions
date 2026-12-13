from datetime import date

import pytest
from pydantic import ValidationError

from src.sources.ocd_master_overrides import (
    OVERRIDES_PATH,
    OCDMasterOverride,
    OverrideAction,
    load_overrides,
    redundancy,
)

ANC_1A_11 = "ocd-division/country:us/district:dc/anc:1a/council_district:11"
ANC_1A_12 = "ocd-division/country:us/district:dc/anc:1a/council_district:12"
MARIN_CITY = "ocd-division/country:us/state:ca/county:marin/cdp:marin_city"
MARIN_CITY_CDP = "ocd-division/country:us/state:ca/cdp:marin_city"
TRACKING = "https://github.com/openstates/jurisdictions/issues/223"
CDP_TRACKING = "https://github.com/openstates/jurisdictions/issues/233"
SOURCE = "https://oanc.dc.gov/anc-profile/anc-1a"


def retire(ocdid: str = ANC_1A_11, **changes) -> dict:
    return {
        "action": "retire",
        "ocdid": ocdid,
        "valid_through": "2022-12-31",
        "reason": "Redistricted.",
        "sources": [SOURCE],
        "tracking_issue": TRACKING,
    } | changes


def add(ocdid: str = MARIN_CITY, **changes) -> dict:
    return {
        "action": "add",
        "ocdid": ocdid,
        "name": "Marin City CDP",
        "reason": "Missing upstream.",
        "sources": [SOURCE],
        "tracking_issue": TRACKING,
    } | changes


class TestShippedFile:
    def test_retires_anc_1a_districts_11_and_12(self):
        overrides = {o.ocdid: o for o in load_overrides()}
        for ocdid in (ANC_1A_11, ANC_1A_12):
            override = overrides[ocdid]
            assert override.action is OverrideAction.RETIRE
            assert override.valid_through == date(2022, 12, 31)
            assert str(override.tracking_issue) == TRACKING

    def test_adds_marin_city_cdp_with_its_census_geoid(self):
        override = {o.ocdid: o for o in load_overrides()}[MARIN_CITY_CDP]
        assert override.action is OverrideAction.ADD
        assert override.name == "Marin City CDP"
        assert override.census_geoid == "place-0645820"
        assert str(override.tracking_issue) == CDP_TRACKING

    def test_default_path_is_the_config_file(self):
        assert OVERRIDES_PATH.parts[-2:] == ("config", "ocd_master_overrides.yaml")


class TestModel:
    def test_retire_requires_valid_through(self):
        with pytest.raises(ValidationError, match="valid_through"):
            OCDMasterOverride.model_validate(retire(valid_through=None))

    def test_add_requires_name(self):
        with pytest.raises(ValidationError, match="name"):
            OCDMasterOverride.model_validate(add(name=None))

    def test_requires_a_source(self):
        with pytest.raises(ValidationError, match="sources"):
            OCDMasterOverride.model_validate(retire(sources=[]))

    def test_requires_a_tracking_issue(self):
        data = retire()
        del data["tracking_issue"]
        with pytest.raises(ValidationError, match="tracking_issue"):
            OCDMasterOverride.model_validate(data)

    def test_rejects_unknown_keys(self):
        with pytest.raises(ValidationError, match="note"):
            OCDMasterOverride.model_validate(retire(note="x"))

    def test_rejects_a_non_division_id(self):
        with pytest.raises(ValidationError):
            OCDMasterOverride.model_validate(
                retire(ocdid="ocd-jurisdiction/country:us/district:dc/government")
            )

    def test_census_geoid_is_optional(self):
        assert OCDMasterOverride.model_validate(add()).census_geoid is None

    @pytest.mark.parametrize("value", ["0645820", "place-", "Place-0645820"])
    def test_census_geoid_uses_the_upstream_format(self, value):
        with pytest.raises(ValidationError, match="census_geoid"):
            OCDMasterOverride.model_validate(add(census_geoid=value))

    def test_is_frozen(self):
        override = OCDMasterOverride.model_validate(retire())
        with pytest.raises(ValidationError):
            override.name = "x"

    @pytest.mark.parametrize(
        ("ocdid", "state"),
        [(ANC_1A_11, "dc"), (MARIN_CITY, "ca")],
    )
    def test_state_reads_state_or_district(self, ocdid, state):
        assert OCDMasterOverride.model_validate(retire(ocdid=ocdid)).state == state


class TestLoad:
    def test_loads_entries_in_order(self, tmp_path):
        path = tmp_path / "overrides.yaml"
        path.write_text(
            "overrides:\n"
            f"  - action: retire\n    ocdid: {ANC_1A_12}\n"
            "    valid_through: 2022-12-31\n    reason: r\n"
            f"    sources: [{SOURCE}]\n    tracking_issue: {TRACKING}\n"
            f"  - action: add\n    ocdid: {MARIN_CITY}\n    name: Marin City\n"
            f"    reason: r\n    sources: [{SOURCE}]\n    tracking_issue: {TRACKING}\n"
        )
        assert [o.ocdid for o in load_overrides(path)] == [ANC_1A_12, MARIN_CITY]

    def test_empty_list_loads_nothing(self, tmp_path):
        path = tmp_path / "overrides.yaml"
        path.write_text("overrides: []\n")
        assert load_overrides(path) == ()

    def test_rejects_duplicate_ids(self, tmp_path):
        path = tmp_path / "overrides.yaml"
        entry = (
            f"  - action: retire\n    ocdid: {ANC_1A_11}\n"
            "    valid_through: 2022-12-31\n    reason: r\n"
            f"    sources: [{SOURCE}]\n    tracking_issue: {TRACKING}\n"
        )
        path.write_text("overrides:\n" + entry + entry)
        with pytest.raises(ValueError, match="more than once"):
            load_overrides(path)


class TestRedundancy:
    def test_retire_of_a_current_upstream_id_is_needed(self):
        override = OCDMasterOverride.model_validate(retire())
        assert redundancy(override, {"validThrough": ""}) is None

    def test_retire_of_an_id_upstream_lacks_is_redundant(self):
        override = OCDMasterOverride.model_validate(retire())
        assert redundancy(override, None) == "not_upstream"

    def test_retire_already_ended_upstream_is_redundant(self):
        override = OCDMasterOverride.model_validate(retire())
        assert redundancy(override, {"validThrough": "2022-12-31"}) == (
            "already_retired_upstream"
        )

    def test_add_of_a_missing_id_is_needed(self):
        assert redundancy(OCDMasterOverride.model_validate(add()), None) is None

    def test_add_of_an_upstream_id_is_redundant(self):
        override = OCDMasterOverride.model_validate(add())
        assert redundancy(override, {}) == "already_upstream"
