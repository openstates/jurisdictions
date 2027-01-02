"""Cross-record integrity checks to run before loading records into a graph.

Each record validates on its own; these checks cover the references between
records that a graph load turns into edges, and report every reference that
would dangle or contradict the OCD hierarchy.
"""

from collections import Counter
from collections.abc import Iterable
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from civic_schemas.ids import linked_id
from civic_schemas.membership import Membership
from civic_schemas.person import Person
from civic_schemas.proceedings import Event
from civic_schemas.shared.administrative_level import AdministrativeLevel
from civic_schemas.shared.ocdid import OCDIdParsed
from civic_schemas.shared.relationship import TargetModel
from src.admin_levels import (
    governing_level,
    jurisdiction_division_ocdid,
    jurisdiction_governs_division,
)
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization
from src.models.post import Post
from src.sources.census_tiger import CITY_GOVERNED_COUNTY_CLASS_CODES


class IssueKind(str, Enum):
    DUPLICATE_RECORD = "duplicate_record"
    MISSING_JURISDICTION = "missing_jurisdiction"
    JURISDICTION_DOES_NOT_GOVERN = "jurisdiction_does_not_govern"
    MISSING_PARENT_DIVISION = "missing_parent_division"
    MISSING_JURISDICTION_DIVISION = "missing_jurisdiction_division"
    ADMINISTRATIVE_LEVEL_MISMATCH = "administrative_level_mismatch"
    MISSING_POST_DIVISION = "missing_post_division"
    POST_DIVISION_NOT_GOVERNED = "post_division_not_governed"
    MISSING_PERSON = "missing_person"
    MISSING_ORGANIZATION = "missing_organization"
    MISSING_PARENT_ORGANIZATION = "missing_parent_organization"
    MISSING_POST = "missing_post"
    POST_NOT_IN_ORGANIZATION = "post_not_in_organization"
    POSTS_EXCEED_TOTAL_SEATS = "posts_exceed_total_seats"
    UNREACHABLE_RECORD = "unreachable_record"
    MISSING_ID = "missing_id"
    MISSING_RELATIONSHIP_TARGET = "missing_relationship_target"


class IntegrityIssue(BaseModel):
    """One reference that would dangle or contradict the hierarchy in a graph."""

    model_config = ConfigDict(frozen=True)

    kind: IssueKind
    record_id: str
    reference: str | None = None


def _is_country(ocdid: str) -> bool:
    return len(OCDIdParsed.parse_ocdid(ocdid).get_segments()) == 1


def _census_values(division: Division, id_type: str) -> set[str]:
    return {
        identifier.value
        for identifier in division.identifiers or []
        if identifier.authority == "census" and identifier.id_type == id_type
    }


def _county_contains(county: Division | None, division: Division) -> bool:
    """Whether the Census places ``division`` in ``county``.

    A CDP's OCD ID does not name its county, so a county governing a CDP is
    confirmed by the CDP's ``census.countyfp`` and ``census.statefp``
    identifiers matching the county's own.
    """
    if county is None:
        return False
    if OCDIdParsed.parse_ocdid(county.ocdid).get_segments()[-1][0] != "county":
        return False
    state = _census_values(county, "statefp")
    code = _census_values(county, "countyfp")
    return (
        len(state) == 1
        and len(code) == 1
        and state == _census_values(division, "statefp")
        and code <= _census_values(division, "countyfp")
    )


def _city_governs_county(
    jurisdiction: Jurisdiction | None,
    city: Division | None,
    county: Division,
) -> bool:
    """Whether the Census places ``county`` under a city's government.

    A county with Census class code ``H6`` has its government functions in a
    municipal government, and a ``C7`` county equivalent is an independent
    city. The city governs it when the city's own Division lies in the county
    by ``census.statefp`` and ``census.countyfp``, and its Jurisdiction lists
    ``administrativeArea2``.
    """
    if jurisdiction is None or city is None:
        return False
    classes = _census_values(county, "classfp")
    if len(classes) != 1 or not classes <= CITY_GOVERNED_COUNTY_CLASS_CODES:
        return False
    if AdministrativeLevel.ADMINISTRATIVE_AREA_2 not in jurisdiction.administrative_levels:
        return False
    return _county_contains(county, city)


