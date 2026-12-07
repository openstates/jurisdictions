from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.models.jurisdiction import Jurisdiction
from src.models.organization import (
    Organization,
    OrganizationClassificationEnum,
    organization_id,
)
from src.models.post import post_id

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
SAUSALITO = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
CITY_SITE = {
    "source_name": "City of Sausalito",
    "source_type": "human_researched",
    "source_url": "https://www.sausalito.gov/",
}
AT_LARGE = {"label": "At-Large", "classification": "at_large", "maximum_memberships": 5}


def test_organization_create_with_required_fields() -> None:
    """Test creating an Organization with only required fields."""
    org = Organization(
        created_at=CREATED_AT,
        name="Seattle City Council",
    )

    assert org.name == "Seattle City Council"
    assert org.classification is None


def test_organization_create_with_all_fields() -> None:
    """Test creating an Organization with all fields."""
    org = Organization(
        created_at=CREATED_AT,
        name="Seattle Parks Department",
        other_names=["Parks", "Parks Dept"],
        url="https://www.seattle.gov/parks",
        classification=OrganizationClassificationEnum.DEPARTMENT,
    )

    assert org.name == "Seattle Parks Department"
    assert org.other_names == ["Parks", "Parks Dept"]
    assert str(org.url) == "https://www.seattle.gov/parks"
    assert org.classification == OrganizationClassificationEnum.DEPARTMENT


def test_organization_rejects_missing_name() -> None:
    """Test that Organization requires name field."""
    with pytest.raises(ValidationError):
        Organization(
            created_at=CREATED_AT,
            other_names=["Parks", "Parks Dept"],
        )


def test_organization_accepts_classification_as_string() -> None:
    """Classification coerces from its string value so YAML loads directly."""
    org = Organization(
        created_at=CREATED_AT,
        name="Seattle Parks Department",
        classification="department",
    )

    assert org.classification == OrganizationClassificationEnum.DEPARTMENT


def test_organization_accepts_explicit_none_classification() -> None:
    """Test that classification may be set to None explicitly."""
    org = Organization(
        created_at=CREATED_AT, name="Seattle Parks Department", classification=None
    )

    assert org.classification is None


def test_organization_rejects_unknown_classification() -> None:
    """Test that classification is constrained to the defined enum values."""
    with pytest.raises(ValidationError):
        Organization(
            created_at=CREATED_AT,
            name="Seattle Parks Department",
            classification="parks_thing",
        )


def test_standalone_organization_with_a_jurisdiction_derives_its_id() -> None:
    jurisdiction = "ocd-jurisdiction/country:us/state:wa/government"
    party = Organization(
        created_at=CREATED_AT,
        name="Example Party",
        classification="party",
        jurisdiction_id=jurisdiction,
    )
    assert party.id == organization_id(jurisdiction, "Example Party")


def test_standalone_organization_without_a_jurisdiction_keeps_no_id() -> None:
    assert (
        Organization(
            created_at=CREATED_AT, name="Example Party", classification="party"
        ).id
        is None
    )


def test_organization_description_and_metadata_round_trip() -> None:
    org = Organization(
        created_at=CREATED_AT,
        name="Sausalito City Council",
        description="Five members elected at large; the council elects a mayor yearly.",
        metadata={"meeting_schedule": "1st and 3rd Tuesday"},
    )
    restored = Organization.model_validate(org.model_dump(mode="json"))
    assert restored == org
    assert restored.metadata.model_extra == {"meeting_schedule": "1st and 3rd Tuesday"}


def test_organization_image_is_an_optional_image() -> None:
    assert (
        Organization(created_at=CREATED_AT, name="Sausalito City Council").image is None
    )

    org = Organization(
        created_at=CREATED_AT,
        name="Sausalito City Council",
        image={
            "url": "https://www.sausalito.gov/seal.png",
            "license": "public-domain",
            "copyright_holder": "City of Sausalito",
        },
    )
    assert str(org.image.url) == "https://www.sausalito.gov/seal.png"
    assert Organization.model_validate(org.model_dump(mode="json")) == org

    with pytest.raises(ValidationError):
        Organization(
            created_at=CREATED_AT,
            name="Sausalito City Council",
            image="https://www.sausalito.gov/seal.png",
        )


