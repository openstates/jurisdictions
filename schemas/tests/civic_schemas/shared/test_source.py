"""Unit tests for ``civic_schemas.shared.source``."""

from datetime import UTC, datetime

import pytest
import yaml
from pydantic import FtpUrl, HttpUrl, ValidationError

from civic_schemas.division import Division
from civic_schemas.jurisdiction import ClassificationEnum, Jurisdiction
from civic_schemas.shared.source import Source, SourceType, Sourcing

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)

_REQUIRED = {
    "source_name": "civicdata.tech",
    "source_type": SourceType.HUMAN,
    "source_url": "https://example.test/civicdata",
}


def _full_source() -> Source:
    return Source(
        slug="census_tiger_place_2024",
        source_name="Census Bureau",
        source_type=SourceType.SCRAPED,
        source_url="https://www2.census.gov/geo/tiger/TIGER2024/PLACE/",
        source_description="TIGER/Line place boundaries",
        dataset="TIGER/Line Shapefiles",
        release="2024",
        publication_date=datetime(2024, 9, 15, tzinfo=UTC),
        retrieval_date=datetime(2026, 8, 1, 14, 30, 5, tzinfo=UTC),
        license="public-domain",
        license_url="https://www.copyright.gov/title17/92chap1.html#105",
        credit="U.S. Census Bureau",
    )


def _cited(path: str, source: Source) -> Sourcing:
    sourcing = Sourcing()
    sourcing.add(path, source)
    return sourcing


def test_source_needs_only_name_type_and_url() -> None:
    source = Source(**_REQUIRED)

    assert source.source_description is None
    assert source.dataset is None
    assert source.release is None
    assert source.publication_date is None
    assert source.retrieval_date is None

    restored = Source.model_validate_json(source.model_dump_json())
    assert restored == source


@pytest.mark.parametrize("missing", ["source_name", "source_type", "source_url"])
def test_source_requires_name_type_and_url(missing) -> None:
    values = {key: value for key, value in _REQUIRED.items() if key != missing}
    with pytest.raises(ValidationError, match=missing):
        Source(**values)


def test_source_rejects_a_url_map() -> None:
    with pytest.raises(ValidationError):
        Source(**{**_REQUIRED, "source_url": {"url": "https://example.test/x"}})


def test_source_fully_populated_round_trips_losslessly() -> None:
    """Every field survives model_dump_json → model_validate_json, dates included."""
    source = _full_source()

    restored = Source.model_validate_json(source.model_dump_json())

    assert restored == source
    assert restored.publication_date.tzinfo is not None
    assert restored.retrieval_date.tzinfo is not None
    assert set(source.model_dump(mode="json")) == {
        "slug",
        "source_name",
        "source_type",
        "source_url",
        "source_description",
        "dataset",
        "release",
        "publication_date",
        "retrieval_date",
        "license",
        "license_url",
        "credit",
    }


def test_source_license_fields_are_optional() -> None:
    source = Source(**_REQUIRED)

    assert source.license is None
    assert source.license_url is None
    assert source.credit is None


def test_source_license_fields_round_trip() -> None:
    source = Source(
        **_REQUIRED,
        license="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        credit="Data: Example County GIS, CC BY 4.0",
    )

    restored = Source.model_validate_json(source.model_dump_json())

    assert restored == source
    assert restored.license == "CC-BY-4.0"
    assert str(restored.license_url) == "https://creativecommons.org/licenses/by/4.0/"
    assert restored.credit == "Data: Example County GIS, CC BY 4.0"


def test_source_license_url_must_be_a_web_url() -> None:
    with pytest.raises(ValidationError, match="license_url"):
        Source(**_REQUIRED, license_url="not a url")


def test_source_license_does_not_change_node_id() -> None:
    """A license recorded later leaves the source's identity, and so its keys, alone."""
    licensed = _tiger().model_copy(
        update={
            "license": "public-domain",
            "license_url": "https://www.copyright.gov/title17/92chap1.html#105",
        }
    )

    assert licensed.node_id == _tiger().node_id


