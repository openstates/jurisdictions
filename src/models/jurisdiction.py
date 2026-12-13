"""Jurisdictions as this pipeline writes them, and their YAML files."""

import logging
from datetime import datetime
from pathlib import Path

import yaml
from pydantic import ConfigDict, Field, model_validator

from civic_schemas import jurisdiction
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.ocdid import OCDIdStr
from civic_schemas.shared.source import missing_item_citations
from src.models.organization import Organization
from src.models.shared.contact import ContactDetail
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

PROJECT_PATH = "jurisdictions/"


class URLObject(jurisdiction.URLObject):
    model_config = ConfigDict(extra="forbid")


class JurisdictionMetadata(jurisdiction.JurisdictionMetadata):
    urls: list[URLObject] = narrowed(
        jurisdiction.JurisdictionMetadata, "urls", default_factory=list
    )


class Jurisdiction(PipelineRecord, jurisdiction.Jurisdiction):
    """A Jurisdiction as this pipeline writes it.

    It requires an ocdid, classification, accurate_asof, and created_at.
    An organization's parent_id must name another organization of this
    Jurisdiction. Its sourcing may cite only the identifiers and
    relationships it has; each Organization is cited in its own sourcing.
    """

    model_config = FORBID_EXTRA

    ocdid: OCDIdStr = narrowed(jurisdiction.Jurisdiction, "ocdid")
    classification: jurisdiction.ClassificationEnum = narrowed(
        jurisdiction.Jurisdiction, "classification"
    )
    accurate_asof: CivicDateTime = narrowed(jurisdiction.Jurisdiction, "accurate_asof")
    created_at: CivicDateTime = created_at_field()
    updated_at: datetime = updated_at_field()
    contact_details: list[ContactDetail] = narrowed(
        jurisdiction.Jurisdiction, "contact_details", default_factory=list
    )
    identifiers: Identifiers | None = identifiers_field(jurisdiction.Jurisdiction)
    feature_flags: list[str] = Field(
        default_factory=list,
        description="The eligible top-level fields (url, metadata, sourcing, organizations, governing_charter, identifiers) this record has had populated since it was first written, sorted. Flags are never removed, so validation fails a record that loses a flagged field instead of the data silently regressing.",
    )
    organizations: list[Organization] = narrowed(
        jurisdiction.Jurisdiction, "organizations", default_factory=list
    )
    relationships: list[Relationship] = narrowed(
        jurisdiction.Jurisdiction, "relationships", default_factory=list
    )
    metadata: JurisdictionMetadata | None = narrowed(
        jurisdiction.Jurisdiction, "metadata", default=None
    )
    sourcing: Sourcing = sourcing_field()
    reviews: list[Review] = reviews_field()

    @model_validator(mode="after")
    def check_parents(self) -> "Jurisdiction":
        ids = {organization.id for organization in self.organizations}
        for organization in self.organizations:
            if organization.parent_id is not None and organization.parent_id not in ids:
                raise ValueError(
                    f"Organization {organization.name!r} has a parent_id that is "
                    "not an organization of this jurisdiction"
                )
        return self

    @model_validator(mode="after")
    def check_citations(self) -> "Jurisdiction":
        for organization in self.organizations or []:
            organization.check_citations()
        organization_paths = [
            path
            for path in self.sourcing.fields
            if path == "organizations" or path.startswith("organizations.")
        ]
        if organization_paths:
            raise ValueError(
                "Cite an organization in its own sourcing, not the Jurisdiction's: "
                f"{', '.join(organization_paths)}"
            )
        missing = missing_item_citations(
            self.sourcing,
            "identifiers",
            {
                (identifier.authority, identifier.id_type)
                for identifier in self.identifiers or []
            },
        )
        missing += missing_item_citations(
            self.sourcing,
            "relationships",
            {(str(relationship.id),) for relationship in self.relationships},
        )
        if missing:
            raise ValueError(
                f"Sourcing cites items this Jurisdiction does not have: {', '.join(missing)}"
            )
        return self

    @classmethod
    def load_jurisdiction(cls, filepath: str | Path) -> "Jurisdiction":
        try:
            data = yaml.safe_load(Path(filepath).read_text())
            return cls(**data)
        except Exception as error:
            logger.exception(
                "Failed to load jurisdiction object",
                extra={"filepath": str(filepath)},
            )
            raise ValueError("Failed to load jurisdiction. Check filepath") from error

    def dump_jurisdiction(self, base_dir: str | Path = PROJECT_PATH):
        base_path = Path(base_dir)
        base_path.mkdir(parents=True, exist_ok=True)
        filepath = base_path / f"{self.name}_{self.id}.yaml"
        data = self.model_dump(exclude_none=False, mode="json")
        with open(filepath, "w") as f:
            yaml.safe_dump(data, f, sort_keys=False)
        return filepath

    def flatten(self) -> dict:
        """A method for converting a nested Jurisdiction object, to a flat record(s) in LongTidy format for export to csv."""
        raise NotImplementedError

    def to_csv(self) -> str:
        """A method to export the flattend record(s) to .csv"""
        raise NotImplementedError
