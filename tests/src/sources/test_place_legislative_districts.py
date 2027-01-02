from pathlib import Path

import pytest

from src.sources.place_legislative_districts import (
    Chamber,
    PlaceLegislativeDistricts,
    parse_place_districts,
    parse_place_districts_snapshot,
    place_districts_spec,
)
from src.sources.snapshot import load_snapshot

FIXTURES = Path("tests/fixtures/census_rel2020")
BASE_URL = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/cd-sld/"
UPPER_HEADER = (
    "OID_SLDU2024_20|GEOID_SLDU2024_20|NAMELSAD_SLDU2024_20|AREALAND_SLDU2024_20|"
    "AREAWATER_SLDU2024_20|MTFCC_SLDU2024_20|FUNCSTAT_SLDU2024_20|OID_PLACE_20|"
    "GEOID_PLACE_20|NAMELSAD_PLACE_20|AREALAND_PLACE_20|AREAWATER_PLACE_20|"
    "MTFCC_PLACE_20|CLASSFP_PLACE_20|FUNCSTAT_PLACE_20|AREALAND_PART|AREAWATER_PART"
)
LOWER_HEADER = UPPER_HEADER.replace("SLDU", "SLDL")


def _row(sld_geoid: str, place_geoid: str, land_part: str = "1000") -> str:
    return (
        f"1|{sld_geoid}|District|10|0|G5210|N|2|{place_geoid}|Place city|"
        f"100|0|G4110|C1|A|{land_part}|0"
    )


def _fixture(chamber: str, state: str):
    path = FIXTURES / f"tab20_sld{chamber}202420_place20_st{state}.txt"
    return parse_place_districts_snapshot(
        load_snapshot(path), Chamber.UPPER if chamber == "u" else Chamber.LOWER
    )


def _all_fixtures() -> PlaceLegislativeDistricts:
    return PlaceLegislativeDistricts.from_files(
        _fixture(chamber, state) for chamber in ("u", "l") for state in ("06", "48", "53")
    )


def test_the_spec_names_the_state_file_of_one_chamber() -> None:
    spec = place_districts_spec(Chamber.UPPER, "06")

    assert spec.source == "census_rel2020"
    assert spec.source_name == "Census Bureau Relationship Files"
    assert spec.release == "2024"
    assert spec.filename == "tab20_sldu202420_place20_st06.txt"
    assert spec.url == BASE_URL + "tab20_sldu202420_place20_st06.txt"
    assert spec.dataset == (
        "2020 Census State Legislative District (2024) to Place Relationship File, "
        "upper chamber"
    )


def test_the_lower_chamber_spec_names_the_sldl_file() -> None:
    spec = place_districts_spec(Chamber.LOWER, "48")

    assert spec.filename == "tab20_sldl202420_place20_st48.txt"
    assert spec.url == BASE_URL + "tab20_sldl202420_place20_st48.txt"
    assert spec.dataset.endswith(", lower chamber")


def test_the_spec_rejects_a_malformed_state_code() -> None:
    with pytest.raises(ValueError, match="state"):
        place_districts_spec(Chamber.UPPER, "6")


def test_the_fixture_metadata_matches_the_spec() -> None:
    for chamber in Chamber:
        for state in ("06", "48", "53"):
            spec = place_districts_spec(chamber, state)
            metadata = load_snapshot(FIXTURES / spec.filename).metadata

            assert (
                metadata.source,
                metadata.source_name,
                metadata.dataset,
                metadata.release,
                metadata.url,
            ) == (spec.source, spec.source_name, spec.dataset, spec.release, spec.url)


def test_sausalito_lies_in_one_district_of_each_chamber() -> None:
    districts = _all_fixtures()

    assert districts.codes_for("0670364", Chamber.UPPER) == ["002"]
    assert districts.codes_for("0670364", Chamber.LOWER) == ["012"]


def test_tacoma_lists_every_district_in_both_chambers() -> None:
    districts = _all_fixtures()

    assert districts.codes_for("5370000", Chamber.UPPER) == ["027", "028", "029"]
    assert districts.codes_for("5370000", Chamber.LOWER) == ["027", "028", "029"]


def test_seattle_lists_every_district_in_both_chambers() -> None:
    districts = _all_fixtures()
    expected = ["032", "034", "036", "037", "043", "046"]

    assert districts.codes_for("5363000", Chamber.UPPER) == expected
    assert districts.codes_for("5363000", Chamber.LOWER) == expected


def test_austin_lists_every_district_slivers_included() -> None:
    districts = _all_fixtures()

    assert districts.codes_for("4805000", Chamber.UPPER) == [
        "005",
        "014",
        "021",
        "024",
        "025",
    ]
    assert districts.codes_for("4805000", Chamber.LOWER) == [
        "017",
        "019",
        "020",
        "045",
        "046",
        "047",
        "048",
        "049",
        "050",
        "051",
        "136",
    ]


def test_a_place_the_files_do_not_list_has_no_districts() -> None:
    districts = _all_fixtures()

    assert districts.codes_for("0699999", Chamber.UPPER) == []
    assert districts.for_place("0699999", Chamber.UPPER) is None


