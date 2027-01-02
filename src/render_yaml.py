"""Deterministic YAML rendering for canonical Division, Jurisdiction, Organization and Post models.

Rendering is intentionally a terminal stage. It accepts already-constructed
models, performs no resolution or canonicalization, and writes byte-stable YAML
for unchanged model inputs.

Every path is computed from the records themselves:

    <kind>/<area>/<slug>_<uuid>.yaml            an area's own records
    <kind>/<area>/<folder>/<slug>_<uuid>.yaml   everything inside the area

``kind`` is ``divisions``, ``jurisdictions``, ``organizations`` or
``posts``. ``area`` is the state or district postal code from the OCD ID
(``tx``, ``dc``), or ``us`` for a record above the states. A state's, the
District of Columbia's or the country's own Division, Jurisdiction and
Organizations sit at the area root. Everything else goes in a ``folder``:

- a Division in the folder of its TIGER/Line layer, read from its
  ``census`` / ``mtfcc`` identifier (``place``, ``cdp``, ``county``,
  ``county_subdivision``, ``school_district``, ``sldu``, ``sldl``), else
  the type of its OCD ID's last segment (``council_district``, ``anc``);
- a Jurisdiction in the folder of its Government Units Survey type, read
  from its ``census`` / ``gus_unit_type`` identifier (``county``,
  ``municipal``, ``township``, ``special_district``, ``school_district``),
  else the type of its Division's last OCD ID segment;
- an Organization in its Jurisdiction's folder, and a Post in its
  Organization's.

GEOIDs are deliberately absent from filenames because they are external
identifiers, may be unavailable, and must not participate in stable
repository identity.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml
from pydantic import BaseModel

from civic_schemas.ids import linked_id
from civic_schemas.shared.ocdid import OCDIdParsed
from src.admin_levels import jurisdiction_division_ocdid
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization
from src.models.post import Post

CanonicalRecord = Division | Jurisdiction | Organization | Post

DIVISIONS = "divisions"
JURISDICTIONS = "jurisdictions"
ORGANIZATIONS = "organizations"
POSTS = "posts"

#: The area of a record above the states.
COUNTRY_AREA = "us"
#: OCD ID segment types that name an area with records of its own at its root.
AREA_SEGMENT_TYPES = frozenset({"state", "district", "territory"})

#: Division folders by TIGER/Line MAF/TIGER feature class code.
MTFCC_FOLDERS: dict[str, str] = {
    "G4020": "county",
    "G4040": "county_subdivision",
    "G4110": "place",
    "G4210": "cdp",
    "G5200": "cd",
    "G5210": "sldu",
    "G5220": "sldl",
    "G5400": "school_district",
    "G5410": "school_district",
    "G5420": "school_district",
}
#: Jurisdiction folders by Government Units Survey ``UNIT_TYPE`` code.
GUS_UNIT_TYPE_FOLDERS: dict[str, str] = {
    "1": "county",
    "2": "municipal",
    "3": "township",
    "4": "special_district",
    "5": "school_district",
}


def slugify(name: str) -> str:
    """Return the stable human-readable filename slug."""
    return "_".join(name.strip().lower().split())


def _segments(ocdid: str) -> list[tuple[str, str]]:
    return OCDIdParsed.parse_ocdid(ocdid).get_segments()


def area_segment(ocdid: str) -> str:
    """The area directory of an OCD ID: its state or district code, else ``us``."""
    segments = _segments(ocdid)
    if len(segments) > 1 and segments[1][0] in AREA_SEGMENT_TYPES:
        return segments[1][1].lower()
    return COUNTRY_AREA


def state_segment(ocdid: str) -> str:
    """Return the state/district directory segment for a canonical OCD ID."""
    segments = _segments(ocdid)
    if len(segments) > 1 and segments[1][0] in AREA_SEGMENT_TYPES:
        return segments[1][1].lower()
    raise ValueError(f"no state or district segment in {ocdid}")


def is_area_root(division_ocdid: str) -> bool:
    """Whether ``division_ocdid`` names an area itself: a state, a district, or the country."""
    segments = _segments(division_ocdid)
    return len(segments) == 1 or (
        len(segments) == 2 and segments[1][0] in AREA_SEGMENT_TYPES
    )


def _identifier(record: Division | Jurisdiction, id_type: str) -> str | None:
    return next(
        (
            identifier.value
            for identifier in record.identifiers or []
            if identifier.authority == "census" and identifier.id_type == id_type
        ),
        None,
    )


def division_folder(division: Division) -> Path:
    """``<area>`` or ``<area>/<folder>`` for a Division."""
    area = Path(area_segment(division.ocdid))
    if is_area_root(division.ocdid):
        return area
    mtfcc = _identifier(division, "mtfcc")
    if mtfcc is not None and mtfcc in MTFCC_FOLDERS:
        return area / MTFCC_FOLDERS[mtfcc]
    return area / _segments(division.ocdid)[-1][0]


def jurisdiction_folder(jurisdiction: Jurisdiction) -> Path:
    """``<area>`` or ``<area>/<folder>`` for a Jurisdiction."""
    division_ocdid = jurisdiction_division_ocdid(jurisdiction.ocdid)
    area = Path(area_segment(division_ocdid))
    if is_area_root(division_ocdid):
        return area
    unit_type = _identifier(jurisdiction, "gus_unit_type")
    if unit_type is not None and unit_type in GUS_UNIT_TYPE_FOLDERS:
        return area / GUS_UNIT_TYPE_FOLDERS[unit_type]
    return area / _segments(division_ocdid)[-1][0]


def _check_namespace(namespace: str) -> None:
    if (
        not namespace
        or "/" in namespace
        or "\\" in namespace
        or namespace in {".", ".."}
    ):
        raise ValueError(f"invalid path namespace: {namespace!r}")


def _relative_path(
    record: CanonicalRecord,
    namespace: str | None,
    jurisdictions: Mapping[str, Jurisdiction],
    organizations: Mapping[UUID, Organization],
) -> Path:
    if isinstance(record, Division):
        kind, folder, name = DIVISIONS, division_folder(record), slugify(record.display_name)
    elif isinstance(record, Jurisdiction):
        kind, folder, name = JURISDICTIONS, jurisdiction_folder(record), slugify(record.name)
    elif isinstance(record, Organization):
        jurisdiction = jurisdictions.get(str(record.jurisdiction_id))
        if jurisdiction is None:
            raise ValueError(
                f"Organization {record.name!r} needs its Jurisdiction "
                f"{record.jurisdiction_id} to place its file"
            )
        kind, folder, name = ORGANIZATIONS, jurisdiction_folder(jurisdiction), slugify(record.name)
    elif isinstance(record, Post):
        organization = organizations.get(linked_id(record.organization_id))
        if organization is None:
            raise ValueError(
                f"Post {record.label!r} needs its Organization {record.organization_id} "
                "to place its file"
            )
        parent = _relative_path(organization, None, jurisdictions, organizations)
        kind = POSTS
        folder = parent.parent.relative_to(ORGANIZATIONS)
        name = f"{slugify(organization.name)}_{slugify(record.label)}"
    else:
        raise TypeError(f"unsupported canonical record: {type(record).__name__}")

    parts: list[str | Path] = [kind]
    if namespace is not None:
        _check_namespace(namespace)
        parts.append(namespace)
    return Path(*parts, folder, f"{name}_{record.id}.yaml")


def record_relative_paths(
    records: Sequence[CanonicalRecord], *, namespace: str | None = None
) -> list[Path]:
    """The deterministic repository-relative path of each of ``records``, in order.

    An Organization is placed by its Jurisdiction and a Post by its
    Organization, so each must be among ``records``. Controlled golden
    fixtures pass ``namespace``, which is inserted after the kind:
    ``divisions/test/tx/county/travis_county_<uuid>.yaml``.
    """
    jurisdictions = {str(r.ocdid): r for r in records if isinstance(r, Jurisdiction)}
    organizations = {r.id: r for r in records if isinstance(r, Organization)}
    return [
        _relative_path(record, namespace, jurisdictions, organizations)
        for record in records
    ]


def record_relative_path(
    record: CanonicalRecord,
    *,
    namespace: str | None = None,
    related: Iterable[CanonicalRecord] = (),
) -> Path:
    """The path of one record; ``related`` holds the Jurisdiction and Organization it needs."""
    return record_relative_paths([record, *related], namespace=namespace)[0]


def render_yaml(value: BaseModel | Mapping[str, Any]) -> str:
    """Serialize one already-resolved value deterministically."""
    if isinstance(value, BaseModel):
        data = value.model_dump(mode="json", exclude_none=False)
    else:
        data = dict(value)

    return yaml.safe_dump(
        data,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )


def write_yaml(path: Path, value: BaseModel | Mapping[str, Any]) -> Path:
    """Write deterministic YAML to an explicit path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_yaml(value), encoding="utf-8")
    return path


def write_yaml_records(
    records: Sequence[CanonicalRecord],
    root: Path,
    *,
    namespace: str | None = None,
) -> list[Path]:
    """Write ``records`` under ``root`` using the stable path policy; return their paths in order."""
    return [
        write_yaml(root / relative, record)
        for relative, record in zip(
            record_relative_paths(records, namespace=namespace), records, strict=True
        )
    ]


def write_yaml_record(
    record: CanonicalRecord,
    root: Path,
    *,
    namespace: str | None = None,
    related: Iterable[CanonicalRecord] = (),
) -> Path:
    """Write one canonical record under ``root``; ``related`` as in ``record_relative_path``."""
    return write_yaml(
        root / record_relative_path(record, namespace=namespace, related=related),
        record,
    )
