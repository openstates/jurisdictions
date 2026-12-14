"""Construct canonical Division and Jurisdiction models from verified pipeline data.

This stage is deliberately offline. It consumes already-normalized,
already-resolved, canonically-verified records and performs no acquisition,
lookup, or network validation.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from civic_schemas.jurisdiction import ClassificationEnum
from civic_schemas.shared.ocdid import OCDIdParsed
from src.admin_levels import governing_level
from src.models.division import (
    Boundary,
    Division,
    Geometry,
)
from src.models.jurisdiction import Jurisdiction
from src.models.shared.identifiers import Identifier
from src.models.shared.source import Source, Sourcing
from src.normalize_government import GovernmentRecord, GovernmentType
from src.ocdid_rule_engine import derive_jurisdiction_candidate
from src.ocdid_validation import (
    OCDIDValidationResult,
    OCDIDValidationStatus,
)
from src.organizations import resolve_organizations
from src.resolve_government import CensusDivisionRecord
from src.sources.census_tiger import series_asof
from src.utils.feature_flags import compute_feature_flags, merge_feature_flags


class CanonicalModels(BaseModel):
    """Canonical records produced for one verified government/division pair."""

    model_config = ConfigDict(frozen=True)

    division: Division
    jurisdiction: Jurisdiction


_JURISDICTION_CLASSIFICATION = {
    GovernmentType.STATE: ClassificationEnum.GOVERNMENT,
    GovernmentType.COUNTY: ClassificationEnum.GOVERNMENT,
    GovernmentType.MUNICIPAL: ClassificationEnum.GOVERNMENT,
    GovernmentType.TOWNSHIP_MCD: ClassificationEnum.GOVERNMENT,
    GovernmentType.SCHOOL_DISTRICT: ClassificationEnum.SCHOOL_SYSTEM,
}


def _require_verified_ocdid(validation: OCDIDValidationResult) -> str:
    if validation.status is not OCDIDValidationStatus.VERIFIED:
        raise ValueError("canonical model construction requires a VERIFIED OCDID")
    if validation.canonical_ocdid is None:
        raise ValueError("verified OCDID result requires canonical_ocdid")

    parsed = OCDIdParsed.parse_ocdid(validation.canonical_ocdid)
    if parsed.type != "ocd-division":
        raise ValueError("canonical Division construction requires an ocd-division ID")

    return validation.canonical_ocdid


def _cite(source: Source, paths: list[str]) -> Sourcing:
    """Cite one source for each of ``paths``."""
    sourcing = Sourcing()
    for path in paths:
        sourcing.add(path, source)
    return sourcing


def _source_observation_time(source: Source, *, label: str):
    """Return a stable timestamp carried by the source snapshot."""
    observed_at = source.retrieval_date or source.publication_date
    if observed_at is None:
        raise ValueError(
            f"{label} requires retrieval_date or publication_date for deterministic output"
        )
    return observed_at


RECORD_TIMESTAMPS = {"accurate_asof", "created_at", "updated_at", "deleted_at"}


def _content(record: Division | Jurisdiction) -> dict:
    """The record as data, without the fields a re-check changes on its own.

    Record timestamps and each source's ``retrieval_date`` move whenever a
    newer snapshot confirms the same facts, so they are not content.
    """
    data = record.model_dump(mode="json", exclude=RECORD_TIMESTAMPS)
    for source in data.get("sourcing", {}).get("sources", {}).values():
        source.pop("retrieval_date", None)
    return data


def _carry_timestamps[R: (Division, Jurisdiction)](record: R, prior: R | None) -> R:
    """Keep ``prior``'s ``created_at``, and its ``updated_at`` when the content is unchanged."""
    if prior is None:
        return record
    update = {"created_at": prior.created_at}
    if _content(record) == _content(prior):
        update["updated_at"] = prior.updated_at
    return record.model_copy(update=update)


COUNTY_ID_TYPES = ("countyfp", "county_names")


def _division_identifiers(
    division: CensusDivisionRecord,
) -> list[Identifier]:
    counties = division.counties
    values: list[tuple[str, str, str | None]] = [
        ("census", "geoid", division.geoid),
        ("census", "geoidfq", division.geoidfq),
        ("census", "statefp", division.state_fips),
        *(("census", "countyfp", code) for code in (counties.countyfp if counties else [])),
        *(("census", "county_names", name) for name in (counties.names if counties else [])),
        ("census", "placefp", division.place_fips),
        ("census", "cousubfp", division.cousub_fips),
        ("nces", "lea", division.lea),
        ("census", "lsad", division.lsad),
        ("census", "classfp", division.classfp),
        ("census", "mtfcc", division.mtfcc),
        ("census", "funcstat", division.funcstat),
    ]

    return [
        Identifier(
            authority=authority,
            id_type=id_type,
            value=value,
        )
        for authority, id_type, value in values
        if value is not None
    ]


def _other_division_names(
    division: CensusDivisionRecord,
    *,
    display_name: str,
) -> list[str]:
    names: list[str] = []
    for value in (division.name, division.namelsad):
        if value and value != display_name and value not in names:
            names.append(value)
    return names


