"""Posts and terms as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict, model_validator

from civic_schemas import post
from civic_schemas.shared.ocdid import OCDIdStr
from src.models.shared.contact import ContactDetail, Link
from src.models.shared.fields import narrowed
from src.models.shared.identifiers import Identifiers


class Term(post.Term):
    model_config = ConfigDict(extra="forbid")


class Post(post.Post):
    """A Post as this pipeline writes it: it has a classification, and a district seat names its Division."""

    model_config = ConfigDict(extra="forbid")

    classification: post.PostClassificationEnum = narrowed(post.Post, "classification")
    division_id: OCDIdStr | None = narrowed(post.Post, "division_id", default=None)
    contact_details: list[ContactDetail] = narrowed(
        post.Post, "contact_details", default_factory=list
    )
    links: list[Link] = narrowed(post.Post, "links", default_factory=list)
    term: Term | None = narrowed(post.Post, "term", default=None)
    identifiers: Identifiers | None = narrowed(post.Post, "identifiers", default=None)

    @model_validator(mode="after")
    def check_district_division(self) -> "Post":
        if (
            self.classification is post.PostClassificationEnum.DISTRICT
            and self.division_id is None
        ):
            raise ValueError("a district post requires a division_id")
        return self
