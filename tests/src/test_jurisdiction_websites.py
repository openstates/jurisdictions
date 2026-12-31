from datetime import UTC, datetime

import pytest

from civic_schemas.shared.source import SourceType
from src.jurisdiction_websites import jurisdiction_website, survey_website_failure
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.resolve_government import CensusDivisionRecord
from src.sources.jurisdiction_websites import JurisdictionWebsites, ListedWebsite
from src.sources.nces_lea_directory import LeaDirectory, LeaDirectoryEntry
from src.sources.snapshot import SnapshotMetadata, source_from_snapshot
from src.sources.usagov_state_governments import StateWebsite, StateWebsites
from src.sources.website_checks import WebsiteCheck, WebsiteChecks, website_source

CHECKED_AT = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)


def _source(name: str, slug: str) -> Source:
    return Source(
        slug=slug,
        source_name=name,
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://example.gov/",
        retrieval_date=datetime(2026, 9, 23, tzinfo=UTC),
    )


SURVEY = _source("Government Units Survey", "census_gus_2026")
TIGER = _source("TIGER/Line", "census_tiger_2025")
NCES = _source("NCES Common Core of Data", "nces_ccd_lea_2024_2025")


def _government(
    government_type: GovernmentType,
    website: str | None,
    *,
    state: str = "TX",
    state_fips: str = "48",
) -> GovernmentRecord:
    return GovernmentRecord(
        census_government_id="191593",
        name="COUNTY OF TRAVIS",
        normalized_name="county of travis",
        government_type=government_type,
        state_fips=state_fips,
        state=state,
        website=website,
        is_active=True,
        source=SURVEY,
    )


def _record(geoid: str = "48453") -> CensusDivisionRecord:
    return CensusDivisionRecord(
        layer="county",
        geography_type="county",
        geoid=geoid,
        name="Travis",
        state_fips="48",
        geometry_source=TIGER,
        geometry_url="https://tigerweb.geo.census.gov/example",
    )


def _loaded(requested: str, final: str) -> WebsiteCheck:
    return WebsiteCheck(
        requested_url=requested, final_url=final, status_code=200, checked_at=CHECKED_AT
    )


def _failed(requested: str) -> WebsiteCheck:
    return WebsiteCheck(requested_url=requested, checked_at=CHECKED_AT, error="ConnectError")


DIRECTORY = LeaDirectory(
    entries={
        "4808940": LeaDirectoryEntry(
            leaid="4808940", name="AUSTIN ISD", website="http://www.austinisd.org"
        )
    },
    source=NCES,
)


def test_a_survey_website_that_loads_is_written_at_its_final_address() -> None:
    check = _loaded("http://www.co.travis.tx.us/", "https://www.traviscountytx.gov/")

    website = jurisdiction_website(
        _government(GovernmentType.COUNTY, "http://www.co.travis.tx.us/"),
        _record(),
        website_checks=WebsiteChecks.from_checks([check]),
    )

    assert website.url == "https://www.traviscountytx.gov/"
    assert website.sources == [SURVEY, website_source(check)]


def test_a_survey_website_that_does_not_load_is_not_written() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.MUNICIPAL, "http://www.w.austintexas.gov"),
        _record(),
        website_checks=WebsiteChecks.from_checks([_failed("http://www.w.austintexas.gov")]),
    )

    assert website.url is None
    assert website.sources == []


def test_a_survey_website_that_was_not_checked_is_not_written() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.COUNTY, "http://www.co.travis.tx.us/"),
        _record(),
        website_checks=WebsiteChecks(),
    )

    assert website.url is None


def test_no_listed_website_writes_none() -> None:
    website = jurisdiction_website(_government(GovernmentType.STATE, None), _record())

    assert website.url is None
    assert website.sources == []


def test_a_school_district_takes_the_nces_website_linked_by_its_geoid() -> None:
    check = _loaded("http://www.austinisd.org", "https://www.austinisd.org/")

    website = jurisdiction_website(
        _government(GovernmentType.SCHOOL_DISTRICT, "http://www.austin.isd.tenet.edu"),
        _record("4808940"),
        website_checks=WebsiteChecks.from_checks(
            [check, _failed("http://www.austin.isd.tenet.edu")]
        ),
        lea_directory=DIRECTORY,
    )

    assert website.url == "https://www.austinisd.org/"
    assert website.sources == [NCES, website_source(check)]