@pytest.mark.parametrize(
    ("publication_date", "retrieval_date"),
    [
        (None, None),
        (datetime(2024, 9, 15, tzinfo=UTC), None),
        (None, datetime(2026, 8, 1, tzinfo=UTC)),
    ],
)
def test_publication_and_retrieval_dates_accept_none_independently(
    publication_date, retrieval_date
) -> None:
    source = Source(
        **_REQUIRED,
        publication_date=publication_date,
        retrieval_date=retrieval_date,
    )

    restored = Source.model_validate_json(source.model_dump_json())
    assert restored.publication_date == publication_date
    assert restored.retrieval_date == retrieval_date


def test_source_url_scalar_round_trips_exact_string() -> None:
    for url in [
        "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer",
        "https://docs.google.com/spreadsheets/d/139NETp-iofSoHtl_-IdSSph6xf_ePFVtR8l6KWYadSI/edit?usp=drive_web&ouid=105992325138979778362",
        "https://data.census.gov/profile/Marin_City_CDP,_California?g=160XX00US0645820",
        "https://tacoma.gov/",
    ]:
        source = Source(**{**_REQUIRED, "source_url": url})
        assert isinstance(source.source_url, HttpUrl)
        assert source.model_dump(mode="json")["source_url"] == url

        restored = Source.model_validate_json(source.model_dump_json())
        assert str(restored.source_url) == url


def test_source_url_accepts_ftp_and_file_schemes() -> None:
    """The Census distributes TIGER/Line over FTP; snapshots are local files."""
    ftp_source = Source(
        **{**_REQUIRED, "source_url": "ftp://ftp2.census.gov/geo/tiger/TIGER2024/PLACE/"}
    )
    assert isinstance(ftp_source.source_url, FtpUrl)
    restored = Source.model_validate_json(ftp_source.model_dump_json())
    assert str(restored.source_url) == str(ftp_source.source_url)

    file_source = Source(
        **{**_REQUIRED, "source_url": "file:///data/snapshots/gus_2022.csv"}
    )
    assert str(file_source.source_url).startswith("file://")


def test_source_url_rejects_non_url_values() -> None:
    for bad in ["not a url", "census gov"]:
        with pytest.raises(ValidationError):
            Source(**{**_REQUIRED, "source_url": bad})


def test_source_metadata_does_not_change_division_uuid() -> None:
    """Release/retrieval metadata is mutable provenance, not identity."""
    common = {
        "accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF,
        "ocdid": "ocd-division/country:us/state:ca/place:sausalito",
        "country": "us",
        "display_name": "Sausalito",
        "jurisdiction_id": "ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        "updated_at": datetime(2026, 4, 8, 12, 0, tzinfo=UTC),
    }
    bare = Source(**_REQUIRED)
    release_2024 = Source(
        **_REQUIRED,
        dataset="TIGER/Line Shapefiles",
        release="2024",
        publication_date=datetime(2024, 9, 15, tzinfo=UTC),
        retrieval_date=datetime(2026, 8, 1, tzinfo=UTC),
    )
    release_2025 = release_2024.model_copy(
        update={
            "release": "2025",
            "publication_date": datetime(2025, 9, 15, tzinfo=UTC),
            "retrieval_date": datetime(2026, 9, 1, tzinfo=UTC),
        }
    )

    ids = {
        Division(**common).id,
        Division(**common, sourcing=_cited("display_name", bare)).id,
        Division(**common, sourcing=_cited("display_name", release_2024)).id,
        Division(**common, sourcing=_cited("display_name", release_2025)).id,
    }

    assert len(ids) == 1
    assert release_2024 != release_2025  # releases remain distinguishable


def test_source_metadata_does_not_change_jurisdiction_uuid() -> None:
    common = {
        "accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF,
        "ocdid": "ocd-jurisdiction/country:us/state:ca/place:sausalito/government",
        "name": "Sausalito City Government",
        "classification": ClassificationEnum.GOVERNMENT,
        "metadata": {"urls": []},
        "updated_at": datetime(2026, 4, 8, 12, 0, tzinfo=UTC),
    }
    before = Source(**_REQUIRED)
    after = Source(
        **_REQUIRED,
        release="v2",
        retrieval_date=datetime(2026, 9, 1, tzinfo=UTC),
    )

    assert Jurisdiction(**common, sourcing=_cited("url", before)).id == (
        Jurisdiction(**common, sourcing=_cited("url", after)).id
    )


