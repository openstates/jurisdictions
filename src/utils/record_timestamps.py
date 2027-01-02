"""Carry a record's timestamps forward from the version already on disk.

A regenerated record is the same record as the one it replaces: it keeps
``created_at``, and keeps ``updated_at`` unless its content changed.
"""

from __future__ import annotations

from civic_schemas.shared.record import TIMESTAMP_FIELDS
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction


def record_content(record: Division | Jurisdiction) -> dict:
    """The record as data, without the fields a re-check changes on its own.

    Record timestamps and each source's ``retrieval_date`` move whenever a
    newer snapshot confirms the same facts, so they are not content.
    """
    data = record.model_dump(mode="json", exclude=set(TIMESTAMP_FIELDS))
    for source in data.get("sourcing", {}).get("sources", {}).values():
        source.pop("retrieval_date", None)
    return data


def carry_timestamps[R: (Division, Jurisdiction)](record: R, prior: R | None) -> R:
    """Keep ``prior``'s ``created_at``, and its ``updated_at`` when the content is unchanged."""
    if prior is None:
        return record
    update = {"created_at": prior.created_at}
    if record_content(record) == record_content(prior):
        update["updated_at"] = prior.updated_at
    return record.model_copy(update=update)
