"""Divisions as this pipeline writes them, and their YAML files."""

import logging
from datetime import datetime
from pathlib import Path

import yaml
from pydantic import ConfigDict, model_validator

from civic_schemas import division
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.identifiers import find_identifier
from civic_schemas.shared.ocdid import OCDIdStr
from civic_schemas.shared.source import missing_item_citations
from src.models.shared.fields import narrowed
from src.models.shared.identifiers import Identifiers
from src.models.shared.record import (
    FORBID_EXTRA,
    PipelineRecord,
    created_at_field,
    identifiers_field,
    reviews_field,
    sourcing_field,
    updated_at_field,
)
from src.models.shared.relationship import Relationship
from src.models.shared.review import Review
from src.models.shared.source import Sourcing

logger = logging.getLogger(__name__)

PROJECT_PATH = "divisions/"


class Centroid(division.Centroid):
    model_config = ConfigDict(extra="forbid")


class Extent(division.Extent):
    model_config = ConfigDict(extra="forbid")


class Boundary(division.Boundary):
    model_config = ConfigDict(extra="forbid")

    centroid: Centroid | None = None
    extent: Extent | None = None


class Geometry(division.Geometry):
    model_config = ConfigDict(extra="forbid")

    boundary: Boundary = narrowed(division.Geometry, "boundary")


class Population(division.Population):
    model_config = ConfigDict(extra="forbid")


class DivisionMetadata(division.DivisionMetadata):
    """Division metadata: any keys are allowed; ``population`` is strict."""

    population: Population | None = narrowed(
        division.DivisionMetadata, "population", default=None
    )


class Division(PipelineRecord, division.Division):
    """A Division as this pipeline writes it.

    It requires an ocdid, country, accurate_asof, and created_at. A
    Division with a ``census`` / ``geoid`` identifier also requires its
    ``census`` / ``mtfcc``: the TIGER/Line feature class code of the
    Census geography it was built from. A Division file holds geometry
    from a single Census series: its
    geometries are parts of one boundary and share one validity window.
    Boundary history is kept by versioning files across runs, not on the
    record.
    """

    model_config = FORBID_EXTRA

    ocdid: OCDIdStr = narrowed(division.Division, "ocdid")
    country: str = narrowed(division.Division, "country")
    accurate_asof: CivicDateTime = narrowed(division.Division, "accurate_asof")
    created_at: CivicDateTime = created_at_field()
    updated_at: datetime = updated_at_field()
    geometries: list[Geometry] = narrowed(
        division.Division, "geometries", default_factory=list
    )
    identifiers: Identifiers | None = identifiers_field(division.Division)
    jurisdiction_id: OCDIdStr | None = narrowed(
        division.Division, "jurisdiction_id", default=None
    )
    relationships: list[Relationship] = narrowed(
        division.Division, "relationships", default_factory=list
    )
    metadata: DivisionMetadata | None = narrowed(
        division.Division, "metadata", default=None
    )
    sourcing: Sourcing = sourcing_field()
    reviews: list[Review] = reviews_field()

    @model_validator(mode="after")
    def check_series_and_citations(self) -> "Division":
        windows = {(g.valid_from, g.valid_to) for g in self.geometries or []}
        if len(windows) > 1:
            raise ValueError(
                "geometries must come from one series and share one validity "
                "window; boundary history belongs in versioned files"
            )
        identifiers = self.identifiers
        if (
            identifiers is not None
            and identifiers.get("geoid", "census") is not None
            and identifiers.get("mtfcc", "census") is None
        ):
            raise ValueError("a Division with a census geoid needs its census mtfcc")
        missing = missing_item_citations(
            self.sourcing,
            "identifiers",
            {
                (identifier.authority, identifier.id_type)
                for identifier in self.identifiers or []
            },
        )
        missing += missing_item_citations(self.sourcing, "geometries", set())
        missing += missing_item_citations(
            self.sourcing,
            "relationships",
            {(str(relationship.id),) for relationship in self.relationships},
        )
        if missing:
            raise ValueError(
                f"Sourcing cites items this Division does not have: {', '.join(missing)}"
            )
        return self

    @classmethod
    def load_division(cls, filepath: str | Path) -> "Division":
        try:
            data = yaml.safe_load(Path(filepath).read_text())
            return cls(**data)
        except Exception as error:
            logger.exception(
                "Failed to load division object",
                extra={"filepath": str(filepath)},
            )
            raise ValueError("Failed to load division. Check filepath") from error

    def dump_division(self, base_dir: str | Path = PROJECT_PATH):
        geoid = find_identifier(self.identifiers, "geoid", "census")
        if not geoid:
            raise ValueError(
                "A census geoid identifier is required to store a division object."
            )
        base_path = Path(base_dir)
        base_path.mkdir(parents=True, exist_ok=True)
        filepath = base_path / f"{self.display_name}_{geoid}_{self.id}.yaml"
        data = self.model_dump(exclude_none=False, mode="json")
        with open(filepath, "w") as f:
            yaml.safe_dump(data, f, sort_keys=False)
        return filepath

    def flatten(self) -> dict:
        """A method for converting a nested Division object, to a flat record(s) in LongTidy format for export to csv."""
        raise NotImplementedError

    def to_csv(self, include_children: bool = True) -> str:
        """A method to export the flattend record(s) to .csv"""
        raise NotImplementedError
