from datetime import UTC, datetime

from civic_schemas.organization import organization_id
from civic_schemas.post import post_id
from src.organizations import resolve_organizations, resolve_posts
from src.sources.governing_bodies import GoverningBodies

SEATTLE_GOV = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
TACOMA_GOV = "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"

CHARTER = {
    "slug": "tacoma_city_charter",
    "source_name": "Tacoma City Charter",
    "source_type": "human_researched",
    "license": "public-domain",
    "source_url": "https://cms.tacoma.gov/cityclerk/Files/Documents/CityCharter.pdf",
    "retrieval_date": "2026-12-26",
}
COUNCIL_PAGE = {
    "slug": "tacoma_city_council",
    "source_name": "Tacoma Council",
    "source_type": "human_researched",
    "license": "unknown",
    "source_url": "https://tacoma.gov/government/departments/city-council/",
    "retrieval_date": "2026-12-27",
}


def _bodies(*entries: dict) -> GoverningBodies:
    return GoverningBodies.model_validate({"governing_bodies": list(entries)})


def _tacoma(**overrides) -> dict:
    return {
        "jurisdiction": TACOMA_GOV,
        "name": "Tacoma City Council",
        "classification": "legislature",
        "total_seats": 9,
        "term_rules": "The Mayor and eight Council Members.",
        "sources": [CHARTER, COUNCIL_PAGE],
        **overrides,
    }


def test_a_jurisdiction_with_no_listed_body_has_no_organizations() -> None:
    assert resolve_organizations(SEATTLE_GOV, governing_bodies=_bodies(_tacoma())) == []


def test_a_listed_body_becomes_an_organization() -> None:
    [council] = resolve_organizations(TACOMA_GOV, governing_bodies=_bodies(_tacoma()))

    assert council.id == organization_id(TACOMA_GOV, "Tacoma City Council", None)
    assert council.jurisdiction_id == TACOMA_GOV
    assert council.parent_id is None
    assert council.name == "Tacoma City Council"
    assert council.classification == "legislature"
    assert council.total_seats == 9
    assert council.term_rules == "The Mayor and eight Council Members."
    assert council.ocdid == f"ocd-organization/{council.id}"
    assert council.metadata is None


PEOPLE_PAGE = {
    "url_type": "people",
    "url": "https://tacoma.gov/government/departments/city-council/council-members/",
    "source": {**COUNCIL_PAGE, "slug": "tacoma_council_members", "retrieval_date": "2026-12-28"},
}


def test_a_listed_page_is_kept_in_the_bodys_metadata_urls() -> None:
    [council] = resolve_organizations(
        TACOMA_GOV, governing_bodies=_bodies(_tacoma(urls=[PEOPLE_PAGE]))
    )

    assert council.metadata.model_extra["urls"] == [
        {"url_type": "people", "description": None, "url": PEOPLE_PAGE["url"]}
    ]
    assert council.sourcing.fields["metadata.urls"] == ["tacoma_council_members"]
    assert council.sourcing.uncited_sources() == []


def test_a_listed_pages_retrieval_dates_the_organization() -> None:
    [council] = resolve_organizations(
        TACOMA_GOV, governing_bodies=_bodies(_tacoma(urls=[PEOPLE_PAGE]))
    )

    assert council.accurate_asof == datetime(2026, 12, 28, tzinfo=UTC)


def test_every_field_is_cited_to_every_source_of_the_entry() -> None:
    [council] = resolve_organizations(TACOMA_GOV, governing_bodies=_bodies(_tacoma()))

    assert sorted(council.sourcing.sources) == ["tacoma_city_charter", "tacoma_city_council"]
    assert council.sourcing.fields == {
        path: ["tacoma_city_charter", "tacoma_city_council"]
        for path in ("name", "classification", "jurisdiction_id", "total_seats", "term_rules")
    }


def test_an_omitted_field_is_not_cited() -> None:
    [council] = resolve_organizations(
        TACOMA_GOV, governing_bodies=_bodies(_tacoma(total_seats=None, term_rules=None))
    )

    assert council.total_seats is None
    assert "total_seats" not in council.sourcing.fields
    assert "term_rules" not in council.sourcing.fields


def test_the_organization_is_dated_by_its_latest_source() -> None:
    [council] = resolve_organizations(TACOMA_GOV, governing_bodies=_bodies(_tacoma()))

    expected = datetime(2026, 12, 27, tzinfo=UTC)
    assert council.accurate_asof == expected
    assert council.created_at == expected
    assert council.updated_at == expected


def test_organizations_are_in_display_order() -> None:
    mayor = _tacoma(name="Office of the Mayor", classification="executive", total_seats=1)

    resolved = resolve_organizations(TACOMA_GOV, governing_bodies=_bodies(_tacoma(), mayor))

    assert [o.name for o in resolved] == ["Office of the Mayor", "Tacoma City Council"]