# --- Sourcing: one provenance index per record ---


def _tiger() -> Source:
    return Source(
        source_name="Census Bureau",
        source_type=SourceType.SCRAPED,
        source_url="https://www2.census.gov/geo/tiger/TIGER2024/PLACE/",
        source_description="TIGER/Line place boundaries",
        dataset="TIGER/Line Shapefiles",
        release="2024",
    )


def _ocd() -> Source:
    return Source(
        source_name="Open Civic Data",
        source_type=SourceType.SCRAPED,
        source_url="https://github.com/opencivicdata/ocd-division-ids",
        source_description=None,
        dataset="ocd-division-ids/identifiers/country-us.csv",
    )


def test_sourcing_stores_each_source_once_and_indexes_fields_by_path() -> None:
    sourcing = Sourcing()
    tiger_key = sourcing.add("classification", _tiger())
    assert sourcing.add("identifiers.census.geoid", _tiger()) == tiger_key
    ocd_key = sourcing.add("display_name", _ocd())

    assert tiger_key != ocd_key
    assert set(sourcing.sources) == {tiger_key, ocd_key}
    assert sourcing.fields == {
        "classification": [tiger_key],
        "identifiers.census.geoid": [tiger_key],
        "display_name": [ocd_key],
    }
    assert sourcing.sources_for("display_name") == [_ocd()]
    assert sourcing.sources_for("url") == []


def test_sourcing_keys_are_readable_slugs() -> None:
    sourcing = Sourcing()
    assert sourcing.add("classification", _tiger()) == (
        "census_bureau_tiger_line_shapefiles_2024"
    )


def test_sourcing_disambiguates_distinct_sources_with_the_same_slug() -> None:
    sourcing = Sourcing()
    first = sourcing.add("classification", _tiger())
    other = _tiger().model_copy(update={"source_description": "Different pull"})
    second = sourcing.add("display_name", other)
    assert second != first
    assert sourcing.sources[second] == other


def test_a_field_can_cite_several_sources_without_repeats() -> None:
    sourcing = Sourcing()
    sourcing.add("display_name", _ocd())
    sourcing.add("display_name", _tiger())
    sourcing.add("display_name", _ocd())
    assert sourcing.sources_for("display_name") == [_ocd(), _tiger()]


def test_sourcing_rejects_a_field_citing_an_unknown_source() -> None:
    with pytest.raises(ValidationError, match="unknown source"):
        Sourcing(sources={}, fields={"display_name": ["missing"]})


def test_sourcing_reports_a_source_no_field_cites() -> None:
    sourcing = Sourcing(sources={"tiger": _tiger()}, fields={})

    assert sourcing.uncited_sources() == ["tiger"]


def test_sourcing_round_trips_through_yaml() -> None:
    sourcing = Sourcing()
    sourcing.add("classification", _tiger())
    sourcing.add("display_name", _ocd())

    text = yaml.safe_dump(sourcing.model_dump(mode="json"), sort_keys=False)
    assert Sourcing.model_validate(yaml.safe_load(text)) == sourcing


def test_check_paths_accepts_fields_nested_fields_and_container_keys() -> None:
    sourcing = Sourcing()
    for path in (
        "display_name",
        "metadata.population",
        "identifiers.census.geoid",
        "geometries",
        "other_names",
    ):
        sourcing.add(path, _tiger())
    sourcing.check_paths(Division)


@pytest.mark.parametrize(
    "path",
    ["metadata.anything_researchers_add", "metadata.population.app_note"],
)
def test_check_paths_accepts_any_key_under_metadata(path) -> None:
    """Metadata holds whatever a researcher adds, so a citation may name any key in it."""
    sourcing = Sourcing()
    sourcing.add(path, _tiger())
    sourcing.check_paths(Division)


@pytest.mark.parametrize("path", ["display_name.first", "ocdid.state", "app_region"])
def test_check_paths_rejects_paths_the_model_does_not_have(path) -> None:
    sourcing = Sourcing()
    sourcing.add(path, _tiger())
    with pytest.raises(ValueError, match=path.replace(".", r"\.")):
        sourcing.check_paths(Division)


