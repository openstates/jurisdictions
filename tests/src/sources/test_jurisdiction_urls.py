from pathlib import Path

import pytest
from pydantic import ValidationError

from src.sources.jurisdiction_urls import (
    JurisdictionUrls,
    ListedUrls,
    load_jurisdiction_urls,
)

SAUSALITO_GOV = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
TACOMA_GOV = "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"
COUNCIL_PAGE = "https://www.sausalito.gov/government/city_council/index.php"


def _source(**overrides) -> dict:
    return {
        "slug": "sausalito_city_council",
        "source_name": "Sausalito City Council",
        "source_type": "human_researched",
        "license": "unknown",
        "source_url": COUNCIL_PAGE,
        "retrieval_date": "2026-12-27",
        **overrides,
    }


def _entry(**overrides) -> dict:
    return {
        "jurisdiction": SAUSALITO_GOV,
        "urls": [{"url_type": "people", "url": COUNCIL_PAGE, "source": _source()}],
        **overrides,
    }


def test_an_entry_validates() -> None:
    listed = ListedUrls.model_validate(_entry())

    [people] = listed.urls
    assert people.url_type == "people"
    assert str(people.url) == COUNCIL_PAGE


def test_an_entry_lists_at_least_one_url() -> None:
    with pytest.raises(ValidationError, match="urls"):
        ListedUrls.model_validate(_entry(urls=[]))


def test_every_source_requires_a_retrieval_date() -> None:
    with pytest.raises(ValidationError, match="retrieval_date"):
        ListedUrls.model_validate(
            _entry(
                urls=[
                    {
                        "url_type": "people",
                        "url": COUNCIL_PAGE,
                        "source": _source(retrieval_date=None),
                    }
                ]
            )
        )


def test_every_source_requires_a_slug() -> None:
    source = {key: value for key, value in _source().items() if key != "slug"}
    with pytest.raises(ValidationError, match="slug"):
        ListedUrls.model_validate(
            _entry(urls=[{"url_type": "people", "url": COUNCIL_PAGE, "source": source}])
        )


def test_the_jurisdiction_must_be_a_jurisdiction_ocdid() -> None:
    with pytest.raises(ValidationError, match="jurisdiction"):
        ListedUrls.model_validate(
            _entry(jurisdiction="ocd-division/country:us/state:ca/place:sausalito")
        )


def test_a_url_must_be_a_web_url() -> None:
    with pytest.raises(ValidationError, match="url"):
        ListedUrls.model_validate(
            _entry(urls=[{"url_type": "people", "url": "not a url", "source": _source()}])
        )


def test_unknown_keys_are_rejected() -> None:
    with pytest.raises(ValidationError, match="note"):
        ListedUrls.model_validate(_entry(note="x"))


def test_a_jurisdiction_appears_once() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        JurisdictionUrls.model_validate({"jurisdiction_urls": [_entry(), _entry()]})


def test_urls_are_listed_by_jurisdiction() -> None:
    listing = JurisdictionUrls.model_validate({"jurisdiction_urls": [_entry()]})

    assert listing.for_jurisdiction(SAUSALITO_GOV) is not None
    assert listing.for_jurisdiction(TACOMA_GOV) is None


def test_load_reads_a_file(tmp_path: Path) -> None:
    path = tmp_path / "jurisdiction_urls.yaml"
    path.write_text(
        "jurisdiction_urls:\n"
        f"  - jurisdiction: {SAUSALITO_GOV}\n"
        "    urls:\n"
        "      - url_type: meetings\n"
        "        url: https://www.sausalito.gov/government/city_council/meetings_and_agendas.php\n"
        "        source:\n"
        "          slug: sausalito_city_council_meetings\n"
        "          source_name: Sausalito City Council Meetings and Agendas\n"
        "          source_type: human_researched\n"
        "          license: unknown\n"
        "          source_url: https://www.sausalito.gov/government/city_council/meetings_and_agendas.php\n"
        "          retrieval_date: 2026-12-27\n"
    )

    [entry] = load_jurisdiction_urls(path).jurisdiction_urls

    assert [u.url_type for u in entry.urls] == ["meetings"]


def test_the_repository_file_lists_sausalito_and_tacoma() -> None:
    listing = load_jurisdiction_urls()

    for ocdid in (SAUSALITO_GOV, TACOMA_GOV):
        listed = listing.for_jurisdiction(ocdid)
        assert listed is not None
        assert [u.url_type for u in listed.urls] == ["people", "meetings"]