def test_organization_number_of_employees_is_optional_and_not_negative() -> None:
    assert (
        Organization(
            created_at=CREATED_AT, name="Seattle Parks Department"
        ).number_of_employees
        is None
    )
    org = Organization(
        created_at=CREATED_AT, name="Seattle Parks Department", number_of_employees=950
    )
    assert org.number_of_employees == 950
    with pytest.raises(ValidationError):
        Organization(
            created_at=CREATED_AT,
            name="Seattle Parks Department",
            number_of_employees=-1,
        )


def test_organization_cannot_record_an_event_role() -> None:
    with pytest.raises(ValidationError, match="cannot record"):
        Organization(
            created_at=CREATED_AT,
            name="Seattle City Council",
            jurisdiction_id="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
            relationships=[
                {"relationship_type": "speaker", "target_organization_id": uuid4()}
            ],
        )


def test_organization_field_order() -> None:
    fields = list(
        Organization(created_at=CREATED_AT, name="Sausalito City Council").model_dump()
    )
    assert fields == Organization.field_order()
    assert fields.index("description") == fields.index("other_names") + 1
    assert fields[-3:] == ["sourcing", "reviews", "metadata"]


@pytest.mark.parametrize(
    "field", ["district_seats", "at_large_seats", "selection", "term"]
)
def test_organization_seat_and_term_fields_moved_or_removed(field: str) -> None:
    with pytest.raises(ValidationError):
        Organization(
            created_at=CREATED_AT, name="Sausalito City Council", **{field: None}
        )


def test_organization_term_rules_is_text() -> None:
    text = "Members serve staggered four-year terms."
    org = Organization(
        created_at=CREATED_AT, name="Sausalito City Council", term_rules=text
    )
    assert Organization.model_validate(org.model_dump(mode="json")).term_rules == text
    with pytest.raises(ValidationError):
        Organization(
            created_at=CREATED_AT,
            name="Sausalito City Council",
            term_rules={"length_years": 4},
        )


def test_total_seats_must_match_the_posts() -> None:
    Organization(
        created_at=CREATED_AT,
        name="Sausalito City Council",
        total_seats=5,
        posts=[AT_LARGE],
    )
    with pytest.raises(ValidationError, match="total_seats"):
        Organization(
            created_at=CREATED_AT,
            name="Sausalito City Council",
            total_seats=4,
            posts=[AT_LARGE],
        )


def test_total_seats_without_posts_is_allowed() -> None:
    assert (
        Organization(
            created_at=CREATED_AT, name="Sausalito City Council", total_seats=5
        ).total_seats
        == 5
    )


def test_organization_sourcing_cites_its_own_fields() -> None:
    org = Organization(
        created_at=CREATED_AT,
        name="Sausalito City Council",
        description="Five members.",
        sourcing={
            "sources": {"city_of_sausalito": CITY_SITE},
            "fields": {"description": ["city_of_sausalito"]},
        },
    )
    assert org.sourcing.fields["description"] == ["city_of_sausalito"]


def test_organization_sourcing_rejects_unknown_paths() -> None:
    with pytest.raises(ValidationError, match="not_a_field"):
        Organization(
            created_at=CREATED_AT,
            name="Sausalito City Council",
            sourcing={
                "sources": {"city_of_sausalito": CITY_SITE},
                "fields": {"not_a_field": ["city_of_sausalito"]},
            },
        )


def _jurisdiction(organization: dict, sourcing: dict | None = None) -> Jurisdiction:
    data = {
        "ocdid": SAUSALITO,
        "name": "City of Sausalito",
        "classification": "government",
        "accurate_asof": ACCURATE_ASOF,
        "created_at": ACCURATE_ASOF,
        "organizations": [organization],
    }
    if sourcing is not None:
        data["sourcing"] = sourcing
    return Jurisdiction.model_validate(data)


