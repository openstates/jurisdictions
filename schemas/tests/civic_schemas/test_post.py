from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.organization import organization_id
from civic_schemas.post import Post, PostClassificationEnum, Term, post_id

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
DISTRICT_1 = "ocd-division/country:us/state:wa/place:seattle/council_district:1"


def _jurisdiction(posts: list[dict]) -> Jurisdiction:
    return Jurisdiction.model_validate(
        {
            "ocdid": SEATTLE,
            "name": "Seattle City Government",
            "classification": "government",
            "accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF,
            "organizations": [
                {
                    "created_at": CREATED_AT, "name": "Seattle City Council",
                    "classification": "legislature",
                    "posts": posts,
                }
            ],
        }
    )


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
    plain = _jurisdiction([_district()]).organizations[0].posts[0]
    labelled = (
        _jurisdiction([_district(other_labels=["Ward 1"])]).organizations[0].posts[0]
    )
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


def test_posts_get_ids_and_their_organization() -> None:
    jurisdiction = _jurisdiction([_district(role="Councilmember")])
    council = jurisdiction.organizations[0]
    [post] = council.posts
    assert council.id == organization_id(SEATTLE, "Seattle City Council")
    assert post.organization_id == council.id
    assert post.id == post_id(council.id, "District 1")
    assert post.division_id == DISTRICT_1


def test_post_round_trips_through_the_jurisdiction() -> None:
    jurisdiction = _jurisdiction(
        [
            _district(),
            {"label": "Position 8 (At-Large)", "classification": "at_large"},
        ]
    )
    restored = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))
    assert restored == jurisdiction


def test_post_labels_are_unique_within_an_organization() -> None:
    with pytest.raises(ValidationError, match="District 1"):
        _jurisdiction([_district(), _district()])


def test_post_division_must_be_a_division_ocdid() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Post(label="District 1", classification="district", division_id=SEATTLE)


def test_post_from_another_organization_is_rejected() -> None:
    with pytest.raises(ValidationError, match="belongs to"):
        _jurisdiction(
            [
                _district(
                    organization_id=str(organization_id(SEATTLE, "Other Board"))
                )
            ]
        )


def test_post_keeps_unknown_fields() -> None:
    assert "sourcing" not in Post.model_fields
    post = Post(label="At-Large", classification="at_large", sourcing=[])
    assert post.model_extra == {"sourcing": []}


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
