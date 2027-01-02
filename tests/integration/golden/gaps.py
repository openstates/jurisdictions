"""Golden data that no pipeline produces yet, each entry naming the ticket that will.

The golden files under ``tests/sample_output/`` describe the final product:
every record and field as it will be once every source is loaded and every
pipeline has run. The census pipeline is the first of those pipelines, so
some golden records and fields have no producer yet. Each ``GoldenGap``
names one, and the ticket that builds the pipeline that will fill it.

The golden comparison leaves a registered gap out of what it checks and
reports it. A gap the pipeline starts filling fails the comparison until its
entry is removed, so the registry lists only what is still missing.

A gap selects:

- a whole record: ``field`` is None;
- an identifier: ``field`` is ``identifiers.<authority>.<id_type>``, and
  selects every identifier of that authority and type;
- any other field: ``field`` is a dotted path of keys, such as
  ``relationships`` or ``metadata.urls``.

Each field gap also covers the field's citations in the record's
``sourcing``, and the sources only those citations used.
"""

from __future__ import annotations

import copy
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

IDENTIFIERS = "identifiers"


class GoldenGap(BaseModel):
    """One golden record or field no pipeline produces yet."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    file: str = Field(description="The golden file, relative to tests/sample_output.")
    field: str | None = Field(
        default=None, description="The field, or None for the whole record."
    )
    ticket: int = Field(gt=0, description="The issue that builds the producing pipeline.")
    reason: str

    @property
    def label(self) -> str:
        return f"#{self.ticket}: {self.field or 'record'}: {self.reason}"


SAUSALITO_SCHOOL_DISTRICT = (
    "divisions/test/ca/school_district/"
    "sausalito_marin_city_cc90a197-b1ee-5e7e-af04-5d1fc36ce2b6.yaml"
)

GAPS: tuple[GoldenGap, ...] = (
    GoldenGap(
        file="divisions/test/dc/anc/anc_1a_35ea0948-7d9e-595f-b616-1df3bd5c70d5.yaml",
        ticket=305,
        reason="Advisory Neighborhood Commissions come from DC GIS",
    ),
    GoldenGap(
        file=(
            "divisions/test/dc/council_district/"
            "anc_1a_district_1_c738edad-1ed5-57f7-80a3-a9ca4488cbfb.yaml"
        ),
        ticket=305,
        reason="single-member districts come from DC GIS",
    ),
    GoldenGap(
        file=(
            "divisions/test/dc/council_district/"
            "anc_1a_district_11_cf77c36f-66b6-592f-a638-9788071ecc65.yaml"
        ),
        ticket=305,
        reason="single-member districts come from DC GIS",
    ),
    GoldenGap(
        file=(
            "jurisdictions/test/dc/anc/"
            "anc_1a_government_a598df3f-3f39-55a6-bb32-fe9e77b835e2.yaml"
        ),
        ticket=305,
        reason="Advisory Neighborhood Commissions come from DC GIS",
    ),
    GoldenGap(
        file=(
            "organizations/test/dc/anc/"
            "advisory_neighborhood_commission_1a_de87d19b-59be-5055-801e-c46dda7605d3.yaml"
        ),
        ticket=305,
        reason="Advisory Neighborhood Commissions come from DC GIS",
    ),
    GoldenGap(
        file=(
            "posts/test/dc/anc/"
            "advisory_neighborhood_commission_1a_1a01_ce214d77-2fba-5b33-8b22-affe2890850a.yaml"
        ),
        ticket=305,
        reason="Advisory Neighborhood Commissions come from DC GIS",
    ),
    GoldenGap(
        file=(
            "divisions/test/tx/council_district/"
            "austin_council_district_8_34071538-4f6c-58fe-9a31-5900590cecf0.yaml"
        ),
        ticket=304,
        reason="council districts come from city GIS",
    ),
    GoldenGap(
        file=(
            "divisions/test/wa/council_district/"
            "seattle_council_district_1_3f69bd27-211e-5717-8087-752df1db0bde.yaml"
        ),
        ticket=304,
        reason="council districts come from city GIS",
    ),
    GoldenGap(
        file="divisions/test/ca/cdp/marin_city_78ed0a2c-1483-5271-9a38-42ef731e4695.yaml",
        ticket=261,
        reason="the census pipeline writes no Division for a CDP without a government",
    ),
    GoldenGap(
        file=(
            "jurisdictions/test/ca/special_district/"
            "marin_city_community_services_district_7419e909-23cf-52d6-97e0-c8e76ddc1017.yaml"
        ),
        ticket=307,
        reason="special districts are built by a separate run",
    ),
    GoldenGap(
        file=(
            "organizations/test/ca/special_district/marin_city_community_services_district"
            "_board_of_directors_c780a0d3-9342-5153-b3d3-b380d659f154.yaml"
        ),
        ticket=307,
        reason="special districts are built by a separate run",
    ),
    GoldenGap(
        file=(
            "posts/test/ca/special_district/marin_city_community_services_district"
            "_board_of_directors_director_833d175b-a897-5e2a-b7b2-580e7851c39a.yaml"
        ),
        ticket=307,
        reason="special districts are built by a separate run",
    ),
    GoldenGap(
        file=SAUSALITO_SCHOOL_DISTRICT,
        field="identifiers.cde.cds_code",
        ticket=308,
        reason="the OCD roster's sch_dist_stateid is not recorded",
    ),
    GoldenGap(
        file=SAUSALITO_SCHOOL_DISTRICT,
        field="identifiers.census.countyfp",
        ticket=289,
        reason="the controlled fixtures have no NCES LEA-to-county file",
    ),
    GoldenGap(
        file=SAUSALITO_SCHOOL_DISTRICT,
        field="identifiers.census.county_names",
        ticket=289,
        reason="the controlled fixtures have no NCES LEA-to-county file",
    ),
    GoldenGap(
        file=SAUSALITO_SCHOOL_DISTRICT,
        field="relationships",
        ticket=309,
        reason="no identifier-linked source relates school districts to places",
    ),
)


def gaps_for(file: str, gaps: tuple[GoldenGap, ...] = GAPS) -> list[GoldenGap]:
    """The gaps registered for ``file``."""
    return [gap for gap in gaps if gap.file == file]


def record_gap(file: str, gaps: tuple[GoldenGap, ...] = GAPS) -> GoldenGap | None:
    """The whole-record gap registered for ``file``, if any."""
    return next((gap for gap in gaps_for(file, gaps) if gap.field is None), None)


def _identifier_parts(field: str) -> tuple[str, str] | None:
    parts = field.split(".")
    if len(parts) == 3 and parts[0] == IDENTIFIERS:
        return parts[1], parts[2]
    return None


def _matches_identifier(item: Any, authority: str, id_type: str) -> bool:
    return (
        isinstance(item, dict)
        and item.get("authority") == authority
        and item.get("id_type") == id_type
    )


def _get(record: dict, path: list[str]) -> Any:
    value: Any = record
    for key in path:
        if not isinstance(value, dict) or key not in value:
            return None
        value = value[key]
    return value


def _remove(record: dict, path: list[str]) -> None:
    parent = _get(record, path[:-1]) if len(path) > 1 else record
    if isinstance(parent, dict):
        parent.pop(path[-1], None)


def _is_cited_by(cited_path: str, field: str) -> bool:
    return cited_path == field or cited_path.startswith(f"{field}.")


def present_in(record: dict, gap: GoldenGap) -> bool:
    """Whether ``record`` has data for the field ``gap`` selects."""
    if gap.field is None:
        raise ValueError("a whole-record gap selects no field")
    identifier = _identifier_parts(gap.field)
    if identifier is not None:
        return any(
            _matches_identifier(item, *identifier)
            for item in record.get(IDENTIFIERS) or []
        )
    value = _get(record, gap.field.split("."))
    return value not in (None, [], {}, "")


def _selected(record: dict, field: str) -> Any:
    identifier = _identifier_parts(field)
    if identifier is not None:
        return [
            item
            for item in record.get(IDENTIFIERS) or []
            if _matches_identifier(item, *identifier)
        ]
    return _get(record, field.split("."))


def fills(expected: dict, actual: dict, gap: GoldenGap) -> bool:
    """Whether ``actual`` carries the golden value for the field ``gap`` selects.

    A different value in that field leaves the gap open: the producer that
    writes the golden value does not exist yet.
    """
    if gap.field is None:
        raise ValueError("a whole-record gap selects no field")
    return present_in(actual, gap) and _selected(actual, gap.field) == _selected(
        expected, gap.field
    )


def without_gaps(record: dict, gaps: list[GoldenGap]) -> dict:
    """``record`` without the fields ``gaps`` select, their citations, or unused sources."""
    result = copy.deepcopy(record)
    fields = [gap.field for gap in gaps if gap.field is not None]
    if not fields:
        return result
    for field in fields:
        identifier = _identifier_parts(field)
        if identifier is not None:
            kept = [
                item
                for item in result.get(IDENTIFIERS) or []
                if not _matches_identifier(item, *identifier)
            ]
            result[IDENTIFIERS] = kept or None
        else:
            _remove(result, field.split("."))

    sourcing = result.get("sourcing")
    if isinstance(sourcing, dict):
        cited = sourcing.get("fields") or {}
        sourcing["fields"] = {
            path: keys
            for path, keys in cited.items()
            if not any(_is_cited_by(path, field) for field in fields)
        }
        used = {key for keys in sourcing["fields"].values() for key in keys}
        sourcing["sources"] = {
            key: source
            for key, source in (sourcing.get("sources") or {}).items()
            if key in used
        }
    return result
