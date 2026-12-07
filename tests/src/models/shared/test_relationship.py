from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.models.shared.relationship import (
    EVENT_ROLES,
    GOVERNMENT_ROLES,
    Relationship,
    RelationshipType,
    link_relationships,
    relationship_id,
)

DC_GOV = "ocd-jurisdiction/country:us/district:dc/government"


def test_relationship_types() -> None:
    assert {kind.value for kind in RelationshipType} == {
        "legislative_authority",
        "funder",
        "boundary_authority",
        "appointing_authority",
        "member_of",
        "host",
        "sponsor",
        "speaker",
        "attendee",
        "invited",
        "subject",
    }


def test_government_and_event_roles_share_only_funder() -> None:
    assert GOVERNMENT_ROLES & EVENT_ROLES == {RelationshipType.FUNDER}
    assert GOVERNMENT_ROLES | EVENT_ROLES == set(RelationshipType)


def test_relationship_can_target_a_person() -> None:
    speaker = uuid4()
    relationship = Relationship(relationship_type="speaker", target_person_id=speaker)
    assert relationship.target == str(speaker)


def test_link_relationships_rejects_a_role_the_holder_cannot_record() -> None:
    relationships = [
        Relationship(relationship_type="speaker", target_person_id=uuid4())
    ]
    with pytest.raises(ValueError, match="cannot record a 'speaker'"):
        link_relationships(
            relationships,
            uuid4(),
            own_keys=set(),
            name="ANC 1A",
            allowed=GOVERNMENT_ROLES,
        )


def test_a_government_can_be_a_member_of_another_body() -> None:
    council_of_governments = uuid4()
    relationship = Relationship(
        relationship_type="member_of", target_organization_id=council_of_governments
    )

    assert relationship.relationship_type is RelationshipType.MEMBER_OF
    assert relationship.target == str(council_of_governments)


def test_relationship_targets_a_jurisdiction_or_an_organization() -> None:
    council = uuid4()
    by_org = Relationship(relationship_type="funder", target_organization_id=council)
    by_jurisdiction = Relationship(
        relationship_type="legislative_authority", target_jurisdiction_id=DC_GOV
    )

    assert by_org.target == str(council)
    assert by_jurisdiction.target == DC_GOV


@pytest.mark.parametrize(
    "targets",
    [{}, {"target_organization_id": uuid4(), "target_jurisdiction_id": DC_GOV}],
    ids=["no target", "two targets"],
)
def test_relationship_needs_exactly_one_target(targets: dict) -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        Relationship(relationship_type="funder", **targets)


def test_target_jurisdiction_must_be_a_jurisdiction_ocdid() -> None:
    with pytest.raises(ValidationError, match="ocd-jurisdiction"):
        Relationship(
            relationship_type="funder",
            target_jurisdiction_id="ocd-division/country:us/district:dc",
        )


def test_relationship_rejects_unknown_types() -> None:
    with pytest.raises(ValidationError):
        Relationship(relationship_type="auditor", target_jurisdiction_id=DC_GOV)


def test_relationship_validity_window() -> None:
    with pytest.raises(ValidationError, match="valid_to"):
        Relationship(
            relationship_type="funder",
            target_jurisdiction_id=DC_GOV,
            valid_from="2020-01-01T00:00:00Z",
            valid_to="2013-01-01T00:00:00Z",
        )


def test_relationship_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        Relationship(
            relationship_type="funder", target_jurisdiction_id=DC_GOV, weight=1
        )


def test_relationship_id_depends_on_holder_type_and_target() -> None:
    holder = uuid4()
    base = relationship_id(holder, "funder", DC_GOV)

    assert base == relationship_id(holder, "funder", DC_GOV)
    assert base != relationship_id(uuid4(), "funder", DC_GOV)
    assert base != relationship_id(holder, "legislative_authority", DC_GOV)
    assert base != relationship_id(holder, "funder", str(uuid4()))


def test_link_relationships_fills_ids() -> None:
    holder = uuid4()
    council = uuid4()
    relationships = [
        Relationship(relationship_type="funder", target_organization_id=council)
    ]

    link_relationships(relationships, holder, own_keys={str(holder)}, name="ANC 1A", allowed=GOVERNMENT_ROLES)

    assert relationships[0].id == relationship_id(holder, "funder", str(council))


def test_link_relationships_rejects_a_duplicate() -> None:
    council = uuid4()
    relationships = [
        Relationship(relationship_type="funder", target_organization_id=council),
        Relationship(relationship_type="funder", target_organization_id=council),
    ]
    with pytest.raises(ValueError, match="more than one"):
        link_relationships(relationships, uuid4(), own_keys=set(), name="ANC 1A", allowed=GOVERNMENT_ROLES)


def test_link_relationships_rejects_the_holder_as_target() -> None:
    holder = uuid4()
    relationships = [
        Relationship(relationship_type="funder", target_organization_id=holder)
    ]
    with pytest.raises(ValueError, match="itself"):
        link_relationships(relationships, holder, own_keys={str(holder)}, name="X", allowed=GOVERNMENT_ROLES)