def test_a_school_district_falls_back_to_the_survey_when_the_nces_website_fails() -> None:
    check = _loaded("http://www.austin.isd.tenet.edu", "https://www.austinisd.org/")

    website = jurisdiction_website(
        _government(GovernmentType.SCHOOL_DISTRICT, "http://www.austin.isd.tenet.edu"),
        _record("4808940"),
        website_checks=WebsiteChecks.from_checks([_failed("http://www.austinisd.org"), check]),
        lea_directory=DIRECTORY,
    )

    assert website.sources == [SURVEY, website_source(check)]


SAUSALITO_GOV = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
TEXAS_GOV = "ocd-jurisdiction/country:us/state:tx/government"
DC_GOV = "ocd-jurisdiction/country:us/district:dc/government"
TRAVIS_GOV = "ocd-jurisdiction/country:us/state:tx/county:travis/government"
RESEARCHED = Source(
    slug="sausalito_official_site",
    source_name="City of Sausalito",
    source_type=SourceType.HUMAN,
    license="unknown",
    source_url="https://www.sausalito.gov/",
    retrieval_date=datetime(2026, 12, 27, tzinfo=UTC),
)
LISTED = JurisdictionWebsites(
    jurisdiction_websites=[
        ListedWebsite(
            jurisdiction=SAUSALITO_GOV, url="https://www.sausalito.gov/", source=RESEARCHED
        )
    ]
)
USAGOV_METADATA = SnapshotMetadata(
    source="usagov",
    source_name="USA.gov",
    dataset="State government websites",
    release="current",
    filename="state_government_websites.csv",
    url="https://www.usa.gov/state-governments",
    sha256="0" * 64,
    size_bytes=1,
    retrieved_at=datetime(2026, 12, 27, 7, 0, tzinfo=UTC),
)
STATE_WEBSITES = StateWebsites(
    entries={
        "TX": StateWebsite(
            usps="TX",
            name="Texas",
            page_url="https://www.usa.gov/states/texas",
            website="https://www.texas.gov/",
        ),
        "DC": StateWebsite(
            usps="DC",
            name="District of Columbia",
            page_url="https://www.usa.gov/states/district-of-columbia",
            website="https://dc.gov/",
        ),
    },
    source=source_from_snapshot(USAGOV_METADATA, slug="usagov_state_directory"),
)


def test_a_researched_website_takes_precedence_and_is_cited_only_to_its_source() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.MUNICIPAL, "http://www.ci.sausalito.ca.us"),
        _record(),
        jurisdiction_ocdid=SAUSALITO_GOV,
        website_checks=WebsiteChecks.from_checks(
            [_loaded("http://www.ci.sausalito.ca.us", "http://www.ci.sausalito.ca.us/")]
        ),
        listed_websites=LISTED,
    )

    assert website.url == "https://www.sausalito.gov/"
    assert website.sources == [RESEARCHED]


@pytest.mark.parametrize(
    "survey_website",
    [
        "https://www.sausalito.gov/",
        "http://www.sausalito.gov",
        "HTTPS://WWW.SAUSALITO.GOV",
    ],
)
def test_a_researched_website_the_survey_already_lists_is_skipped_and_logged(
    survey_website, caplog
) -> None:
    check = _loaded(survey_website, "https://www.sausalito.gov/")

    with caplog.at_level("WARNING", logger="src.jurisdiction_websites"):
        website = jurisdiction_website(
            _government(GovernmentType.MUNICIPAL, survey_website),
            _record(),
            jurisdiction_ocdid=SAUSALITO_GOV,
            website_checks=WebsiteChecks.from_checks([check]),
            listed_websites=LISTED,
        )

    assert website.url == "https://www.sausalito.gov/"
    assert website.sources == [SURVEY, website_source(check)]
    record = next(r for r in caplog.records if r.msg == "jurisdiction website redundant")
    assert record.jurisdiction == SAUSALITO_GOV
    assert record.survey_website == survey_website


def test_a_researched_website_on_another_path_of_the_survey_host_is_kept() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.MUNICIPAL, "https://www.sausalito.gov/old"),
        _record(),
        jurisdiction_ocdid=SAUSALITO_GOV,
        listed_websites=LISTED,
    )

    assert website.sources == [RESEARCHED]


def test_a_researched_website_applies_only_to_its_jurisdiction() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.COUNTY, None),
        _record(),
        jurisdiction_ocdid=TRAVIS_GOV,
        listed_websites=LISTED,
    )

    assert website.url is None


