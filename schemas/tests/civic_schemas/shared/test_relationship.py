from enum import Enum
from uuid import uuid4

import pytest
from pydantic import Field, ValidationError

from civic_schemas.division import Division
from civic_schemas.election import Election, RetentionContest
from civic_schemas.ids import generate_id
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
    TargetModel,
    link_relationships,
    relationship_id,
)

DC_GOV = generate_id("ocd-jurisdiction/country:us/district:dc/government")
ATLANTA_OCDID = "ocd-division/country:us/state:ga/place:atlanta"
FULTON = generate_id("ocd-division/country:us/state:ga/county:fulton")
DEKALB = generate_id("ocd-division/country:us/state:ga/county:dekalb")


def _atlanta(**overrides) -> Division:
    fields = {
        "ocdid": ATLANTA_OCDID,
        "country": "us",
        "display_name": "Atlanta",
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
    }
    return Division(**{**fields, **overrides})


def _overlaps(target) -> dict:
    return {"relationship_type": "overlaps", "target_model": "Division", "target_id": target}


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


def test_target_models_are_the_package_models_with_an_id() -> None:
    assert {model.value for model in TargetModel} == {
        "Division",
        "Jurisdiction",
        "Organization",
        "Post",
        "LegislativeSession",
        "Person",
        "Membership",
        "Election",
        "CandidateContest",
        "BallotMeasureContest",
        "RetentionContest",
        "PartyContest",
        "Candidacy",
        "ContestResult",
        "Event",
        "Motion",
        "VoteEvent",
        "Vote",
        "Speech",
    }


def test_every_target_model_is_a_package_model_with_an_id() -> None:
    import civic_schemas.division
    import civic_schemas.election
    import civic_schemas.jurisdiction
    import civic_schemas.membership
    import civic_schemas.organization
    import civic_schemas.person
    import civic_schemas.post
    import civic_schemas.proceedings

    modules = [
        civic_schemas.division,
        civic_schemas.election,
        civic_schemas.jurisdiction,
        civic_schemas.membership,
        civic_schemas.organization,
        civic_schemas.person,
        civic_schemas.post,
        civic_schemas.proceedings,
    ]
    classes = {
        name: getattr(module, name)
        for module in modules
        for name in dir(module)
        if isinstance(getattr(module, name), type)
    }
    for target in TargetModel:
        assert target.value in classes, target
        assert "id" in classes[target.value].model_fields, target


def test_relationship_names_its_target_by_model_and_id() -> None:
    target = uuid4()
    relationship = Relationship(
        relationship_type="funder", target_model="Organization", target_id=target
    )

    assert relationship.target_model is TargetModel.ORGANIZATION
    assert relationship.target_id == target


def test_target_model_accepts_the_model_class() -> None:
    relationship = Relationship(
        relationship_type="funder", target_model=Jurisdiction, target_id=DC_GOV
    )

    assert relationship.target_model is TargetModel.JURISDICTION


def test_target_model_accepts_a_subclass_and_stores_the_package_name() -> None:
    class MyJurisdiction(Jurisdiction):
        pass

    relationship = Relationship(
        relationship_type="funder", target_model=MyJurisdiction, target_id=DC_GOV
    )

    assert relationship.target_model is TargetModel.JURISDICTION


def test_target_model_keeps_a_package_subclass_name() -> None:
    relationship = Relationship(
        relationship_type="subject", target_model=RetentionContest, target_id=uuid4()
    )

    assert relationship.target_model is TargetModel.RETENTION_CONTEST


def test_target_model_rejects_a_class_that_is_not_a_package_model() -> None:
    class Bill:
        pass

    with pytest.raises(ValidationError, match="target_model"):
        Relationship(relationship_type="funder", target_model=Bill, target_id=uuid4())


def test_target_model_rejects_an_unknown_name() -> None:
    with pytest.raises(ValidationError, match="target_model"):
        Relationship(relationship_type="funder", target_model="Bill", target_id=uuid4())


