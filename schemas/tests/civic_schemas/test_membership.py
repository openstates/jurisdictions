from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.membership import Membership
from civic_schemas.organization import OrganizationClassificationEnum

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)

PERSON = uuid4()
COUNCIL = uuid4()
SEAT = uuid4()
PARTY = uuid4()


def test_membership_links_a_person_to_a_post() -> None:
    membership = Membership(created_at=CREATED_AT, 
        person_id=PERSON,
        organization_id=COUNCIL,
        post_id=SEAT,
        role="Councilmember",
        valid_from="2024-01-01",
    )
    assert membership.valid_to is None
    assert membership.id is not None


def test_membership_id_is_derived_and_stable() -> None:
    first = Membership(created_at=CREATED_AT, person_id=PERSON, post_id=SEAT, valid_from="2024-01-01")
    again = Membership(created_at=CREATED_AT, person_id=PERSON, post_id=SEAT, valid_from="2024-01-01")
    later = Membership(created_at=CREATED_AT, person_id=PERSON, post_id=SEAT, valid_from="2028-01-01")
    assert first.id == again.id
    assert first.id != later.id


def test_membership_needs_an_organization_or_a_post() -> None:
    """Popolo: a membership names a person and an organization or post."""
    with pytest.raises(ValidationError, match="organization_id or post_id"):
        Membership(created_at=CREATED_AT, person_id=PERSON)


def test_membership_can_be_on_behalf_of_a_party() -> None:
    membership = Membership(created_at=CREATED_AT, 
        person_id=PERSON, post_id=SEAT, on_behalf_of_id=PARTY, end_reason="term ended"
    )
    assert membership.on_behalf_of_id == PARTY
    assert OrganizationClassificationEnum.PARTY.value == "party"


@pytest.mark.parametrize("value", ["2024", "2024-01", "2024-01-08"])
def test_membership_dates_may_be_partial(value) -> None:
    assert Membership(created_at=CREATED_AT, person_id=PERSON, post_id=SEAT, valid_to=value).valid_to == value


def test_membership_valid_to_cannot_precede_valid_from() -> None:
    with pytest.raises(ValidationError, match="valid_to"):
        Membership(created_at=CREATED_AT, 
            person_id=PERSON, post_id=SEAT, valid_from="2024-01-01", valid_to="2023-12"
        )


def test_membership_round_trips() -> None:
    membership = Membership(created_at=CREATED_AT, 
        person_id=PERSON,
        organization_id=COUNCIL,
        post_id=SEAT,
        contact_details=[{"type": "voice", "value": "206-555-0100", "note": "Office"}],
    )
    assert Membership.model_validate(membership.model_dump(mode="json")) == membership


def test_membership_keeps_unknown_fields() -> None:
    assert "party" not in Membership.model_fields
    membership = Membership(
        created_at=CREATED_AT, person_id=PERSON, post_id=SEAT, party="Democratic"
    )
    assert membership.model_extra == {"party": "Democratic"}
