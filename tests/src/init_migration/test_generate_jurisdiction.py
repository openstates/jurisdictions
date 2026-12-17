"""
Unit tests for generate_jurisdiction.py

Tests cover:
- JurGenerator initialization
- Jurisdiction OCD ID derivation
- Jurisdiction generation from Division
- Fallback name and URL generation
- YAML file serialization
- AI lookup stub behavior
"""

from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

import pytest

from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.source import SourceType
from src.init_migration.generate_jurisdiction import (
    JurGenerator,
    get_jurisdiction_filename,
)
from src.init_migration.pipeline_models import GeneratorReq, OCDidIngestResp
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.utils.yaml_manager import YamlManager

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)

# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def sample_generator_request(tmp_path) -> GeneratorReq:
    """Create a GeneratorReq for jurisdiction generation."""
    parsed = OCDIdParsed.parse_ocdid("ocd-division/country:us/state:ca/place:seattle")
    test_uuid = uuid5(NAMESPACE_URL, "ocd-division/country:us/state:ca/place:seattle")
    resp = OCDidIngestResp(
        uuid=test_uuid,
        ocdid=parsed,
        raw_record={},
    )
    # Create dummy validation CSV files, one per tab. Only the divisions tab
    # carries a row; the other two just need the shared header.
    header = "STATEFP,NAMELSAD,GEOID_Census\n"
    divisions_csv = tmp_path / "validation.csv"
    divisions_csv.write_text(f"{header}06,Seattle,0600000\n")
    states_csv = tmp_path / "states_validation.csv"
    states_csv.write_text(header)
    counties_csv = tmp_path / "counties_validation.csv"
    counties_csv.write_text(header)

    req = GeneratorReq(
        data=resp,
        build_base_object=False,
        jurisdiction_ai_url=False,  # AI lookup disabled for unit tests
        division_geo_req=False,
        division_population_req=False,
        validation_data_division_filepath=str(divisions_csv),
        validation_data_states_filepath=str(states_csv),
        validation_data_counties_filepath=str(counties_csv),
    )
    return req


@pytest.fixture
def sample_division(sample_generator_request) -> Division:
    """Create a sample Division object for testing."""
    return Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        ocdid="ocd-division/country:us/state:ca/place:seattle",
        country="us",
        display_name="Seattle",
        geometries=[],
        other_names=[],
        jurisdiction_id="ocd-jurisdiction/country:us/state:ca/place:seattle/government",
        identifiers=None,
    )


@pytest.fixture
def jur_generator(sample_generator_request) -> JurGenerator:
    """Create a JurGenerator instance for testing."""
    return JurGenerator(req=sample_generator_request)


# ============================================================================
# TEST: FILENAME GENERATION
# ============================================================================


class TestGetJurisdictionFilename:
    """Tests for get_jurisdiction_filename function."""

    def test_filename_from_standard_ocdid(self):
        """Filename should derive from second-to-last OCD ID segment."""
        ocdid = "ocd-jurisdiction/country:us/state:ca/place:seattle/government"
        test_uuid = uuid5(NAMESPACE_URL, "test")
        filename = get_jurisdiction_filename(ocdid, test_uuid)

        assert filename.endswith(f"_{test_uuid}.yaml")
        assert "seattle" in filename

    def test_filename_with_colons_replaced(self):
        """Colons in OCD ID segments should be replaced with underscores."""
        ocdid = "ocd-jurisdiction/country:us/state:ca/county:marin/government"
        test_uuid = uuid5(NAMESPACE_URL, "test")
        filename = get_jurisdiction_filename(ocdid, test_uuid)

        assert "marin" in filename
        assert ":" not in filename  # No colons in filename

    def test_filename_handles_trailing_slash(self):
        """Filename generation should handle trailing slashes."""
        ocdid = "ocd-jurisdiction/country:us/state:ca/place:seattle/government/"
        test_uuid = uuid5(NAMESPACE_URL, "test")
        filename = get_jurisdiction_filename(ocdid, test_uuid)

        assert "seattle" in filename
        assert filename.endswith(".yaml")


# ============================================================================
# TEST: JUR GENERATOR INITIALIZATION
# ============================================================================


class TestJurGeneratorInitialization:
    """Tests for JurGenerator initialization."""

    def test_jur_generator_initializes(self, jur_generator, sample_generator_request):
        """JurGenerator should initialize with request data."""
        assert jur_generator.req == sample_generator_request
        assert jur_generator.data == sample_generator_request.data
        assert jur_generator.uuid == sample_generator_request.data.uuid
        assert jur_generator.division is None
        assert jur_generator.jurisdiction is None

    def test_jur_generator_with_division(
        self, sample_generator_request, sample_division
    ):
        """JurGenerator should accept optional Division in constructor."""
        jur_gen = JurGenerator(req=sample_generator_request, division=sample_division)
        assert jur_gen.division == sample_division


