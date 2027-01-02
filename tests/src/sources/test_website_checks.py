from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from civic_schemas.shared.source import SourceType
from src.sources.website_checks import (
    PLACEHOLDER_PAGES,
    RETRY_TIMEOUT,
    WebsiteCheck,
    WebsiteChecks,
    check_websites,
    load_website_checks,
    main,
    normalize_url,
    page_title,
    parse_website_checks,
    placeholder_page,
    website_source,
)

CHECKED_AT = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)
IIS_PAGE = (
    '<!DOCTYPE html><html><head><meta http-equiv="Content-Type" content="text/html">'
    "<title>IIS Windows Server</title></head><body><div id=\"container\">"
    '<a href="http://go.microsoft.com/fwlink/?linkid=66138&amp;clcid=0x409">'
    '<img src="iisstart.png" alt="IIS" width="960" height="600" /></a></div></body></html>'
)
CITY_PAGE = (
    "<html><head><title>\n  Sausalito, CA\n</title></head>"
    "<body><h1>Welcome to Sausalito</h1><p>City Council agendas</p></body></html>"
)


def _html(body: str, status: int = 200) -> httpx.Response:
    return httpx.Response(status, html=body)


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        (CITY_PAGE, "Sausalito, CA"),
        ("<html><head><title>A &amp; B</title></head></html>", "A & B"),
        ("<html><body>No title</body></html>", None),
        (
            (
                "<html><head><title>City of Tacoma</title></head><body>"
                "<svg><title>Search</title></svg></body></html>"
            ),
            "City of Tacoma",
        ),
        ("<html><head><title>   </title></head></html>", None),
    ],
)
def test_page_title_is_the_title_element_text_with_whitespace_collapsed(html, expected) -> None:
    assert page_title(html) == expected


@pytest.mark.parametrize(
    ("html", "server"),
    [
        (IIS_PAGE, "IIS"),
        ("<html><head><title>IIS7</title></head><body></body></html>", "IIS"),
        ('<html><body><img src="/iisstart.png"></body></html>', "IIS"),
        ("<html><head><title>Welcome to nginx!</title></head></html>", "nginx"),
        (
            "<html><head><title>Apache2 Ubuntu Default Page: It works</title></head></html>",
            "Apache",
        ),
        (
            "<html><head><title>Apache2 Debian Default Page: It works</title></head></html>",
            "Apache",
        ),
        (
            "<html><head><title>Test Page for the Apache HTTP Server</title></head></html>",
            "Apache",
        ),
        ("<html><body><h1>It works!</h1></body></html>", "Apache"),
        ("<html><body><p>No pagebuilder data.</p></body></html>", "page builder"),
    ],
)
def test_server_default_and_placeholder_pages_are_recognized(html, server) -> None:
    reason = placeholder_page(html)

    assert reason is not None
    assert server in reason


@pytest.mark.parametrize(
    "html",
    [
        CITY_PAGE,
        "<html><body><h1>It works!</h1><p>Our new permit portal is live.</p></body></html>",
        "<html><head><title>Apache County, Arizona</title></head></html>",
        "",
        # An empty page-builder widget inside a page with content.
        (
            "<html><head><title>Sausalito, CA</title></head><body><div class=\"hero\">"
            '<span class="rz-builder-info rz-builder-empty-data">No pagebuilder data.</span>'
            "</div><p>City Council agendas and minutes</p></body></html>"
        ),
    ],
)
def test_a_page_with_real_content_is_not_a_placeholder(html) -> None:
    assert placeholder_page(html) is None


def test_every_placeholder_page_is_named_once() -> None:
    names = [page.name for page in PLACEHOLDER_PAGES]
    assert len(names) == len(set(names))
    assert all(page.patterns for page in PLACEHOLDER_PAGES)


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


@pytest.mark.asyncio
@respx.mock
async def test_a_page_that_loads_records_its_title() -> None:
    respx.get("https://www.sausalito.gov/").mock(return_value=_html(CITY_PAGE))

    checks = await check_websites(["https://www.sausalito.gov/"], checked_at=CHECKED_AT)

    check = checks.check_for("https://www.sausalito.gov/")
    assert check.title == "Sausalito, CA"
    assert check.rejected is None
    assert check.loads
    assert check.failure_reason is None


@pytest.mark.asyncio
@respx.mock
async def test_a_server_default_page_does_not_load() -> None:
    respx.get("http://www.ci.sausalito.ca.us/").mock(return_value=_html(IIS_PAGE))

    checks = await check_websites(["http://www.ci.sausalito.ca.us"], checked_at=CHECKED_AT)

    check = checks.check_for("http://www.ci.sausalito.ca.us")
    assert check.status_code == 200
    assert check.final_url == "http://www.ci.sausalito.ca.us/"
    assert check.title == "IIS Windows Server"
    assert check.rejected is not None and "IIS" in check.rejected
    assert not check.loads
    assert check.failure_reason == check.rejected


