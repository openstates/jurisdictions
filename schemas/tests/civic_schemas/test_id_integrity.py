"""A stored id must match the id its key fields give; changes are validated."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from civic_schemas.division import Division
from civic_schemas.election import Candidacy, Election
from civic_schemas.errors import IdMismatchError
from civic_schemas.ids import generate_id
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.proceedings import Event
from civic_schemas.shared.review import Review

SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
DIVISION = "ocd-division/country:us/state:wa/place:seattle"
OTHER = UUID("6f1c7e7e-0000-4000-8000-0000000000ff")
A = UUID("6f1c7e7e-0000-4000-8000-000000000001")


def test_a_division_whose_id_does_not_match_its_ocd_id_is_rejected():
    stale = Division(ocdid=DIVISION, display_name="Seattle").model_dump()
    stale["ocdid"] = "ocd-division/country:us/state:wa/place:tacoma"
    with pytest.raises(ValidationError, match="id does not match"):
        Division.model_validate(stale)


def test_the_mismatch_error_is_an_id_mismatch_error():
    assert issubclass(IdMismatchError, ValueError)
    try:
        Jurisdiction(ocdid=SEATTLE, name="Seattle", id=OTHER)
    except ValidationError as error:
        assert "id does not match" in str(error)
        assert str(generate_id(SEATTLE)) in str(error)
    else:
        pytest.fail("expected a mismatch")


def test_a_renamed_organization_with_its_old_id_is_rejected():
    council = Organization(name="City Council", jurisdiction_id=SEATTLE)
    with pytest.raises(ValidationError, match="id does not match"):
        Organization(name="Council", jurisdiction_id=SEATTLE, id=council.id)


def test_a_post_with_a_stale_id_is_rejected():
    council = Organization(name="City Council", jurisdiction_id=SEATTLE)
    with pytest.raises(ValidationError, match="id does not match"):
        Post(organization_id=council.id, label="District 1", id=OTHER)


def test_a_relationship_with_a_stale_id_is_rejected():
    with pytest.raises(ValidationError, match="id does not match"):
        Jurisdiction(
            ocdid=SEATTLE,
            name="Seattle",
            relationships=[
                {
                    "id": OTHER,
                    "relationship_type": "funder",
                    "target_model": "Jurisdiction",
                    "target_id": A,
                }
            ],
        )


@pytest.mark.parametrize(
    "build",
    [
        lambda id_: Membership(person_id=A, organization_id=A, id=id_),
        lambda id_: Election(name="General", date="2025-11-04", id=id_),
        lambda id_: Candidacy(person_id=A, ballot_name="J", contest_id=A, post_id=A, id=id_),
    ],
)
def test_other_derived_ids_are_checked(build):
    with pytest.raises(ValidationError, match="id does not match"):
        build(OTHER)


def test_an_id_with_no_key_to_check_is_kept():
    assert Division(id=OTHER, display_name="Somewhere").id == OTHER
    assert Organization(name="Council", id=OTHER).id == OTHER


def test_person_and_event_ids_stay_fixed_once_created():
    assert Person(id=OTHER, legal_name="Jane Doe", id_state="wa", name="Jane").id == OTHER
    assert Event(id=OTHER, name="Meeting", organizer={"person_id": A}).id == OTHER


def test_an_application_can_record_a_mismatch_instead_of_raising():
    class Lenient(Organization):
        def on_id_mismatch(self, expected: UUID) -> None:
            self.reviews.append(
                Review(
                    kind="issue",
                    code="id_mismatch",
                    field="id",
                    to_value=str(expected),
                    reviewer="my_app",
                    reviewer_type="programmatically_generated",
                    created_at="2026-01-01T00:00:00Z",
                )
            )

    council = Lenient(name="Council", jurisdiction_id=SEATTLE, id=OTHER)
    assert council.id == OTHER
    assert council.reviews[0].to_value == str(
        Organization(name="Council", jurisdiction_id=SEATTLE).id
    )


def test_assigning_an_invalid_value_is_rejected():
    jurisdiction = Jurisdiction(ocdid=SEATTLE, name="Seattle")
    with pytest.raises(ValidationError):
        jurisdiction.ocdid = "not an ocd id"


def test_changing_a_key_field_in_place_is_caught():
    division = Division(ocdid=DIVISION, display_name="Seattle")
    with pytest.raises(ValidationError, match="id does not match"):
        division.ocdid = "ocd-division/country:us/state:wa/place:tacoma"


def test_assigning_a_valid_value_works():
    jurisdiction = Jurisdiction(ocdid=SEATTLE, name="Seattle")
    jurisdiction.url = "https://www.seattle.gov"
    assert str(jurisdiction.url) == "https://www.seattle.gov/"