# --- Global source identity ---


def test_source_node_id_ignores_observation_dates() -> None:
    """Retrieval and publication dates are edge properties, not identity."""
    first = _tiger().model_copy(update={"retrieval_date": datetime(2026, 1, 1, tzinfo=UTC)})
    later = _tiger().model_copy(
        update={
            "retrieval_date": datetime(2026, 9, 1, tzinfo=UTC),
            "publication_date": datetime(2025, 9, 1, tzinfo=UTC),
            "source_description": "re-pulled",
            "source_type": SourceType.HUMAN,
        }
    )
    assert first.node_id == later.node_id


@pytest.mark.parametrize(
    "change",
    [
        {"source_name": "Census"},
        {"dataset": "TIGER/Line Shapefiles (Cartographic)"},
        {"release": "2025"},
        {"source_url": "https://www2.census.gov/geo/tiger/TIGER2025/PLACE/"},
    ],
)
def test_source_node_id_changes_with_identity_fields(change) -> None:
    assert _tiger().model_copy(update=change).node_id != _tiger().node_id


def test_same_local_key_in_two_records_can_be_two_sources() -> None:
    """Local sourcing keys are per-record names; node_id is the global identity."""
    a, b = Sourcing(), Sourcing()
    key_a = a.add("display_name", _tiger())
    key_b = b.add(
        "display_name",
        _tiger().model_copy(update={"source_url": "https://example.test/other"}),
    )
    assert key_a == key_b
    assert a.sources[key_a].node_id != b.sources[key_b].node_id


def test_source_slug_is_optional() -> None:
    assert Source(**_REQUIRED).slug is None


def test_source_license_is_optional() -> None:
    assert Source(**_REQUIRED).license is None


@pytest.mark.parametrize("slug", ["census_tiger_place_2025", "ocd", "nces_ccd_2024_25"])
def test_source_accepts_a_readable_slug(slug) -> None:
    assert Source(**_REQUIRED, slug=slug).slug == slug


@pytest.mark.parametrize(
    "slug", ["Census", "census tiger", "census-tiger", "_census", "census_", "a__b"]
)
def test_source_rejects_a_slug_that_is_not_lowercase_words_joined_by_underscores(
    slug,
) -> None:
    with pytest.raises(ValidationError, match="slug"):
        Source(**_REQUIRED, slug=slug)


def test_source_slug_does_not_change_node_id() -> None:
    assert _tiger().model_copy(update={"slug": "census_tiger_place_2024"}).node_id == (
        _tiger().node_id
    )


def test_sourcing_keys_a_source_by_its_slug() -> None:
    sourcing = Sourcing()
    key = sourcing.add("display_name", _tiger().model_copy(update={"slug": "tiger_place"}))

    assert key == "tiger_place"
    assert sourcing.fields == {"display_name": ["tiger_place"]}


def test_sourcing_reuses_a_slugged_source_cited_again() -> None:
    sourcing = Sourcing()
    source = _tiger().model_copy(update={"slug": "tiger_place"})
    sourcing.add("display_name", source)
    sourcing.add("identifiers.census.geoid", source)

    assert list(sourcing.sources) == ["tiger_place"]


def test_sourcing_rejects_one_slug_for_two_different_sources() -> None:
    sourcing = Sourcing()
    sourcing.add("display_name", _tiger().model_copy(update={"slug": "tiger"}))
    other = _tiger().model_copy(update={"slug": "tiger", "release": "2025"})

    with pytest.raises(ValueError, match="tiger"):
        sourcing.add("identifiers.census.geoid", other)


def test_sourcing_rejects_a_source_stored_under_a_key_other_than_its_slug() -> None:
    with pytest.raises(ValidationError, match="slug"):
        Sourcing.model_validate(
            {
                "sources": {"other_key": {**_REQUIRED, "slug": "tiger_place"}},
                "fields": {"display_name": ["other_key"]},
            }
        )


def test_sourcing_without_slugs_keeps_the_derived_key() -> None:
    assert Sourcing().add("display_name", _tiger()) == "census_bureau_tiger_line_shapefiles_2024"
