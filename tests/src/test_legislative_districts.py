"""Tests for pairing Open States legislative districts with Census districts."""

from pathlib import Path

import pytest

from src.legislative_districts import (
    MatchMethod,
    UnmatchedReason,
    district_name_key,
    match_legislative_districts,
)
from src.ocdid_validation import OCDIDValidationStatus
from src.sources.census_tiger import TigerRecord
from src.sources.ocd_master import OCDMasterIndex, parse_master_csv
from src.sources.openstates_metadata import (
    OpenStatesChamber,
    OpenStatesDistrict,
    OpenStatesLegislature,
)
from src.sources.snapshot import load_snapshot

FIXTURE = Path("tests/fixtures/ocd_master/country-us.csv")
UPPER = "state_legislative_district_upper"
LOWER = "state_legislative_district_lower"
AZ = "ocd-division/country:us/state:az"


def _index(*ids_and_same_as: tuple[str, str]) -> OCDMasterIndex:
    rows = "".join(f"{ocdid},name,{same_as}\n" for ocdid, same_as in ids_and_same_as)
    entries, _ = parse_master_csv("id,name,sameAs\n" + rows)
    return OCDMasterIndex(entries, metadata=load_snapshot(FIXTURE).metadata)


def _district(name: str, division_id: str | None, seats: int = 1) -> OpenStatesDistrict:
    return OpenStatesDistrict(
        name=name, division_id=division_id, seats=seats, title="Member", voting=True
    )


def _chamber(chamber_type: str, *districts: OpenStatesDistrict) -> OpenStatesChamber:
    return OpenStatesChamber(
        chamber_type=chamber_type,
        name=chamber_type.title(),
        title="Member",
        seats=sum(d.seats for d in districts),
        organization_id="ocd-organization/00000000-0000-0000-0000-000000000000",
        districts=districts,
    )


def _legislature(state: str, *chambers: OpenStatesChamber) -> OpenStatesLegislature:
    return OpenStatesLegislature(
        state=state,
        name="Legislature",
        organization_id="ocd-organization/00000000-0000-0000-0000-000000000001",
        division_id=f"ocd-division/country:us/state:{state}",
        jurisdiction_id=f"ocd-jurisdiction/country:us/state:{state}/government",
        unicameral=len(chambers) == 1,
        chambers=chambers,
    )


def _census(layer: str, statefp: str, code: str, name: str) -> TigerRecord:
    return TigerRecord(
        layer=layer,
        geography="state_legislative_district",
        geoid=statefp + code,
        name=name,
        statefp=statefp,
    )


def test_districts_with_the_same_name_are_paired_and_their_ocd_ids_verified():
    legislature = _legislature(
        "az",
        _chamber("upper", _district("1", f"{AZ}/sldu:1")),
        _chamber("lower", _district("1", f"{AZ}/sldl:1", seats=2)),
    )
    census = [_census(UPPER, "04", "001", "1"), _census(LOWER, "04", "001", "1")]
    index = _index((f"{AZ}/sldl:1", f"{AZ}/sldu:1"), (f"{AZ}/sldu:1", ""))

    result = match_legislative_districts(legislature, census, index)

    assert [(m.chamber_type, m.census.layer, m.method) for m in result.matched] == [
        ("upper", UPPER, MatchMethod.EXACT),
        ("lower", LOWER, MatchMethod.EXACT),
    ]
    house = result.matched[1]
    assert house.district.seats == 2
    assert house.census.geoid == "04001"
    assert house.validation.status is OCDIDValidationStatus.VERIFIED
    assert house.validation.canonical_ocdid == f"{AZ}/sldl:1"
    assert house.validation.coterminous == (f"{AZ}/sldu:1",)
    assert result.unmatched_openstates == ()
    assert result.unmatched_census == ()


