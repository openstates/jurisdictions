from datetime import UTC, datetime

import httpx
import pytest
import respx

from civic_schemas.shared.source import SourceType
from src.sources.website_checks import (
    WebsiteCheck,
    WebsiteChecks,
    check_websites,
    normalize_url,
    parse_website_checks,
    website_source,
)

CHECKED_AT = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.austinisd.org:443/", "https://www.austinisd.org/"),
        ("http://Example.ORG:80/path", "http://example.org/path"),
        ("https://example.org:8443/", "https://example.org:8443/"),
        ("https://example.org", "https://example.org/"),
    ],
)
def test_normalize_url_drops_default_ports_and_lowers_the_host(url, expected) -> None:
    assert normalize_url(url) == expected


@pytest.mark.asyncio
@respx.mock
async def test_a_website_that_redirects_is_recorded_at_its_final_address() -> None:
    respx.get("http://www.co.travis.tx.us/").mock(
        return_value=httpx.Response(301, headers={"Location": "https://www.traviscountytx.gov/"})
    )
    respx.get("https://www.traviscountytx.gov/").mock(return_value=httpx.Response(200))

    checks = await check_websites(["http://www.co.travis.tx.us/"], checked_at=CHECKED_AT)

    check = checks.check_for("http://www.co.travis.tx.us/")
    assert check == WebsiteCheck(
        requested_url="http://www.co.travis.tx.us/",
        final_url="https://www.traviscountytx.gov/",
        status_code=200,
        checked_at=CHECKED_AT,
    )
    assert check.loads


@pytest.mark.asyncio
@respx.mock
async def test_a_website_whose_host_does_not_resolve_does_not_load() -> None:
    respx.get("http://www.w.austintexas.gov/").mock(side_effect=httpx.ConnectError("no host"))

    checks = await check_websites(["http://www.w.austintexas.gov"], checked_at=CHECKED_AT)

    check = checks.check_for("http://www.w.austintexas.gov")
    assert check is not None
    assert check.final_url is None
    assert check.error == "ConnectError"
    assert not check.loads


@pytest.mark.asyncio
@respx.mock
async def test_a_website_that_refuses_the_request_does_not_load() -> None:
    respx.get("http://www.ci.seattle.wa.us/").mock(return_value=httpx.Response(403))

    checks = await check_websites(["http://www.ci.seattle.wa.us/"], checked_at=CHECKED_AT)

    check = checks.check_for("http://www.ci.seattle.wa.us/")
    assert check.status_code == 403
    assert not check.loads


@pytest.mark.asyncio
@respx.mock
async def test_an_address_without_a_scheme_is_requested_over_http() -> None:
    respx.get("http://www.example.gov/").mock(return_value=httpx.Response(200))

    checks = await check_websites(["www.example.gov"], checked_at=CHECKED_AT)

    assert checks.check_for("www.example.gov").final_url == "http://www.example.gov/"


def test_checks_round_trip_through_csv() -> None:
    checks = WebsiteChecks.from_checks(
        [
            WebsiteCheck(
                requested_url="http://www.co.travis.tx.us/",
                final_url="https://www.traviscountytx.gov/",
                status_code=200,
                checked_at=CHECKED_AT,
            ),
            WebsiteCheck(
                requested_url="http://www.w.austintexas.gov",
                checked_at=CHECKED_AT,
                error="ConnectError",
            ),
        ]
    )

    assert parse_website_checks(checks.to_csv()) == checks


def test_a_loaded_website_is_cited_to_its_final_address_at_the_check_time() -> None:
    source = website_source(
        WebsiteCheck(
            requested_url="http://www.co.travis.tx.us/",
            final_url="https://www.traviscountytx.gov/",
            status_code=200,
            checked_at=CHECKED_AT,
        )
    )

    assert source.source_name == "www.traviscountytx.gov"
    assert source.source_type == SourceType.SCRAPED
    assert str(source.source_url) == "https://www.traviscountytx.gov/"
    assert source.retrieval_date == CHECKED_AT
    assert source.license == "unknown"


def test_a_website_that_did_not_load_has_no_source() -> None:
    with pytest.raises(ValueError, match="did not load"):
        website_source(
            WebsiteCheck(
                requested_url="http://www.w.austintexas.gov",
                checked_at=CHECKED_AT,
                error="ConnectError",
            )
        )