def test_organization_sourcing_cites_its_posts() -> None:
    council = organization_id(SAUSALITO, "Sausalito City Council")
    seat = post_id(council, "At-Large")
    jurisdiction = _jurisdiction(
        {
            "created_at": CREATED_AT,
            "name": "Sausalito City Council",
            "posts": [AT_LARGE],
            "sourcing": {
                "sources": {"city_of_sausalito": CITY_SITE},
                "fields": {f"posts.{seat}": ["city_of_sausalito"]},
            },
        }
    )
    assert jurisdiction.organizations[0].sourcing.sources_for(f"posts.{seat}")


def test_organization_sourcing_rejects_a_missing_post() -> None:
    with pytest.raises(ValidationError, match="posts.not-a-post"):
        _jurisdiction(
            {
                "created_at": CREATED_AT,
                "name": "Sausalito City Council",
                "posts": [AT_LARGE],
                "sourcing": {
                    "sources": {"city_of_sausalito": CITY_SITE},
                    "fields": {"posts.not-a-post": ["city_of_sausalito"]},
                },
            }
        )


def test_jurisdiction_sourcing_rejects_organization_paths() -> None:
    council = organization_id(SAUSALITO, "Sausalito City Council")
    with pytest.raises(ValidationError, match="organizations"):
        _jurisdiction(
            {"created_at": CREATED_AT, "name": "Sausalito City Council"},
            sourcing={
                "sources": {"city_of_sausalito": CITY_SITE},
                "fields": {f"organizations.{council}": ["city_of_sausalito"]},
            },
        )


MAYOR = {
    "label": "Mayor",
    "role": "Mayor",
    "classification": "at_large",
    "selection": "appointed",
    "concurrent": True,
}


def test_concurrent_posts_do_not_count_toward_total_seats() -> None:
    council = Organization(
        created_at=CREATED_AT,
        name="Sausalito City Council",
        total_seats=5,
        posts=[AT_LARGE, MAYOR],
    )
    assert council.total_seats == 5
    with pytest.raises(ValidationError, match="total_seats"):
        Organization(
            created_at=CREATED_AT,
            name="Sausalito City Council",
            total_seats=6,
            posts=[AT_LARGE, MAYOR],
        )


SESSION = {
    "identifier": "2025-2026",
    "name": "2025-2026 Regular Session",
    "classification": "primary",
    "start_date": "2024-12-02T00:00:00Z",
    "end_date": "2026-11-30T00:00:00Z",
}


def test_legislative_sessions_belong_to_the_organization() -> None:
    from src.models.organization import legislative_session_id

    jurisdiction = _jurisdiction(
        {
            "created_at": CREATED_AT,
            "name": "Sausalito City Council",
            "legislative_sessions": [SESSION],
        }
    )
    council = jurisdiction.organizations[0]
    [session] = council.legislative_sessions
    assert session.organization_id == council.id
    assert session.id == legislative_session_id(council.id, "2025-2026")
    restored = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))
    assert restored == jurisdiction


def test_standalone_organization_derives_session_ids() -> None:
    council = Organization(
        created_at=CREATED_AT,
        name="Sausalito City Council",
        jurisdiction_id=SAUSALITO,
        legislative_sessions=[SESSION],
    )
    assert council.legislative_sessions[0].id is not None


def test_legislative_session_identifiers_are_unique() -> None:
    with pytest.raises(ValidationError, match="2025-2026"):
        Organization(
            created_at=CREATED_AT,
            name="Sausalito City Council",
            legislative_sessions=[SESSION, SESSION],
        )


def test_legislative_session_classification_is_primary_or_special() -> None:
    from src.models.organization import LegislativeSession

    assert LegislativeSession(identifier="2026s1", classification="special")
    with pytest.raises(ValidationError):
        LegislativeSession(identifier="2026s1", classification="regular")


def test_legislative_session_end_cannot_precede_start() -> None:
    from src.models.organization import LegislativeSession

    with pytest.raises(ValidationError, match="end_date"):
        LegislativeSession(
            identifier="2025-2026",
            start_date="2026-01-01T00:00:00Z",
            end_date="2025-01-01T00:00:00Z",
        )


def test_legislative_session_from_another_organization_is_rejected() -> None:
    other = organization_id(SAUSALITO, "Planning Commission")
    with pytest.raises(ValidationError, match="belongs to"):
        Organization(
            created_at=CREATED_AT,
            name="Sausalito City Council",
            jurisdiction_id=SAUSALITO,
            legislative_sessions=[{**SESSION, "organization_id": str(other)}],
        )


