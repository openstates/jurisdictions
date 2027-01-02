"""Tests for building a state legislature's Organizations and Posts."""

from civic_schemas.organization import OrganizationClassificationEnum
from civic_schemas.post import PostClassificationEnum
from src.legislative_districts import match_legislative_districts
from src.legislature_organizations import build_legislature_organizations
from tests.fixtures.legislatures import (
    LOWER,
    UPPER,
    census,
    chamber,
    district,
    idaho_house_seats,
    legislature,
    roster,
    source,
)

OPEN_STATES = source("Open States", "openstates-metadata")
AZ = "ocd-division/country:us/state:az"
AZ_GOVERNMENT = "ocd-jurisdiction/country:us/state:az/government"


def _held_by(records, organization):
    """The Posts of ``records`` that ``organization`` holds."""
    return [p for p in records.posts if p.organization_id == organization.ocdid]


def _arizona():
    az = legislature(
        "az",
        chamber("upper", district("1", f"{AZ}/sldu:1", title="Senator"), name="Senate"),
        chamber(
            "lower",
            district("1", f"{AZ}/sldl:1", seats=2, title="Representative"),
            name="House",
        ),
        name="Arizona State Legislature",
    )
    index = roster((f"{AZ}/sldl:1", f"{AZ}/sldu:1"), (f"{AZ}/sldu:1", ""))
    census_districts = [census(UPPER, "04", "001", "1"), census(LOWER, "04", "001", "1")]
    return az, match_legislative_districts(az, census_districts, index)


def test_a_bicameral_legislature_has_two_chambers_under_it():
    az, matches = _arizona()

    records = build_legislature_organizations(az, matches, openstates_source=OPEN_STATES)
    body, senate, house = records.organizations

    assert (body.name, body.classification, body.parent_id) == (
        "Arizona State Legislature",
        OrganizationClassificationEnum.LEGISLATURE,
        None,
    )
    assert body.total_seats == 3
    assert _held_by(records, body) == []
    assert [(o.name, o.classification, o.total_seats) for o in (senate, house)] == [
        ("Senate", OrganizationClassificationEnum.UPPER, 1),
        ("House", OrganizationClassificationEnum.LOWER, 2),
    ]
    for organization in (body, senate, house):
        assert organization.jurisdiction_id == AZ_GOVERNMENT
        assert organization.sourcing.uncited_sources() == []
        assert organization.sourcing.sources_for("name") == [OPEN_STATES]
    assert senate.parent_id == house.parent_id == body.ocdid
    assert body.identifiers.get("organization", "openstates").value == az.organization_id
    assert (
        house.identifiers.get("organization", "openstates").value
        == az.chambers[1].organization_id
    )


def test_each_seat_is_a_post_for_its_district():
    az, matches = _arizona()

    records = build_legislature_organizations(az, matches, openstates_source=OPEN_STATES)
    _, senate, house = records.organizations

    (seat,) = _held_by(records, house)
    assert seat.label == "1"
    assert seat.role == "Representative"
    assert seat.classification is PostClassificationEnum.DISTRICT
    assert seat.division_id == f"{AZ}/sldl:1"
    assert seat.maximum_memberships == 2
    assert seat.organization_id == house.ocdid
    assert seat.ocdid == f"ocd-post/{seat.id}"
    assert seat.accurate_asof == seat.created_at == OPEN_STATES.retrieval_date
    assert seat.sourcing.uncited_sources() == []
    for field in ("organization_id", "label", "role", "classification", "division_id", "maximum_memberships"):
        assert seat.sourcing.sources_for(field) == [OPEN_STATES]
    assert [(p.label, p.role, p.division_id) for p in _held_by(records, senate)] == [
        ("1", "Senator", f"{AZ}/sldu:1")
    ]


def test_a_unicameral_legislature_holds_its_seats_itself():
    ne_division = "ocd-division/country:us/state:ne"
    ne = legislature(
        "ne",
        chamber(
            "unicameral",
            district("1", f"{ne_division}/sldu:1", title="Senator"),
            name="Nebraska Legislature",
        ),
        name="Nebraska Legislature",
    )
    matches = match_legislative_districts(
        ne, [census(UPPER, "31", "001", "1")], roster((f"{ne_division}/sldu:1", ""))
    )

    records = build_legislature_organizations(ne, matches, openstates_source=OPEN_STATES)
    (body,) = records.organizations

    assert body.name == "Nebraska Legislature"
    assert body.classification is OrganizationClassificationEnum.LEGISLATURE
    assert body.parent_id is None
    assert body.total_seats == 1
    assert [(p.label, p.division_id) for p in records.posts] == [
        ("1", f"{ne_division}/sldu:1")
    ]
    assert body.identifiers.get("organization", "openstates").value == ne.organization_id


def test_each_designated_seat_of_a_district_is_its_own_post():
    id_division = "ocd-division/country:us/state:id"
    idaho = legislature(
        "id",
        chamber(
            "lower",
            district("1A", f"{id_division}/sldl:1a"),
            district("1B", f"{id_division}/sldl:1b"),
            name="House",
        ),
    )
    seats = idaho_house_seats()
    matches = match_legislative_districts(
        idaho,
        [census(LOWER, "16", "001", "1")],
        roster((f"{id_division}/sldl:1", "")),
        seated=seats,
    )

    records = build_legislature_organizations(
        idaho, matches, openstates_source=OPEN_STATES, seated=seats
    )
    _, house = records.organizations

    assert [(p.label, p.division_id, p.maximum_memberships) for p in _held_by(records, house)] == [
        ("1A", f"{id_division}/sldl:1", 1),
        ("1B", f"{id_division}/sldl:1", 1),
    ]
    (entry,) = seats.seated_districts
    for post in _held_by(records, house):
        assert post.sourcing.sources_for("division_id") == [
            OPEN_STATES,
            entry.source,
        ]


def test_a_maryland_subdistrict_seat_names_its_subdistrict():
    md = "ocd-division/country:us/state:md"
    maryland = legislature(
        "md", chamber("lower", district("1A", f"{md}/sldl:1a"), name="House of Delegates")
    )
    matches = match_legislative_districts(
        maryland, [census(LOWER, "24", "01A", "1A")], roster((f"{md}/sldl:1a", ""))
    )

    records = build_legislature_organizations(maryland, matches, openstates_source=OPEN_STATES)
    _, house = records.organizations

    assert [(p.label, p.division_id) for p in _held_by(records, house)] == [("1A", f"{md}/sldl:1a")]


def test_a_district_that_was_not_paired_has_no_post_but_keeps_its_seats_counted():
    nh = "ocd-division/country:us/state:nh"
    new_hampshire = legislature(
        "nh",
        chamber(
            "lower",
            district("Belknap 1", f"{nh}/sldl:belknap_1"),
            district("Belknap 8", f"{nh}/sldl:belknap_8"),
        ),
    )
    matches = match_legislative_districts(
        new_hampshire,
        [census(LOWER, "33", "001", "Belknap 1")],
        roster((f"{nh}/sldl:belknap_1", "")),
    )

    records = build_legislature_organizations(
        new_hampshire, matches, openstates_source=OPEN_STATES
    )
    _, house = records.organizations

    assert [p.label for p in _held_by(records, house)] == ["Belknap 1"]
    assert house.total_seats == 2