def test_target_id_may_be_the_targets_ocdid() -> None:
    dc = "ocd-jurisdiction/country:us/district:dc/government"
    relationship = Relationship(
        relationship_type="funder", target_model="Jurisdiction", target_id=dc
    )
    assert relationship.target_id == dc
    council = f"ocd-organization/{uuid4()}"
    assert (
        Relationship(
            relationship_type="funder", target_model="Organization", target_id=council
        ).target_id
        == council
    )


def test_target_id_ocdid_must_match_the_target_model() -> None:
    with pytest.raises(ValidationError, match="target_id"):
        Relationship(
            relationship_type="funder",
            target_model="Organization",
            target_id="ocd-jurisdiction/country:us/district:dc/government",
        )
    with pytest.raises(ValidationError, match="target_id"):
        Relationship(
            relationship_type="funder",
            target_model="Jurisdiction",
            target_id=f"ocd-post/{uuid4()}",
        )


def test_target_id_is_an_ocdid_or_a_uuid() -> None:
    with pytest.raises(ValidationError, match="target_id"):
        Relationship(relationship_type="funder", target_model="Organization", target_id="council")


def test_a_target_by_ocdid_or_id_gives_the_same_relationship_id() -> None:
    dc = "ocd-jurisdiction/country:us/district:dc/government"
    holder = uuid4()
    assert relationship_id(holder, "funder", dc) == relationship_id(
        holder, "funder", generate_id(dc)
    )


@pytest.mark.parametrize("missing", ["target_model", "target_id"])
def test_relationship_needs_a_target_model_and_id(missing: str) -> None:
    fields = {"relationship_type": "funder", "target_model": "Organization", "target_id": uuid4()}
    del fields[missing]

    with pytest.raises(ValidationError, match=missing):
        Relationship(**fields)


def test_relationship_serializes_the_target_model_name() -> None:
    relationship = Relationship(
        relationship_type="funder", target_model=Organization, target_id=uuid4()
    )
    dumped = relationship.model_dump(mode="json")

    assert dumped["target_model"] == "Organization"
    assert Relationship.model_validate(dumped) == relationship


def test_a_division_target_id_is_computed_from_its_ocd_id() -> None:
    fulton = Division(
        ocdid="ocd-division/country:us/state:ga/county:fulton",
        country="us",
        display_name="Fulton County",
        created_at="2026-01-01T00:00:00Z",
        accurate_asof="2026-01-01T00:00:00Z",
    )

    assert fulton.id == FULTON


def test_a_spatial_role_needs_a_division_target() -> None:
    with pytest.raises(ValidationError, match="Division"):
        Relationship(relationship_type="within", target_model="Jurisdiction", target_id=DC_GOV)


def test_a_division_target_needs_a_spatial_role() -> None:
    with pytest.raises(ValidationError, match="spatial"):
        Relationship(relationship_type="funder", target_model="Division", target_id=FULTON)


def test_a_record_cannot_target_itself() -> None:
    own_id = uuid4()
    with pytest.raises(ValidationError, match="itself"):
        _atlanta(id=own_id, relationships=[_overlaps(own_id)])


def test_a_division_cannot_relate_to_itself() -> None:
    with pytest.raises(ValidationError, match="itself"):
        _atlanta(relationships=[_overlaps(generate_id(ATLANTA_OCDID))])


def test_a_division_in_two_counties_overlaps_each() -> None:
    atlanta = _atlanta(relationships=[_overlaps(FULTON), _overlaps(DEKALB)])

    assert [r.target_id for r in atlanta.relationships] == [FULTON, DEKALB]
    assert atlanta.relationships[0].id == relationship_id(atlanta.id, "overlaps", FULTON)


def test_a_division_records_only_spatial_roles() -> None:
    with pytest.raises(ValidationError, match="cannot record"):
        _atlanta(
            relationships=[
                {"relationship_type": "member_of", "target_model": "Organization", "target_id": uuid4()}
            ]
        )


