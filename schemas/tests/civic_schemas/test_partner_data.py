"""Records from partner systems validate without inventing values they lack."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from civic_schemas.division import Centroid, Division, Geometry
from civic_schemas.election import BallotMeasureContest, ContestResult
from civic_schemas.ids import generate_id
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.organization import Organization, OrganizationClassificationEnum
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.proceedings import Event
from civic_schemas.shared.contact import ContactDetail
from civic_schemas.shared.image import Image
from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.relationship import Relationship
from civic_schemas.shared.source import Source, SourceType

SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
DIVISION = "ocd-division/country:us/state:wa/place:seattle"
A = UUID("6f1c7e7e-0000-4000-8000-000000000001")


# Required fields


def test_a_record_needs_no_created_at():
    assert Organization(name="City Council").created_at is None


def test_a_division_derives_its_country_and_needs_no_accurate_asof():
    division = Division(ocdid=DIVISION, display_name="Seattle")
    assert division.country == "us"
    assert division.accurate_asof is None


def test_a_jurisdiction_derives_its_classification_from_its_ocd_id():
    assert Jurisdiction(ocdid=SEATTLE, name="Seattle").classification.value == "government"


def test_a_jurisdiction_without_an_ocd_id_needs_no_classification():
    assert Jurisdiction(id=A, name="Somewhere").classification is None


def test_a_post_needs_no_classification():
    post = Post(label="Mayor", division_id=DIVISION)
    assert post.classification is None


def test_an_event_needs_no_organizer():
    event = Event(name="Town hall", start_date="2025-03-04")
    assert event.organizer is None
    assert event.id == Event(name="Town hall", start_date="2025-03-04").id


def test_a_person_with_an_id_needs_no_legal_name_or_id_state():
    person = Person(id=A, name="Jane Doe")
    assert person.legal_name is None


def test_a_person_without_an_id_needs_a_legal_name_and_id_state():
    with pytest.raises(ValidationError, match="needs an id, or a legal_name and id_state"):
        Person(name="Jane Doe")


def test_an_id_state_is_lowercased():
    assert Person(legal_name="Jane Doe", id_state="WA", name="Jane").id_state == "wa"


def test_a_source_needs_a_url_or_a_description():
    phone = Source(
        source_name="City Clerk",
        source_type="human_researched",
        source_description="Phone call with the clerk's office, 2026-01-05.",
    )
    assert phone.source_url is None
    with pytest.raises(ValidationError, match="source_url or a source_description"):
        Source(source_name="City Clerk", source_type="human_researched")


def test_an_image_needs_no_license():
    assert Image(url="https://example.org/seal.png").license is None


# Accepted values


@pytest.mark.parametrize(
    ("value", "expected"),
    [("Legislature", "legislature"), ("ADVISORY-BOARD", "advisory_board")],
)
def test_enum_values_ignore_case_and_dashes(value, expected):
    classification = Organization(name="X", classification=value).classification
    assert classification == OrganizationClassificationEnum(expected)


def test_an_at_large_post_written_with_a_hyphen_is_accepted():
    assert Post(label="Seat 1", classification="at-large").classification.value == "at_large"


@pytest.mark.parametrize("value", ["council", "caucus", "corporation"])
def test_descriptive_lists_accept_other_values(value):
    assert Organization(name="X", classification=value).classification == value


def test_source_type_and_post_selection_accept_other_values():
    assert Source(
        source_name="x", source_type="Human_Researched", source_url="https://x.org"
    ).source_type is SourceType.HUMAN
    assert Source(
        source_name="x", source_type="crowdsourced", source_url="https://x.org"
    ).source_type == "crowdsourced"
    assert Post(label="Seat", selection="ex_officio").selection == "ex_officio"


def test_a_legislature_jurisdiction_explains_what_to_use_instead():
    with pytest.raises(ValidationError, match="Organization"):
        Jurisdiction(ocdid="ocd-jurisdiction/country:us/state:nc/legislature", name="NCGA")


def test_relationship_roles_stay_closed():
    with pytest.raises(ValidationError):
        Relationship(relationship_type="contractor", target_model="Organization", target_id=A)


# Input variations


@pytest.mark.parametrize(
    "raw",
    [
        "ocd-division/country:us/state:wa/place:seattle/",
        "OCD-DIVISION/country:us/state:WA/place:Seattle",
        "  ocd-division/country:us/state:wa/place:seattle  ",
    ],
)
def test_ocd_ids_are_cleaned_before_validation(raw):
    division = Division(ocdid=raw, display_name="Seattle")
    assert division.ocdid == DIVISION
    assert division.id == generate_id(DIVISION)


def test_a_country_code_is_lowercased():
    assert Division(ocdid=DIVISION, display_name="Seattle", country="US").country == "us"


def test_an_ocd_id_must_start_with_its_country():
    with pytest.raises(ValidationError, match="country"):
        Division(ocdid="ocd-division/state:wa/place:seattle", display_name="Seattle")


@pytest.mark.parametrize("segment", ["type:foo", "raw_ocdid:foo", "base_ocdid:foo"])
def test_segment_names_that_match_parser_fields_parse(segment):
    parsed = OCDIdParsed.parse_ocdid(f"ocd-division/country:us/{segment}")
    assert parsed.get_segments()[-1] == tuple(segment.split(":"))
    assert parsed.type == "ocd-division"


def test_a_parsing_error_is_a_value_error():
    from civic_schemas.errors import OCDIdParsingError

    assert issubclass(OCDIdParsingError, ValueError)


def test_empty_strings_in_optional_fields_are_none():
    organization = Organization(name="X", url="", classification="", valid_from="")
    assert organization.url is None
    assert organization.classification is None
    assert organization.valid_from is None


@pytest.mark.parametrize("build", [
    lambda: Organization(name="  "),
    lambda: Jurisdiction(ocdid=SEATTLE, name=""),
    lambda: Post(label=""),
])
def test_names_that_feed_ids_cannot_be_empty(build):
    with pytest.raises(ValidationError):
        build()


@pytest.mark.parametrize("raw", ["seattle.gov", "www.seattle.gov", " https://www.seattle.gov "])
def test_a_bare_domain_gets_https(raw):
    assert str(Organization(name="X", url=raw).url).startswith("https://")


def test_a_geometry_url_may_be_long():
    url = "https://gis.example.org/query?where=" + "x" * 3000
    assert Geometry(boundary={}, url=url).url is not None


def test_contact_detail_types_ignore_case_and_values_are_trimmed():
    with pytest.raises(ValidationError):
        ContactDetail(type="Email", value="not an email")
    contact = ContactDetail(type="Email", value=" clerk@seattle.gov ")
    assert contact.type == "email"
    assert contact.value == "clerk@seattle.gov"


# Partial data


def test_listing_some_of_a_bodys_seats_is_accepted():
    Organization(name="Council", total_seats=9, posts=[{"label": "D1"}, {"label": "D2"}])
    with pytest.raises(ValidationError, match="total_seats"):
        Organization(name="Board", total_seats=1, posts=[{"label": "D1"}, {"label": "D2"}])


def test_a_jurisdiction_may_list_a_committee_whose_parent_it_does_not_list():
    Jurisdiction(
        ocdid=SEATTLE,
        name="Seattle",
        organizations=[{"name": "Budget Committee", "parent_id": A}],
    )


def test_leaving_and_rejoining_are_two_relationships():
    target = generate_id("ocd-jurisdiction/country:us/state:wa/region:psrc/government")
    jurisdiction = Jurisdiction(
        ocdid=SEATTLE,
        name="Seattle",
        relationships=[
            {"relationship_type": "member_of", "target_model": "Jurisdiction",
             "target_id": target, "valid_from": "2001", "valid_to": "2005"},
            {"relationship_type": "member_of", "target_model": "Jurisdiction",
             "target_id": target, "valid_from": "2010"},
        ],
    )
    first, second = jurisdiction.relationships
    assert first.id != second.id


def test_a_relationship_without_valid_from_keeps_its_id():
    from civic_schemas.shared.relationship import relationship_id

    assert relationship_id(A, "funder", A) == relationship_id(A, "funder", A, None)


def test_an_event_can_be_about_a_division():
    Event(
        name="Redistricting hearing",
        organizer={"jurisdiction_id": SEATTLE},
        relationships=[
            {"relationship_type": "subject", "target_model": "Division",
             "target_id": generate_id(DIVISION)},
        ],
    )


def test_a_ballot_measure_may_list_no_options_but_not_one():
    assert BallotMeasureContest(name="Prop 1", election_id=A).options == []
    with pytest.raises(ValidationError, match="options"):
        BallotMeasureContest(name="Prop 1", election_id=A, options=["yes"])


def test_a_result_has_no_status_unless_given():
    assert ContestResult(contest_id=A).status is None


def test_a_centroid_is_range_checked_and_may_be_three_dimensional():
    assert Centroid(coordinates=[-122.3, 47.6, 50.0]).coordinates[2] == 50.0
    with pytest.raises(ValidationError):
        Centroid(coordinates=[500, 900])
