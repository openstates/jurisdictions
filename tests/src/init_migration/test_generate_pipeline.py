import polars as pl

from src.init_migration.generate_pipeline import GeneratePipeline


def _pipeline_with_rows(rows):
    pipeline = GeneratePipeline.__new__(GeneratePipeline)
    pipeline.validation_df = pl.DataFrame(rows)
    return pipeline


def test_place_exact_match_prefers_single_active_funcstat():
    pipeline = _pipeline_with_rows(
        [
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "mesquite",
                "FUNCSTAT": "A",
                "GEOID": "4847892",
            },
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "mesquite",
                "FUNCSTAT": "S",
                "GEOID": "4847898",
            },
        ]
    )

    matches = pipeline.find_matches("ocd-division/country:us/state:tx/place:mesquite")

    assert matches.height == 1
    assert matches["GEOID"].to_list() == ["4847892"]
    assert matches["FUNCSTAT"].to_list() == ["A"]


def test_place_exact_match_preserves_ambiguity_with_multiple_active_rows():
    pipeline = _pipeline_with_rows(
        [
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "example",
                "FUNCSTAT": "A",
                "GEOID": "4800001",
            },
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "example",
                "FUNCSTAT": "A",
                "GEOID": "4800002",
            },
            {
                "STATEFP": "48",
                "layer": "tl_2025_48_place",
                "normalized_place_name": "example",
                "FUNCSTAT": "S",
                "GEOID": "4800003",
            },
        ]
    )

    matches = pipeline.find_matches("ocd-division/country:us/state:tx/place:example")

    assert matches.height == 3


def test_pipeline_uses_passed_validation_frame_without_reading_csvs(monkeypatch):
    """A frame passed in is used as-is; the CSV paths in the request are not read."""
    from uuid import uuid4

    from src.init_migration.pipeline_models import GeneratorReq, OCDidIngestResp
    from src.models.ocdid import OCDIdParsed

    def fail_read_csv(*args, **kwargs):
        raise AssertionError("validation CSV should not be read")

    monkeypatch.setattr(pl, "read_csv", fail_read_csv)
    validation_df = pl.DataFrame({"normalized_place_name": ["seattle"]})
    ocdid = "ocd-division/country:us/state:wa/place:seattle"
    req = GeneratorReq(
        data=OCDidIngestResp(
            uuid=uuid4(), ocdid=OCDIdParsed.parse_ocdid(ocdid), raw_record={}
        ),
        validation_data_division_filepath="missing_divisions.csv",
        validation_data_states_filepath="missing_states.csv",
        validation_data_counties_filepath="missing_counties.csv",
    )

    pipeline = GeneratePipeline(req, validation_df=validation_df)

    assert pipeline.validation_df is validation_df