def test_the_repository_file_is_the_default() -> None:
    [council] = resolve_organizations(TACOMA_GOV)

    assert council.name == "Tacoma City Council"


SITE = {**COUNCIL_PAGE, "slug": "tacoma_council_site", "retrieval_date": "2026-12-29"}


def test_a_cited_website_and_contact_are_written_and_cited_to_their_own_source() -> None:
    entry = _tacoma(
        url={"url": "https://tacoma.gov/council/", "source": SITE},
        contact_details=[
            {"type": "address", "value": "747 Market St", "source": SITE},
            {"type": "voice", "value": "(253) 591-5100", "source": SITE},
        ],
    )

    [council] = resolve_organizations(TACOMA_GOV, governing_bodies=_bodies(entry))

    assert str(council.url) == "https://tacoma.gov/council/"
    assert [(c.type, c.value) for c in council.contact_details] == [
        ("address", "747 Market St"),
        ("voice", "(253) 591-5100"),
    ]
    assert council.sourcing.fields["url"] == ["tacoma_council_site"]
    assert council.sourcing.fields["contact_details"] == ["tacoma_council_site"]
    assert council.accurate_asof == datetime(2026, 12, 29, tzinfo=UTC)


TACOMA_DISTRICT_1 ="ocd-division/country:us/state:wa/place:tacoma/council_district:1"
SEATS = [
    {"label": "Mayor", "role": "Mayor", "classification": "at_large", "selection": "elected"},
    {
        "label": "Position 1",
        "other_labels": ["District 1"],
        "role": "Council Member",
        "classification": "district",
        "division_id": TACOMA_DISTRICT_1,
    },
    {
        "label": "Position 6",
        "role": "Council Member",
        "classification": "at_large",
        "maximum_memberships": 7,
    },
]


def _tacoma_with_seats() -> tuple[list, GoverningBodies]:
    bodies = _bodies(_tacoma(posts=SEATS))
    return resolve_organizations(TACOMA_GOV, governing_bodies=bodies), bodies


def test_a_body_without_listed_seats_has_no_posts() -> None:
    bodies = _bodies(_tacoma())
    organizations = resolve_organizations(TACOMA_GOV, governing_bodies=bodies)

    assert resolve_posts(organizations, governing_bodies=bodies) == []


def test_a_listed_seat_becomes_a_post_naming_its_organization_by_ocdid() -> None:
    [council], bodies = _tacoma_with_seats()

    posts = resolve_posts([council], governing_bodies=bodies)

    district = next(post for post in posts if post.label == "Position 1")
    assert district.organization_id == council.ocdid
    assert district.id == post_id(council.ocdid, "Position 1")
    assert district.ocdid == f"ocd-post/{district.id}"
    assert district.other_labels == ["District 1"]
    assert district.role == "Council Member"
    assert district.classification == "district"
    assert district.division_id == TACOMA_DISTRICT_1
    assert district.maximum_memberships == 1
    assert district.concurrent is False


def test_seats_are_in_display_order() -> None:
    [council], bodies = _tacoma_with_seats()

    posts = resolve_posts([council], governing_bodies=bodies)

    assert [post.label for post in posts] == ["Mayor", "Position 6", "Position 1"]


def test_every_set_seat_field_is_cited_to_every_source_of_the_entry() -> None:
    [council], bodies = _tacoma_with_seats()

    posts = {post.label: post for post in resolve_posts([council], governing_bodies=bodies)}

    sources = ["tacoma_city_charter", "tacoma_city_council"]
    assert posts["Mayor"].sourcing.fields == {
        path: sources
        for path in (
            "organization_id",
            "label",
            "role",
            "classification",
            "maximum_memberships",
            "selection",
        )
    }
    assert set(posts["Position 1"].sourcing.fields) == {
        "organization_id",
        "label",
        "other_labels",
        "role",
        "classification",
        "division_id",
        "maximum_memberships",
    }
    assert posts["Mayor"].sourcing.uncited_sources() == []


def test_a_post_is_dated_by_the_latest_source_of_its_entry() -> None:
    [council], bodies = _tacoma_with_seats()

    [post, *_] = resolve_posts([council], governing_bodies=bodies)

    expected = datetime(2026, 12, 27, tzinfo=UTC)
    assert (post.accurate_asof, post.created_at, post.updated_at) == (
        expected,
        expected,
        expected,
    )


def test_an_organization_not_in_the_file_has_no_posts() -> None:
    [council], _ = _tacoma_with_seats()

    assert resolve_posts([council], governing_bodies=_bodies()) == []


def test_the_repository_file_lists_the_seats_of_a_body() -> None:
    [council] = resolve_organizations(TACOMA_GOV)

    posts = resolve_posts([council])

    assert sum(post.maximum_memberships for post in posts if not post.concurrent) == 9