def build_division(
    *,
    division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
) -> Division:
    """Build a canonical Division from resolved geography and verified OCD identity."""
    canonical_ocdid = _require_verified_ocdid(validation)
    parsed = OCDIdParsed.parse_ocdid(canonical_ocdid)
    identifiers = _division_identifiers(division)
    display_name = validation.canonical_name or division.name

    release = division.geometry_source.release
    geometry = Geometry(
        valid_from=series_asof(release) if release else None,
        boundary=Boundary(),
        url=division.geometry_url,
    )

    sourcing = _cite(
        division.geometry_source,
        [
            "display_name",
            *dict.fromkeys(
                f"identifiers.{identifier.authority}.{identifier.id_type}"
                for identifier in identifiers
                if identifier.id_type not in COUNTY_ID_TYPES
            ),
            "geometries",
        ],
    )
    if division.counties is not None:
        sourcing.add("identifiers.census.countyfp", division.counties.countyfp_source)
        if division.counties.names and division.counties.names_source is not None:
            sourcing.add(
                "identifiers.census.county_names", division.counties.names_source
            )

    return Division(
        ocdid=canonical_ocdid,
        country=parsed.country,
        display_name=display_name,
        other_names=_other_division_names(
            division,
            display_name=display_name,
        ),
        geometries=[geometry],
        sourcing=sourcing,
        identifiers=identifiers,
        jurisdiction_id=None,
        accurate_asof=_source_observation_time(
            division.geometry_source,
            label="division geometry source",
        ),
        created_at=_source_observation_time(
            division.geometry_source,
            label="division geometry source",
        ),
        updated_at=_source_observation_time(
            division.geometry_source,
            label="division geometry source",
        ),
    )


def _jurisdiction_classification(
    government: GovernmentRecord,
) -> ClassificationEnum:
    try:
        return _JURISDICTION_CLASSIFICATION[government.government_type]
    except KeyError as error:
        raise ValueError(
            "no Phase 9 Jurisdiction classification for government type "
            f"{government.government_type.value!r}"
        ) from error


def build_jurisdiction(
    *,
    government: GovernmentRecord,
    division: Division,
    prior: Jurisdiction | None = None,
) -> Jurisdiction:
    """Build a canonical Jurisdiction governing one verified canonical Division.

    ``prior`` is the record already on disk for the same OCD ID, if any; its
    ``feature_flags`` carry forward so a regeneration never drops a flag, its
    ``created_at`` carries forward unchanged, and its ``updated_at`` is kept
    when the content has not changed.
    """
    observed_at = _source_observation_time(
        government.source,
        label="government source",
    )
    classification = _jurisdiction_classification(government)
    jurisdiction_candidate = derive_jurisdiction_candidate(
        division.ocdid,
        classification=classification.value,
    )
    jurisdiction_ocdid = jurisdiction_candidate.value

    jurisdiction = Jurisdiction(
        ocdid=jurisdiction_ocdid,
        administrative_levels=[governing_level(jurisdiction_ocdid)],
        organizations=resolve_organizations(jurisdiction_ocdid),
        name=government.name,
        url=government.website,
        classification=classification,
        identifiers=[
            Identifier(
                authority="census",
                id_type="gus_pid",
                value=government.census_government_id,
            )
        ],
        sourcing=_cite(
            government.source,
            [
                "administrative_levels",
                "name",
                "classification",
                "identifiers.census.gus_pid",
                "url",
            ],
        ),
        accurate_asof=observed_at,
        created_at=observed_at,
        updated_at=observed_at,
    )
    jurisdiction.feature_flags = merge_feature_flags(
        prior.feature_flags if prior is not None else None,
        compute_feature_flags(jurisdiction),
    )
    return _carry_timestamps(jurisdiction, prior)


def build_canonical_models(
    *,
    government: GovernmentRecord,
    resolved_division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
    prior_division: Division | None = None,
    prior_jurisdiction: Jurisdiction | None = None,
) -> CanonicalModels:
    """Build both canonical models for one verified pipeline record.

    ``prior_division`` and ``prior_jurisdiction`` are the records already on
    disk for the same OCD IDs, if any. Each new record keeps its prior's
    ``created_at``, and its ``updated_at`` when the content has not changed.
    """
    division = build_division(
        division=resolved_division,
        validation=validation,
    )
    jurisdiction = build_jurisdiction(
        government=government,
        division=division,
        prior=prior_jurisdiction,
    )
    sourcing = division.sourcing.model_copy(deep=True)
    sourcing.merge(_cite(government.source, ["jurisdiction_id"]))
    division = division.model_copy(
        update={"jurisdiction_id": jurisdiction.ocdid, "sourcing": sourcing}
    )
    division = _carry_timestamps(division, prior_division)
    return CanonicalModels(
        division=division,
        jurisdiction=jurisdiction,
    )


def validate_canonical_models(models: CanonicalModels) -> CanonicalModels:
    """Revalidate canonical models entirely from in-memory serialized data."""
    return CanonicalModels.model_validate(models.model_dump())
