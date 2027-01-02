import pytest
from pydantic import ValidationError

from civic_schemas.errors import OCDIdParsingError
from civic_schemas.shared.ocdid import (
    OCDIdParsed,
    OCDIdStr,
    get_ocdid_type,
    validate_ocdid,
)


def test_validate_ocdid_accepts_division_prefix() -> None:
    ocdid = "ocd-division/country:us/state:wa/place:seattle"

    assert validate_ocdid(ocdid) == ocdid


def test_validate_ocdid_accepts_jurisdiction_prefix() -> None:
    ocdid = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"

    assert validate_ocdid(ocdid) == ocdid


def test_validate_ocdid_accepts_non_us_country_root() -> None:
    ocdid = "ocd-division/country:ca"

    assert validate_ocdid(ocdid) == ocdid


def test_validate_ocdid_rejects_invalid_prefix() -> None:
    with pytest.raises(ValueError, match="must start with"):
        validate_ocdid("country:us/state:wa/place:seattle")


@pytest.mark.parametrize(
    "raw_ocdid",
    [
        "ocd-person/2f0c5e2b-9b0e-4c55-9a40-6a0d2f7f1c11",
        "ocd-organization/2f0c5e2b-9b0e-4c55-9a40-6a0d2f7f1c11",
        "ocd-bill/2f0c5e2b-9b0e-4c55-9a40-6a0d2f7f1c11",
    ],
)
def test_parse_ocdid_supports_only_division_and_jurisdiction_ids(raw_ocdid) -> None:
    with pytest.raises(OCDIdParsingError, match="must start with 'ocd-division/'"):
        OCDIdParsed.parse_ocdid(raw_ocdid)


def test_validate_ocdid_rejects_malformed_country_root() -> None:
    with pytest.raises(ValueError, match="country segment"):
        validate_ocdid("ocd-division/country:")


def test_get_ocdid_type_returns_division_type() -> None:
    ocdid: OCDIdStr = validate_ocdid("ocd-division/country:us/state:wa/place:seattle")

    assert get_ocdid_type(ocdid) == "ocd-division"


def test_get_ocdid_type_returns_jurisdiction_type() -> None:
    ocdid: OCDIdStr = validate_ocdid(
        "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    )

    assert get_ocdid_type(ocdid) == "ocd-jurisdiction"


def test_ocdid_parsed_populates_type_from_raw_ocdid() -> None:
    parsed = OCDIdParsed(
        country="us",
        state="wa",
        place="seattle",
        base_ocdid="ocd-division/country:us/state:wa/place:seattle",
        raw_ocdid="ocd-division/country:us/state:wa/place:seattle",
    )

    assert parsed.type == "ocd-division"


def test_ocdid_parsed_accepts_jurisdiction_type_from_raw_ocdid() -> None:
    parsed = OCDIdParsed(
        country="us",
        state="wa",
        place="seattle",
        base_ocdid="ocd-division/country:us/state:wa/place:seattle",
        raw_ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    )

    assert parsed.type == "ocd-jurisdiction"


def test_ocdid_parsed_rejects_mismatched_type() -> None:
    with pytest.raises(ValidationError, match="must match the raw_ocdid prefix"):
        OCDIdParsed(
            type="ocd-jurisdiction",
            country="us",
            state="wa",
            place="seattle",
            base_ocdid="ocd-division/country:us/state:wa/place:seattle",
            raw_ocdid="ocd-division/country:us/state:wa/place:seattle",
        )


def test_parse_ocdid_returns_parsed_model_for_division() -> None:
    parsed = OCDIdParsed.parse_ocdid("ocd-division/country:us/state:wa/place:seattle")

    assert parsed.type == "ocd-division"
    assert parsed.country == "us"
    assert parsed.state == "wa"
    assert parsed.place == "seattle"
    assert parsed.base_ocdid == "ocd-division/country:us/state:wa/place:seattle"


def test_parse_ocdid_returns_parsed_model_for_jurisdiction() -> None:
    parsed = OCDIdParsed.parse_ocdid(
        "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    )

    assert parsed.type == "ocd-jurisdiction"
    assert parsed.country == "us"
    assert parsed.state == "wa"
    assert parsed.place == "seattle"
    assert parsed.base_ocdid == "ocd-jurisdiction/country:us/state:wa/place:seattle"


def test_get_last_segment_accepts_model_instance() -> None:
    parsed = OCDIdParsed(
        country="us",
        state="wa",
        place="seattle",
        base_ocdid="ocd-division/country:us/state:wa/place:seattle",
        raw_ocdid="ocd-division/country:us/state:wa/place:seattle",
    )

    assert OCDIdParsed.get_last_segment(parsed) == "place:seattle"


def test_get_last_segment_accepts_validated_string_jurisdiction() -> None:
    ocdid: OCDIdStr = validate_ocdid(
        "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    )

    assert OCDIdParsed.get_last_segment(ocdid) == "place:seattle"


def test_get_last_segment_returns_correct_segment_for_division() -> None:
    ocdid: OCDIdStr = validate_ocdid("ocd-division/country:us/state:wa/place:seattle")

    assert OCDIdParsed.get_last_segment(ocdid) == "place:seattle"


def test_get_last_segment_returns_correct_segment_for_jurisdiction() -> None:
    ocdid: OCDIdStr = validate_ocdid(
        "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    )

    assert OCDIdParsed.get_last_segment(ocdid) == "place:seattle"


def test_build_ancestor_ocdids_returns_intermediate_divisions() -> None:
    parsed = OCDIdParsed(
        country="us",
        state="wa",
        county="king",
        place="seattle",
        base_ocdid="ocd-division/country:us/state:wa/county:king/place:seattle",
        raw_ocdid="ocd-division/country:us/state:wa/county:king/place:seattle",
    )

    ancestors = OCDIdParsed.build_ancestor_ocdids(parsed)

    assert [ancestor.raw_ocdid for ancestor in ancestors] == [
        "ocd-division/country:us/state:wa",
        "ocd-division/country:us/state:wa/county:king",
    ]
    assert all(ancestor.type == "ocd-division" for ancestor in ancestors)


@pytest.mark.parametrize(
    ("raw_ocdid", "expected"),
    [
        ("ocd-division/country:us", [("country", "us")]),
        (
            "ocd-division/country:us/district:dc/anc:1a/council_district:1",
            [
                ("country", "us"),
                ("district", "dc"),
                ("anc", "1a"),
                ("council_district", "1"),
            ],
        ),
        (
            "ocd-division/country:us/state:tx/regional:houston_metro",
            [("country", "us"), ("state", "tx"), ("regional", "houston_metro")],
        ),
        (
            "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
            [("country", "us"), ("state", "wa"), ("place", "seattle")],
        ),
        ("ocd-jurisdiction/country:us/government", [("country", "us")]),
    ],
)
def test_get_segments_returns_ordered_key_value_pairs(raw_ocdid, expected) -> None:
    """Every keyed segment is returned in order; a jurisdiction classification is not."""
    assert OCDIdParsed.parse_ocdid(raw_ocdid).get_segments() == expected