# ============================================================================
# TEST: AI LOOKUP
# ============================================================================


class TestAILookup:
    """Tests for AI lookup functionality."""

    def test_ai_lookup_disabled_returns_none(self, jur_generator, sample_division):
        """AI lookup should return None when jurisdiction_ai_url is False."""
        jur_generator.req.jurisdiction_ai_url = False
        result = jur_generator._ai_lookup(sample_division)
        assert result is None

    def test_ai_lookup_enabled_raises_not_implemented(
        self, jur_generator, sample_division
    ):
        """AI lookup should raise NotImplementedError when jurisdiction_ai_url is True."""
        jur_generator.req.jurisdiction_ai_url = True
        with pytest.raises(
            NotImplementedError, match="AI jurisdiction lookup is not yet implemented"
        ):
            jur_generator._ai_lookup(sample_division)


# Jurisdiction OCDID derivation moved to jurisdiction_seed.derive_jurisdiction_ocdid;
# its tests live in tests/src/init_migration/test_jurisdiction_seed.py


# ============================================================================
# TEST: JURISDICTION GENERATION
# ============================================================================


class TestGenerateJurisdiction:
    """Tests for generate_jurisdiction method."""

    def test_generate_jurisdiction_basic(self, jur_generator, sample_division):
        """Should generate a Jurisdiction object from a Division."""
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division,
            uuid=jur_generator.uuid,
            classification="government",
        )

        assert isinstance(jurisdiction, Jurisdiction)
        assert jurisdiction.ocdid.startswith("ocd-jurisdiction/")
        assert jurisdiction.name is not None
        # No AI lookup -> no website resolved, and none is fabricated.
        assert jurisdiction.url is None
        assert jurisdiction.classification == "government"

    def test_generated_jurisdiction_has_required_fields(
        self, jur_generator, sample_division
    ):
        """Generated Jurisdiction should have all required fields.

        ``url`` is deliberately absent from this list: a website is
        enrichment, not a requirement, so it is asserted as None in
        ``test_generate_jurisdiction_basic`` instead.
        """
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division,
            uuid=jur_generator.uuid,
            classification="government",
        )

        # Required fields per Jurisdiction model
        assert jurisdiction.id is not None
        assert jurisdiction.ocdid is not None
        assert jurisdiction.name is not None
        assert jurisdiction.classification is not None
        assert jurisdiction.feature_flags is not None
        assert jurisdiction.sourcing is not None
        assert jurisdiction.accurate_asof is not None
        assert jurisdiction.updated_at is not None

    def test_new_jurisdiction_takes_the_run_asof_for_every_timestamp(
        self, sample_generator_request, sample_division
    ):
        run_asof = datetime(2026, 6, 1, tzinfo=UTC)
        req = sample_generator_request.model_copy(update={"asof_datetime": run_asof})
        generator = JurGenerator(req=req)

        jurisdiction = generator.generate_jurisdiction(
            division=sample_division, uuid=generator.uuid
        )

        assert jurisdiction.accurate_asof == run_asof
        assert jurisdiction.created_at == run_asof
        assert jurisdiction.updated_at == run_asof

    def test_generated_jurisdiction_fallback_name(self, jur_generator, sample_division):
        """Generated Jurisdiction should use fallback name when AI lookup disabled."""
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division,
            uuid=jur_generator.uuid,
            classification="government",
        )

        # With AI disabled, should use deterministic fallback
        assert "Seattle" in jurisdiction.name
        assert "Government" in jurisdiction.name

    def test_generated_jurisdiction_does_not_fabricate_url(
        self, jur_generator, sample_division
    ):
        """No synthetic website is invented when AI lookup is disabled.

        The generator previously fell back to a synthetic
        ``/division/{ocdid}`` address on an external domain, which is not the
        jurisdiction's website. An unresolved site must stay None.
        """
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division,
            uuid=jur_generator.uuid,
            classification="government",
        )

        assert jurisdiction.url is None

        # Division provenance still belongs in sourcing, not in the url field.
        sourcing_urls = [
            str(source.source_url) for source in jurisdiction.sourcing.sources.values()
        ]
        assert any(
            u.startswith("https://github.com/openstates/jurisdictions/")
            for u in sourcing_urls
        )
        assert not any("opencivicdata.org" in u for u in sourcing_urls)

    def test_generate_with_different_classifications(
        self, jur_generator, sample_division
    ):
        """Should generate jurisdictions with different classifications."""
        for classification in ["government", "transit_authority", "school_system"]:
            jurisdiction = jur_generator.generate_jurisdiction(
                division=sample_division,
                uuid=jur_generator.uuid,
                classification=classification,
            )
            assert jurisdiction.classification == classification

    def test_generate_requires_division(self, jur_generator):
        """Should raise ValueError if Division is missing."""
        with pytest.raises(ValueError, match="Division object or ocdid is missing"):
            jur_generator.generate_jurisdiction(division=None, uuid=jur_generator.uuid)

    def test_generate_requires_division_ocdid(self, jur_generator):
        """Should raise ValueError if Division OCD ID is missing."""
        bad_division = Division(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            ocdid="ocd-division/country:us/state:ca/place:seattle",  # Provide valid ocdid first
            country="us",
            display_name="Test",
            geometries=[],
            jurisdiction_id="ocd-jurisdiction/country:us/state:ca/place:seattle/government",
        )
        # Assignment is validated, so copy without validation to build the bad state
        bad_division = bad_division.model_copy(update={"ocdid": None})
        with pytest.raises(ValueError):
            jur_generator.generate_jurisdiction(
                division=bad_division, uuid=jur_generator.uuid
            )

    def test_generated_jurisdiction_sourcing(self, jur_generator, sample_division):
        """Generated Jurisdiction should have sourcing information."""
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division, uuid=jur_generator.uuid
        )

        [source] = jurisdiction.sourcing.sources_for("ocdid")
        assert jurisdiction.sourcing.sources_for("name") == [source]
        assert jurisdiction.sourcing.sources_for("administrative_levels") == [source]
        assert source.source_type == SourceType.HUMAN

    def test_generated_jurisdiction_timestamps(self, jur_generator, sample_division):
        """Generated Jurisdiction should have valid timestamps."""
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division, uuid=jur_generator.uuid
        )

        assert jurisdiction.accurate_asof is not None
        assert jurisdiction.updated_at is not None
        assert isinstance(jurisdiction.accurate_asof, datetime)
        assert isinstance(jurisdiction.updated_at, datetime)

    def test_generated_jurisdiction_metadata_urls(self, jur_generator, sample_division):
        """Generated Jurisdiction metadata should have urls field."""
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division, uuid=jur_generator.uuid
        )

        assert jurisdiction.metadata is not None
        assert hasattr(jurisdiction.metadata, "urls")
        assert isinstance(jurisdiction.metadata.urls, list)


