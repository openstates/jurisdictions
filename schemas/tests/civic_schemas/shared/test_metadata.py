from civic_schemas.division import DivisionMetadata
from civic_schemas.jurisdiction import JurisdictionMetadata
from civic_schemas.shared.metadata import Metadata


def test_metadata_accepts_arbitrary_keys() -> None:
    metadata = Metadata.model_validate({"meeting_schedule": "1st Tuesday"})

    assert metadata.model_extra == {"meeting_schedule": "1st Tuesday"}
    assert Metadata.model_validate(metadata.model_dump()) == metadata


def test_typed_record_metadata_extends_the_shared_class() -> None:
    assert issubclass(DivisionMetadata, Metadata)
    assert issubclass(JurisdictionMetadata, Metadata)


def test_typed_metadata_keeps_extra_keys() -> None:
    metadata = DivisionMetadata.model_validate(
        {"population": {"value": 7075}, "note": "from the city"}
    )

    assert metadata.population.value == 7075
    assert metadata.model_extra == {"note": "from the city"}
