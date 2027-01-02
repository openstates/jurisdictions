from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.organization import Organization, organization_id, organization_ocdid
from civic_schemas.post import Post, PostClassificationEnum, Term, post_id, post_ocdid

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
DISTRICT_1 = "ocd-division/country:us/state:wa/place:seattle/council_district:1"
COUNCIL = organization_id(SEATTLE, "Seattle City Council")
COUNCIL_OCDID = organization_ocdid(COUNCIL)


def _seat(**fields) -> Post:
    """A seat of the Seattle City Council."""
    return Post.model_validate({"organization_id": COUNCIL_OCDID, **fields})


def _district(label: str = "District 1", **kwargs) -> dict:
    return {
        "label": label,
        "classification": "district",
        "division_id": DISTRICT_1,
        **kwargs,
    }


def test_post_requires_a_label() -> None:
    post = Post(label="At-Large", classification="at_large")
    assert post.maximum_memberships == 1
    assert post.division_id is None
    with pytest.raises(ValidationError):
        Post(classification="at_large")
    assert Post(label="At-Large").classification is None


def test_post_other_labels_and_links_default_to_empty() -> None:
    post = Post(label="At-Large", classification="at_large")
    assert post.other_labels == []
    assert post.links == []


def test_post_other_labels_and_links_round_trip() -> None:
    post = Post(
        **_district(
            other_labels=["Ward 1", "D1"],
            links=[
                {
                    "url": "https://www.seattle.gov/council/district-1",
                    "note": "Seat page",
                },
                {
                    "url": "https://library.municode.com/wa/seattle/codes/charter",
                    "note": "Charter section creating the seat",
                },
            ],
        )
    )

    restored = Post.model_validate(post.model_dump(mode="json"))
    assert restored == post
    assert restored.other_labels == ["Ward 1", "D1"]
    assert str(restored.links[0].url) == "https://www.seattle.gov/council/district-1"


def test_post_other_labels_do_not_change_the_post_id() -> None:
    plain = _seat(**_district())
    labelled = _seat(**_district(other_labels=["Ward 1"]))
    assert labelled.id == plain.id


def test_post_classification_values() -> None:
    assert {member.value for member in PostClassificationEnum} == {
        "district",
        "at_large",
    }
    assert Post(label="At-Large", classification="at-large").classification == "at_large"
    with pytest.raises(ValidationError):
        Post(label="At-Large", classification="statewide")


def test_district_post_division_is_optional() -> None:
    post = Post(label="District 1", classification="district")
    assert post.division_id is None


def test_post_division_can_be_the_divisions_id() -> None:
    district = uuid4()
    post = Post(label="District 1", classification="district", division_id=str(district))
    assert post.division_id == district
    assert Post.model_validate(post.model_dump(mode="json")) == post


def test_at_large_post_rejects_a_division_id() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post(label="At-Large", classification="at_large", division_id=uuid4())


def test_at_large_post_rejects_a_division() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post(label="At-Large", classification="at_large", division_id=DISTRICT_1)


def test_post_selection_and_term_round_trip() -> None:
    post = Post(
        label="At-Large",
        classification="at_large",
        selection="elected",
        maximum_memberships=5,
        term={"length_years": 4, "staggered": True},
    )
    restored = Post.model_validate(post.model_dump(mode="json"))
    assert restored == post
    assert restored.term == Term(length_years=4, staggered=True)


def test_term_keeps_unknown_fields() -> None:
    assert "rules" not in Term.model_fields
    term = Term(length_years=4, rules="four-year terms")
    assert term.model_dump()["rules"] == "four-year terms"


def test_post_selection_keeps_other_values() -> None:
    assert Post(label="At-Large", classification="at_large", selection="mixed").selection == "mixed"
    assert Post(label="At-Large", selection="Elected").selection == "elected"


def test_a_post_derives_its_id_from_its_organization_and_label() -> None:
    post = _seat(**_district(role="Councilmember"))
    assert post.organization_id == COUNCIL_OCDID
    assert post.id == post_id(COUNCIL_OCDID, "District 1")
    assert post.division_id == DISTRICT_1


