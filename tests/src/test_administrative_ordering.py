"""Tests for ordering records from the broadest government to the narrowest."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from civic_schemas.division import Division
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from src.administrative_ordering import (
    CIVIC_ROLES,
    civic_role,
    division_sort_key,
    in_display_order,
    jurisdiction_sort_key,
    organization_sort_key,
    person_sort_key,
    post_sort_key,
    post_sort_keys,
)

ASOF = datetime(2026, 6, 1, tzinfo=UTC)


def _shuffled(items: list) -> list:
    """The items in a fixed order that differs from the expected one."""
    return list(reversed(items[1::2])) + items[::2]


BODIES: dict[str, list[Organization]] = {}


def _belonging_to(ocdid: str, organizations: list[Organization]) -> list[Organization]:
    """``organizations`` naming the Jurisdiction ``ocdid``, with their ids derived."""
    return [
        Organization.model_validate({**o.model_dump(), "jurisdiction_id": ocdid})
        for o in organizations
    ]


def _jurisdiction(
    ocdid: str, name: str, levels: list[str], organizations: list[Organization] | None = None
) -> Jurisdiction:
    """A Jurisdiction; its ``organizations``, when given, are kept in ``BODIES`` under its OCD ID."""
    if organizations is not None:
        BODIES[ocdid] = _belonging_to(ocdid, organizations)
    return Jurisdiction(ocdid=ocdid, name=name, administrative_levels=levels)


def _organization(jurisdiction: Jurisdiction, name: str) -> Organization:
    return next(o for o in BODIES[jurisdiction.ocdid] if o.name == name)


def _post(jurisdiction: Jurisdiction, organization: str, label: str) -> Post:
    return next(p for p in _organization(jurisdiction, organization).posts if p.label == label)


# --- The governments over one Seattle address ---

US = _jurisdiction(
    "ocd-jurisdiction/country:us/government",
    "United States Government",
    ["country"],
    [
        Organization(
            name="United States Senate",
            classification="upper",
            posts=[
                Post(label="Seat 1", role="U.S. Senator", division_id="ocd-division/country:us/state:wa"),
                Post(label="Seat 2", role="U.S. Senator", division_id="ocd-division/country:us/state:wa"),
            ],
        ),
        Organization(
            name="United States House of Representatives",
            classification="lower",
            posts=[
                Post(
                    label="WA-7",
                    role="U.S. Representative",
                    classification="district",
                    division_id="ocd-division/country:us/state:wa/cd:7",
                )
            ],
        ),
    ],
)
WA = _jurisdiction(
    "ocd-jurisdiction/country:us/state:wa/government",
    "Washington State Government",
    ["administrativeArea1"],
    [
        Organization(
            name="Washington Executive",
            classification="executive",
            posts=[
                Post(label="Attorney General", role="Attorney General"),
                Post(label="Governor", role="Governor"),
                Post(label="Lieutenant Governor", role="Lieutenant Governor"),
            ],
        ),
        Organization(
            name="Washington State Senate",
            classification="upper",
            posts=[
                Post(
                    label="District 43",
                    role="State Senator",
                    classification="district",
                    division_id="ocd-division/country:us/state:wa/sldu:43",
                )
            ],
        ),
        Organization(
            name="Washington House of Representatives",
            classification="lower",
            posts=[
                Post(
                    label="District 43 Position 2",
                    role="State Representative",
                    classification="district",
                    division_id="ocd-division/country:us/state:wa/sldl:43",
                ),
                Post(
                    label="District 43 Position 1",
                    role="State Representative",
                    classification="district",
                    division_id="ocd-division/country:us/state:wa/sldl:43",
                ),
            ],
        ),
        Organization(name="Washington State Legislature", classification="legislature"),
        Organization(name="Washington Supreme Court", classification="judiciary"),
    ],
)
SOUND_TRANSIT = _jurisdiction(
    "ocd-jurisdiction/country:us/state:wa/regional:sound_transit/transit_authority",
    "Sound Transit",
    ["regional"],
)
KING = _jurisdiction(
    "ocd-jurisdiction/country:us/state:wa/county:king/government",
    "King County Government",
    ["administrativeArea2"],
    [
        Organization(
            name="King County Council",
            classification="legislature",
            posts=[
                Post(label="District 10", role="Councilmember", classification="district"),
                Post(label="District 2", role="Councilmember", classification="district"),
            ],
        ),
        Organization(
            name="King County Executive",
            classification="executive",
            posts=[Post(label="County Executive", role="County Executive")],
        ),
    ],
)
SCHOOLS = _jurisdiction(
    "ocd-jurisdiction/country:us/state:wa/county:king/school_district:seattle_public_schools/school_system",
    "Seattle Public Schools",
    ["administrativeArea2"],
    [
        Organization(
            name="Seattle School Board",
            classification="board",
            posts=[Post(label="District 1", role="School Board Director", classification="district")],
        )
    ],
)
SEATTLE = _jurisdiction(
    "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    "Seattle City Government",
    ["locality"],
    [
        Organization(
            name="Seattle City Council",
            classification="legislature",
            posts=[
                Post(
                    label="District 10",
                    role="Councilmember",
                    classification="district",
                    division_id="ocd-division/country:us/state:wa/place:seattle/council_district:10",
                ),
                Post(label="Position 8 (At-Large)", role="Councilmember", classification="at_large", maximum_memberships=2),
                Post(
                    label="District 2",
                    role="Councilmember",
                    classification="district",
                    division_id="ocd-division/country:us/state:wa/place:seattle/council_district:2",
                ),
            ],
        ),
        Organization(name="Finance Committee", classification="committee"),
        Organization(name="Office of the Mayor", classification="executive", posts=[Post(label="Mayor", role="Mayor")]),
        Organization(name="Seattle Board of Park Commissioners", classification="board"),
        Organization(name="Seattle Department of Transportation", classification="department"),
        Organization(name="Seattle Ethics and Elections Commission", classification="commission"),
        Organization(name="Progressive Caucus", classification="caucus"),
        Organization(name="City of Seattle", classification="government"),
    ],
)
GOVERNMENTS = [US, WA, SOUND_TRANSIT, KING, SCHOOLS, SEATTLE]
ORGANIZATIONS = [o for j in GOVERNMENTS for o in BODIES.get(j.ocdid, [])]


# --- Division ---


def _division(ocdid: str, name: str) -> Division:
    return Division(ocdid=f"ocd-division/country:us/{ocdid}", display_name=name)


def test_divisions_containing_a_seattle_address_sort_from_country_to_council_district():
    country = Division(ocdid="ocd-division/country:us", display_name="United States")
    state = _division("state:wa", "Washington")
    congressional = _division("state:wa/cd:7", "Congressional District 7")
    senate = _division("state:wa/sldu:43", "Legislative District 43")
    county = _division("state:wa/county:king", "King County")
    schools = _division("state:wa/county:king/school_district:seattle_public_schools", "Seattle Public Schools")
    city = _division("state:wa/place:seattle", "Seattle")
    ward = _division("state:wa/place:seattle/council_district:3", "Council District 3")
    governments = {
        country.ocdid: US,
        state.ocdid: WA,
        county.ocdid: KING,
        schools.ocdid: SCHOOLS,
        city.ocdid: SEATTLE,
        ward.ocdid: SEATTLE,
    }
    expected = [country, state, congressional, senate, county, schools, city, ward]

    ordered = sorted(
        _shuffled(expected), key=lambda d: division_sort_key(d, governments.get(d.ocdid))
    )

    assert [d.display_name for d in ordered] == [d.display_name for d in expected]


def test_a_division_without_a_government_takes_the_level_of_the_unit_that_governs_its_ocd_id():
    county = _division("state:wa/county:king", "King County")
    ward = _division("state:wa/place:seattle/council_district:3", "Council District 3")
    school = _division("state:wa/county:king/school_district:seattle_public_schools", "Seattle Public Schools")

    assert division_sort_key(county) < division_sort_key(school) < division_sort_key(ward)


def test_a_special_division_takes_its_governments_level():
    district = _division("state:wa/water:cascade", "Cascade Water District")
    county = _division("state:wa/county:king", "King County")
    water_board = _jurisdiction(
        "ocd-jurisdiction/country:us/state:wa/water:cascade/special_purpose_district",
        "Cascade Water District",
        ["locality"],
    )

    assert division_sort_key(county) < division_sort_key(district, water_board)


def test_district_numbers_sort_in_natural_order():
    two = _division("state:wa/place:seattle/council_district:2", "District 2")
    ten = _division("state:wa/place:seattle/council_district:10", "District 10")

    assert division_sort_key(two) < division_sort_key(ten)


def test_a_parent_division_sorts_before_its_child():
    city = _division("state:wa/place:seattle", "Seattle")
    ward = _division("state:wa/place:seattle/council_district:1", "Alki")

    assert division_sort_key(city, SEATTLE) < division_sort_key(ward, SEATTLE)


# --- Jurisdiction ---


def test_governments_over_a_seattle_address_sort_from_federal_to_city():
    ordered = sorted(_shuffled(GOVERNMENTS), key=jurisdiction_sort_key)

    assert [j.name for j in ordered] == [j.name for j in GOVERNMENTS]


def test_a_consolidated_government_sorts_at_the_level_its_ocd_id_names():
    marin = _jurisdiction("ocd-jurisdiction/country:us/state:ca/county:marin/government", "Marin County", ["administrativeArea2"])
    san_francisco = _jurisdiction(
        "ocd-jurisdiction/country:us/state:ca/place:san_francisco/government",
        "City and County of San Francisco",
        ["locality", "administrativeArea2"],
    )
    sausalito = _jurisdiction("ocd-jurisdiction/country:us/state:ca/place:sausalito/government", "Sausalito", ["locality"])

    ordered = sorted([sausalito, san_francisco, marin], key=jurisdiction_sort_key)

    assert ordered == [marin, san_francisco, sausalito]


def test_within_a_level_a_general_government_sorts_before_a_special_district():
    district = _jurisdiction(
        "ocd-jurisdiction/country:us/state:ca/county:marin/cdp:marin_city/special_district:marin_city_community_services_district/special_purpose_district",
        "Marin City Community Services District",
        ["locality"],
    )
    sausalito = _jurisdiction("ocd-jurisdiction/country:us/state:ca/place:sausalito/government", "Sausalito", ["locality"])

    assert jurisdiction_sort_key(sausalito) < jurisdiction_sort_key(district)


def test_a_jurisdiction_without_levels_takes_the_level_of_its_ocd_id():
    county = _jurisdiction("ocd-jurisdiction/country:us/state:wa/county:king/government", "King County", [])

    assert jurisdiction_sort_key(WA) < jurisdiction_sort_key(county) < jurisdiction_sort_key(SEATTLE)


# --- Organization ---


def test_a_states_organizations_sort_executive_legislature_chambers_courts():
    expected = [
        "Washington Executive",
        "Washington State Legislature",
        "Washington State Senate",
        "Washington House of Representatives",
        "Washington Supreme Court",
    ]
    organizations = [_organization(WA, name) for name in _shuffled(expected)]

    ordered = sorted(organizations, key=lambda o: organization_sort_key(o, WA))

    assert [o.name for o in ordered] == expected


def test_a_citys_organizations_sort_by_kind_with_unknown_kinds_last():
    expected = [
        "City of Seattle",
        "Office of the Mayor",
        "Seattle City Council",
        "Seattle Department of Transportation",
        "Seattle Board of Park Commissioners",
        "Seattle Ethics and Elections Commission",
        "Finance Committee",
        "Progressive Caucus",
    ]
    organizations = [_organization(SEATTLE, name) for name in _shuffled(expected)]

    ordered = sorted(organizations, key=lambda o: organization_sort_key(o, SEATTLE))

    assert [o.name for o in ordered] == expected


def test_organizations_of_different_governments_sort_by_government_first():
    city_executive = _organization(SEATTLE, "Office of the Mayor")
    state_court = _organization(WA, "Washington Supreme Court")

    assert organization_sort_key(state_court, WA) < organization_sort_key(city_executive, SEATTLE)


def test_an_organization_outside_the_jurisdiction_is_rejected():
    with pytest.raises(ValueError, match="not an organization of"):
        organization_sort_key(_organization(SEATTLE, "Office of the Mayor"), WA)


# --- Post ---


@pytest.mark.parametrize(
    ("title", "role"),
    [
        ("President", "headOfState"),
        ("Governor", "headOfGovernment"),
        ("Mayor", "headOfGovernment"),
        ("County Executive", "headOfGovernment"),
        ("Lieutenant Governor", "deputyHeadOfGovernment"),
        ("Deputy Mayor", "deputyHeadOfGovernment"),
        ("Attorney General", "governmentOfficer"),
        ("Sheriff", "governmentOfficer"),
        ("U.S. Senator", "legislatorUpperBody"),
        ("state  senator", "legislatorUpperBody"),
        ("U.S. Representative", "legislatorLowerBody"),
        ("Assemblymember", "legislatorLowerBody"),
        ("Chief Justice", "highestCourtJudge"),
        ("Judge", "judge"),
        ("School Board Director", "schoolBoard"),
        ("Councilmember", "otherRole"),
        (None, "otherRole"),
    ],
)
def test_a_title_maps_to_a_civic_role(title, role):
    assert civic_role(title) == role
    assert role in CIVIC_ROLES


def test_seats_over_a_seattle_address_sort_from_federal_to_city():
    expected = [
        (US, "United States Senate", "Seat 1"),
        (US, "United States Senate", "Seat 2"),
        (US, "United States House of Representatives", "WA-7"),
        (WA, "Washington Executive", "Governor"),
        (WA, "Washington Executive", "Lieutenant Governor"),
        (WA, "Washington Executive", "Attorney General"),
        (WA, "Washington State Senate", "District 43"),
        (WA, "Washington House of Representatives", "District 43 Position 1"),
        (WA, "Washington House of Representatives", "District 43 Position 2"),
        (KING, "King County Executive", "County Executive"),
        (KING, "King County Council", "District 2"),
        (KING, "King County Council", "District 10"),
        (SCHOOLS, "Seattle School Board", "District 1"),
        (SEATTLE, "Office of the Mayor", "Mayor"),
        (SEATTLE, "Seattle City Council", "Position 8 (At-Large)"),
        (SEATTLE, "Seattle City Council", "District 2"),
        (SEATTLE, "Seattle City Council", "District 10"),
    ]
    seats = [
        (j, _organization(j, organization), _post(j, organization, label))
        for j, organization, label in expected
    ]

    ordered = sorted(
        _shuffled(seats), key=lambda seat: post_sort_key(seat[2], seat[1], seat[0])
    )

    assert [post.id for *_, post in ordered] == [post.id for *_, post in seats]


def test_a_head_of_government_sorts_first_within_its_body():
    council = _jurisdiction(
        "ocd-jurisdiction/country:us/state:wa/place:tacoma/government",
        "Tacoma",
        ["locality"],
        [
            Organization(
                name="Tacoma City Council",
                classification="legislature",
                posts=[
                    Post(label="District 1", role="Councilmember", classification="district"),
                    Post(label="Mayor", role="Mayor", classification="at_large"),
                ],
            )
        ],
    )
    body = _organization(council, "Tacoma City Council")
    member = _post(council, "Tacoma City Council", "District 1")
    mayor = _post(council, "Tacoma City Council", "Mayor")

    assert post_sort_key(mayor, body, council) < post_sort_key(member, body, council)


def test_a_seat_without_a_classification_or_division_sorts_as_at_large():
    city = _jurisdiction(
        "ocd-jurisdiction/country:us/state:wa/place:tacoma/government",
        "Tacoma",
        ["locality"],
        [
            Organization(
                name="Tacoma City Council",
                posts=[
                    Post(label="A District", role="Councilmember", division_id="ocd-division/country:us/state:wa/place:tacoma/council_district:1"),
                    Post(label="Z Position", role="Councilmember"),
                ],
            )
        ],
    )
    body = _organization(city, "Tacoma City Council")
    district = _post(city, "Tacoma City Council", "A District")
    at_large = _post(city, "Tacoma City Council", "Z Position")

    assert post_sort_key(at_large, body, city) < post_sort_key(district, body, city)


def test_a_post_outside_the_jurisdiction_is_rejected():
    mayor = _post(SEATTLE, "Office of the Mayor", "Mayor")
    with pytest.raises(ValueError, match="not an organization of"):
        post_sort_key(mayor, _organization(SEATTLE, "Office of the Mayor"), WA)


def test_a_post_of_another_organization_is_rejected():
    mayor = _post(SEATTLE, "Office of the Mayor", "Mayor")
    with pytest.raises(ValueError, match="not held by"):
        post_sort_key(mayor, _organization(SEATTLE, "Seattle City Council"), SEATTLE)


# --- Person ---


def _person(name: str, sort_name: str | None = None) -> Person:
    return Person(id=uuid4(), name=name, sort_name=sort_name)


def _held(person: Person, post: Post, valid_from: str = "2024-01-01", valid_to: str | None = None) -> Membership:
    return Membership(
        person_id=person.id,
        organization_id=post.organization_id,
        post_id=post.id,
        valid_from=valid_from,
        valid_to=valid_to,
    )


def test_people_sort_by_the_seats_they_hold():
    keys = post_sort_keys(GOVERNMENTS, ORGANIZATIONS)
    senator = _person("Patty Murray", "Murray, Patty")
    governor = _person("Bob Ferguson", "Ferguson, Bob")
    mayor = _person("Katie Wilson", "Wilson, Katie")
    memberships = [
        _held(mayor, _post(SEATTLE, "Office of the Mayor", "Mayor")),
        _held(senator, _post(US, "United States Senate", "Seat 1")),
        _held(governor, _post(WA, "Washington Executive", "Governor")),
    ]

    ordered = sorted([mayor, governor, senator], key=lambda p: person_sort_key(p, memberships, keys, ASOF))

    assert ordered == [senator, governor, mayor]


def test_a_person_with_two_seats_sorts_by_the_higher_one():
    keys = post_sort_keys(GOVERNMENTS, ORGANIZATIONS)
    both = _person("Ana Both", "Both, Ana")
    county = _person("Cy County", "County, Cy")
    memberships = [
        _held(both, _post(SCHOOLS, "Seattle School Board", "District 1")),
        _held(both, _post(WA, "Washington State Senate", "District 43")),
        _held(county, _post(KING, "King County Executive", "County Executive")),
    ]

    ordered = sorted([county, both], key=lambda p: person_sort_key(p, memberships, keys, ASOF))

    assert ordered == [both, county]


def test_people_sharing_one_seat_sort_by_sort_name():
    keys = post_sort_keys(GOVERNMENTS, ORGANIZATIONS)
    seat = _post(SEATTLE, "Seattle City Council", "Position 8 (At-Large)")
    zed = _person("Ann Zed", "Zed, Ann")
    able = _person("Bo Able", "Able, Bo")
    memberships = [_held(zed, seat), _held(able, seat)]

    ordered = sorted([zed, able], key=lambda p: person_sort_key(p, memberships, keys, ASOF))

    assert ordered == [able, zed]


def test_a_person_without_a_sort_name_sorts_by_name():
    keys = post_sort_keys(GOVERNMENTS, ORGANIZATIONS)
    seat = _post(SEATTLE, "Seattle City Council", "Position 8 (At-Large)")
    zed = _person("Zed Ann")
    able = _person("Able Bo")
    memberships = [_held(zed, seat), _held(able, seat)]

    assert person_sort_key(able, memberships, keys, ASOF) < person_sort_key(zed, memberships, keys, ASOF)


def test_only_seats_held_on_the_date_count():
    keys = post_sort_keys(GOVERNMENTS, ORGANIZATIONS)
    former = _person("Fay Former", "Former, Fay")
    future = _person("Fred Future", "Future, Fred")
    mayor = _person("Katie Wilson", "Wilson, Katie")
    memberships = [
        _held(former, _post(US, "United States Senate", "Seat 2"), "2010-01-01", "2020-01-01"),
        _held(future, _post(WA, "Washington Executive", "Governor"), "2029-01-01"),
        _held(mayor, _post(SEATTLE, "Office of the Mayor", "Mayor")),
    ]

    ordered = sorted([former, future, mayor], key=lambda p: person_sort_key(p, memberships, keys, ASOF))

    assert ordered[0] == mayor


def test_a_person_holding_no_seat_sorts_after_every_office_holder():
    keys = post_sort_keys(GOVERNMENTS, ORGANIZATIONS)
    nobody = _person("Aaron Aardvark", "Aardvark, Aaron")
    member = _person("Zoe Zed", "Zed, Zoe")
    memberships = [_held(member, _post(SEATTLE, "Seattle City Council", "District 10"))]

    assert person_sort_key(member, memberships, keys, ASOF) < person_sort_key(nobody, memberships, keys, ASOF)


def test_post_sort_keys_index_every_post_by_id():
    keys = post_sort_keys([SEATTLE], ORGANIZATIONS)
    mayor = _post(SEATTLE, "Office of the Mayor", "Mayor")
    office = _organization(SEATTLE, "Office of the Mayor")

    assert isinstance(next(iter(keys)), UUID)
    assert keys[mayor.id] == post_sort_key(mayor, office, SEATTLE)
    assert len(keys) == sum(len(o.posts) for o in BODIES[SEATTLE.ocdid])


# --- Stored order: a Jurisdiction's Organizations and their posts ---


def _unordered_city_bodies() -> list[Organization]:
    return [
        Organization(name="Finance Committee", classification="committee"),
        Organization(
            name="Seattle City Council",
            classification="legislature",
            posts=[
                Post(label="District 10", role="Councilmember", classification="district"),
                Post(label="Council President", role="Councilmember", classification="at_large"),
                Post(label="District 2", role="Councilmember", classification="district"),
            ],
        ),
        Organization(name="Progressive Caucus", classification="caucus"),
        Organization(
            name="Office of the Mayor",
            classification="executive",
            posts=[
                Post(label="Deputy Mayor", role="Deputy Mayor"),
                Post(label="Mayor", role="Mayor"),
            ],
        ),
    ]


def test_organizations_and_their_posts_are_put_in_display_order():
    ordered = in_display_order(_unordered_city_bodies())

    assert [o.name for o in ordered] == [
        "Office of the Mayor",
        "Seattle City Council",
        "Finance Committee",
        "Progressive Caucus",
    ]
    assert [p.label for p in ordered[0].posts] == ["Mayor", "Deputy Mayor"]
    assert [p.label for p in ordered[1].posts] == ["Council President", "District 2", "District 10"]


def test_an_organization_without_posts_keeps_none():
    council = _unordered_city_bodies()[1].model_copy(update={"posts": None})

    [ordered] = in_display_order([council])

    assert ordered.posts is None


def test_putting_organizations_in_display_order_leaves_the_given_ones_unchanged():
    bodies = _unordered_city_bodies()

    in_display_order(bodies)

    assert bodies[0].name == "Finance Committee"
    assert bodies[1].posts[0].label == "District 10"


def test_organizations_in_display_order_sort_in_display_order():
    city = SEATTLE
    bodies = _belonging_to(city.ocdid, in_display_order(_unordered_city_bodies()))

    organization_keys = [organization_sort_key(o, city) for o in bodies]
    post_keys = [[post_sort_key(p, o, city) for p in o.posts] for o in bodies]

    assert organization_keys == sorted(organization_keys)
    assert all(keys == sorted(keys) for keys in post_keys)
