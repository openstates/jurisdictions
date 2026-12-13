"""Date fields accept partial dates and never compare naive with aware datetimes."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from civic_schemas.organization import Organization
from civic_schemas.proceedings import Event
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.dates import CivicDateTime, FuzzyDateTime, PartialDate
from civic_schemas.shared.review import Review


class Dated(CivicModel):
    when: CivicDateTime | None = None


class Fuzzy(CivicModel):
    when: FuzzyDateTime | None = None


class Partial(CivicModel):
    when: PartialDate | None = None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2021", datetime(2021, 1, 1, tzinfo=UTC)),
        ("1850", datetime(1850, 1, 1, tzinfo=UTC)),
        ("2021-05", datetime(2021, 5, 1, tzinfo=UTC)),
        ("2021-05-04", datetime(2021, 5, 4, tzinfo=UTC)),
        ("2021-05-04T10:30:00", datetime(2021, 5, 4, 10, 30, tzinfo=UTC)),
        ("2021-05-04T10:30:00.000Z", datetime(2021, 5, 4, 10, 30, tzinfo=UTC)),
        (date(2021, 5, 4), datetime(2021, 5, 4, tzinfo=UTC)),
        (datetime(2021, 5, 4, 10, 30), datetime(2021, 5, 4, 10, 30, tzinfo=UTC)),
    ],
)
def test_a_datetime_field_accepts_partial_dates_and_treats_naive_as_utc(value, expected):
    assert Dated(when=value).when == expected


def test_an_aware_datetime_keeps_its_offset():
    pacific = timezone(timedelta(hours=-8))
    assert Dated(when="2021-05-04T10:30:00-08:00").when == datetime(
        2021, 5, 4, 10, 30, tzinfo=pacific
    )


@pytest.mark.parametrize("value", [2021, 1620000000, 1.5, "1620000000", "20210504"])
def test_a_number_is_not_a_date(value):
    with pytest.raises(ValidationError, match="not a date"):
        Dated(when=value)


def test_an_impossible_partial_date_is_rejected():
    with pytest.raises(ValidationError):
        Dated(when="2021-13")


def test_an_empty_string_in_an_optional_date_is_none():
    assert Dated(when="").when is None
    assert Dated(when="  ").when is None


def test_a_window_mixing_naive_and_aware_dates_is_compared_safely():
    organization = Organization(
        name="Board",
        valid_from="2020-01-01",
        valid_to="2021-01-01T00:00:00Z",
    )
    assert organization.valid_from < organization.valid_to
    with pytest.raises(ValidationError, match="valid_to cannot be before valid_from"):
        Organization(name="Board", valid_from="2021", valid_to="2020-06-01T00:00:00Z")


def test_a_review_mixing_naive_and_aware_dates_raises_a_validation_error():
    with pytest.raises(ValidationError, match="resolved_at"):
        Review(
            kind="issue",
            code="x",
            reviewer="me",
            reviewer_type="human_researched",
            created_at="2024-01-02T00:00:00",
            resolved_at="2024-01-01T00:00:00Z",
        )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2025", "2025"),
        ("2025-03-04", "2025-03-04"),
        ("2025-03-04T14:00Z", "2025-03-04T14:00:00Z"),
        ("2025-03-04T14:00:00.000Z", "2025-03-04T14:00:00Z"),
        ("2025-03-04T14:00:00+00:00", "2025-03-04T14:00:00Z"),
        ("2025-03-04T14:00:00-0800", "2025-03-04T14:00:00-08:00"),
        ("2025-03-04 14:00:00-08:00", "2025-03-04T14:00:00-08:00"),
        (datetime(2025, 3, 4, 14, tzinfo=UTC), "2025-03-04T14:00:00Z"),
        (date(2025, 3, 4), "2025-03-04"),
    ],
)
def test_a_fuzzy_datetime_is_stored_in_one_canonical_form(value, expected):
    assert Fuzzy(when=value).when == expected


def test_a_fuzzy_datetime_with_a_time_needs_an_offset():
    with pytest.raises(ValidationError, match="UTC offset"):
        Fuzzy(when="2025-03-04T14:00:00")
    with pytest.raises(ValidationError, match="UTC offset"):
        Fuzzy(when=datetime(2025, 3, 4, 14))


def test_an_event_cannot_end_before_it_starts():
    organizer = {"person_id": "6f1c7e7e-0000-4000-8000-000000000001"}
    with pytest.raises(ValidationError, match="end_date cannot be before start_date"):
        Event(
            name="Meeting",
            organizer=organizer,
            start_date="2025-03-04T14:00:00-08:00",
            end_date="2025-03-04T21:00:00Z",
        )
    Event(
        name="Meeting",
        organizer=organizer,
        start_date="2025-03-04T14:00:00-08:00",
        end_date="2025-03-04T23:00:00Z",
    )
    Event(name="Fair", organizer=organizer, start_date="2025-03", end_date="2025-03-04")


@pytest.mark.parametrize("value", ["2021", "2021-05", "2021-05-04"])
def test_a_partial_date_keeps_its_precision(value):
    assert Partial(when=value).when == value


def test_a_partial_date_accepts_date_objects():
    assert Partial(when=date(2021, 5, 4)).when == "2021-05-04"


@pytest.mark.parametrize("value", ["1970-13-45", "2021-02-30", "2021-00"])
def test_an_impossible_partial_date_string_is_rejected(value):
    with pytest.raises(ValidationError):
        Partial(when=value)