@pytest.mark.parametrize(
    ("ours", "census_name"),
    [
        ("Barnstable, Dukes and Nantucket", "Barnstable-Dukes-Nantucket"),
        ("Berkshire, Hampden, Franklin and Hampshire", "Berkshire-Hampden-Franklin-Hampshire"),
        ("Chittenden Southeast", "Chittenden South East"),
        ("1", "01"),
        ("Belknap 1", "Belknap 01"),
    ],
)
def test_names_written_differently_are_paired_and_keep_their_published_spelling(
    ours, census_name
):
    division_id = "ocd-division/country:us/state:ma/sldl:x"
    legislature = _legislature("ma", _chamber("lower", _district(ours, division_id)))
    census = [_census(LOWER, "25", "001", census_name)]

    result = match_legislative_districts(legislature, census, _index((division_id, "")))

    (match,) = result.matched
    assert match.method is MatchMethod.NORMALIZED
    assert match.district.name == ours
    assert match.census.name == census_name


def test_the_name_key_ignores_separators_spacing_case_and_leading_zeros():
    assert district_name_key("Barnstable, Dukes and Nantucket") == "barnstable-dukes-nantucket"
    assert district_name_key("Chittenden South East") == "chittendensoutheast"
    assert district_name_key("Belknap 01") == district_name_key("Belknap 1")
    assert district_name_key("10") == "10"
    assert district_name_key("0") == "0"
    assert district_name_key("34A") == "34a"


def test_a_district_census_does_not_publish_is_reported():
    floterial = _district("Belknap 8", "ocd-division/country:us/state:nh/sldl:belknap_8")
    legislature = _legislature("nh", _chamber("lower", floterial))

    result = match_legislative_districts(legislature, [], _index())

    assert result.matched == ()
    (unmatched,) = result.unmatched_openstates
    assert unmatched.district == floterial
    assert unmatched.reason is UnmatchedReason.NO_CENSUS_DISTRICT
    assert unmatched.census is None


def test_a_census_district_open_states_does_not_list_is_reported():
    legislature = _legislature("az", _chamber("upper"))
    extra = _census(UPPER, "04", "031", "31")

    result = match_legislative_districts(legislature, [extra], _index())

    (unmatched,) = result.unmatched_census
    assert unmatched.census == extra
    assert unmatched.reason is UnmatchedReason.NO_OPEN_STATES_DISTRICT


def test_a_paired_district_whose_ocd_id_is_not_in_the_roster_is_reported():
    seat = _district("1", "ocd-division/country:us/state:id/sldl:1a")
    legislature = _legislature("id", _chamber("lower", seat))
    census = [_census(LOWER, "16", "001", "1")]

    result = match_legislative_districts(legislature, census, _index())

    assert result.matched == ()
    (unmatched,) = result.unmatched_openstates
    assert unmatched.reason is UnmatchedReason.OCD_ID_NOT_VERIFIED
    assert unmatched.census == census[0]


def test_a_district_without_an_ocd_id_is_reported():
    legislature = _legislature("az", _chamber("upper", _district("1", None)))
    census = [_census(UPPER, "04", "001", "1")]

    result = match_legislative_districts(legislature, census, _index())

    (unmatched,) = result.unmatched_openstates
    assert unmatched.reason is UnmatchedReason.NO_OCD_ID


def test_a_unicameral_legislature_is_paired_with_senate_districts():
    division_id = "ocd-division/country:us/state:ne/sldu:1"
    legislature = _legislature("ne", _chamber("unicameral", _district("1", division_id)))
    census = [_census(UPPER, "31", "001", "1"), _census(LOWER, "31", "001", "1")]

    result = match_legislative_districts(legislature, census, _index((division_id, "")))

    (match,) = result.matched
    assert match.census.layer == UPPER
    (unmatched,) = result.unmatched_census
    assert unmatched.census.layer == LOWER


def test_two_census_districts_with_the_same_name_key_are_an_error():
    legislature = _legislature("nj", _chamber("lower"))
    census = [_census(LOWER, "34", "001", "1"), _census(LOWER, "34", "901", "01")]

    with pytest.raises(ValueError, match="same name key"):
        match_legislative_districts(legislature, census, _index())
