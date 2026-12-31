from datetime import UTC, datetime
from pathlib import Path

import pytest

from civic_schemas.jurisdiction import ClassificationEnum
from civic_schemas.shared.source import SourceType
from src.models.jurisdiction import (
    Jurisdiction,
    JurisdictionMetadata,
    URLObject,
)
from src.models.shared.identifiers import Identifier
from src.models.shared.source import (
    Source,
    Sourcing,
)
from src.render_yaml import write_yaml
from src.utils.feature_flags import (
    ELIGIBLE_FIELDS,
    compute_feature_flags,
    load_prior_jurisdiction,
    merge_feature_flags,
    missing_flagged_fields,
)

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
OCDID = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"
STUB_URL = "https://github.com/openstates/jurisdictions/tree/main/jurisdictions"


def _sourcing() -> Sourcing:
    sourcing = Sourcing()
    sourcing.add(
        "name",
        Source(
            slug="census_gus_2026",
            source_name="U.S. Census Bureau",
            source_type=SourceType.SCRAPED,
            license="public-domain",
            source_url="https://www.census.gov/",
            source_description="Controlled fixture",
            retrieval_date=datetime(2026, 9, 23, tzinfo=UTC),
        ),
    )
    return sourcing


def _metadata() -> JurisdictionMetadata:
    return JurisdictionMetadata(
        urls=[URLObject(url_type="people", url="https://www.sausalito.gov/council")]
    )


def _identifiers() -> list[Identifier]:
    return [
        Identifier(authority="census", id_type="gus_pid", value="161205"),
        Identifier(authority="census", id_type="gus_unit_type", value="2"),
    ]


def _jurisdiction(**overrides) -> Jurisdiction:
    values = {
        "ocdid": OCDID,
        "name": "City of Sausalito",
        "classification": ClassificationEnum.GOVERNMENT,
        "accurate_asof": datetime(2026, 9, 1, tzinfo=UTC),
        "created_at": datetime(2026, 9, 1, tzinfo=UTC),
        "updated_at": datetime(2026, 9, 23, tzinfo=UTC),
    }
    values.update(overrides)
    return Jurisdiction(**values)


def _full() -> Jurisdiction:
    return _jurisdiction(
        url="https://www.sausalito.gov/",
        metadata=_metadata(),
        sourcing=_sourcing(),
        governing_charter="https://www.sausalito.gov/charter.pdf",
        identifiers=_identifiers(),
    )


def test_populated_fields_are_flagged_sorted() -> None:
    jurisdiction = _jurisdiction(
        url="https://www.sausalito.gov/",
        metadata=_metadata(),
        sourcing=_sourcing(),
        identifiers=_identifiers(),
    )

    assert compute_feature_flags(jurisdiction) == [
        "identifiers",
        "metadata",
        "sourcing",
        "url",
    ]


def test_every_eligible_field_is_flagged_when_populated() -> None:
    assert compute_feature_flags(_full()) == sorted(ELIGIBLE_FIELDS)


def test_organizations_are_not_a_jurisdiction_field() -> None:
    assert "organizations" not in ELIGIBLE_FIELDS


def test_empty_none_and_placeholder_fields_are_not_flagged() -> None:
    jurisdiction = _jurisdiction(
        url=STUB_URL,
        metadata=JurisdictionMetadata(urls=[]),
        sourcing=Sourcing(),
        governing_charter=STUB_URL,
        identifiers=[],
    )

    assert compute_feature_flags(jurisdiction) == []


def test_bare_jurisdiction_has_no_flags() -> None:
    assert compute_feature_flags(_jurisdiction()) == []


def test_excluded_fields_are_never_flagged() -> None:
    flags = compute_feature_flags(_full())

    for excluded in (
        "id",
        "ocdid",
        "name",
        "classification",
        "accurate_asof",
        "created_at",
        "updated_at",
        "deleted_at",
        "feature_flags",
    ):
        assert excluded not in flags
    assert set(flags) <= set(ELIGIBLE_FIELDS)


def test_existing_flags_on_the_input_do_not_feed_back_into_compute() -> None:
    jurisdiction = _jurisdiction(feature_flags=["term", "url"])

    assert compute_feature_flags(jurisdiction) == []


def test_merge_is_union_sorted_without_duplicates() -> None:
    assert merge_feature_flags(["url", "term"], ["term", "metadata"]) == [
        "metadata",
        "term",
        "url",
    ]


def test_merge_without_prior_returns_new_sorted() -> None:
    assert merge_feature_flags(None, ["url", "metadata"]) == ["metadata", "url"]


def test_merge_never_removes_a_prior_flag() -> None:
    assert merge_feature_flags(["term", "url"], []) == ["term", "url"]


def test_compute_is_deterministic() -> None:
    first = compute_feature_flags(_full())
    second = compute_feature_flags(_full())

    assert first == second


def test_missing_flagged_fields_reports_exactly_the_dropped_fields() -> None:
    jurisdiction = _jurisdiction(
        url="https://www.sausalito.gov/",
        feature_flags=["governing_charter", "metadata", "url"],
    )

    assert missing_flagged_fields(jurisdiction) == ["governing_charter", "metadata"]


def test_missing_flagged_fields_is_empty_when_all_flagged_fields_present() -> None:
    jurisdiction = _full().model_copy(update={"feature_flags": ["term", "url"]})

    assert missing_flagged_fields(jurisdiction) == []


def test_missing_flagged_fields_treats_placeholder_as_missing() -> None:
    jurisdiction = _jurisdiction(url=STUB_URL, feature_flags=["url"])

    assert missing_flagged_fields(jurisdiction) == ["url"]


def test_missing_flagged_fields_ignores_unknown_flag_names() -> None:
    jurisdiction = _jurisdiction(feature_flags=["legacy_capability"])

    assert missing_flagged_fields(jurisdiction) == []


def test_load_prior_jurisdiction_returns_none_when_no_yaml_exists(
    tmp_path: Path,
) -> None:
    assert load_prior_jurisdiction(OCDID, tmp_path) is None


def test_load_prior_jurisdiction_finds_record_by_ocdid(tmp_path: Path) -> None:
    prior = _full().model_copy(update={"feature_flags": ["term", "url"]})
    write_yaml(tmp_path / "ca" / "local" / "sausalito.yaml", prior)

    loaded = load_prior_jurisdiction(OCDID, tmp_path)

    assert loaded is not None
    assert loaded.ocdid == OCDID
    assert loaded.feature_flags == ["term", "url"]


def test_load_prior_jurisdiction_rejects_ambiguous_matches(tmp_path: Path) -> None:
    prior = _full()
    write_yaml(tmp_path / "ca" / "local" / "a.yaml", prior)
    write_yaml(tmp_path / "ca" / "county" / "b.yaml", prior)

    with pytest.raises(ValueError, match="more than one"):
        load_prior_jurisdiction(OCDID, tmp_path)
