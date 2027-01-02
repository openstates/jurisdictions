"""Tests for administrative level classification."""

import pytest

from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.organization import Organization
from civic_schemas.post import Post
from civic_schemas.shared.administrative_level import AdministrativeLevel
from src.admin_levels import (
    classify_level,
    governing_division_ocdid,
    governing_level,
    jurisdiction_division_ocdid,
    jurisdiction_governs_division,
    post_levels,
    segment_level,
)

# --- A Post's levels: its Organization's Jurisdiction's ---


def _seat(
    jurisdiction_ocdid: str,
    levels: list[str],
    body: str,
    label: str,
    division_id: str | None = None,
    selection: str | None = None,
) -> tuple[Post, Organization, Jurisdiction]:
    jurisdiction = Jurisdiction(
        ocdid=jurisdiction_ocdid,
        name="Government",
        administrative_levels=levels,
    )
    organization = Organization(jurisdiction_id=jurisdiction_ocdid, name=body)
    post = Post(
        organization_id=organization.id,
        label=label,
        division_id=division_id,
        selection=selection,
    )
    return post, organization, jurisdiction


US = "ocd-jurisdiction/country:us/government"
WA = "ocd-jurisdiction/country:us/state:wa/government"


@pytest.mark.parametrize(
    ("jurisdiction_ocdid", "levels", "body", "label", "division_id", "selection", "expected"),
    [
        pytest.param(
            US, ["country"], "United States Senate", "Senator from Washington",
            "ocd-division/country:us/state:wa", "elected",
            [AdministrativeLevel.COUNTRY],
            id="us-senator-elected-statewide-serves-the-country",
        ),
        pytest.param(
            WA, ["administrativeArea1"], "Washington House of Representatives",
            "Representative, District 1, Position 1",
            "ocd-division/country:us/state:wa/sldl:1", "elected",
            [AdministrativeLevel.ADMINISTRATIVE_AREA_1],
            id="state-legislator-from-a-special-division",
        ),
        pytest.param(
            WA, ["administrativeArea1"], "King County Superior Court",
            "Judge, Position 1", "ocd-division/country:us/state:wa/county:king",
            "elected", [AdministrativeLevel.ADMINISTRATIVE_AREA_1],
            id="county-elected-judge-of-a-state-court",
        ),
        pytest.param(
            US, ["country"], "United States House of Representatives",
            "Delegate from the District of Columbia",
            "ocd-division/country:us/district:dc", "elected",
            [AdministrativeLevel.COUNTRY],
            id="dc-delegate-to-congress",
        ),
        pytest.param(
            "ocd-jurisdiction/country:us/state:wa/regional:sound_transit/transit_authority",
            ["regional"], "Sound Transit Board", "Seattle Representative",
            None, "appointed", [AdministrativeLevel.REGIONAL],
            id="seat-on-a-regional-board-filled-by-a-member-city",
        ),
        pytest.param(
            "ocd-jurisdiction/country:us/state:ca/place:san_francisco/government",
            ["locality", "administrativeArea2"], "Board of Supervisors",
            "Supervisor, District 1",
            "ocd-division/country:us/state:ca/place:san_francisco/council_district:1",
            "elected",
            [AdministrativeLevel.LOCALITY, AdministrativeLevel.ADMINISTRATIVE_AREA_2],
            id="consolidated-city-county",
        ),
    ],
)
def test_a_post_takes_its_jurisdictions_levels(
    jurisdiction_ocdid, levels, body, label, division_id, selection, expected
):
    post, organization, jurisdiction = _seat(
        jurisdiction_ocdid, levels, body, label, division_id, selection
    )

    assert post_levels(post, organization, jurisdiction) == expected


def test_a_post_outside_the_jurisdiction_has_no_levels_there():
    _, _, washington = _seat(WA, ["administrativeArea1"], "Washington State Senate", "Senator")
    senator, senate, _ = _seat(US, ["country"], "United States Senate", "Senator")

    with pytest.raises(ValueError, match="not an organization of"):
        post_levels(senator, senate, washington)


