from enum import Enum
from uuid import uuid4

import pytest
from pydantic import Field, ValidationError

from civic_schemas.division import Division
from civic_schemas.election import Election
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.membership import Membership
from civic_schemas.organization import Organization
from civic_schemas.person import Person
from civic_schemas.proceedings import Event, Motion, Speech, VoteEvent
from civic_schemas.shared.relationship import (
    EVENT_ROLES,
    GOVERNMENT_ROLES,
    SPATIAL_ROLES,
    Relationship,
    RelationshipHolder,
    RelationshipType,
    link_relationships,
    relationship_id,
)

DC_GOV = "ocd-jurisdiction/country:us/district:dc/government"
ATLANTA = "ocd-division/country:us/state:ga/place:atlanta"
FULTON = "ocd-division/country:us/state:ga/county:fulton"
DEKALB = "ocd-division/country:us/state:ga/county:dekalb"


def _atlanta(**overrides) -> Division:
    fields = {
        "ocdid": ATLANTA,
        "country": "us",
        "display_name": "Atlanta",
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
    }
    return Division(**{**fields, **overrides})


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
        "equals",
        "within",
        "contains",
        "overlaps",
        "touches",
    }


def test_government_and_event_roles_share_only_funder() -> None:
    assert GOVERNMENT_ROLES & EVENT_ROLES == {RelationshipType.FUNDER}
    assert GOVERNMENT_ROLES | EVENT_ROLES | SPATIAL_ROLES == set(RelationshipType)


def test_spatial_roles_use_the_ogc_predicate_names() -> None:
    assert {role.value for role in SPATIAL_ROLES} == {
        "equals",
        "within",
        "contains",
        "overlaps",
        "touches",
    }


def test_spatial_roles_belong_to_divisions_only() -> None:
    assert not SPATIAL_ROLES & GOVERNMENT_ROLES
    assert not SPATIAL_ROLES & EVENT_ROLES


def test_equals_is_documented_as_coextensive() -> None:
    assert "coextensive" in RelationshipType.__doc__


def test_relationship_can_target_a_division() -> None:
    relationship = Relationship(relationship_type="overlaps", target_division_id=FULTON)

    assert relationship.target == FULTON


def test_target_division_must_be_a_division_ocdid() -> None:
    with pytest.raises(ValidationError, match="ocd-division"):
        Relationship(relationship_type="within", target_division_id=DC_GOV)


def test_a_spatial_role_needs_a_division_target() -> None:
    with pytest.raises(ValidationError, match="target_division_id"):
        Relationship(relationship_type="within", target_jurisdiction_id=DC_GOV)


def test_a_division_target_needs_a_spatial_role() -> None:
    with pytest.raises(ValidationError, match="spatial"):
        Relationship(relationship_type="funder", target_division_id=FULTON)


def test_a_jurisdiction_target_can_be_its_id() -> None:
    target = uuid4()
    relationship = Relationship(
        relationship_type="funder", target_jurisdiction_id=str(target)
    )
    assert relationship.target_jurisdiction_id == target
    assert relationship.target == str(target)


def test_a_division_target_can_be_its_id() -> None:
    target = uuid4()
    relationship = Relationship(relationship_type="within", target_division_id=target)
    assert relationship.target_division_id == target
    assert relationship.target == str(target)


def test_an_ocd_id_target_stays_a_string() -> None:
    relationship = Relationship(relationship_type="funder", target_jurisdiction_id=DC_GOV)
    assert relationship.target_jurisdiction_id == DC_GOV


def test_a_target_that_is_neither_an_ocd_id_nor_a_uuid_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Relationship(relationship_type="funder", target_jurisdiction_id="dc-government")


def test_an_id_target_round_trips() -> None:
    relationship = Relationship(relationship_type="within", target_division_id=uuid4())
    restored = Relationship.model_validate(relationship.model_dump(mode="json"))
    assert restored == relationship


def test_a_record_cannot_target_itself_by_id() -> None:
    own_id = uuid4()
    with pytest.raises(ValidationError, match="itself"):
        _atlanta(
            id=own_id,
            relationships=[{"relationship_type": "within", "target_division_id": own_id}],
        )


def test_a_division_in_two_counties_overlaps_each() -> None:
    atlanta = _atlanta(
        relationships=[
            {"relationship_type": "overlaps", "target_division_id": FULTON},
            {"relationship_type": "overlaps", "target_division_id": DEKALB},
        ]
    )

    assert [r.target for r in atlanta.relationships] == [FULTON, DEKALB]
    assert atlanta.relationships[0].id == relationship_id(atlanta.id, "overlaps", FULTON)


