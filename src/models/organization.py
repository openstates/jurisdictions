"""Organizations and legislative sessions as this pipeline writes them.

Unknown keys are rejected, and an Organization's sourcing may cite only the
identifiers, posts, sessions, and relationships it has.
"""

from datetime import datetime

from pydantic import ConfigDict, model_validator

from civic_schemas import organization
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.ocdid import OCDIdStr
from civic_schemas.shared.source import missing_item_citations
from src.models.post import Post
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


class LegislativeSession(organization.LegislativeSession):
    model_config = ConfigDict(extra="forbid")

    identifiers: Identifiers | None = narrowed(
        organization.LegislativeSession, "identifiers", default=None
    )


class Organization(PipelineRecord, organization.Organization):
    """An Organization as this pipeline writes it; it requires created_at."""

    model_config = FORBID_EXTRA

    created_at: CivicDateTime = created_at_field()
    updated_at: datetime = updated_at_field()
    jurisdiction_id: OCDIdStr | None = narrowed(
        organization.Organization, "jurisdiction_id", default=None
    )
    image: Image | None = narrowed(organization.Organization, "image", default=None)
    identifiers: Identifiers | None = identifiers_field(organization.Organization)
    contact_details: list[ContactDetail] = narrowed(
        organization.Organization, "contact_details", default_factory=list
    )
    posts: list[Post] | None = narrowed(
        organization.Organization, "posts", default=None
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
        children = [
            *(self.posts or []),
            *self.legislative_sessions,
            *self.relationships,
        ]
        if all(child.id is not None for child in children):
            self.check_citations()
        return self

    def check_citations(self) -> None:
        """Raise ValueError for a citation of an identifier or post this organization lacks."""
        missing = missing_item_citations(
            self.sourcing,
            "identifiers",
            {
                (identifier.authority, identifier.id_type)
                for identifier in self.identifiers or []
            },
        )
        missing += missing_item_citations(
            self.sourcing, "posts", {(str(post.id),) for post in self.posts or []}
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