def test_a_state_government_takes_the_usagov_website_cited_to_its_page() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.STATE, None),
        _record("48"),
        jurisdiction_ocdid=TEXAS_GOV,
        state_websites=STATE_WEBSITES,
    )

    assert website.url == "https://www.texas.gov/"
    [source] = website.sources
    assert str(source.source_url) == "https://www.usa.gov/states/texas"


def test_a_checked_usagov_website_is_written_at_its_final_address_and_cites_the_check() -> None:
    check = _loaded("https://www.texas.gov/", "https://www.texas.gov/")

    website = jurisdiction_website(
        _government(GovernmentType.STATE, None),
        _record("48"),
        jurisdiction_ocdid=TEXAS_GOV,
        website_checks=WebsiteChecks.from_checks([check]),
        state_websites=STATE_WEBSITES,
    )

    assert website.url == "https://www.texas.gov/"
    assert website.sources == [
        STATE_WEBSITES.source_for(STATE_WEBSITES.for_state("TX")),
        website_source(check),
    ]


def test_a_usagov_website_whose_check_fails_is_not_written() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.STATE, None),
        _record("48"),
        jurisdiction_ocdid=TEXAS_GOV,
        website_checks=WebsiteChecks.from_checks([_failed("https://www.texas.gov/")]),
        state_websites=STATE_WEBSITES,
    )

    assert website.url is None
    assert website.sources == []


def test_the_district_government_takes_the_usagov_website_before_the_survey() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.MUNICIPAL, "http://www.dc.gov", state="DC", state_fips="11"),
        _record("11001"),
        jurisdiction_ocdid=DC_GOV,
        website_checks=WebsiteChecks.from_checks(
            [_loaded("http://www.dc.gov", "https://dc.gov/")]
        ),
        state_websites=STATE_WEBSITES,
    )

    assert website.url == "https://dc.gov/"
    [source] = website.sources
    assert str(source.source_url) == "https://www.usa.gov/states/district-of-columbia"


def test_a_local_government_does_not_read_the_usagov_directory() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.COUNTY, None),
        _record(),
        jurisdiction_ocdid=TRAVIS_GOV,
        state_websites=STATE_WEBSITES,
    )

    assert website.url is None


def test_a_placeholder_page_is_not_written() -> None:
    check = WebsiteCheck(
        requested_url="http://www.ci.sausalito.ca.us",
        final_url="http://www.ci.sausalito.ca.us/",
        status_code=200,
        checked_at=CHECKED_AT,
        title="IIS Windows Server",
        rejected="IIS default page",
    )

    website = jurisdiction_website(
        _government(GovernmentType.MUNICIPAL, "http://www.ci.sausalito.ca.us"),
        _record(),
        website_checks=WebsiteChecks.from_checks([check]),
    )

    assert website.url is None


@pytest.mark.parametrize(
    ("website", "checks", "expected"),
    [
        (None, [], "no website listed"),
        ("http://www.co.travis.tx.us/", [], "not checked"),
        (
            "http://www.w.austintexas.gov",
            [_failed("http://www.w.austintexas.gov")],
            "ConnectError",
        ),
        (
            "http://www.ci.sausalito.ca.us",
            [
                WebsiteCheck(
                    requested_url="http://www.ci.sausalito.ca.us",
                    final_url="http://www.ci.sausalito.ca.us/",
                    status_code=200,
                    checked_at=CHECKED_AT,
                    rejected="IIS default page",
                )
            ],
            "IIS default page",
        ),
        (
            "http://www.co.travis.tx.us/",
            [_loaded("http://www.co.travis.tx.us/", "https://www.traviscountytx.gov/")],
            "loads",
        ),
    ],
)
def test_survey_website_failure_says_why_the_listed_address_was_not_written(
    website, checks, expected
) -> None:
    assert (
        survey_website_failure(
            _government(GovernmentType.COUNTY, website), WebsiteChecks.from_checks(checks)
        )
        == expected
    )


def test_only_a_school_district_reads_the_nces_directory() -> None:
    website = jurisdiction_website(
        _government(GovernmentType.COUNTY, None),
        _record("4808940"),
        website_checks=WebsiteChecks.from_checks(
            [_loaded("http://www.austinisd.org", "https://www.austinisd.org/")]
        ),
        lea_directory=DIRECTORY,
    )

    assert website.url is None