def test_organization_sourcing_cites_its_sessions() -> None:
    from src.models.organization import legislative_session_id

    council = organization_id(SAUSALITO, "Sausalito City Council")
    session = legislative_session_id(council, "2025-2026")
    sourcing = {
        "sources": {"city_of_sausalito": CITY_SITE},
        "fields": {f"legislative_sessions.{session}": ["city_of_sausalito"]},
    }
    _jurisdiction(
        {
            "created_at": CREATED_AT,
            "name": "Sausalito City Council",
            "legislative_sessions": [SESSION],
            "sourcing": sourcing,
        }
    )
    with pytest.raises(ValidationError, match="legislative_sessions"):
        _jurisdiction(
            {
                "created_at": CREATED_AT,
                "name": "Sausalito City Council",
                "sourcing": sourcing,
            }
        )


DC_GOV = "ocd-jurisdiction/country:us/district:dc/government"
DC_LAW = {
    "source_name": "Council of the District of Columbia",
    "source_type": "human_researched",
    "source_url": "https://code.dccouncil.gov/us/dc/council/code/sections/1-309.01",
}


def _dc(*organizations: dict) -> Jurisdiction:
    return Jurisdiction.model_validate(
        {
            "ocdid": DC_GOV,
            "name": "District of Columbia",
            "classification": "government",
            "accurate_asof": ACCURATE_ASOF,
            "created_at": ACCURATE_ASOF,
            "organizations": list(organizations),
        }
    )


def test_organization_relationships_point_at_a_peer() -> None:
    from src.models.shared.relationship import relationship_id

    council = organization_id(DC_GOV, "Council of the District of Columbia")
    anc = organization_id(DC_GOV, "Advisory Neighborhood Commission 1A")
    link = relationship_id(anc, "legislative_authority", str(council))
    jurisdiction = _dc(
        {"created_at": CREATED_AT, "name": "Council of the District of Columbia"},
        {
            "created_at": CREATED_AT,
            "name": "Advisory Neighborhood Commission 1A",
            "relationships": [
                {
                    "relationship_type": "legislative_authority",
                    "target_organization_id": str(council),
                }
            ],
            "sourcing": {
                "sources": {"dc_law": DC_LAW},
                "fields": {f"relationships.{link}": ["dc_law"]},
            },
        },
    )
    [relationship] = jurisdiction.organizations[1].relationships
    assert relationship.id == link
    restored = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))
    assert restored == jurisdiction


def test_organization_sourcing_rejects_a_missing_relationship() -> None:
    with pytest.raises(ValidationError, match="relationships.not-a-link"):
        _dc(
            {
                "created_at": CREATED_AT,
                "name": "Advisory Neighborhood Commission 1A",
                "sourcing": {
                    "sources": {"dc_law": DC_LAW},
                    "fields": {"relationships.not-a-link": ["dc_law"]},
                },
            }
        )


def test_organization_cannot_relate_to_itself() -> None:
    anc = organization_id(DC_GOV, "Advisory Neighborhood Commission 1A")
    with pytest.raises(ValidationError, match="itself"):
        _dc(
            {
                "created_at": CREATED_AT,
                "name": "Advisory Neighborhood Commission 1A",
                "relationships": [
                    {"relationship_type": "funder", "target_organization_id": str(anc)}
                ],
            }
        )


def test_standalone_organization_derives_relationship_ids() -> None:
    council = Organization(
        created_at=CREATED_AT,
        name="Example Party",
        jurisdiction_id=DC_GOV,
        relationships=[
            {"relationship_type": "funder", "target_jurisdiction_id": DC_GOV}
        ],
    )
    assert council.relationships[0].id is not None


def test_jurisdiction_has_no_legislative_sessions() -> None:
    with pytest.raises(ValidationError, match="legislative_sessions"):
        Jurisdiction(
            ocdid=SAUSALITO,
            name="City of Sausalito",
            classification="government",
            accurate_asof=ACCURATE_ASOF,
            created_at=ACCURATE_ASOF,
            legislative_sessions=[],
        )