# ============================================================================
# TEST: JURISDICTION EXISTENCE CHECKING
# ============================================================================


def test_generated_jurisdiction_takes_its_organizations_from_the_resolver(
    monkeypatch, jur_generator, sample_division
):
    import src.init_migration.generate_jurisdiction as generator
    from src.models.organization import Organization

    seen: list[str] = []

    def fake_resolver(jurisdiction_ocdid: str) -> list[Organization]:
        seen.append(jurisdiction_ocdid)
        return [Organization(created_at=CREATED_AT, name="Seattle City Council", classification="legislature")]

    monkeypatch.setattr(generator, "resolve_organizations", fake_resolver)
    jurisdiction = jur_generator.generate_jurisdiction(
        division=sample_division, uuid=jur_generator.uuid
    )
    assert seen == [jurisdiction.ocdid]
    assert [org.name for org in jurisdiction.organizations] == ["Seattle City Council"]


class TestJurisdictionExistence:
    """Tests for _jurisdiction_exists and related methods."""

    def test_jurisdiction_exists_returns_bool(self, jur_generator):
        """_jurisdiction_exists should return boolean."""
        result = jur_generator._jurisdiction_exists(
            "ocd-jurisdiction/country:us/state:ca/place:seattle/government"
        )
        assert isinstance(result, bool)

    def test_jurisdiction_exists_handles_invalid_ocdid(self, jur_generator):
        """_jurisdiction_exists should handle invalid OCD IDs gracefully."""
        result = jur_generator._jurisdiction_exists("invalid-ocdid")
        assert isinstance(result, bool)


# ============================================================================
# TEST: YAML SERIALIZATION
# ============================================================================


