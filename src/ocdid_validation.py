"""Validate generated OCDID candidates against the canonical OCD corpus."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from src.models.shared.source import Source
from src.normalize_government import GovernmentRecord
from src.ocdid_rule_engine import OCDIDCandidate
from src.resolve_government import CensusDivisionRecord
from src.sources.ocd_master import OCDMasterIndex
from src.sources.ocd_master_overrides import CENSUS_GEOID


class OCDIDValidationStatus(str, Enum):
    """Terminal status for canonical OCDID validation."""

    VERIFIED = "VERIFIED"
    QUARANTINED = "QUARANTINED"


class OCDIDReviewSuggestion(BaseModel):
    """A possible canonical OCDID shown only for human review."""

    model_config = ConfigDict(frozen=True)

    ocdid: str
    name: str
    score: float


class OCDIDValidationResult(BaseModel):
    """Result of validating one generated candidate against canonical OCD.

    ``canonical_geoid`` is the Census GEOID the master gives the canonical id
    (its ``census_geoid`` without the type prefix), when it gives one.
    ``aliases`` are the ids recorded as aliases of ``canonical_ocdid`` (see
    ``OCDMasterIndex.aliases_of``), and ``aliases_sources`` are the sources
    that link them. ``coterminous`` are the districts of the other legislative
    chamber with the same boundaries (see ``OCDMasterIndex.coterminous_of``),
    and ``coterminous_sources`` cite the roster that links them.
    """

    model_config = ConfigDict(frozen=True)

    status: OCDIDValidationStatus
    candidate: OCDIDCandidate
    canonical_ocdid: str | None
    canonical_name: str | None
    canonical_geoid: str | None = None
    reason: str | None = None
    review_suggestions: tuple[OCDIDReviewSuggestion, ...] = ()
    aliases: tuple[str, ...] = ()
    aliases_sources: tuple[Source, ...] = ()
    coterminous: tuple[str, ...] = ()
    coterminous_sources: tuple[Source, ...] = ()


class OCDIDReviewStatus(str, Enum):
    """Human-review state for a quarantined candidate."""

    PENDING = "pending"


class OCDIDReview(BaseModel):
    """Human-review fields carried with a quarantine record."""

    model_config = ConfigDict(frozen=True)

    status: OCDIDReviewStatus = OCDIDReviewStatus.PENDING
    decision: str | None = None
    canonical_ocdid: str | None = None
    notes: str | None = None


class OCDIDQuarantineRecord(BaseModel):
    """Self-contained review record for one unknown OCDID candidate."""

    model_config = ConfigDict(frozen=True)

    government: GovernmentRecord
    division: CensusDivisionRecord
    candidate: OCDIDCandidate
    reason: str
    nearest_master_ids: tuple[OCDIDReviewSuggestion, ...]
    review: OCDIDReview = Field(default_factory=OCDIDReview)


def _review_suggestions(
    candidate: OCDIDCandidate,
    index: OCDMasterIndex,
) -> tuple[OCDIDReviewSuggestion, ...]:
    return tuple(
        OCDIDReviewSuggestion(
            ocdid=suggestion.ocdid,
            name=suggestion.name,
            score=suggestion.score,
        )
        for suggestion in index.suggest(candidate.value)
    )


def _census_geoid(value: str) -> str | None:
    """The GEOID in a roster ``census_geoid``: ``place-4805000`` or a bare ``4808940``."""
    _, separator, geoid = value.strip().partition("-")
    return (geoid if separator else value.strip()) or None


def validate_candidate(
    candidate: OCDIDCandidate,
    index: OCDMasterIndex,
) -> OCDIDValidationResult:
    """Validate by exact membership; suggestions are review context only.

    A candidate that carries a ``census_geoid`` verifies as the roster entry
    with that ``census_geoid``; with none, it falls back to exact membership,
    and with more than one, it is quarantined.

    A candidate that is an alias verifies as the canonical id it names. A
    candidate that Open Civic Data lists as a corrected id verifies as the id
    it was corrected to. A House or Senate district that shares its boundaries with the other
    chamber's district verifies as itself and carries that district as
    ``coterminous``.
    """
    entry = None
    if candidate.census_geoid is not None:
        matches = index.by_census_geoid(candidate.census_geoid)
        if len(matches) > 1:
            return OCDIDValidationResult(
                status=OCDIDValidationStatus.QUARANTINED,
                candidate=candidate,
                canonical_ocdid=None,
                canonical_name=None,
                reason="census_geoid_not_unique",
                review_suggestions=tuple(
                    OCDIDReviewSuggestion(ocdid=match.ocdid, name=match.name, score=100.0)
                    for match in matches
                ),
            )
        entry = matches[0] if matches else None
    if entry is None:
        corrected = index.corrected(candidate.value)
        entry = index.get(corrected or candidate.value)

    if entry is None:
        return OCDIDValidationResult(
            status=OCDIDValidationStatus.QUARANTINED,
            candidate=candidate,
            canonical_ocdid=None,
            canonical_name=None,
            reason="not_in_canonical_corpus",
            review_suggestions=_review_suggestions(candidate, index),
        )

    same_as = index.same_as(entry.ocdid)
    if same_as is not None:
        entry = index.get(same_as)
        if entry is None:
            return OCDIDValidationResult(
                status=OCDIDValidationStatus.QUARANTINED,
                candidate=candidate,
                canonical_ocdid=None,
                canonical_name=None,
                reason="alias_of_unknown_id",
            )

    coterminous = index.coterminous_of(entry.ocdid)
    return OCDIDValidationResult(
        status=OCDIDValidationStatus.VERIFIED,
        candidate=candidate,
        canonical_ocdid=entry.ocdid,
        canonical_name=entry.name,
        canonical_geoid=_census_geoid(entry.attributes.get(CENSUS_GEOID, "")),
        aliases=tuple(index.aliases_of(entry.ocdid)),
        aliases_sources=tuple(index.alias_sources(entry.ocdid)),
        coterminous=tuple(coterminous),
        coterminous_sources=(index.source(),) if coterminous else (),
    )


def build_quarantine_record(
    *,
    government: GovernmentRecord,
    division: CensusDivisionRecord,
    validation: OCDIDValidationResult,
) -> OCDIDQuarantineRecord:
    """Build a self-contained review record from a quarantined validation."""
    if validation.status is not OCDIDValidationStatus.QUARANTINED:
        raise ValueError("quarantine record requires a quarantined validation result")

    if validation.reason is None:
        raise ValueError("quarantined validation result requires a reason")

    return OCDIDQuarantineRecord(
        government=government,
        division=division,
        candidate=validation.candidate,
        reason=validation.reason,
        nearest_master_ids=validation.review_suggestions,
    )