def test_a_post_of_another_organization_has_no_levels_there():
    _, state_senate, washington = _seat(
        WA, ["administrativeArea1"], "Washington State Senate", "Senator"
    )
    senator, _, _ = _seat(US, ["country"], "United States Senate", "Senator")

    with pytest.raises(ValueError, match="not held by"):
        post_levels(senator, state_senate, washington)

# --- Classification of the most specific segment ---


@pytest.mark.parametrize(
    ("ocdid", "expected"),
    [
        ("ocd-division/country:us", AdministrativeLevel.COUNTRY),
        ("ocd-division/country:us/state:wa", AdministrativeLevel.ADMINISTRATIVE_AREA_1),
        (
            "ocd-division/country:us/district:dc",
            AdministrativeLevel.ADMINISTRATIVE_AREA_1,
        ),
        (
            "ocd-division/country:us/territory:pr",
            AdministrativeLevel.ADMINISTRATIVE_AREA_1,
        ),
        (
            "ocd-division/country:us/state:tx/county:harris",
            AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        ),
        (
            "ocd-division/country:us/state:tx/place:austin",
            AdministrativeLevel.LOCALITY,
        ),
        (
            "ocd-division/country:us/state:tx/place:austin/council_district:8",
            AdministrativeLevel.SUB_LOCALITY_1,
        ),
        (
            "ocd-division/country:us/state:oh/place:cincinnati/ward:4",
            AdministrativeLevel.SUB_LOCALITY_1,
        ),
        (
            "ocd-division/country:us/state:oh/board_of_education:1",
            AdministrativeLevel.SPECIAL,
        ),
    ],
)
def test_classify_level(ocdid, expected):
    assert classify_level(ocdid) == expected


# --- The governing unit a division is filed under ---


@pytest.mark.parametrize(
    ("ocdid", "expected"),
    [
        # A bare unit governs at its own level.
        ("ocd-division/country:us", AdministrativeLevel.COUNTRY),
        ("ocd-division/country:us/state:wa", AdministrativeLevel.ADMINISTRATIVE_AREA_1),
        (
            "ocd-division/country:us/state:tx/county:harris",
            AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        ),
        ("ocd-division/country:us/state:tx/place:austin", AdministrativeLevel.LOCALITY),
        # A subdivision resolves to the unit that governs it.
        (
            "ocd-division/country:us/state:tx/county:harris/council_district:3",
            AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        ),
        (
            "ocd-division/country:us/state:tx/county:harris/constable_district:1",
            AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        ),
        (
            "ocd-division/country:us/state:oh/board_of_education:1",
            AdministrativeLevel.ADMINISTRATIVE_AREA_1,
        ),
        (
            "ocd-division/country:us/state:tx/place:austin/council_district:8",
            AdministrativeLevel.LOCALITY,
        ),
        (
            "ocd-division/country:us/state:wa/place:seattle/school_board_district:1",
            AdministrativeLevel.LOCALITY,
        ),
        # DC has no place layer, so the ANC is the governing unit.
        ("ocd-division/country:us/district:dc/anc:1a", AdministrativeLevel.LOCALITY),
        (
            "ocd-division/country:us/district:dc/anc:1a/council_district:1",
            AdministrativeLevel.LOCALITY,
        ),
        # A CDP is place-like, so it pulls the level back down from the county.
        (
            "ocd-division/country:us/state:tx/county:harris/cdp:bunker_hill",
            AdministrativeLevel.LOCALITY,
        ),
        (
            ("ocd-division/country:us/state:tx/county:harris/cdp:bunker_hill"
            "/special_district:utility"),
            AdministrativeLevel.LOCALITY,
        ),
    ],
)
def test_governing_level(ocdid, expected):
    assert governing_level(ocdid) == expected


def test_jurisdiction_ids_ignore_the_classification_segment():
    """A Jurisdiction ID ends in an unkeyed classification, not a unit."""
    assert (
        governing_level("ocd-jurisdiction/country:us/state:wa/place:seattle/government")
        == AdministrativeLevel.LOCALITY
    )
    assert (
        governing_level("ocd-jurisdiction/country:us/state:tx/county:harris/government")
        == AdministrativeLevel.ADMINISTRATIVE_AREA_2
    )
    assert (
        governing_level("ocd-jurisdiction/country:us/state:wa/government")
        == AdministrativeLevel.ADMINISTRATIVE_AREA_1
    )


