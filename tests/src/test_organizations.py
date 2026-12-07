from src.organizations import resolve_organizations

SEATTLE_GOV = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def test_no_charter_source_is_connected_yet() -> None:
    assert resolve_organizations(SEATTLE_GOV) == []
