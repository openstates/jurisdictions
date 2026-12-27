from datetime import UTC, datetime

from civic_schemas.shared.source import SourceType
from src.jurisdiction_websites import jurisdiction_website
from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord, GovernmentType
from src.resolve_government import CensusDivisionRecord
from src.sources.nces_lea_directory import LeaDirectory, LeaDirectoryEntry
from src.sources.website_checks import WebsiteCheck, WebsiteChecks, website_source

CHECKED_AT = datetime(2026, 12, 27, 6, 0, tzinfo=UTC)


def _source(name: str) -> Source:
    return Source(
        source_name=name,
        source_type=SourceType.SCRAPED,
        license="public-domain",
        source_url="https://example.gov/",
        retrieval_date=datetime(2026, 9, 23, tzinfo=UTC),
    )


SURVEY = _source("Government Units Survey")
TIGER = _source("TIGER/Line")
NCES = _source("NCES Common Core of Data")


def _government(government_type: GovernmentType, website: str | None) -> GovernmentRecord:
    return GovernmentRecord(
        census_government_id="191593",
        name="COUNTY OF TRAVIS",
        normalized_name="county of travis",
        government_type=government_type,
        state_fips="48",
        state="TX",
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
