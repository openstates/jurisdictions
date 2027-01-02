"""Date and time types.

``CivicDateTime`` is the type of every datetime field. It also accepts a
partial date (``2021``, ``2021-05``) as the first moment of that period, and
treats a time without an offset as UTC, so any two values can be compared.
``PartialDate`` and ``FuzzyDateTime`` keep a date as text, at the precision it
was given.
"""

import re
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator, WithJsonSchema

_NOT_A_NUMBER = (
    "a number is not a date: give an ISO 8601 date or time, e.g. '2021', "
    "'2021-05-04', or '2021-05-04T10:30:00Z'"
)
_PARTIAL = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
_FUZZY = re.compile(
    r"^(?P<date>\d{4}(?:-\d{2}(?:-\d{2})?)?)"
    r"(?:[T ](?P<hour>\d{2}):(?P<minute>\d{2})(?::(?P<second>\d{2})(?:\.\d+)?)?"
    r"\s*(?P<offset>Z|[+-]\d{2}(?::?\d{2})?)?)?$"
)
_PARTIAL_PATTERN = r"^[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?$"
_FUZZY_PATTERN = (
    r"^[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?$"
    r"|^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-][0-9]{2}:[0-9]{2})$"
)


def _check_partial(text: str) -> str:
    match = _PARTIAL.match(text)
    if not match:
        raise ValueError(f"{text!r} is not a date: use YYYY, YYYY-MM, or YYYY-MM-DD")
    year, month, day = match.groups()
    try:
        date(int(year), int(month or 1), int(day or 1))
    except ValueError as error:
        raise ValueError(f"{text!r} is not a valid date") from error
    return text


def _to_datetime(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float | Decimal):
        # pydantic reports a ValueError as a validation error; a TypeError escapes.
        raise ValueError(_NOT_A_NUMBER)  # noqa: TRY004
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit() and len(text) != 4:
            raise ValueError(_NOT_A_NUMBER)
        if _PARTIAL.match(text) and len(text) < 10:
            _check_partial(text)
            year, _, month = text.partition("-")
            return datetime(int(year), int(month or 1), 1)
        return text
    return value


def _assume_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


#: A datetime. A partial date is its first moment (``2021`` → 2021-01-01);
#: a value without an offset is UTC. Numbers are rejected rather than read as
#: Unix timestamps.
CivicDateTime = Annotated[
    datetime, BeforeValidator(_to_datetime), AfterValidator(_assume_utc)
]


def _to_partial(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return _check_partial(value.strip())
    return value


#: An ISO 8601 date that may be partial: ``YYYY``, ``YYYY-MM``, or
#: ``YYYY-MM-DD``. Public records often give only a year.
PartialDate = Annotated[
    str,
    BeforeValidator(_to_partial),
    WithJsonSchema({"type": "string", "pattern": _PARTIAL_PATTERN}),
]


def _format_offset(offset: timedelta) -> str:
    if offset == timedelta(0):
        return "Z"
    sign = "-" if offset < timedelta(0) else "+"
    minutes = abs(int(offset.total_seconds())) // 60
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"


def _format_fuzzy(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError(
            "a time needs a UTC offset, e.g. '2025-03-04T14:00:00-08:00' or "
            "'2025-03-04T22:00:00Z'"
        )
    return value.strftime("%Y-%m-%dT%H:%M:%S") + _format_offset(value.utcoffset())


def _parse_offset(text: str) -> timezone:
    if text == "Z":
        return UTC
    sign = -1 if text[0] == "-" else 1
    digits = text[1:].replace(":", "")
    hours, minutes = int(digits[:2]), int(digits[2:] or 0)
    return timezone(sign * timedelta(hours=hours, minutes=minutes))


def _to_fuzzy(value: Any) -> Any:
    if isinstance(value, datetime):
        return _format_fuzzy(value)
    if isinstance(value, date):
        return value.isoformat()
    if not isinstance(value, str):
        return value
    text = value.strip()
    match = _FUZZY.match(text)
    if not match:
        raise ValueError(
            f"{text!r} is not a date or time: use YYYY, YYYY-MM, YYYY-MM-DD, or "
            "YYYY-MM-DDTHH:MM:SS with a UTC offset"
        )
    day = _check_partial(match["date"])
    if match["hour"] is None:
        return day
    if len(day) != 10:
        raise ValueError(f"{text!r} gives a time without a full date")
    if match["offset"] is None:
        _format_fuzzy(datetime(2000, 1, 1))
    year, month, dom = (int(part) for part in day.split("-"))
    moment = datetime(
        year,
        month,
        dom,
        int(match["hour"]),
        int(match["minute"]),
        int(match["second"] or 0),
        tzinfo=_parse_offset(match["offset"]),
    )
    return _format_fuzzy(moment)


#: A partial date, or a full date with a time and offset (Open Civic Data
#: fuzzy datetime, OCDEP 101): ``2025``, ``2025-03-04``,
#: ``2025-03-04T14:00:00-08:00``. Stored in one form: seconds included,
#: fractions dropped, ``Z`` for UTC.
FuzzyDateTime = Annotated[
    str,
    BeforeValidator(_to_fuzzy),
    WithJsonSchema({"type": "string", "pattern": _FUZZY_PATTERN}),
]


def fuzzy_moment(value: str) -> datetime | None:
    """The instant a FuzzyDateTime with a time names; None for a date alone."""
    if "T" not in value:
        return None
    return datetime.fromisoformat(value)


def fuzzy_key(value: str | None) -> str:
    """A FuzzyDateTime as it appears in an id key: UTC when it has a time."""
    if value is None:
        return ""
    moment = fuzzy_moment(value)
    if moment is None:
        return value
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def fuzzy_precedes(end: str, start: str) -> bool:
    """Whether ``end`` is before ``start``, compared at the precision both have."""
    end_moment, start_moment = fuzzy_moment(end), fuzzy_moment(start)
    if end_moment is not None and start_moment is not None:
        return end_moment < start_moment
    end_day, start_day = end[:10], start[:10]
    length = min(len(end_day), len(start_day))
    return end_day[:length] < start_day[:length]


def partial_precedes(end: str, start: str) -> bool:
    """Whether partial date ``end`` is before ``start``, at the precision both have."""
    length = min(len(end), len(start))
    return end[:length] < start[:length]