# --- County-equivalents and regional authorities ---


@pytest.mark.parametrize(
    ("ocdid", "expected"),
    [
        ("ocd-division/country:us/state:tx/regional:houston_metro", AdministrativeLevel.REGIONAL),
        # Parishes and boroughs are county-equivalents.
        (
            "ocd-division/country:us/state:la/parish:orleans/council_district:a",
            AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        ),
        ("ocd-division/country:us/state:ak/borough:juneau", AdministrativeLevel.ADMINISTRATIVE_AREA_2),
        # A precinct takes the level of the unit that governs it.
        (
            "ocd-division/country:us/state:tx/county:harris/precinct:101",
            AdministrativeLevel.ADMINISTRATIVE_AREA_2,
        ),
    ],
)
def test_county_equivalents_and_regional_authorities(ocdid, expected):
    assert governing_level(ocdid) == expected


# --- The division a government belongs to ---


@pytest.mark.parametrize(
    ("ocdid", "expected"),
    [
        (
            "ocd-division/country:us/state:tx/place:austin/council_district:8",
            "ocd-division/country:us/state:tx/place:austin",
        ),
        (
            "ocd-division/country:us/state:oh/place:cincinnati/ward:4/precinct:2",
            "ocd-division/country:us/state:oh/place:cincinnati",
        ),
        ("ocd-division/country:us/state:wa/cd:7", "ocd-division/country:us/state:wa"),
        # School and special districts carry their own government.
        (
            "ocd-division/country:us/state:tx/school_district:austin_isd",
            "ocd-division/country:us/state:tx/school_district:austin_isd",
        ),
        (
            "ocd-division/country:us/state:ca/place:sausalito",
            "ocd-division/country:us/state:ca/place:sausalito",
        ),
    ],
)
def test_governing_division_ocdid(ocdid, expected):
    assert governing_division_ocdid(ocdid) == expected


def test_jurisdiction_division_ocdid_drops_the_classification():
    assert jurisdiction_division_ocdid(
        "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    ) == "ocd-division/country:us/state:wa/place:seattle"


@pytest.mark.parametrize(
    ("division", "jurisdiction", "expected"),
    [
        (
            "ocd-division/country:us/state:tx/place:austin/council_district:8",
            "ocd-jurisdiction/country:us/state:tx/place:austin/government",
            True,
        ),
        # A special district serving a CDP sits below it.
        (
            "ocd-division/country:us/state:ca/cdp:marin_city",
            (
                "ocd-jurisdiction/country:us/state:ca/cdp:marin_city/"
                "special_district:marin_city_csd/governing_board"
            ),
            True,
        ),
        # A CDP governed by its county sits above it.
        (
            "ocd-division/country:us/state:ca/county:marin/cdp:marin_city",
            "ocd-jurisdiction/country:us/state:ca/county:marin/government",
            True,
        ),
        # A state-level CDP's county is not in its OCD ID, so the hierarchy
        # alone cannot show the county governs it.
        (
            "ocd-division/country:us/state:ca/cdp:marin_city",
            "ocd-jurisdiction/country:us/state:ca/county:marin/government",
            False,
        ),
        (
            "ocd-division/country:us/state:wa/place:seattle/council_district:1",
            "ocd-jurisdiction/country:us/state:wa/place:tacoma/government",
            False,
        ),
    ],
)
def test_jurisdiction_governs_division(division, jurisdiction, expected):
    assert jurisdiction_governs_division(jurisdiction, division) is expected


def test_district_is_state_level_only_directly_under_a_country() -> None:
    assert segment_level("district", parent="country") is (
        AdministrativeLevel.ADMINISTRATIVE_AREA_1
    )
    assert segment_level("district", parent="transit") is AdministrativeLevel.SPECIAL
    assert segment_level("ward", parent="place") is AdministrativeLevel.SUB_LOCALITY_1
    assert segment_level("not_a_type", parent="place") is None