def test_a_post_id_is_the_same_from_the_organizations_id_or_ocdid() -> None:
    assert post_id(COUNCIL_OCDID, "District 1") == post_id(COUNCIL, "District 1")


def test_a_post_derives_its_ocdid_from_its_id() -> None:
    post = _seat(**_district())
    assert post.ocdid == f"ocd-post/{post.id}"
    assert post.ocdid == post_ocdid(post.id)


def test_a_post_ocdid_that_does_not_match_is_rejected() -> None:
    with pytest.raises(ValidationError, match="ocdid"):
        _seat(**_district(), ocdid=f"ocd-post/{uuid4()}")


def test_a_post_ocdid_must_be_an_ocd_post_id() -> None:
    with pytest.raises(ValidationError, match="ocdid"):
        Post(label="District 1", ocdid=COUNCIL_OCDID)


def test_a_post_names_its_organization_by_ocdid_or_by_id() -> None:
    by_id = Post(label="District 1", organization_id=str(COUNCIL))
    assert by_id.organization_id == COUNCIL
    assert by_id.id == _seat(label="District 1").id
    with pytest.raises(ValidationError, match="organization_id"):
        Post(label="District 1", organization_id=DISTRICT_1)
    with pytest.raises(ValidationError, match="organization_id"):
        Post(label="District 1", organization_id=f"ocd-post/{uuid4()}")


def test_a_post_without_an_organization_has_no_id() -> None:
    post = Post(label="District 1")
    assert post.id is None
    assert post.ocdid is None


def test_a_post_id_that_does_not_match_is_rejected() -> None:
    with pytest.raises(ValidationError, match="id does not match"):
        _seat(**_district(), id=str(uuid4()))


def test_a_post_round_trips_as_its_own_record() -> None:
    post = _seat(
        **_district(),
        created_at=CREATED_AT,
        sourcing={
            "sources": {
                "seattle_council": {
                    "source_name": "Seattle City Council",
                    "source_type": "human_researched",
                    "source_url": "https://www.seattle.gov/council",
                    "retrieval_date": "2026-01-01T00:00:00Z",
                }
            },
            "fields": {"label": ["seattle_council"]},
        },
    )
    restored = Post.model_validate(post.model_dump(mode="json"))
    assert restored == post
    assert restored.sourcing.sources_for("label")


def test_a_post_is_a_record() -> None:
    fields = Post.list_fields()
    assert fields[:4] == ["id", "ocdid", "organization_id", "label"]
    assert fields[-4:] == ["identifiers", "sourcing", "reviews", "metadata"]
    assert {"created_at", "updated_at", "accurate_asof", "deleted_at"} <= set(fields)


def test_an_organization_has_no_posts_field() -> None:
    assert "posts" not in Organization.model_fields


def test_post_division_must_be_a_division_ocdid() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post(label="District 1", classification="district", division_id=SEATTLE)


def test_post_keeps_unknown_fields() -> None:
    assert "notes" not in Post.model_fields
    post = Post(label="At-Large", classification="at_large", notes=[])
    assert post.model_extra == {"notes": []}


def test_post_carries_identifiers() -> None:
    post = Post(
        label="District 1",
        classification="district",
        division_id="ocd-division/country:us/state:wa/place:seattle/council_district:1",
        identifiers=[{"authority": "wa_sos", "id_type": "office", "value": "SEA-01"}],
    )
    restored = Post.model_validate(post.model_dump(mode="json"))
    assert restored.identifiers.get("office", authority="wa_sos").value == "SEA-01"


def test_post_concurrent_defaults_to_false() -> None:
    assert Post(label="At-Large", classification="at_large").concurrent is False


def test_post_concurrent_round_trips() -> None:
    mayor = Post(
        label="Mayor",
        role="Mayor",
        classification="at_large",
        selection="appointed",
        concurrent=True,
    )
    assert Post.model_validate(mayor.model_dump(mode="json")).concurrent is True
