import pytest

from civic_schemas.organization import Organization
from civic_schemas.post import Post
from src import organizations
from src.organizations import resolve_organizations

SEATTLE_GOV = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"


def test_no_charter_source_is_connected_yet() -> None:
    assert resolve_organizations(SEATTLE_GOV) == []


def test_resolved_organizations_and_posts_are_in_display_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    charter = [
        Organization(
            name="Seattle City Council",
            classification="legislature",
            posts=[
                Post(
                    label="District 2",
                    classification="district",
                    division_id="ocd-division/country:us/state:wa/place:seattle/council_district:2",
                ),
                Post(label="Mayor", role="Mayor", classification="at_large"),
            ],
        ),
        Organization(name="Office of the Mayor", classification="executive"),
    ]
    monkeypatch.setattr(organizations, "_charter_organizations", lambda _ocdid: charter)

    resolved = resolve_organizations(SEATTLE_GOV)

    assert [o.name for o in resolved] == ["Office of the Mayor", "Seattle City Council"]
    assert [p.label for p in resolved[1].posts] == ["Mayor", "District 2"]