def test_each_place_cites_the_file_of_its_state_and_chamber() -> None:
    districts = _all_fixtures()

    [sausalito_upper] = districts.for_place("0670364", Chamber.UPPER).sources
    [austin_lower] = districts.for_place("4805000", Chamber.LOWER).sources
    assert str(sausalito_upper.source_url) == BASE_URL + "tab20_sldu202420_place20_st06.txt"
    assert str(austin_lower.source_url) == BASE_URL + "tab20_sldl202420_place20_st48.txt"
    assert (sausalito_upper.slug, austin_lower.slug) == (
        "census_sldu_place_2024",
        "census_sldl_place_2024",
    )
    assert sausalito_upper.release == "2024"
    assert sausalito_upper.license == "public-domain"
    assert sausalito_upper.dataset == (
        "2020 Census State Legislative District (2024) to Place Relationship File, "
        "upper chamber"
    )


def test_the_fixture_files_parse_without_row_errors() -> None:
    for chamber in ("u", "l"):
        for state in ("06", "48", "53"):
            assert _fixture(chamber, state).errors == []


def test_a_byte_order_mark_before_the_header_is_ignored() -> None:
    text = "﻿" + "\n".join([UPPER_HEADER, _row("06002", "0670364")])

    parsed = parse_place_districts(text, "st06.txt", Chamber.UPPER)

    assert parsed.districts == {"0670364": ["002"]}
    assert parsed.errors == []


def test_the_district_code_is_the_last_three_characters_of_the_geoid() -> None:
    text = "\n".join([LOWER_HEADER, _row("50A-1", "5010675"), _row("50CHI", "5010675")])

    parsed = parse_place_districts(text, "st50.txt", Chamber.LOWER)

    assert parsed.districts == {"5010675": ["A-1", "CHI"]}


def test_a_sliver_with_no_land_in_common_is_still_listed() -> None:
    text = "\n".join([UPPER_HEADER, _row("48005", "4805000", land_part="0")])

    parsed = parse_place_districts(text, "st48.txt", Chamber.UPPER)

    assert parsed.districts == {"4805000": ["005"]}


def test_area_with_no_district_defined_is_skipped() -> None:
    text = "\n".join([UPPER_HEADER, _row("06ZZZ", "0670364"), _row("06002", "0670364")])

    parsed = parse_place_districts(text, "st06.txt", Chamber.UPPER)

    assert parsed.districts == {"0670364": ["002"]}
    assert parsed.errors == []


def test_a_row_outside_every_place_is_skipped() -> None:
    text = "\n".join([UPPER_HEADER, _row("06002", ""), _row("06003", "0670364")])

    parsed = parse_place_districts(text, "st06.txt", Chamber.UPPER)

    assert parsed.districts == {"0670364": ["003"]}
    assert parsed.errors == []


def test_a_header_only_file_lists_nothing() -> None:
    parsed = parse_place_districts(LOWER_HEADER + "\n", "st31.txt", Chamber.LOWER)

    assert parsed.districts == {}
    assert parsed.errors == []


def test_a_repeated_pair_is_listed_once() -> None:
    text = "\n".join([UPPER_HEADER, _row("06002", "0670364"), _row("06002", "0670364")])

    parsed = parse_place_districts(text, "st06.txt", Chamber.UPPER)

    assert parsed.districts == {"0670364": ["002"]}


def test_malformed_rows_are_reported_not_linked() -> None:
    text = "\n".join(
        [
            UPPER_HEADER,
            _row("0600", "0670364"),
            _row("06002", "067036"),
            _row("06002", "5370000"),
            _row("06002", "0645820"),
        ]
    )

    parsed = parse_place_districts(text, "st06.txt", Chamber.UPPER)

    assert parsed.districts == {"0645820": ["002"]}
    assert [(error.line, error.key) for error in parsed.errors] == [
        (2, "0670364"),
        (3, "067036"),
        (4, "5370000"),
    ]


def test_a_file_of_the_other_chamber_is_rejected() -> None:
    text = "\n".join([LOWER_HEADER, _row("06012", "0670364")])

    with pytest.raises(ValueError, match="GEOID_SLDU2024_20"):
        parse_place_districts(text, "st06.txt", Chamber.UPPER)


def test_files_are_combined_only_with_their_source() -> None:
    parsed = parse_place_districts(
        "\n".join([UPPER_HEADER, _row("06002", "0670364")]), "st06.txt", Chamber.UPPER
    )

    with pytest.raises(ValueError, match="source"):
        PlaceLegislativeDistricts.from_files([parsed])


def test_a_place_listed_by_two_files_of_one_chamber_cites_both() -> None:
    state_file = _fixture("u", "06")
    other = state_file.model_copy(
        update={
            "districts": {"0670364": ["003"]},
            "source": state_file.source.model_copy(update={"dataset": "national file"}),
        }
    )

    districts = PlaceLegislativeDistricts.from_files([state_file, other])

    entry = districts.for_place("0670364", Chamber.UPPER)
    assert entry.codes == ["002", "003"]
    assert [source.dataset for source in entry.sources] == [
        state_file.source.dataset,
        "national file",
    ]