def test_a_division_records_only_spatial_roles() -> None:
    with pytest.raises(ValidationError, match="spatial|cannot record"):
        _atlanta(relationships=[{"relationship_type": "member_of", "target_division_id": FULTON}])


def test_a_division_cannot_relate_to_itself() -> None:
    with pytest.raises(ValidationError, match="itself"):
        _atlanta(relationships=[{"relationship_type": "equals", "target_division_id": ATLANTA}])


def test_a_jurisdiction_cannot_record_a_spatial_role() -> None:
    with pytest.raises(ValidationError):
        Jurisdiction(
            ocdid="ocd-jurisdiction/country:us/state:ga/place:atlanta/government",
            name="City of Atlanta",
            classification="government",
            created_at="2026-01-01T00:00:00Z",
            accurate_asof="2026-01-01T00:00:00Z",
            relationships=[{"relationship_type": "overlaps", "target_division_id": FULTON}],
        )


@pytest.mark.parametrize(
    ("model", "roles", "after"),
    [
        (Jurisdiction, GOVERNMENT_ROLES, "governing_charter"),
        (Organization, GOVERNMENT_ROLES, "legislative_sessions"),
        (Event, EVENT_ROLES, "parent_id"),
        (Division, SPATIAL_ROLES, "jurisdiction_id"),
    ],
    ids=lambda value: getattr(value, "__name__", ""),
)
def test_relationship_holders_declare_their_roles_and_keep_their_field_order(
    model, roles, after
) -> None:
    names = model.list_fields()

    assert issubclass(model, RelationshipHolder)
    assert model.relationship_roles == roles
    assert names.index("relationships") == names.index(after) + 1


def test_only_the_relationship_holders_have_relationships() -> None:
    holders = {Jurisdiction, Organization, Event, Division}
    records = {Person, Membership, Election, Motion, VoteEvent, Speech}

    assert all(issubclass(model, RelationshipHolder) for model in holders)
    assert not any(issubclass(model, RelationshipHolder) for model in records)
    assert not any("relationships" in model.model_fields for model in records)


def test_an_application_adds_relationships_to_its_own_subclass() -> None:
    class MyPerson(RelationshipHolder, Person):
        relationship_roles = frozenset({RelationshipType.MEMBER_OF})
        relationships: list[Relationship] = Field(default_factory=list)

    council = uuid4()
    person = MyPerson(
        created_at="2026-01-01T00:00:00Z",
        name="Jane Doe",
        legal_name="Jane Marie Doe",
        id_state="wa",
        relationships=[{"relationship_type": "member_of", "target_organization_id": council}],
    )

    assert person.relationships[0].id == relationship_id(person.id, "member_of", str(council))
    with pytest.raises(ValidationError, match="cannot record a 'funder'"):
        MyPerson(
            created_at="2026-01-01T00:00:00Z",
            name="Jane Doe",
            legal_name="Jane Marie Doe",
            id_state="wa",
            relationships=[{"relationship_type": "funder", "target_organization_id": council}],
        )


def test_an_application_adds_its_own_relationship_type() -> None:
    class MyRelationshipType(str, Enum):
        CONTRACTOR = "contractor"

    class MyRelationship(Relationship):
        relationship_type: RelationshipType | MyRelationshipType

    class MyJurisdiction(Jurisdiction):
        relationship_roles = GOVERNMENT_ROLES | {MyRelationshipType.CONTRACTOR}
        relationships: list[MyRelationship] = Field(default_factory=list)

    city = MyJurisdiction(
        ocdid="ocd-jurisdiction/country:us/state:ga/place:atlanta/government",
        name="City of Atlanta",
        classification="government",
        created_at="2026-01-01T00:00:00Z",
        accurate_asof="2026-01-01T00:00:00Z",
        relationships=[{"relationship_type": "contractor", "target_organization_id": uuid4()}],
    )

    assert city.relationships[0].relationship_type is MyRelationshipType.CONTRACTOR


def test_a_relationship_holder_must_declare_the_field() -> None:
    with pytest.raises(TypeError, match="relationships"):

        class NoField(RelationshipHolder, Person):
            relationship_roles = frozenset({RelationshipType.MEMBER_OF})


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


def test_relationship_keeps_unknown_fields() -> None:
    relationship = Relationship(
        relationship_type="funder", target_jurisdiction_id=DC_GOV, weight=1
    )

    assert relationship.model_dump()["weight"] == 1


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
