"""Posts and terms as this pipeline writes them, and their YAML files.

Unknown keys are rejected, and a Post's sourcing may cite only the
identifiers it has.
"""

import logging
from datetime import datetime
from pathlib import Path

import yaml
from pydantic import ConfigDict, model_validator

from civic_schemas import post
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.ocdid import OCDIdStr
from civic_schemas.shared.source import missing_item_citations
from src.models.organization import OrganizationOCDId
from src.models.shared.contact import ContactDetail, Link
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
from src.models.shared.review import Review
from src.models.shared.source import Sourcing

logger = logging.getLogger(__name__)


class Term(post.Term):
    model_config = ConfigDict(extra="forbid")


class Post(PipelineRecord, post.Post):
    """A Post as this pipeline writes it, one record per file.

    It requires created_at, the OCD ID of its Organization, and a
    classification, and a district seat names its Division. Its id and OCD
    ID are always derived.
    """

    model_config = FORBID_EXTRA

    created_at: CivicDateTime = created_at_field()
    updated_at: datetime = updated_at_field()
    organization_id: OrganizationOCDId = narrowed(post.Post, "organization_id")
    classification: post.PostClassificationEnum = narrowed(post.Post, "classification")
    division_id: OCDIdStr | None = narrowed(post.Post, "division_id", default=None)
    contact_details: list[ContactDetail] = narrowed(
        post.Post, "contact_details", default_factory=list
    )
    links: list[Link] = narrowed(post.Post, "links", default_factory=list)
    term: Term | None = narrowed(post.Post, "term", default=None)
    identifiers: Identifiers | None = identifiers_field(post.Post)
    sourcing: Sourcing = sourcing_field()
    reviews: list[Review] = reviews_field()

    @model_validator(mode="after")
    def check_district_division(self) -> "Post":
        if (
            self.classification is post.PostClassificationEnum.DISTRICT
            and self.division_id is None
        ):
            raise ValueError("a district post requires a division_id")
        return self

    @model_validator(mode="after")
    def check_sourcing(self) -> "Post":
        missing = missing_item_citations(
            self.sourcing,
            "identifiers",
            {
                (identifier.authority, identifier.id_type)
                for identifier in self.identifiers or []
            },
        )
        if missing:
            raise ValueError(
                f"Sourcing cites items this Post does not have: {', '.join(missing)}"
            )
        return self

    @classmethod
    def load_post(cls, filepath: str | Path) -> "Post":
        try:
            data = yaml.safe_load(Path(filepath).read_text())
            return cls(**data)
        except Exception as error:
            logger.exception("Failed to load post object", extra={"filepath": str(filepath)})
            raise ValueError("Failed to load post. Check filepath") from error