def check_integrity(
    divisions: Iterable[Division],
    jurisdictions: Iterable[Jurisdiction],
    *,
    organizations: Iterable[Organization] = (),
    posts: Iterable[Post] = (),
    persons: Iterable[Person] = (),
    memberships: Iterable[Membership] = (),
    records: Iterable[BaseModel] = (),
) -> list[IntegrityIssue]:
    """Return every cross-record issue in the corpus; empty when it is consistent.

    ``organizations`` are the bodies of the Jurisdictions, and bodies outside
    any government, such as parties; ``posts`` are their seats. A body's
    seats, not counting concurrent ones, may not add up to more than its
    ``total_seats``. ``persons``, ``memberships``, and ``records`` (elections,
    contests, candidacies, events, motions, votes, speeches) are populated by
    applications, not the pipeline, and are checked only when given. Every
    record must be reachable from a Division or Jurisdiction by following
    references in either direction.
    """
    organizations = list(organizations)
    posts = list(posts)
    persons = list(persons)
    memberships = list(memberships)
    records = list(records)
    divisions = list(divisions)
    jurisdictions = list(jurisdictions)
    division_ids = {division.ocdid for division in divisions}
    division_by_id = {division.ocdid: division for division in divisions}
    jurisdiction_ids = {jurisdiction.ocdid for jurisdiction in jurisdictions}
    jurisdiction_by_id = {jurisdiction.ocdid: jurisdiction for jurisdiction in jurisdictions}
    issues: list[IntegrityIssue] = []

    counts = Counter(record.ocdid for record in [*divisions, *jurisdictions])
    issues += [
        IntegrityIssue(kind=IssueKind.DUPLICATE_RECORD, record_id=ocdid)
        for ocdid, count in sorted(counts.items())
        if count > 1
    ]

    for division in divisions:
        parent = division.parent_ocdid
        if parent and not _is_country(parent) and parent not in division_ids:
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.MISSING_PARENT_DIVISION,
                    record_id=division.ocdid,
                    reference=parent,
                )
            )
        if division.jurisdiction_id is None:
            continue
        if division.jurisdiction_id not in jurisdiction_ids:
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.MISSING_JURISDICTION,
                    record_id=division.ocdid,
                    reference=division.jurisdiction_id,
                )
            )
        own_division = division_by_id.get(
            jurisdiction_division_ocdid(division.jurisdiction_id)
        )
        if not jurisdiction_governs_division(
            division.jurisdiction_id, division.ocdid
        ) and not (
            _county_contains(own_division, division)
            or _city_governs_county(
                jurisdiction_by_id.get(division.jurisdiction_id),
                own_division,
                division,
            )
        ):
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.JURISDICTION_DOES_NOT_GOVERN,
                    record_id=division.ocdid,
                    reference=division.jurisdiction_id,
                )
            )

    for jurisdiction in jurisdictions:
        own_division = jurisdiction_division_ocdid(jurisdiction.ocdid)
        if own_division not in division_ids:
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.MISSING_JURISDICTION_DIVISION,
                    record_id=jurisdiction.ocdid,
                    reference=own_division,
                )
            )
        expected_level = governing_level(jurisdiction.ocdid)
        levels = jurisdiction.administrative_levels
        if levels and levels[0] != expected_level:
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.ADMINISTRATIVE_LEVEL_MISMATCH,
                    record_id=jurisdiction.ocdid,
                    reference=expected_level.civic_name,
                )
            )

    organization_ids = {organization.id for organization in organizations}
    for organization in organizations:
        record_id = str(organization.id)
        owner = organization.jurisdiction_id
        if owner is not None and str(owner) not in jurisdiction_ids:
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.MISSING_JURISDICTION,
                    record_id=record_id,
                    reference=str(owner),
                )
            )
        if (
            organization.parent_id is not None
            and linked_id(organization.parent_id) not in organization_ids
        ):
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.MISSING_PARENT_ORGANIZATION,
                    record_id=record_id,
                    reference=str(organization.parent_id),
                )
            )

    organization_by_id = {organization.id: organization for organization in organizations}
    seats: Counter = Counter()
    for post in posts:
        record_id = str(post.id)
        organization = organization_by_id.get(linked_id(post.organization_id))
        if organization is None:
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.MISSING_ORGANIZATION,
                    record_id=record_id,
                    reference=str(post.organization_id),
                )
            )
        elif not post.concurrent:
            seats[organization.id] += post.maximum_memberships
        if post.division_id is None:
            continue
        if post.division_id not in division_ids:
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.MISSING_POST_DIVISION,
                    record_id=record_id,
                    reference=post.division_id,
                )
            )
        owner = organization.jurisdiction_id if organization is not None else None
        if owner is not None and not jurisdiction_governs_division(
            str(owner), post.division_id
        ):
            issues.append(
                IntegrityIssue(
                    kind=IssueKind.POST_DIVISION_NOT_GOVERNED,
                    record_id=record_id,
                    reference=post.division_id,
                )
            )
    issues += [
        IntegrityIssue(
            kind=IssueKind.POSTS_EXCEED_TOTAL_SEATS,
            record_id=str(organization_id),
            reference=str(count),
        )
        for organization_id, count in sorted(seats.items(), key=lambda item: str(item[0]))
        if organization_by_id[organization_id].total_seats is not None
        and count > organization_by_id[organization_id].total_seats
    ]

    issues += _check_memberships(jurisdictions, organizations, posts, persons, memberships)
    issues += _check_relationships(jurisdictions, organizations, persons, records)
    others = [*organizations, *posts, *persons, *memberships, *records]
    identified = [record for record in others if _has_key(record)]
    issues += [
        IntegrityIssue(
            kind=IssueKind.MISSING_ID,
            record_id=_record_label(record),
            reference=type(record).__name__,
        )
        for record in others
        if not _has_key(record)
    ]
    issues += _unreachable_records(divisions, jurisdictions, identified)
    return issues


