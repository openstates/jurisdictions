"""Organizations and legislative sessions as this pipeline writes them, and their YAML files.

Unknown keys are rejected, and an Organization's sourcing may cite only the
identifiers, sessions, and relationships it has.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import ConfigDict, StringConstraints, model_validator

from civic_schemas import organization
from civic_schemas.ids import record_ocdid_pattern
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.ocdid import OCDIdStr
from civic_schemas.shared.source import missing_item_citations
from src.models.shared.contact import ContactDetail
from src.models.shared.fields import narrowed
from src.models.shared.identifiers import Identifiers
from src.models.shared.image import Image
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

#: An Organization's OCD ID. This pipeline links to an Organization only by
#: its OCD ID, never by its bare id.
OrganizationOCDId = Annotated[
    str, StringConstraints(pattern=record_ocdid_pattern("organization"))
]


class LegislativeSession(organization.LegislativeSession):
    model_config = ConfigDict(extra="forbid")

    organization_id: OrganizationOCDId | None = narrowed(
        organization.LegislativeSession, "organization_id", default=None
    )
    identifiers: Identifiers | None = narrowed(
        organization.LegislativeSession, "identifiers", default=None
    )


class Organization(PipelineRecord, organization.Organization):
    """An Organization as this pipeline writes it, one record per file.

    It requires created_at and the OCD ID of its Jurisdiction, so its id and
    its own OCD ID are always derived. It names its parent by OCD ID.
    """

    model_config = FORBID_EXTRA

    created_at: CivicDateTime = created_at_field()
    updated_at: datetime = updated_at_field()
    jurisdiction_id: OCDIdStr = narrowed(organization.Organization, "jurisdiction_id")
    parent_id: OrganizationOCDId | None = narrowed(
        organization.Organization, "parent_id", default=None
    )
    image: Image | None = narrowed(organization.Organization, "image", default=None)
    identifiers: Identifiers | None = identifiers_field(organization.Organization)
    contact_details: list[ContactDetail] = narrowed(
        organization.Organization, "contact_details", default_factory=list
    )
    legislative_sessions: list[LegislativeSession] = narrowed(
        organization.Organization, "legislative_sessions", default_factory=list
    )
    relationships: list[Relationship] = narrowed(
        organization.Organization, "relationships", default_factory=list
    )
    sourcing: Sourcing = sourcing_field()
    reviews: list[Review] = reviews_field()

    @model_validator(mode="after")
    def check_sourcing(self) -> "Organization":
        self.check_citations()
        return self

    def check_citations(self) -> None:
        """Raise ValueError for a citation of an identifier, session, or relationship this organization lacks."""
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
            "legislative_sessions",
            {(str(session.id),) for session in self.legislative_sessions},
        )
        missing += missing_item_citations(
            self.sourcing,
            "relationships",
            {(str(relationship.id),) for relationship in self.relationships},
        )
        if missing:
            raise ValueError(
                f"Sourcing cites items this Organization does not have: {', '.join(missing)}"
            )

    @classmethod
    def load_organization(cls, filepath: str | Path) -> "Organization":
        try:
            data = yaml.safe_load(Path(filepath).read_text())
            return cls(**data)
        except Exception as error:
            logger.exception(
                "Failed to load organization object",
                extra={"filepath": str(filepath)},
            )
            raise ValueError("Failed to load organization. Check filepath") from error
