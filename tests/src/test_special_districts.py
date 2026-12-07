from src.special_districts import SPECIAL_DISTRICT_TYPES, classify_special_district

PORT = "ocd-division/country:us/state:wa/county:king/special_district:port_of_seattle"


def test_no_special_district_classifier_is_connected_yet() -> None:
    assert classify_special_district(PORT, lsad_code=None) is None


def test_special_district_types_cover_the_ocd_special_purpose_segments() -> None:
    assert {
        "special_district",
        "special_purpose_district",
        "transit",
        "water",
        "sewer",
        "sanitation",
        "park_district",
        "health_care",
    } <= SPECIAL_DISTRICT_TYPES
