from pathlib import Path

import pytest
from pydantic import ValidationError

from src.sources.jurisdiction_websites import (
    JurisdictionWebsites,
    ListedWebsite,
    load_jurisdiction_websites,
)

SAUSALITO_GOV = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
AUSTIN_GOV = "ocd-jurisdiction/country:us/state:tx/place:austin/government"
SEATTLE_GOV = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
TACOMA_GOV = "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"


def _source(**overrides) -> dict:
    return {
        "slug": "sausalito_official_site",
        "source_name": "City of Sausalito",
        "source_type": "human_researched",
        "license": "unknown",
        "source_url": "https://www.sausalito.gov/",
        "retrieval_date": "2026-12-27",
        **overrides,
    }


def _entry(**overrides) -> dict:
    return {
        "jurisdiction": SAUSALITO_GOV,
        "url": "https://www.sausalito.gov/",
        "source": _source(),
        **overrides,
    }


def test_an_entry_validates() -> None:
    entry = ListedWebsite.model_validate(_entry())

    assert entry.jurisdiction == SAUSALITO_GOV
    assert str(entry.url) == "https://www.sausalito.gov/"
    assert entry.source.source_name == "City of Sausalito"


def test_the_source_requires_a_retrieval_date() -> None:
    with pytest.raises(ValidationError, match="retrieval_date"):
        ListedWebsite.model_validate(_entry(source=_source(retrieval_date=None)))


def test_the_source_is_human_researched() -> None:
    with pytest.raises(ValidationError, match="human_researched"):
        ListedWebsite.model_validate(
            _entry(source=_source(source_type="programmatically_generated"))
        )


def test_the_jurisdiction_must_be_a_jurisdiction_ocdid() -> None:
    with pytest.raises(ValidationError, match="jurisdiction"):
        ListedWebsite.model_validate(
            _entry(jurisdiction="ocd-division/country:us/state:ca/place:sausalito")
        )


def test_the_url_must_be_a_web_url() -> None:
    with pytest.raises(ValidationError, match="url"):
        ListedWebsite.model_validate(_entry(url="not a url"))


def test_unknown_keys_are_rejected() -> None:
    with pytest.raises(ValidationError, match="note"):
        ListedWebsite.model_validate(_entry(note="x"))


def test_a_jurisdiction_appears_once() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        JurisdictionWebsites.model_validate({"jurisdiction_websites": [_entry(), _entry()]})


def test_websites_are_listed_by_jurisdiction() -> None:
    listing = JurisdictionWebsites.model_validate({"jurisdiction_websites": [_entry()]})

    assert listing.for_jurisdiction(SAUSALITO_GOV) is not None
    assert listing.for_jurisdiction(TACOMA_GOV) is None


def test_load_reads_a_file(tmp_path: Path) -> None:
    path = tmp_path / "jurisdiction_websites.yaml"
    path.write_text(
        "jurisdiction_websites:\n"
        f"  - jurisdiction: {AUSTIN_GOV}\n"
        "    url: https://www.austintexas.gov/\n"
        "    source:\n"
        "      slug: austin_official_site\n"
        "      source_name: City of Austin\n"
        "      source_type: human_researched\n"
        "      license: unknown\n"
        "      source_url: https://www.austintexas.gov/\n"
        "      retrieval_date: 2026-12-27\n"
    )

    [entry] = load_jurisdiction_websites(path).jurisdiction_websites

    assert entry.jurisdiction == AUSTIN_GOV


def test_an_empty_file_lists_nothing(tmp_path: Path) -> None:
    path = tmp_path / "jurisdiction_websites.yaml"
    path.write_text("")

    assert load_jurisdiction_websites(path).jurisdiction_websites == []


@pytest.mark.parametrize(
    ("ocdid", "url"),
    [
        (SAUSALITO_GOV, "https://www.sausalito.gov/"),
        (AUSTIN_GOV, "https://www.austintexas.gov/"),
        (SEATTLE_GOV, "https://www.seattle.gov/"),
    ],
)
def test_the_repository_file_lists_each_researched_website(ocdid: str, url: str) -> None:
    entry = load_jurisdiction_websites().for_jurisdiction(ocdid)

    assert entry is not None
    assert str(entry.url) == url
    assert str(entry.source.source_url) == url
    assert entry.source.retrieval_date is not None
    assert entry.source.retrieval_date.date().isoformat() == "2026-12-27"
