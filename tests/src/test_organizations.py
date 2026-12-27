from datetime import UTC, datetime

from civic_schemas.organization import organization_id
from src.organizations import resolve_organizations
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
    assert council.posts is None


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
