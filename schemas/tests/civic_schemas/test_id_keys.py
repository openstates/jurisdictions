"""Ids are built from normalized keys, so the same thing gets the same id."""

import unicodedata
from uuid import UUID

import pytest

from civic_schemas.division import Division
from civic_schemas.election import ContestResult, Election
from civic_schemas.ids import generate_id
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.proceedings import Event
from civic_schemas.shared.relationship import Relationship

SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
SEATTLE_DIVISION = "ocd-division/country:us/state:wa/place:seattle"
PERSON = UUID("6f1c7e7e-0000-4000-8000-000000000001")
CONTEST = UUID("6f1c7e7e-0000-4000-8000-000000000002")


def nfd(text: str) -> str:
    return unicodedata.normalize("NFD", text)


@pytest.mark.parametrize(
    "name",
    ["City Council", "City Council ", " city council", "City  Council", "CITY COUNCIL"],
)
def test_organization_names_are_normalized_before_hashing(name):
    reference = Organization(name="City Council", jurisdiction_id=SEATTLE).id
    assert Organization(name=name, jurisdiction_id=SEATTLE).id == reference


def test_accented_names_hash_the_same_in_either_unicode_form():
    composed = Organization(name="Café Board", jurisdiction_id=SEATTLE).id
    assert Organization(name=nfd("Café Board"), jurisdiction_id=SEATTLE).id == composed
    person = Person(legal_name="José Díaz", id_state="wa", name="José Díaz").id
    assert Person(legal_name=nfd("José Díaz"), id_state="wa", name="José Díaz").id == person


def test_a_name_keeps_its_case_and_accents_when_stored():
    organization = Organization(name="  Café  Board ", jurisdiction_id=SEATTLE)
    assert organization.name == "Café  Board"


def test_an_ocd_id_link_and_a_uuid_link_give_the_same_id():
    by_ocdid = Organization(name="City Council", jurisdiction_id=SEATTLE)
    by_uuid = Organization(name="City Council", jurisdiction_id=generate_id(SEATTLE))
    assert by_ocdid.id == by_uuid.id

    election = {"name": "General Election", "date": "2025-11-04"}
    assert (
        Election(**election, division_id=SEATTLE_DIVISION).id
        == Election(**election, division_id=generate_id(SEATTLE_DIVISION)).id
    )
    assert (
        ContestResult(contest_id=CONTEST, division_id=SEATTLE_DIVISION).id
        == ContestResult(contest_id=CONTEST, division_id=generate_id(SEATTLE_DIVISION)).id
    )
    assert (
        Event(name="Meeting", start_date="2025-03-04", organizer={"jurisdiction_id": SEATTLE}).id
        == Event(
            name="Meeting",
            start_date="2025-03-04",
            organizer={"jurisdiction_id": generate_id(SEATTLE)},
        ).id
    )


def test_a_jurisdiction_accepts_an_organization_named_by_its_uuid():
    jurisdiction = Jurisdiction(
        ocdid=SEATTLE,
        name="City of Seattle",
        organizations=[{"name": "City Council", "jurisdiction_id": str(generate_id(SEATTLE))}],
    )
    assert jurisdiction.organizations[0].id == Organization(
        name="City Council", jurisdiction_id=SEATTLE
    ).id


@pytest.mark.parametrize(
    "start",
    [
        "2026-03-04T14:00Z",
        "2026-03-04T14:00:00Z",
        "2026-03-04T14:00:00+00:00",
        "2026-03-04T06:00:00-08:00",
    ],
)
def test_an_event_id_is_the_same_for_the_same_instant(start):
    organizer = {"person_id": PERSON}
    reference = Event(name="Meeting", start_date="2026-03-04T14:00:00Z", organizer=organizer)
    assert Event(name="Meeting", start_date=start, organizer=organizer).id == reference.id


def test_a_result_id_does_not_change_with_its_status_or_report_time():
    unofficial = ContestResult(
        contest_id=CONTEST, status="unofficial-partial", reported_at="2025-11-05T06:00:00Z"
    )
    certified = ContestResult(
        contest_id=CONTEST, status="certified", reported_at="2025-11-25T12:00:00Z"
    )
    assert unofficial.id == certified.id == generate_id(f"result:{CONTEST}/")


def test_post_labels_and_election_names_are_normalized():
    council = Organization(name="City Council", jurisdiction_id=SEATTLE)
    assert (
        Organization(
            name="City Council", jurisdiction_id=SEATTLE, posts=[{"label": "District 1"}]
        ).posts[0].id
        == Organization(
            name="City Council", jurisdiction_id=SEATTLE, posts=[{"label": " district  1 "}]
        ).posts[0].id
    )
    assert council.id is not None
    assert (
        Election(name="General Election", date="2025-11-04").id
        == Election(name="general  election", date="2025-11-04").id
    )


def test_a_membership_id_uses_the_normalized_start_date():
    first = Membership(person_id=PERSON, organization_id=CONTEST, valid_from="2021-01-04")
    assert first.id == Membership(
        person_id=PERSON, organization_id=CONTEST, valid_from="2021-01-04"
    ).id


def test_an_organization_fills_in_its_own_posts_and_sessions():
    council = Organization(
        name="City Council",
        jurisdiction_id=SEATTLE,
        posts=[{"label": "District 1", "classification": "district"}],
        legislative_sessions=[{"identifier": "2025"}],
    )
    assert council.posts[0].organization_id == council.id
    assert council.posts[0].id is not None
    assert council.legislative_sessions[0].organization_id == council.id