def test_a_jurisdiction_cannot_record_a_spatial_role() -> None:
    with pytest.raises(ValidationError):
        Jurisdiction(
            ocdid="ocd-jurisdiction/country:us/state:ga/place:atlanta/government",
            name="City of Atlanta",
            classification="government",
            created_at="2026-01-01T00:00:00Z",
            accurate_asof="2026-01-01T00:00:00Z",
            relationships=[_overlaps(FULTON)],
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
        relationships=[
            {"relationship_type": "member_of", "target_model": "Organization", "target_id": council}
        ],
    )

    assert person.relationships[0].id == relationship_id(person.id, "member_of", council)
    with pytest.raises(ValidationError, match="cannot record a 'funder'"):
        MyPerson(
            created_at="2026-01-01T00:00:00Z",
            name="Jane Doe",
            legal_name="Jane Marie Doe",
            id_state="wa",
            relationships=[
                {"relationship_type": "funder", "target_model": "Organization", "target_id": council}
            ],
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
        relationships=[
            {"relationship_type": "contractor", "target_model": "Organization", "target_id": uuid4()}
        ],
    )

    assert city.relationships[0].relationship_type is MyRelationshipType.CONTRACTOR


def test_an_application_adds_its_own_target_model() -> None:
    class MyTargetModel(str, Enum):
        BILL = "Bill"

    class MyRelationship(Relationship):
        target_model: TargetModel | MyTargetModel

    relationship = MyRelationship(
        relationship_type="subject", target_model="Bill", target_id=uuid4()
    )

    assert relationship.target_model is MyTargetModel.BILL


def test_a_relationship_holder_must_declare_the_field() -> None:
    with pytest.raises(TypeError, match="relationships"):

        class NoField(RelationshipHolder, Person):
            relationship_roles = frozenset({RelationshipType.MEMBER_OF})


def test_relationship_rejects_unknown_types() -> None:
    with pytest.raises(ValidationError):
        Relationship(relationship_type="auditor", target_model="Jurisdiction", target_id=DC_GOV)


def test_relationship_validity_window() -> None:
    with pytest.raises(ValidationError, match="valid_to"):
        Relationship(
            relationship_type="funder",
            target_model="Jurisdiction",
            target_id=DC_GOV,
            valid_from="2020-01-01T00:00:00Z",
            valid_to="2013-01-01T00:00:00Z",
        )


def test_relationship_keeps_unknown_fields() -> None:
    relationship = Relationship(
        relationship_type="funder", target_model="Jurisdiction", target_id=DC_GOV, weight=1
    )

    assert relationship.model_dump()["weight"] == 1


def test_relationship_id_depends_on_holder_type_and_target() -> None:
    holder = uuid4()
    base = relationship_id(holder, "funder", DC_GOV)

    assert base == relationship_id(holder, "funder", DC_GOV)
    assert base != relationship_id(uuid4(), "funder", DC_GOV)
    assert base != relationship_id(holder, "legislative_authority", DC_GOV)
    assert base != relationship_id(holder, "funder", uuid4())


def _funder(target) -> Relationship:
    return Relationship(relationship_type="funder", target_model="Organization", target_id=target)


def test_link_relationships_returns_copies_with_ids() -> None:
    holder = uuid4()
    council = uuid4()
    relationships = [_funder(council)]

    linked = link_relationships(relationships, holder, name="ANC 1A", allowed=GOVERNMENT_ROLES)

    assert linked[0].id == relationship_id(holder, "funder", council)
    assert relationships[0].id is None


def test_link_relationships_rejects_a_role_the_holder_cannot_record() -> None:
    relationships = [
        Relationship(relationship_type="speaker", target_model="Person", target_id=uuid4())
    ]
    with pytest.raises(ValueError, match="cannot record a 'speaker'"):
        link_relationships(relationships, uuid4(), name="ANC 1A", allowed=GOVERNMENT_ROLES)


def test_link_relationships_rejects_a_duplicate() -> None:
    council = uuid4()
    relationships = [_funder(council), _funder(council)]
    with pytest.raises(ValueError, match="more than one"):
        link_relationships(relationships, uuid4(), name="ANC 1A", allowed=GOVERNMENT_ROLES)


def test_link_relationships_rejects_the_holder_as_target() -> None:
    holder = uuid4()
    with pytest.raises(ValueError, match="itself"):
        link_relationships([_funder(holder)], holder, name="X", allowed=GOVERNMENT_ROLES)