class TestDumpJurisdiction:
    """Tests for dump_jurisdiction method."""

    def test_dump_jurisdiction_creates_file(
        self, jur_generator, sample_division, tmp_path
    ):
        """dump_jurisdiction should create a YAML file."""
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division, uuid=jur_generator.uuid
        )
        jur_generator.jurisdiction = jurisdiction

        output_dir = tmp_path / "jurisdictions"
        output_path = jur_generator.dump_jurisdiction(output_dir=output_dir)

        assert output_path.exists()
        assert output_path.suffix == ".yaml"
        # The file should be created in a subdirectory structure (state/local/)
        assert "jurisdictions" in str(output_path)

    def test_dump_jurisdiction_file_contains_valid_yaml(
        self, jur_generator, sample_division, tmp_path
    ):
        """Dumped YAML file should contain valid YAML and Jurisdiction data."""
        jurisdiction = jur_generator.generate_jurisdiction(
            division=sample_division, uuid=jur_generator.uuid
        )
        jur_generator.jurisdiction = jurisdiction

        output_dir = tmp_path / "jurisdictions"
        output_path = jur_generator.dump_jurisdiction(output_dir=output_dir)

        # Use YamlManager to read and validate YAML
        yaml_mgr = YamlManager(base_path=output_dir)
        data = yaml_mgr.read(output_path)

        assert isinstance(data, dict)
        assert data.get("ocdid") == jurisdiction.ocdid
        assert data.get("name") == jurisdiction.name
        assert data.get("classification") == jurisdiction.classification

    def test_dump_jurisdiction_requires_generated_jurisdiction(
        self, jur_generator, tmp_path
    ):
        """dump_jurisdiction should raise error if jurisdiction not generated."""
        # JurGenerator without a generated jurisdiction
        with pytest.raises(ValueError, match="Jurisdiction object does not exist"):
            jur_generator.dump_jurisdiction(output_dir=tmp_path)


# ============================================================================
# TEST: INTEGRATION SCENARIOS
# ============================================================================


class TestJurisdictionGenerationIntegration:
    """Integration tests for full jurisdiction generation workflow."""

    def test_full_workflow_division_to_jurisdiction(
        self, sample_generator_request, sample_division, tmp_path
    ):
        """Should complete full workflow: create generator, generate jurisdiction, dump file."""
        # Create generator
        jur_gen = JurGenerator(req=sample_generator_request, division=sample_division)

        # Generate jurisdiction
        jurisdiction = jur_gen.generate_jurisdiction(
            division=sample_division, uuid=jur_gen.uuid, classification="government"
        )

        # Dump to file
        output_dir = tmp_path / "jurisdictions"
        output_path = jur_gen.dump_jurisdiction(output_dir=output_dir)

        # Verify result
        assert output_path.exists()
        assert jurisdiction.ocdid is not None
        assert jurisdiction.name is not None

    def test_multiple_classifications_generate_distinct_jurisdictions(
        self, sample_generator_request, sample_division, tmp_path
    ):
        """Should generate distinct jurisdictions for different classifications."""
        classifications = ["government", "transit_authority", "school_system"]
        jurisdictions = []

        for classification in classifications:
            jur_gen = JurGenerator(req=sample_generator_request)
            jurisdiction = jur_gen.generate_jurisdiction(
                division=sample_division,
                uuid=jur_gen.uuid,
                classification=classification,
            )
            jurisdictions.append(jurisdiction)

        # All should have different OCD IDs (due to different classifications)
        ocdids = [j.ocdid for j in jurisdictions]
        assert len(set(ocdids)) == len(ocdids)  # All unique

        # All should have the same base but different classification
        for jur in jurisdictions:
            assert "place:seattle" in jur.ocdid


def test_generate_jurisdiction_reuses_existing_ocdid(
    tmp_path,
    monkeypatch,
    sample_generator_request,
    sample_division,
):
    """An existing Jurisdiction OCD ID should be reused instead of duplicated."""
    import yaml

    monkeypatch.chdir(tmp_path)

    jurisdiction_ocdid = (
        "ocd-jurisdiction/country:us/state:ca/place:seattle/government"
    )

    existing = Jurisdiction(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        id=uuid5(NAMESPACE_URL, "existing-seattle-jurisdiction"),
        ocdid=jurisdiction_ocdid,
        name="Existing Seattle Government",
        url="https://example.com",
        classification="government",
        metadata={"urls": []},
    )

    jur_dir = tmp_path / "jurisdictions" / "ca" / "local"
    jur_dir.mkdir(parents=True)
    existing_path = jur_dir / "existing_seattle.yaml"
    existing_path.write_text(
        yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
    )

    jur_gen = JurGenerator(
        req=sample_generator_request,
        division=sample_division,
    )

    result = jur_gen.generate_jurisdiction(
        division=sample_division,
        uuid=jur_gen.uuid,
        classification="government",
    )
    output_path = jur_gen.dump_jurisdiction(output_dir=tmp_path)

    assert result.id == existing.id
    assert result.ocdid == jurisdiction_ocdid
    assert result.name == "Existing Seattle Government"
    assert output_path.resolve() == existing_path.resolve()
    assert len(list(jur_dir.glob("*.yaml"))) == 1