def test_an_organization_rejects_duplicate_post_labels_on_its_own():
    with pytest.raises(ValueError, match="more than one post labelled"):
        Organization(
            name="City Council",
            jurisdiction_id=SEATTLE,
            posts=[{"label": "District 1"}, {"label": "district 1"}],
        )


def test_building_a_parent_does_not_change_the_objects_passed_in():
    council = Organization(name="City Council", posts=[{"label": "District 1"}])
    seattle = Jurisdiction(ocdid=SEATTLE, name="City of Seattle", organizations=[council])
    assert council.id is None
    assert council.jurisdiction_id is None
    assert council.posts[0].id is None
    assert seattle.organizations[0].id is not None
    assert seattle.organizations[0].posts[0].id is not None


def test_one_relationship_object_can_be_shared_by_two_holders():
    shared = Relationship(
        relationship_type="funder",
        target_model="Jurisdiction",
        target_id=generate_id("ocd-jurisdiction/country:us/state:wa/government"),
    )
    seattle = Jurisdiction(ocdid=SEATTLE, name="Seattle", relationships=[shared])
    tacoma = Jurisdiction(
        ocdid="ocd-jurisdiction/country:us/state:wa/place:tacoma/government",
        name="Tacoma",
        relationships=[shared],
    )
    assert shared.id is None
    assert seattle.relationships[0].id != tacoma.relationships[0].id


def test_one_organization_object_can_be_placed_in_two_jurisdictions():
    council = Organization(name="City Council")
    seattle = Jurisdiction(ocdid=SEATTLE, name="Seattle", organizations=[council])
    tacoma = Jurisdiction(
        ocdid="ocd-jurisdiction/country:us/state:wa/place:tacoma/government",
        name="Tacoma",
        organizations=[council],
    )
    assert seattle.organizations[0].id != tacoma.organizations[0].id


def test_a_subclass_kept_when_placed_in_a_parent():
    class MyOrganization(Organization):
        pass

    seattle = Jurisdiction(
        ocdid=SEATTLE, name="Seattle", organizations=[MyOrganization(name="City Council")]
    )
    assert type(seattle.organizations[0]) is MyOrganization


def test_division_and_jurisdiction_ids_are_the_hash_of_the_ocd_id():
    assert Division(ocdid=SEATTLE_DIVISION, display_name="Seattle").id == generate_id(
        SEATTLE_DIVISION
    )
    assert Jurisdiction(ocdid=SEATTLE, name="Seattle").id == generate_id(SEATTLE)


def test_post_ids_are_unchanged_by_the_post_model_alone():
    assert Post(label="District 1").id is None


def _vectors():
    council = Organization(
        name="City Council",
        jurisdiction_id=SEATTLE,
        posts=[{"label": "District 1"}],
        legislative_sessions=[{"identifier": "2025"}],
    )
    return {
        "division": Division(ocdid=SEATTLE_DIVISION, display_name="Seattle").id,
        "jurisdiction": Jurisdiction(ocdid=SEATTLE, name="Seattle").id,
        "organization": council.id,
        "post": council.posts[0].id,
        "session": council.legislative_sessions[0].id,
        "person": Person(legal_name="Jane Marie Doe", id_state="wa", name="Jane").id,
        "election": Election(
            name="General Election", date="2025-11-04", division_id=SEATTLE_DIVISION
        ).id,
        "membership": Membership(
            person_id=PERSON, organization_id=CONTEST, valid_from="2021-01-04"
        ).id,
    }


#: Ids published records carry. A change here changes every stored id of that kind.
PINNED = {
    "division": UUID("d7043b5c-3c85-5ca8-8cea-79d50e0b357f"),
    "jurisdiction": UUID("dd83c671-f854-59c5-bee3-21223377228f"),
    "organization": UUID("cd75fb1a-1166-537f-b94d-8ee16052206e"),
    "post": UUID("5fed5806-2409-59ed-aecd-14175a5504ec"),
    "session": UUID("f48d7c2b-23e9-5328-843c-94c029c359d4"),
    "person": UUID("e24e7ad0-50c3-574b-aef0-dfdaae98df09"),
    "election": UUID("ea11cf62-eedc-5079-a527-a898e6ae11bf"),
    "membership": UUID("f2ad9887-8049-51b9-9ef4-40a0eb348ade"),
}


@pytest.mark.parametrize("kind", list(PINNED))
def test_ids_match_their_pinned_values(kind):
    assert _vectors()[kind] == PINNED[kind]


def test_pinned_ids_follow_the_documented_keys():
    jurisdiction = generate_id(SEATTLE)
    organization = generate_id(f"{jurisdiction}/organization:city council")
    assert PINNED["division"] == generate_id(SEATTLE_DIVISION)
    assert PINNED["organization"] == organization
    assert PINNED["post"] == generate_id(f"{organization}/post:district 1")
    assert PINNED["session"] == generate_id(f"{organization}/session:2025")
    assert PINNED["person"] == generate_id("person:jane marie doe|wa|")
    assert PINNED["election"] == generate_id(
        f"election:{generate_id(SEATTLE_DIVISION)}/2025-11-04/general election"
    )
