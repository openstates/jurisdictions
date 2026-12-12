"""Posts and terms as this pipeline writes them: unknown keys are rejected."""

from pydantic import ConfigDict

from civic_schemas import post
from src.models.shared.contact import ContactDetail, Link
from src.models.shared.fields import narrowed
from src.models.shared.identifiers import Identifiers


class Term(post.Term):
    model_config = ConfigDict(extra="forbid")


class Post(post.Post):
    model_config = ConfigDict(extra="forbid")

    contact_details: list[ContactDetail] = narrowed(
        post.Post, "contact_details", default_factory=list
    )
    links: list[Link] = narrowed(post.Post, "links", default_factory=list)
    term: Term | None = narrowed(post.Post, "term", default=None)
    identifiers: Identifiers | None = narrowed(post.Post, "identifiers", default=None)