def test_generate_jurisdiction_reuses_existing_under_configured_output_root(
    tmp_path,
    monkeypatch,
    sample_generator_request,
    sample_division,
):
    """Reuse must search the configured output root, not the process CWD.

    A run whose output root is not the working directory would otherwise miss
    its own previous output and write a second file for the same OCD ID.
    """
    import yaml

    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)

    output_root = tmp_path / "generated"
    jurisdiction_ocdid = (
        "ocd-jurisdiction/country:us/state:ca/place:seattle/government"
    )

    existing = Jurisdiction(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        id=uuid5(NAMESPACE_URL, "existing-seattle-jurisdiction"),
        ocdid=jurisdiction_ocdid,
        name="Existing Seattle Government",
        url="https://example.com",
        classification="government",
        metadata={"urls": []},
    )

    jur_dir = output_root / "jurisdictions" / "ca" / "local"
    jur_dir.mkdir(parents=True)
    existing_path = jur_dir / "existing_seattle.yaml"
    existing_path.write_text(
        yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
    )

    jur_gen = JurGenerator(
        req=sample_generator_request,
        division=sample_division,
        output_root=output_root,
    )

    result = jur_gen.generate_jurisdiction(
        division=sample_division,
        uuid=jur_gen.uuid,
        classification="government",
    )
    output_path = jur_gen.dump_jurisdiction()

    assert result.id == existing.id
    assert output_path.resolve() == existing_path.resolve()
    assert len(list(jur_dir.glob("*.yaml"))) == 1


def test_generate_jurisdiction_reuses_existing_outside_local_dir(
    tmp_path,
    sample_generator_request,
    sample_division,
):
    """Reuse must find the OCD ID wherever in the state tree it was written.

    Earlier runs left Jurisdictions directly under the state directory, so a
    search limited to `local/` would duplicate them.
    """
    import yaml

    output_root = tmp_path / "generated"
    jurisdiction_ocdid = (
        "ocd-jurisdiction/country:us/state:ca/place:seattle/government"
    )

    existing = Jurisdiction(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
        id=uuid5(NAMESPACE_URL, "state-level-seattle-jurisdiction"),
        ocdid=jurisdiction_ocdid,
        name="Existing Seattle Government",
        url="https://example.com",
        classification="government",
        metadata={"urls": []},
    )

    state_dir = output_root / "jurisdictions" / "ca"
    state_dir.mkdir(parents=True)
    existing_path = state_dir / "california_seattle.yaml"
    existing_path.write_text(
        yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
    )

    jur_gen = JurGenerator(
        req=sample_generator_request,
        division=sample_division,
        output_root=output_root,
    )

    result = jur_gen.generate_jurisdiction(
        division=sample_division,
        uuid=jur_gen.uuid,
        classification="government",
    )
    output_path = jur_gen.dump_jurisdiction()

    assert result.id == existing.id
    assert output_path.resolve() == existing_path.resolve()
    assert not (output_root / "jurisdictions" / "ca" / "local").exists()


def test_duplicate_existing_jurisdiction_ocdid_fails_closed(
    tmp_path,
    sample_generator_request,
    sample_division,
):
    """Two files carrying one Jurisdiction OCD ID must not be silently reused.

    Picking one arbitrarily would leave the duplicate in place, so the run
    stops instead and the conflict gets resolved in the data.
    """
    import yaml

    output_root = tmp_path / "generated"
    jurisdiction_ocdid = (
        "ocd-jurisdiction/country:us/state:ca/place:seattle/government"
    )

    jur_dir = output_root / "jurisdictions" / "ca" / "local"
    jur_dir.mkdir(parents=True)

    for suffix in ("one", "two"):
        existing = Jurisdiction(accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF, 
            id=uuid5(NAMESPACE_URL, f"duplicate-jurisdiction-{suffix}"),
            ocdid=jurisdiction_ocdid,
            name=f"Seattle {suffix}",
            url="https://example.com",
            classification="government",
            metadata={"urls": []},
        )
        (jur_dir / f"{suffix}.yaml").write_text(
            yaml.safe_dump(existing.model_dump(mode="json"), sort_keys=False)
        )

    jur_gen = JurGenerator(
        req=sample_generator_request,
        division=sample_division,
        output_root=output_root,
    )

    with pytest.raises(ValueError, match="Duplicate Jurisdiction OCDID"):
        jur_gen.generate_jurisdiction(
            division=sample_division,
            uuid=jur_gen.uuid,
            classification="government",
        )