def _has_key(record: BaseModel) -> bool:
    """Whether a record can become a graph node: it has an ocdid or an id."""
    return bool(getattr(record, "ocdid", None) or getattr(record, "id", None))


def _record_label(record: BaseModel) -> str:
    """A readable name for a record that has no id."""
    for name in ("name", "label", "title"):
        value = getattr(record, name, None)
        if value:
            return str(value)
    return type(record).__name__


def _record_key(record: BaseModel) -> str:
    return getattr(record, "ocdid", None) or str(record.id)


def _has_id(model: BaseModel) -> bool:
    return "id" in type(model).model_fields


def _references(model: BaseModel) -> set[str]:
    """Ids a record points to: ``*_id`` and ``*_ids`` fields, including those on
    embedded objects without an id of their own (e.g. a contest's posts or an
    event's organizer)."""
    refs: set[str] = set()
    for name in type(model).model_fields:
        if name in ("id", "sourcing"):
            continue
        value = getattr(model, name)
        if value is None:
            continue
        if name.endswith("_id"):
            refs.add(str(value))
        elif name.endswith("_ids"):
            refs.update(str(item) for item in value)
        elif isinstance(value, BaseModel) and not _has_id(value):
            refs |= _references(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, BaseModel) and not _has_id(item):
                    refs |= _references(item)
    return refs


def _nested_records(model: BaseModel) -> list[BaseModel]:
    """Records stored inside another record, e.g. an Organization's legislative sessions."""
    nested = []
    for name in type(model).model_fields:
        value = getattr(model, name)
        if isinstance(value, list):
            nested += [
                item for item in value if isinstance(item, BaseModel) and _has_id(item)
            ]
    return nested


def _unreachable_records(
    divisions: list[Division],
    jurisdictions: list[Jurisdiction],
    others: list[BaseModel],
) -> list[IntegrityIssue]:
    """Records with no chain of references to a Division or Jurisdiction."""
    nodes: list[BaseModel] = []
    links: dict[int, set[str]] = {}
    contained: list[tuple[int, int]] = []

    def add(record: BaseModel) -> int:
        index = len(nodes)
        nodes.append(record)
        links[index] = _references(record)
        if isinstance(record, Division) and record.parent_ocdid:
            links[index].add(record.parent_ocdid)
        if isinstance(record, Jurisdiction):
            links[index].add(jurisdiction_division_ocdid(record.ocdid))
        for child in _nested_records(record):
            contained.append((index, add(child)))
        return index

    roots = [add(record) for record in [*divisions, *jurisdictions]]
    for record in others:
        add(record)

    index_by_key: dict[str, int] = {}
    for index, record in enumerate(nodes):
        if not _has_key(record):
            continue
        index_by_key.setdefault(_record_key(record), index)
        if record.id is not None:
            index_by_key.setdefault(str(record.id), index)

    neighbours: dict[int, set[int]] = {index: set() for index in links}
    for index, refs in links.items():
        for ref in refs:
            if ref in index_by_key:
                neighbours[index].add(index_by_key[ref])
                neighbours[index_by_key[ref]].add(index)
    for parent, child in contained:
        neighbours[parent].add(child)
        neighbours[child].add(parent)

    reached = set(roots)
    frontier = list(roots)
    while frontier:
        for neighbour in neighbours[frontier.pop()]:
            if neighbour not in reached:
                reached.add(neighbour)
                frontier.append(neighbour)

    return [
        IntegrityIssue(
            kind=IssueKind.UNREACHABLE_RECORD,
            record_id=_record_key(record),
            reference=type(record).__name__,
        )
        for index, record in enumerate(nodes)
        if index not in reached
    ]


