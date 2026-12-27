from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from civic_schemas.shared.source import SourceType
from src.sources.snapshot import SnapshotStore, load_snapshot
from src.sources.usagov_state_governments import (
    INDEX_URL,
    StateWebsite,
    fetch_state_websites,
    parse_index,
    parse_snapshot,
    parse_state_page,
    snapshot_state_websites,
    state_websites_csv,
    state_websites_spec,
)

FIXTURE = (
    Path(__file__).resolve().parents[2] / "fixtures" / "usagov" / "state_government_websites.csv"
)
RETRIEVED_AT = datetime(2026, 12, 27, 7, 0, tzinfo=UTC)

INDEX = """
<form id="stateForm"><ul id="statelist" class="one-column-bullet">
  <li>
        <a class="url" id="DC" href="/states/district-of-columbia">District of Columbia (DC)</a>
  </li>
  <li>
        <a class="url" id="FM" href="/states/federated-states-of-micronesia">Federated States of Micronesia (FM)</a>
  </li>
  <li>
        <a class="url" id="TX" href="/states/texas">Texas (TX)</a>
  </li>
</ul></form>
<a href="/states/texas/agencies">Texas agencies</a>
"""


def _state_page(name: str, website: str) -> str:
    return f"""
<main><h1>{name}</h1>
<div>
  <h2 class="usa-prose line-height-2">Governor</h2>
  <span class="field field--name-field-governor"><a href="https://gov.example/">Governor</a></span>
</div>
<div>
  <h2 class="usa-prose line-height-2">State government website</h2>


      <span class="field field--name-field-website field--type-link field--label-hidden field__item line-height-2"><a href="{website}">{name}</a></span>
</div>
</main>
"""


def test_the_index_lists_each_state_with_its_postal_code_and_page() -> None:
    listed = parse_index(INDEX)

    assert [(entry.usps, entry.name, entry.page_url) for entry in listed] == [
        ("DC", "District of Columbia", "https://www.usa.gov/states/district-of-columbia"),
        (
            "FM",
            "Federated States of Micronesia",
            "https://www.usa.gov/states/federated-states-of-micronesia",
        ),
        ("TX", "Texas", "https://www.usa.gov/states/texas"),
    ]


def test_a_state_page_gives_the_state_government_website() -> None:
    assert parse_state_page(_state_page("Texas", "https://www.texas.gov/")) == (
        "https://www.texas.gov/"
    )


def test_a_state_page_without_a_website_section_gives_none() -> None:
    page = '<main><h2>Governor</h2><span class="field"><a href="https://gov.example/">x</a></span>'
    assert parse_state_page(page) is None


@pytest.mark.asyncio
@respx.mock
async def test_fetch_reads_the_index_and_each_state_page() -> None:
    respx.get(INDEX_URL).mock(return_value=httpx.Response(200, html=INDEX))
    respx.get("https://www.usa.gov/states/district-of-columbia").mock(
        return_value=httpx.Response(200, html=_state_page("District of Columbia", "https://dc.gov/"))
    )
    respx.get("https://www.usa.gov/states/federated-states-of-micronesia").mock(
        return_value=httpx.Response(200, html="<main><h1>FSM</h1></main>")
    )
    respx.get("https://www.usa.gov/states/texas").mock(
        return_value=httpx.Response(200, html=_state_page("Texas", "https://www.texas.gov/"))
    )

    async with httpx.AsyncClient() as client:
        entries = await fetch_state_websites(client)

    assert [(e.usps, e.website) for e in entries] == [
        ("DC", "https://dc.gov/"),
        ("FM", None),
        ("TX", "https://www.texas.gov/"),
    ]


@pytest.mark.asyncio
@respx.mock
async def test_snapshot_stores_the_parsed_listing_with_its_sidecar(tmp_path: Path) -> None:
    respx.get(INDEX_URL).mock(return_value=httpx.Response(200, html=INDEX))
    respx.get("https://www.usa.gov/states/district-of-columbia").mock(
        return_value=httpx.Response(200, html=_state_page("District of Columbia", "https://dc.gov/"))
    )
    respx.get("https://www.usa.gov/states/federated-states-of-micronesia").mock(
        return_value=httpx.Response(200, html="<main></main>")
    )
    respx.get("https://www.usa.gov/states/texas").mock(
        return_value=httpx.Response(200, html=_state_page("Texas", "https://www.texas.gov/"))
    )

    snapshot = await snapshot_state_websites(SnapshotStore(tmp_path), retrieved_at=RETRIEVED_AT)

    spec = state_websites_spec()
    assert snapshot.path == tmp_path / spec.source / spec.release / spec.filename
    assert snapshot.metadata.retrieved_at == RETRIEVED_AT
    websites = parse_snapshot(load_snapshot(snapshot.path))
    assert websites.for_state("TX").website == "https://www.texas.gov/"
    assert websites.for_state("FM").website is None


def test_the_listing_is_written_as_csv() -> None:
    entries = [
        StateWebsite(
            usps="TX",
            name="Texas",
            page_url="https://www.usa.gov/states/texas",
            website="https://www.texas.gov/",
        )
    ]

    text = state_websites_csv(entries)

    assert text.splitlines()[0] == "usps,name,page_url,website"
    assert "TX,Texas,https://www.usa.gov/states/texas,https://www.texas.gov/" in text


def test_the_fixture_lists_texas_and_the_district_each_cited_to_its_page() -> None:
    websites = parse_snapshot(load_snapshot(FIXTURE))

    texas = websites.for_state("TX")
    assert texas.website == "https://www.texas.gov/"
    source = websites.source_for(texas)
    assert str(source.source_url) == "https://www.usa.gov/states/texas"
    assert source.slug == "usagov_state_directory"
    assert source.source_name == "USA.gov"
    assert source.source_type == SourceType.SCRAPED
    assert source.license == "public-domain"
    assert str(source.license_url) == "https://www.copyright.gov/title17/92chap1.html#105"
    assert source.retrieval_date is not None
    assert "https://www.texas.gov/" in source.source_description

    district = websites.for_state("DC")
    assert district.website == "https://dc.gov/"
    assert str(websites.source_for(district).source_url) == (
        "https://www.usa.gov/states/district-of-columbia"
    )
    assert websites.for_state("CA") is None
