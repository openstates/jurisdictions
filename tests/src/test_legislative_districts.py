"""Tests for pairing Open States legislative districts with Census districts."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from civic_schemas.shared.relationship import RelationshipType, TargetModel
from civic_schemas.shared.source import SourceType
from src.legislative_districts import (
    MatchMethod,
    UnmatchedReason,
    build_legislative_district_divisions,
    district_name_key,
    match_legislative_districts,
)
from src.models.shared.source import Source
from src.ocdid_validation import OCDIDValidationStatus
from src.sources.census_tiger import TigerRecord, load_tiger_config
from src.sources.legislative_seats import LegislativeSeats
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
    assert [district.seats for district in house.districts] == [2]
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
    assert [district.name for district in match.districts] == [ours]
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


ID = "ocd-division/country:us/state:id"


def _idaho_house_seats() -> LegislativeSeats:
    return LegislativeSeats.model_validate(
        {
            "seated_districts": [
                {
                    "state": "id",
                    "chamber": "lower",
                    "seats": ["A", "B"],
                    "reason": "Each district's seats are Position A and Position B.",
                    "source": {
                        "source_name": "Idaho Legislature",
                        "source_type": "human_researched",
                        "source_url": "https://legislature.idaho.gov/",
                        "retrieval_date": "2026-12-25",
                    },
                }
            ]
        }
    )


def test_a_seated_districts_seats_are_paired_as_one_district():
    legislature = _legislature(
        "id",
        _chamber("upper", _district("1", f"{ID}/sldu:1")),
        _chamber(
            "lower",
            _district("1B", f"{ID}/sldl:1b"),
            _district("1A", f"{ID}/sldl:1a"),
        ),
    )
    census = [_census(UPPER, "16", "001", "1"), _census(LOWER, "16", "001", "1")]
    index = _index((f"{ID}/sldl:1", f"{ID}/sldu:1"), (f"{ID}/sldu:1", ""))

    result = match_legislative_districts(
        legislature, census, index, seated=_idaho_house_seats()
    )

    senate, house = result.matched
    assert [d.name for d in senate.districts] == ["1"]
    assert [d.name for d in house.districts] == ["1A", "1B"]
    assert house.method is MatchMethod.EXACT
    assert house.validation.canonical_ocdid == f"{ID}/sldl:1"
    assert house.validation.candidate.rule == "legislative_seats.district"
    assert house.validation.coterminous == (f"{ID}/sldu:1",)
    assert result.unmatched_openstates == ()
    assert result.unmatched_census == ()


def test_each_seat_of_a_seated_district_not_in_the_roster_is_reported():
    legislature = _legislature(
        "id",
        _chamber(
            "lower",
            _district("1A", f"{ID}/sldl:1a"),
            _district("1B", f"{ID}/sldl:1b"),
        ),
    )
    census = [_census(LOWER, "16", "001", "1")]

    result = match_legislative_districts(
        legislature, census, _index(), seated=_idaho_house_seats()
    )

    assert result.matched == ()
    assert [(u.district.name, u.reason) for u in result.unmatched_openstates] == [
        ("1A", UnmatchedReason.OCD_ID_NOT_VERIFIED),
        ("1B", UnmatchedReason.OCD_ID_NOT_VERIFIED),
    ]
    assert all(u.census == census[0] for u in result.unmatched_openstates)


def test_a_district_of_a_seated_chamber_that_names_no_seat_is_an_error():
    legislature = _legislature("id", _chamber("lower", _district("1", f"{ID}/sldl:1")))

    with pytest.raises(ValueError, match="ends in none of the seats"):
        match_legislative_districts(
            legislature, [], _index(), seated=_idaho_house_seats()
        )


def test_two_census_districts_with_the_same_name_key_are_an_error():
    legislature = _legislature("nj", _chamber("lower"))
    census = [_census(LOWER, "34", "001", "1"), _census(LOWER, "34", "901", "01")]

    with pytest.raises(ValueError, match="same name key"):
        match_legislative_districts(legislature, census, _index())


def _source(name: str, dataset: str) -> Source:
    return Source(
        source_name=name,
        source_type=SourceType.SCRAPED,
        source_url="https://example.org/",
        dataset=dataset,
        release="2025",
        retrieval_date=datetime(2026, 12, 1, tzinfo=UTC),
    )


TIGER_SOURCES = {
    UPPER: _source("U.S. Census Bureau", "SLDU"),
    LOWER: _source("U.S. Census Bureau", "SLDL"),
}
OPEN_STATES = _source("Open States", "openstates-metadata")


def _build(legislature, census, index):
    matches = match_legislative_districts(legislature, census, index)
    return matches, build_legislative_district_divisions(
        legislature,
        matches,
        tiger_config=load_tiger_config(),
        geometry_sources=TIGER_SOURCES,
        openstates_source=OPEN_STATES,
    )


def test_each_paired_district_is_a_division_governed_by_the_state():
    legislature = _legislature(
        "az",
        _chamber("upper", _district("1", f"{AZ}/sldu:1")),
        _chamber("lower", _district("1", f"{AZ}/sldl:1", seats=2)),
    )
    census = [_census(UPPER, "04", "001", "1"), _census(LOWER, "04", "001", "1")]
    index = _index((f"{AZ}/sldl:1", f"{AZ}/sldu:1"), (f"{AZ}/sldu:1", ""))

    _, (senate, house) = _build(legislature, census, index)

    assert (senate.ocdid, house.ocdid) == (f"{AZ}/sldu:1", f"{AZ}/sldl:1")
    for division in (senate, house):
        assert division.jurisdiction_id == "ocd-jurisdiction/country:us/state:az/government"
        assert division.sourcing.sources_for("jurisdiction_id") == [OPEN_STATES]
        assert division.sourcing.uncited_sources() == []
    assert "/Legislative/MapServer/2/" in str(house.geometries[0].url)
    assert "/Legislative/MapServer/1/" in str(senate.geometries[0].url)
    assert house.sourcing.sources_for("geometries") == [TIGER_SOURCES[LOWER]]
    geoids = [i.value for i in house.identifiers if i.id_type == "geoid"]
    assert geoids == ["04001"]


def test_coterminous_districts_equal_each_other():
    legislature = _legislature(
        "az",
        _chamber("upper", _district("1", f"{AZ}/sldu:1")),
        _chamber("lower", _district("1", f"{AZ}/sldl:1", seats=2)),
    )
    census = [_census(UPPER, "04", "001", "1"), _census(LOWER, "04", "001", "1")]
    index = _index((f"{AZ}/sldl:1", f"{AZ}/sldu:1"), (f"{AZ}/sldu:1", ""))

    matches, (senate, house) = _build(legislature, census, index)

    for division, other in ((senate, house), (house, senate)):
        (equals,) = division.relationships
        assert equals.relationship_type is RelationshipType.EQUALS
        assert equals.target_model is TargetModel.DIVISION
        assert equals.target_id == other.id
        assert division.sourcing.sources_for(f"relationships.{equals.id}") == list(
            matches.matched[0].validation.coterminous_sources
        )


def test_a_coterminous_district_that_is_not_written_is_not_related():
    legislature = _legislature(
        "az",
        _chamber("upper", _district("1", f"{AZ}/sldu:1")),
        _chamber("lower", _district("1", None)),
    )
    census = [_census(UPPER, "04", "001", "1"), _census(LOWER, "04", "001", "1")]
    index = _index((f"{AZ}/sldl:1", f"{AZ}/sldu:1"), (f"{AZ}/sldu:1", ""))

    _, (senate,) = _build(legislature, census, index)

    assert senate.relationships == []
    assert [i for i in senate.identifiers if i.authority == "ocd"] == []


def test_a_unicameral_districts_lower_chamber_id_is_an_alias():
    ne = "ocd-division/country:us/state:ne"
    legislature = _legislature("ne", _chamber("unicameral", _district("1", f"{ne}/sldu:1")))
    census = [_census(UPPER, "31", "001", "1")]
    index = _index((f"{ne}/sldl:1", f"{ne}/sldu:1"), (f"{ne}/sldu:1", ""))

    matches, (division,) = _build(legislature, census, index)

    assert division.relationships == []
    aliases = [
        i.value for i in division.identifiers if (i.authority, i.id_type) == ("ocd", "alias")
    ]
    assert aliases == [f"{ne}/sldl:1"]
    assert division.sourcing.sources_for("identifiers.ocd.alias") == list(
        matches.matched[0].validation.coterminous_sources
    )
    assert division.sourcing.uncited_sources() == []