def _check_memberships(
    jurisdictions: list[Jurisdiction],
    organizations: list[Organization],
    posts: list[Post],
    persons: list[Person],
    memberships: list[Membership],
) -> list[IntegrityIssue]:
    organization_ids = {org.id for org in organizations}
    post_organization = {post.id: linked_id(post.organization_id) for post in posts}
    person_ids = {person.id for person in persons}
    issues: list[IntegrityIssue] = []

    def report(kind: IssueKind, membership: Membership, reference: object) -> None:
        issues.append(
            IntegrityIssue(
                kind=kind, record_id=str(membership.id), reference=str(reference)
            )
        )

    for membership in memberships:
        if linked_id(membership.person_id) not in person_ids:
            report(IssueKind.MISSING_PERSON, membership, membership.person_id)
        for org_id in (membership.organization_id, membership.on_behalf_of_id):
            if org_id is not None and linked_id(org_id) not in organization_ids:
                report(IssueKind.MISSING_ORGANIZATION, membership, org_id)
        if membership.post_id is None:
            continue
        post_id = linked_id(membership.post_id)
        if post_id not in post_organization:
            report(IssueKind.MISSING_POST, membership, membership.post_id)
        elif (
            membership.organization_id is not None
            and post_organization[post_id] != linked_id(membership.organization_id)
        ):
            report(IssueKind.POST_NOT_IN_ORGANIZATION, membership, membership.post_id)
    return issues


def _check_relationships(
    jurisdictions: list[Jurisdiction],
    organizations: list[Organization],
    persons: list[Person],
    records: list[BaseModel],
) -> list[IntegrityIssue]:
    """Relationships whose target Jurisdiction, Organization, or Person is not in the corpus.

    A target is found by its model and id; an id that belongs to a record of
    another model is missing.
    """
    all_organizations = organizations
    targets = (
        {(TargetModel.JURISDICTION, j.id) for j in jurisdictions}
        | {(TargetModel.ORGANIZATION, org.id) for org in all_organizations}
        | {(TargetModel.PERSON, person.id) for person in persons}
    )
    holders: list[tuple[str, BaseModel]] = (
        [(j.ocdid, j) for j in jurisdictions]
        + [(str(org.id), org) for org in all_organizations]
        + [(str(event.id), event) for event in records if isinstance(event, Event)]
    )
    return [
        IntegrityIssue(
            kind=IssueKind.MISSING_RELATIONSHIP_TARGET,
            record_id=key,
            reference=str(relationship.target_id),
        )
        for key, holder in holders
        for relationship in holder.relationships
        if (relationship.target_model, linked_id(relationship.target_id)) not in targets
    ]


def load_corpus(
    root: Path | str,
) -> tuple[list[Division], list[Jurisdiction], list[Organization], list[Post]]:
    """Load every Division, Jurisdiction, Organization and Post YAML under ``root``.

    They are read from ``root/divisions``, ``root/jurisdictions``,
    ``root/organizations`` and ``root/posts``.
    """
    root = Path(root)
    divisions = [
        Division.load_division(path)
        for path in sorted((root / "divisions").rglob("*.yaml"))
    ]
    jurisdictions = [
        Jurisdiction.load_jurisdiction(path)
        for path in sorted((root / "jurisdictions").rglob("*.yaml"))
    ]
    organizations = [
        Organization.load_organization(path)
        for path in sorted((root / "organizations").rglob("*.yaml"))
    ]
    posts = [Post.load_post(path) for path in sorted((root / "posts").rglob("*.yaml"))]
    return divisions, jurisdictions, organizations, posts