@pytest.mark.asyncio
@respx.mock
async def test_a_timed_out_check_is_retried_once_with_a_longer_timeout() -> None:
    timeouts: list[float | None] = []

    def respond(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"]["read"])
        if len(timeouts) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return _html("<html><head><title>City of Tacoma</title></head></html>")

    respx.get("https://tacoma.gov/").mock(side_effect=respond)

    checks = await check_websites(["https://tacoma.gov/"], checked_at=CHECKED_AT)

    check = checks.check_for("https://tacoma.gov/")
    assert check.loads
    assert check.title == "City of Tacoma"
    assert len(timeouts) == 2
    assert timeouts[1] == RETRY_TIMEOUT.read
    assert timeouts[1] > timeouts[0]


@pytest.mark.asyncio
@respx.mock
async def test_a_check_that_times_out_twice_does_not_load() -> None:
    route = respx.get("http://www.cityoftacoma.org/").mock(
        side_effect=httpx.ReadTimeout("slow")
    )

    checks = await check_websites(["http://www.cityoftacoma.org/"], checked_at=CHECKED_AT)

    check = checks.check_for("http://www.cityoftacoma.org/")
    assert route.call_count == 2
    assert check.error == "ReadTimeout"
    assert not check.loads
    assert check.failure_reason == "ReadTimeout"


@pytest.mark.asyncio
@respx.mock
async def test_a_host_that_does_not_resolve_is_not_retried() -> None:
    route = respx.get("http://www.w.austintexas.gov/").mock(
        side_effect=httpx.ConnectError("no host")
    )

    await check_websites(["http://www.w.austintexas.gov"], checked_at=CHECKED_AT)

    assert route.call_count == 1


def test_a_refused_request_fails_with_its_status() -> None:
    check = WebsiteCheck(
        requested_url="http://www.ci.seattle.wa.us/",
        final_url="http://www.ci.seattle.wa.us/",
        status_code=403,
        checked_at=CHECKED_AT,
    )

    assert check.failure_reason == "HTTP 403"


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
            WebsiteCheck(
                requested_url="http://www.ci.sausalito.ca.us",
                final_url="http://www.ci.sausalito.ca.us/",
                status_code=200,
                checked_at=CHECKED_AT,
                title="IIS Windows Server",
                rejected="IIS default page",
            ),
        ]
    )

    text = checks.to_csv()

    assert text.splitlines()[0] == (
        "requested_url,final_url,status_code,checked_at,error,title,rejected"
    )
    assert parse_website_checks(text) == checks


def test_checks_recorded_without_title_columns_still_read() -> None:
    text = (
        "requested_url,final_url,status_code,checked_at,error\n"
        "http://www.dc.gov,https://dc.gov/,200,2026-12-27T06:09:52+00:00,\n"
    )

    check = parse_website_checks(text).check_for("http://www.dc.gov")

    assert check.title is None
    assert check.loads


def test_main_rechecks_the_addresses_of_a_recorded_run(tmp_path: Path, monkeypatch) -> None:
    recorded = tmp_path / "website_checks.csv"
    recorded.write_text(
        WebsiteChecks.from_checks(
            [
                WebsiteCheck(
                    requested_url="http://www.dc.gov",
                    final_url="https://dc.gov/",
                    status_code=200,
                    checked_at=CHECKED_AT,
                )
            ]
        ).to_csv()
    )
    calls = {}

    async def fake_check_websites(urls, *, checked_at, client=None):
        calls["urls"] = sorted(urls)
        calls["checked_at"] = checked_at
        return WebsiteChecks.from_checks(
            [WebsiteCheck(requested_url=url, checked_at=checked_at, error="ConnectError")
             for url in urls]
        )

    monkeypatch.setattr("src.sources.website_checks.check_websites", fake_check_websites)

    status = main(
        ["--recheck", str(recorded), "--out", str(recorded), "http://www.example.gov"]
    )

    assert status == 0
    assert calls["urls"] == ["http://www.dc.gov", "http://www.example.gov"]
    assert calls["checked_at"].tzinfo is not None
    assert calls["checked_at"].microsecond == 0
    rechecked = load_website_checks(recorded)
    assert sorted(rechecked.checks) == ["http://www.dc.gov", "http://www.example.gov"]
    assert rechecked.check_for("http://www.dc.gov").error == "ConnectError"


def test_a_loaded_website_is_cited_to_its_final_address_at_the_check_time() -> None:
    source = website_source(
        WebsiteCheck(
            requested_url="http://www.co.travis.tx.us/",
            final_url="https://www.traviscountytx.gov/",
            status_code=200,
            checked_at=CHECKED_AT,
        )
    )

    assert source.slug == "traviscountytx_gov"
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
