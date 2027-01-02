# How to use this package

`civic_schemas` gives civic data applications a shared shape for governments,
bodies, seats, people, elections, proceedings (i.e., public meetings), and
divisions (think geopolitical areas). Most applications already have their own
models. The package is built for mapping your data to these models and back,
so that two applications that both map to `civic_schemas` can exchange records
without a custom integration between them.

The models are detailed, and some have many fields. You do not need to use
them all: fill the fields your data has and leave the rest out. Mapping your
data to a model is a good task to hand to an AI agent. Point it at your
models and the `civic_schemas` model you want to exchange, and have it write
the mapping code with you.

This guide covers the fields that make that exchange work, how stable record
ids are built, how subclassing works, how record timestamps are used, the
Pydantic helpers every model has, where your mapping code goes, how to record
relationships that are not a simple hierarchy, how the models line up with
schema.org, and how to make the models stricter for your own application.
[How the models relate](model_relationships.md) maps the models and the
fields that link them. Each field is described in its model's field
descriptions; mappings to other standards are in
[schema_alignment/](schema_alignment/).

## Fields for interoperability

Every top-level record (Division, Jurisdiction, Organization, Post, Person,
Membership, Election and its contests, Candidacy, ContestResult, Event,
Motion, VoteEvent, Speech) inherits four shared fields from `Record`. They are
written last in every serialized record, after the record's own fields.

| Field | Holds |
|---|---|
| `identifiers` | The record's ids in other systems |
| `sourcing` | Where each field's value came from |
| `reviews` | Human, AI, and automated review notes |
| `metadata` | Anything else worth keeping, under any key |

`Vote` and `LegislativeSession` live inside other records and carry
`identifiers` only.

### Identity: `identifiers`

Each entry records an id for the same real-world thing in another dataset:
yours, a government source such as the Census Bureau, or a published id in
another civic data repository.

```python
"identifiers": [
    {"authority": "census", "id_type": "geoid", "value": "0670364"},
    {"authority": "my_app", "id_type": "agency", "value": "A-1042"},
]
```

- `authority` names who issued the id; `id_type` names which of their ids it
  is. Use a slug for your own application as the authority.
- `value` is always a string, so leading zeros survive.
- `identifiers` is an empty list by default and keeps entries in the order
  given. A single entry may be given without a list.
- Look one up with `record.identifiers.get("agency", authority="my_app")`,
  or every entry of that kind with `get_all`. The authority is required, so a
  lookup never matches another authority's id of the same name.

`identifiers` and stable record ids both map your records to other sources.
`identifiers` holds the ids other systems give a record. The record's own `id`
is built from its stable fields, so every application that builds the same
record gets the same `id`; see
[Stable ids](#stable-ids-the-same-record-gets-the-same-id). Your own ids go in
`identifiers`, never in `id`.

**Open Civic Data IDs are the exception.** OCD Division and Jurisdiction IDs
are used widely enough that they are top-level fields rather than identifier
entries: `ocdid` on Division and Jurisdiction, and `division_id` or
`jurisdiction_id` on the records that point at one (an Organization's
`jurisdiction_id`, a Post's `division_id`, an Election's `division_id`).
Every other record whose `id` is derived has an OCD ID of its own,
`ocd-<type>/<id>` (an Organization is `ocd-organization/<id>`, a Post
`ocd-post/<id>`), and records link to each other by it. See
[Record OCD IDs](ocd_ids.md#record-ocd-ids) for the rules.

**OCD IDs are optional, but strongly recommended.** Many applications do not
use them, and can still map the rest of their data. A Division or Jurisdiction
without an `ocdid` needs an `id` instead. With an OCD ID, a record gets the
same `id` in every application, joins other datasets that use OCD IDs, takes
its place in the area hierarchy, and can be linked to in a way any application
can follow (every link also accepts a record's `id`). See
[Open Civic Data IDs](ocd_ids.md) for why they are recommended, what changes
without one, their formats, and parsing them with
`civic_schemas.shared.ocdid.OCDIdParsed.parse_ocdid`.

### Stable ids: the same record gets the same id

**The problem.** Most applications give each record an id of their own: a
database counter or a random UUID. The Seattle City Council is `42` in one
application and `a3f9c2e1-…` in another, so to exchange records the two need
a table mapping one's ids to the other's, or they match records by name and
get it wrong when names differ ("City of Seattle" or "Seattle"). Importing
the same data twice creates duplicates, because each import mints new ids.

**The solution.** Most `civic_schemas` records get their `id` from the fields
that identify the real-world thing, such as a government's OCD ID, rather
than from a counter or a random number. Every application that builds the
same record computes the same `id`, without talking to the others, and
building the record again next year gives the same `id` it has today.

#### Why stable ids help

- **Exchanging records.** When you receive a record from another application,
  its `id` tells you whether you already have it: insert it if the `id` is
  new, update your copy if it is not. There is no lookup table between your
  ids and theirs.
- **Merging sources.** Records for the same government built from two
  sources, say a Census file and a city website, get the same `id`, so they
  merge instead of duplicating.
- **Tracking a record over time.** Facts that change (a website, a phone
  number, a population figure, a boundary, the timestamps) are not part of
  the `id`, so the record keeps its `id` as they change. Compare this year's
  version of a record with last year's by `id` to see what changed, and
  references to it from other records keep working.
- **Links that hold.** Records point at each other by OCD ID (a Post's
  `organization_id` is its Organization's `ocd-organization/<id>`, a
  Membership's `person_id` its Person's `ocd-person/<id>`), and child ids are
  built from their parent's, so a whole tree of records can be rebuilt with
  every link intact.

#### What each id is built from

An `id` is a UUID5: `civic_schemas.ids.generate_id(key)`, a one-way hash of a
text key. The same key always gives the same `id`. Key fields are normalized
first, so values written differently give the same `id`:

- names and labels are compared in Unicode NFC, ignoring case, surrounding
  whitespace, and repeated spaces (`"City Council"`, `" city  council"`);
- times are compared in UTC, to the second, so `2026-03-04T06:00:00-08:00`
  and `2026-03-04T14:00:00Z` are the same start;
- a link by OCD ID and a link by `id` give the same key, so an Organization
  whose `jurisdiction_id` is Seattle's OCD ID gets the same `id` as one whose
  `jurisdiction_id` is Seattle's `id`.

| Record | Key fields |
|---|---|
| Division, Jurisdiction | `ocdid` (recommended)<br><br>If your application does not use OCD IDs, you must give the record an `id` of your own. That `id` is not interoperable: another application that builds the same record gets a different one. Neither are the ids built from it, such as the Jurisdiction's Organizations and their Posts, or Elections in the Division (see [No OCD ID](#when-an-id-is-not-stable)). |
| Organization | its Jurisdiction (OCD ID, or `id` when it has none), `parent_id`, `name` |
| Post | `organization_id`, `label` |
| LegislativeSession | `organization_id`, `identifier` |
| Person | `legal_name` (ignoring case and spacing), `id_state`, `id_disambiguator` |
| Membership | `person_id`, `organization_id`, `post_id`, `valid_from` |
| Election | `division_id`, `date`, `name` |
| Contest | `election_id`, `name` |
| Candidacy | `contest_id`, `post_id`, `person_id` |
| ContestResult | `contest_id`, `division_id`. One record per contest and reporting Division, updated in place as results move from unofficial to certified. |
| Event | the organizer, `start_date`, `name` |
| Motion | its most specific link (`event_id`, else `legislative_session_id`, else `organization_id`), and `identifier`; or `date` and `text` when it has no `identifier` |
| VoteEvent | its most specific link (`motion_id`, else `event_id`, else `legislative_session_id`, else `organization_id`), and `identifier`; or `start_date` when it has no `identifier` |
| Vote | `vote_event_id`, `voter_id` |
| Speech | a turn in a transcript: `event_id`, `position`; a standalone address: `event_id` (when it has one), the speaker (`creator_id`, or `attribution_text`), `date`, `title` |
| Relationship | the holder's `id`, `relationship_type`, the target, and `valid_from` when it is set |

Stable `id`s are automatically generated when you leave out the `id` field.
A record whose `id` is the derived one also gets its `ocdid`,
`ocd-<type>/<id>` (see [Record OCD IDs](ocd_ids.md#record-ocd-ids)); an
`ocdid` you give must match the `id`.

An Event, Motion, VoteEvent, Vote, or Speech whose key fields are missing
gets a random `id` instead: an Event with neither `start_date` nor `name`, a
Motion with neither `identifier` nor `date`, a VoteEvent with neither
`identifier` nor `start_date`, a Vote with no `voter_id`, and a Speech with
neither a `position` nor both a `date` and a `title`. A random `id` cannot be
recomputed: loading the same record twice gives two `id`s, and two sources
that describe it get different ones, so a record with a random `id` has no
`ocdid`. An application that needs stable `id`s for these records subclasses
them and requires the key fields.
Some are generated only once the record's parent is known:

- An Organization's, once it has a `jurisdiction_id`. Without one, it has
  no `id` and no `ocdid` unless you give them, as for a political party.
- A Post's, once it has an `organization_id`.
- A LegislativeSession's, by the Organization that holds it, once that
  Organization has an `id`.

```python
from civic_schemas.jurisdiction import Jurisdiction

seattle = {"ocdid": "ocd-jurisdiction/country:us/state:wa/place:seattle/government"}
mine = Jurisdiction.model_validate({**seattle, "name": "City of Seattle"})
theirs = Jurisdiction.model_validate(
    {**seattle, "name": "Seattle", "url": "https://www.seattle.gov/"}
)
assert mine.id == theirs.id  # name and url are not part of the key
```

#### An id that does not match its fields

An `id` you give is checked against the one the record's key fields give.
When they differ, for example because an Organization was renamed but kept
its old `id`, validation raises `civic_schemas.errors.IdMismatchError` (a
`ValueError`, reported as a `ValidationError`), naming both ids. Remove the
`id` to derive it again. An `id` with no key fields to check it against, such
as that of a Division with no `ocdid`, is kept as given.

Some records are exempt. A Person's `id` is derived once, when the record is
created, and kept when the legal name changes. An Event's `id` is kept when
its time or name changes, since a rescheduled meeting is still the same
meeting. A Motion's, VoteEvent's, or Speech's `id` is likewise derived once
and kept, so a corrected title or text does not change it.

An application that would rather keep the record and flag it overrides the
hook the check calls: `on_id_mismatch(expected)` for the record's own `id`,
and `on_nested_id_mismatch(item, path, expected)` for a session or
relationship inside it (`path` is, for example, `legislative_sessions.0`). Mutate the record
in the hook, for example by appending a review:

```python
from uuid import UUID

from civic_schemas.organization import Organization
from civic_schemas.shared.review import Review


class MyOrganization(Organization):
    def on_id_mismatch(self, expected: UUID) -> None:
        self.reviews.append(
            Review(
                kind="issue",
                code="id_mismatch",
                field="id",
                from_value=str(self.id),
                to_value=str(expected),
                reviewer="my_app",
                reviewer_type="programmatically_generated",
            )
        )
```

#### Records placed in other records are copied

An Organization keeps copies of its sessions. The copies get the
Organization's link and their ids; the objects you passed in are not
changed, so one object can be placed in two Organizations. Read the linked
copies from the Organization, as in `council.legislative_sessions[0].id`.

An Organization is a record of its own, not part of its Jurisdiction: it
names the Jurisdiction in `jurisdiction_id`, by its OCD ID or its `id`. A
Post is likewise a record of its own that names its Organization in
`organization_id`, by the Organization's OCD ID or its `id`.

#### When an id is not stable

- **A key field changes.** Renaming an Organization or relabeling a Post
  makes a new record, with a new `id` and `ocdid`, as does a new OCD ID for a
  Division. To connect the new record to the old one, keep the old OCD ID in
  the new record's `identifiers`.
  A Post's `other_labels` are not part of its key, so record a former label
  there.
- **No OCD ID.** A Division or Jurisdiction without an `ocdid` has nothing to
  build an `id` from, so you must give one. It identifies the record within
  your application, but it is not interoperable: another application that
  builds the same record gets a different one. The same goes for ids built
  from it: the Organizations of a Jurisdiction without an `ocdid`, their
  Posts, and Elections that name a Division by its `id`. Store these ids with
  the records and send them along when you exchange the records. See
  [Open Civic Data IDs](ocd_ids.md).
- **Random ids.** Motion, VoteEvent, and Speech get a random `id`, as does an
  Event with neither a `start_date` nor a `name`, and a Vote with no
  `voter_id`. These records have no `ocdid`. Store the `id` with the record
  and send it along when you exchange the record; building the record again
  gives a different one.

Your own application's ids go in `identifiers`, not in `id`, so the `id`
stays the same in every application.

### Provenance: `sourcing`

`sourcing` records where data came from, field by field. Use it in addition
to identifiers, or instead of them when your dataset has no id for the
record. It also lets you publish your own data as a source for others.

```python
"sourcing": {
    "sources": {
        "marin_lafco": {
            "slug": "marin_lafco",
            "source_name": "Marin LAFCo",
            "source_type": "human_researched",
            "source_url": "https://www.marinlafco.org/marin-city-community-services-district",
            "retrieval_date": "2026-01-01T00:00:00Z",
        }
    },
    "fields": {"url": ["marin_lafco"]},
}
```

- `sources` stores each source once under a readable key. A source may carry
  a `slug`, its short readable name in lowercase words joined by underscores
  (`marin_lafco`, `census_tiger_place_2025`); `sourcing.add()` then stores it
  under that slug, and a slug that already names a different source in the
  record is an error. Without a slug, the key is built from `source_name`,
  `dataset`, and `release`. The slug is optional and does not change the
  source's `node_id`.
- `fields` maps a dotted path on the record to the keys of the sources that
  support it. Items inside a list are addressed by a stable key, not a
  position: `identifiers.census.geoid`, `relationships.<relationship id>`.
- `source_type` says how the value was produced: `human_researched`,
  `ai_generated`, or `programmatically_generated`. Other values, such as
  `crowdsourced`, are accepted as given.
- A source needs a `source_url`, or a `source_description` when it has no
  address, such as a phone call with a city clerk.
- `license` names the terms the source's data is offered under: an SPDX
  identifier such as `CC0-1.0` or `CC-BY-4.0`, or `public-domain`,
  `all-rights-reserved`, or `unknown` (looked for and not found). Works of the
  U.S. federal government are `public-domain`. `license_url` links the license
  text or the source's terms page, and `credit` is the attribution the license
  asks for. These fields are optional and do not change the source's
  `node_id`.
- The package does not require every field to be cited. Call
  `record.sourcing.check_paths(type(record))` to find citations of paths the
  record does not declare (any key under `metadata` is accepted), and
  `record.sourcing.uncited_sources()` to find sources nothing cites.

### Review: `reviews`

It's common to have humans (and now sometimes agents) review and validate the
data in a record, so the package includes a model that helps you track that
work. `reviews` records human and AI review of a record for validation and
verification: issues, warnings, and comments, with who gave each one.

```python
"reviews": [
    {
        "kind": "warning",
        "code": "url_unverified",
        "description": "Website not checked since the last board election.",
        "url": "https://github.com/example/civic-data/issues/12",
        "reviewer": "my_app",
        "reviewer_type": "programmatically_generated",
        "created_at": "2026-01-01T00:00:00Z",
    }
]
```

`kind` is `issue`, `warning`, or `comment`: an `issue` is a problem in the
record's data that needs a fix. `url` optionally links to where the note is
tracked or discussed, such as an issue or pull request in a code repository.
`reviewer_type` uses the same values as `source_type`, so a reader can tell a
person's finding from an agent's.

A note that proposes a change names the field in `field`, a dotted path in the
same form `sourcing` uses (`name`, `identifiers.census.geoid`). It carries the
value as it is now in `from_value` and the value it should become in
`to_value`; both accept any type: a string, number, list, or object. Leave
`field` out when the note is about the whole record. Call
`review.check_path(type(record))` to confirm the record has that field; it
checks paths the same way `sourcing.check_paths` does.

```python
{
    "kind": "issue",
    "code": "name_outdated",
    "description": "The district's legal name changed in 2025.",
    "field": "name",
    "from_value": "Marin City CSD",
    "to_value": "Marin City Community Services District",
    "reviewer": "jdoe",
    "reviewer_type": "human_researched",
    "created_at": "2026-01-01T00:00:00Z",
}
```

Set `resolved_at` when the note has been dealt with, or remove the review from
the stored record.

### Metadata: `metadata`

`metadata` accepts any keys. Use it for facts that have no field. Some record
types define typed keys: `metadata.population` on a Division, typed `urls` on
a Jurisdiction, and `wiki_url` (the record's Wikipedia page) on Divisions,
Jurisdictions, Organizations, and People.

### Fields the models do not declare ("extra fields")

Every model keeps keys it does not declare. They validate, stay on the object
(`record.model_extra`), and are written back out by `model_dump`, at every
level of nesting. Data your application adds is never silently dropped when a
record passes through code that uses this package.

`record.unknown_fields()` lists a record's extra fields, each with the
declared field it most resembles, so a misspelled field is not kept quietly:

```python
from civic_schemas.jurisdiction import Jurisdiction

seattle = Jurisdiction(
    ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
    name="City of Seattle",
    administrative_level="locality",
    color="blue",
)
seattle.unknown_fields()
# {'administrative_level': 'administrative_levels', 'color': None}
```

An extra field may not take the name of a value the model derives, such as a
Division's `parent_ocdid`.

Prefer `metadata` for data you mean to share: other applications look for
extra facts there, and a key in `metadata` cannot collide with a field a
later version of the package adds. If you want unknown keys rejected instead,
see [Making the models stricter](#making-the-models-stricter).

## What the models accept

The models read data as people and spreadsheets usually write it, and store
it in one form:

- **Required fields.** Only what a record cannot do without is required: a
  name or label, and the fields its links need (a Membership's `person_id`, a
  Contest's `election_id`). A Division or Jurisdiction needs an `ocdid` or an
  `id`; a Person needs an `id`, or a `legal_name` and `id_state` to derive
  one. A Division's `country` and a Jurisdiction's `classification` are
  derived from the `ocdid` when left out.
- **Names** that feed an id cannot be blank, and surrounding whitespace is
  removed when they are stored. Case and inner spacing are kept.
- **Blank values.** An empty or blank string in an optional field is read as
  None.
- **Dates and times** (`created_at`, `valid_from`, `accurate_asof`, and the
  like) accept a year (`2021`), a month (`2021-03`), a date, or a date and
  time. A partial date becomes the first day of the period. A time with no
  UTC offset is read as UTC, so every stored time can be compared with every
  other. A bare number is rejected, so a timestamp in seconds is not read as
  a date. A Person's `birth_date`, `death_date`, and other-name
  `start_date` / `end_date` (`PartialDate`) keep the precision they were
  given. An Event's `start_date` and `end_date` take a
  date, or a date and time with a UTC offset, and are written in one form
  (`2025-03-04T14:00:00-08:00`); the end cannot come before the start.
- **OCD IDs** are trimmed and lowercased, and a trailing `/` is dropped, so
  `OCD-DIVISION/country:us/state:WA/` is stored as
  `ocd-division/country:us/state:wa`. See [Open Civic Data IDs](ocd_ids.md).
- **Links** that take an OCD ID or an `id` (`division_id`,
  `jurisdiction_id`) give one error naming both forms when a value is
  neither.
- **Web addresses** are trimmed, and a bare domain gets `https://`
  (`seattle.gov` becomes `https://seattle.gov/`). A Geometry's `url` may be
  any length, for long GIS query URLs. A ContactDetail's `type` is stored in
  lowercase and its `value` trimmed.
- **Enum values** match regardless of case, spaces, `-`, and `_`
  (`At-Large` is `at_large`). Lists that describe something
  (an Organization's or session's classification, a Post's `selection`, a
  source's or reviewer's type, election and result kinds, Jurisdiction URL
  types) also accept values the package does not list, stored as given; such
  a value is a plain string, not an Enum member. Lists whose values carry
  rules stay closed: a Jurisdiction's classification (a legislature or other
  body is an Organization, and the error says so), a Post's classification,
  relationship roles, and relationship target models.
- **Partial lists.** An Organization may give its `total_seats` without any
  of its Posts. A Jurisdiction may list a committee without its parent body. A ballot measure's `options`
  may be empty while unknown, but not a single choice.
- **Assignment** is validated: `record.url = "seattle.gov"` stores
  `https://seattle.gov/`, and assigning an invalid value, or changing a key
  field so the stored `id` no longer matches, raises a `ValidationError`.

## Subclassing and inherited fields

Much of this guide asks you to *subclass* a model. A subclass is a new class
built on an existing one:

```python
from civic_schemas.organization import Organization


class MyOrganization(Organization):
    ...
```

`MyOrganization` *inherits* everything `Organization` has: every field, every
validation rule, and every method. You add to it or change it only where you
need to. A `MyOrganization` is still an `Organization`, so any code that
expects an `Organization` accepts it.

The published models use inheritance too. Every model builds on
`CivicModel`, which keeps unknown keys and provides `list_fields()`.
`Organization` is a subclass of `Record`, and inherits `created_at`,
`updated_at`, `deleted_at`, `identifiers`, `sourcing`, `reviews`, and
`metadata` from it. Those fields are on every Organization, even though they
do not appear in the `class Organization(Record):` body in
`organization.py`.

**When a field is missing from a model's class body, look at the classes it
inherits from**: the names in parentheses after the class name (`Record`
above), and theirs in turn. To see the full list in one place, ask the model:

```python
>>> Organization.list_fields()
['id', 'jurisdiction_id', 'parent_id', 'name', 'classification', ...,
 'valid_from', 'valid_to', 'created_at', 'updated_at', 'deleted_at',
 'identifiers', 'sourcing', 'reviews', 'metadata']
```

Every model has `list_fields()`. It returns every field, inherited ones
included, in the order the model writes them out; for a record that is its
own fields first, then `valid_from` / `valid_to` and the timestamps, and the
shared fields last. Unknown keys a particular object
holds are not listed; they are in its `model_extra`. Pydantic's own
`model_fields` has the same names in declaration order, inherited fields
first.

The same holds for your own subclasses: a `MyOrganization` whose body
declares only two methods still has every Organization field, and
`MyOrganization.list_fields()` shows them, along with any fields it adds.
Most code editors also jump to a parent class with "go to definition".

A field you add in a subclass is a declared field, typed and validated like
any other. Only keys that no class declares go to `model_extra`:

```python
class MyOrganization(Organization):
    my_app_id: str | None = None


council = MyOrganization(
    name="Seattle City Council",
    created_at="2026-01-01T00:00:00Z",
    my_app_id="A-1042",
    color="blue",
)
"my_app_id" in MyOrganization.list_fields()  # True: a declared field
council.model_extra                           # {'color': 'blue'}

# Read by the published model, which does not declare my_app_id:
Organization.model_validate(council.model_dump()).model_extra
# {'my_app_id': 'A-1042', 'color': 'blue'}
```

## Timestamps: when a record changed

Every record inherits four timestamps from `Record`. They describe the
record itself, the data your application holds, not the real world:

| Field | Default | Holds |
|---|---|---|
| `accurate_asof` | `None` | When the record's facts were last checked and found correct. A check that finds nothing to change advances it and leaves `updated_at` alone. |
| `created_at` | `None` | When the record was first created. Set it once and keep it on every later update or re-import. |
| `updated_at` | `None` | When the record's content last changed. |
| `deleted_at` | `None` | When the record was soft-deleted; `None` while it is current. |

A record writes its own fields, then `valid_from` / `valid_to`, then these
four timestamps, then any unknown keys, then the shared fields.

Dates about the real world are the validity window, `valid_from` /
`valid_to`, which every model built on `ValidityWindow` has: every record,
and the parts of a record that begin and end on their own (a boundary
geometry, a relationship, a seat, a contact detail, a ticket offer). The
window is when the thing existed or applied: when a government, body, seat,
or boundary existed, when a person held a membership, when a contact detail
was in use. Both ends are optional, a year or month alone is stored as the
first day of that period, and `valid_to` cannot be before `valid_from`. A
dissolved government gets `valid_to`, not `deleted_at`.

### How applications use them

- **Sync and incremental export.** A consumer asks for records with
  `updated_at` after its last sync, instead of re-reading everything.
- **Conflict checks.** Before overwriting a stored record, compare its
  `updated_at` with the one your edit started from; if they differ, someone
  else changed it first.
- **Display and audit.** "Last updated" in a user interface, or a trail of
  when each record changed.
- **Soft delete.** Set `deleted_at` instead of removing the record, and filter
  deleted records out of current views. Deletions then travel with the data:
  a consumer that syncs on `updated_at` learns a record was removed (set
  `updated_at` too when you delete), which it cannot learn from a record that
  is simply gone. Clearing `deleted_at` restores the record.

These work only if `updated_at` changes when the content changes and not
otherwise. Saving or re-importing an unchanged record should keep its
existing `updated_at`; otherwise every record looks new on every run, and
consumers re-sync data that has not changed. Compare content without the
timestamps to decide:

```python
from datetime import UTC, datetime

from civic_schemas.organization import Organization

TIMESTAMPS = {"created_at", "updated_at", "deleted_at"}


def save(stored: Organization | None, incoming: Organization) -> Organization:
    if stored is None:
        return incoming
    if stored.model_dump(exclude=TIMESTAMPS) == incoming.model_dump(exclude=TIMESTAMPS):
        return stored  # unchanged: keep both timestamps
    return incoming.model_copy(
        update={"created_at": stored.created_at, "updated_at": datetime.now(UTC)}
    )
```

Use timezone-aware UTC datetimes (`datetime.now(UTC)`, not
`datetime.now()`); a datetime without a time zone is read as UTC.
`model_dump(mode="json")` writes them as ISO 8601 strings, such as
`2026-01-01T00:00:00Z`.

### Defaulting to the current time

The timestamps default to `None` because the package cannot
know when your application wrote a record. A default of "now" would stamp a
record as changed every time it is built, including when you load stored
data that has no `updated_at`, and two builds of the same record would not be
equal.

If your application stamps records as it creates them, default the
timestamps to the current time in a subclass:

```python
from datetime import UTC, datetime

from pydantic import Field

from civic_schemas.organization import Organization


def utc_now() -> datetime:
    return datetime.now(UTC)


class MyOrganization(Organization):
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


MyOrganization(name="Seattle City Council").updated_at  # the current time
```

A re-declared field keeps its place in the output, so `list_fields()` is
unchanged. The default applies whenever the key is missing, including when
you load a stored record without one; if that would give old records a
misleading time, leave the default at `None` and set the timestamp where your
application writes records. Leave `deleted_at` at `None` and set it when a
record is deleted.

## Pydantic's built-in helpers

The models are [Pydantic](https://docs.pydantic.dev/) models, so Pydantic's
own methods work on every one of them. The ones you will use most:

| Helper | What it does |
|---|---|
| `Model.model_validate(data)` | Build a model from a dict (or an object), validating every field. This checks types and can apply custom validators you have added, too. Raises `ValidationError` if the data is invalid. |
| `Model.model_validate_json(text)` | The same, from a JSON string. |
| `obj.model_dump()` | The model as a dict of Python values (datetimes stay `datetime`, URLs stay URL objects). |
| `obj.model_dump(mode="json")` | The model as a dict of JSON-safe values (datetimes and URLs become strings, enums their values). Use this before writing YAML or JSON yourself. |
| `obj.model_dump_json()` | The model as a JSON string. |
| `obj.model_copy(update={...})` | A copy with some fields changed. The update is **not** validated; to check it, run the copy back through `model_validate(copy.model_dump())`. Assigning a field instead (`obj.name = ...`) is validated. |
| `Model.model_fields` | Each field's definition: `.annotation` (its type), `.is_required()`, `.description`, `.default`. Names are in declaration order, inherited fields first. |
| `obj.model_extra` | Keys in the input data that the model does not declare, as a dict. These are not fields of the model, but values passed in when reading data from another source; they are kept on the object and written back out by `model_dump`. Every model here sets Pydantic's `extra="allow"`; see [Extra data](https://docs.pydantic.dev/latest/concepts/models/#extra-data) in the Pydantic documentation, and [Fields the models do not declare](#fields-the-models-do-not-declare-extra-fields) in this guide. Hint: fields you add in a subclass are real fields, not extras; see them with `list_fields()` (see [Subclassing and inherited fields](#subclassing-and-inherited-fields)). |
| `Model.model_json_schema()` | A JSON Schema for the model, for validating data in other languages or generating forms and docs. Every record's dump validates against it. |

`model_dump` and `model_dump_json` take options that shape the output:

- `exclude_none=True` drops fields whose value is `None`.
- `exclude_unset=True` keeps only fields that were given a value (or set by
  the model itself, such as a derived `id`).
- `include={...}` / `exclude={...}` pick fields by name.

Two helpers come from this package rather than Pydantic: `list_fields()`
(see [Subclassing and inherited fields](#subclassing-and-inherited-fields))
and the `from_app` / `to_app` mapping hooks (see
[Mapping your own data](#mapping-your-own-data)).

```python
from pydantic import ValidationError

from civic_schemas.jurisdiction import Jurisdiction

SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"

seattle = Jurisdiction.model_validate(
    {"ocdid": SEATTLE, "name": "City of Seattle", "my_app_id": "seattle"}
)
seattle.model_extra                          # {'my_app_id': 'seattle'}
seattle.model_dump(mode="json", exclude_none=True)
[name for name, field in Jurisdiction.model_fields.items() if field.is_required()]
# ['name']

try:
    Jurisdiction.model_validate({"ocdid": SEATTLE, "url": "not a url"})
except ValidationError as error:
    [problem["loc"] for problem in error.errors()]
    # [('name',), ('url',)]
```

## Mapping your own data

Every record, and every `Post`, `Vote`, and `LegislativeSession`, has two
methods for your mapping code:

- `from_app(data)`, a class method that builds the model from your
  application's data;
- `to_app()`, which converts the model back to your application's data.

On the published models both are placeholders that raise
`NotImplementedError`. [Subclass](#subclassing-and-inherited-fields) the model
and override them. The subclass is still an instance of the published model,
so any code written against `civic_schemas` accepts it.

Whatever your data looks like, the conventions are the same:

- Put your id for the object in `identifiers` under your application's
  authority, so `to_app` (and other applications) can find it again.
- Put facts with no field in `metadata` where the model has it; anything else
  is kept as an extra field.
- Build nested models with their own subclasses, and build a record that
  names another (a Post naming its Organization) after the record it names.

### Example 1: Popolo data

An application that stores [Popolo](https://www.popoloproject.com/specs/)
JSON maps it like this, following
[schema_alignment/popolo_alignment.md](schema_alignment/popolo_alignment.md).
Popolo's `founding_date` / `dissolution_date` and `start_date` / `end_date`
become `valid_from` / `valid_to`; a Post with an `area_id` is a district seat.
Popolo keeps posts beside their organization, as the package does, so a
post's `from_app` takes the Organization it belongs to. Popolo has no
jurisdiction, so the organization's `from_app` takes the government's OCD ID:
an Organization's `id` is built from its Jurisdiction and name, and without
one the Organization has no `id`.

```python
from datetime import UTC, datetime
from typing import Any

from civic_schemas.organization import Organization
from civic_schemas.post import Post

APP = "my_popolo"


class PopoloPost(Post):
    @classmethod
    def from_app(
        cls, data: dict[str, Any], organization: Organization | None = None
    ) -> "PopoloPost":
        area_id = data.get("area_id")
        return cls(
            organization_id=(organization.ocdid or organization.id) if organization else None,
            label=data["label"],
            role=data.get("role"),
            classification="district" if area_id else "at_large",
            division_id=area_id,
            valid_from=data.get("start_date"),
            valid_to=data.get("end_date"),
            identifiers=[{"authority": APP, "id_type": "post", "value": data["id"]}],
        )

    def to_app(self, organization_id: str | None = None) -> dict[str, Any]:
        popolo = {
            "id": self.identifiers.get("post", authority=APP).value,
            "label": self.label,
            "role": self.role,
            "organization_id": organization_id,
            "area_id": self.division_id,
            "start_date": self.valid_from.date().isoformat() if self.valid_from else None,
            "end_date": self.valid_to.date().isoformat() if self.valid_to else None,
        }
        return {key: value for key, value in popolo.items() if value is not None}


class PopoloOrganization(Organization):
    @classmethod
    def from_app(
        cls, data: dict[str, Any], jurisdiction_id: str | None = None
    ) -> "PopoloOrganization":
        return cls(
            jurisdiction_id=jurisdiction_id,
            name=data["name"],
            classification=data.get("classification"),
            other_names=[other["name"] for other in data.get("other_names", [])],
            valid_from=data.get("founding_date"),
            valid_to=data.get("dissolution_date"),
            identifiers=[
                {"authority": APP, "id_type": "organization", "value": data["id"]}
            ],
            created_at=datetime.now(UTC),
        )

    def to_app(self) -> dict[str, Any]:
        popolo = {
            "id": self.identifiers.get("organization", authority=APP).value,
            "name": self.name,
            # An open list: an Enum member, or a value the package does not list.
            "classification": getattr(self.classification, "value", self.classification),
            "other_names": [{"name": name} for name in self.other_names] or None,
            "founding_date": self.valid_from.date().isoformat() if self.valid_from else None,
            "dissolution_date": self.valid_to.date().isoformat() if self.valid_to else None,
        }
        return {key: value for key, value in popolo.items() if value is not None}
```

```python
SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"

council = PopoloOrganization.from_app(
    {
        "id": "ocd-organization/2f0c5e2b-9b0e-4c55-9a40-6a0d2f7f1c11",
        "name": "Seattle City Council",
        "classification": "legislature",
        "other_names": [{"name": "City Council"}],
    },
    jurisdiction_id=SEATTLE,
)
district = PopoloPost.from_app(
    {
        "id": "seattle-council-district-1",
        "label": "District 1",
        "role": "Councilmember",
        "area_id": "ocd-division/country:us/state:wa/place:seattle/council_district:1",
    },
    council,
)
council.id  # built from the jurisdiction and the name
council.ocdid  # "ocd-organization/" followed by council.id
district.organization_id == council.ocdid  # True: the post names its organization
# Popolo's own "ocd-organization/2f0c…" id is in council.identifiers, not in ocdid.
organization = council.to_app()  # back to Popolo JSON
post = district.to_app(organization_id=organization["id"])
```

A Post gets its `id` once it names an Organization that has an `id`: here
from the `jurisdiction_id` passed to the organization's `from_app`. An
Organization with no `jurisdiction_id` has no `id`, and a Post naming none
has no `id` either.

An override may take extra arguments, like the Organization above, as long
as the first argument is your data.

### Example 2: My Civic Data App, with methods named for your app

The hooks are a convention, not a limit. A subclass can carry conversions to
and from your own models under names that say what they convert, which helps
when one model has more than one source. Here My Civic Data App keeps
councils in its own `Council` model and names its methods after itself; its
`from_app` and `to_app` hand off to them, so code written against the hooks
still works.

```python
from datetime import UTC, datetime

from pydantic import BaseModel

from civic_schemas.organization import Organization


class Council(BaseModel):
    """How My Civic Data App stores a council in its own database."""

    council_id: int
    city_ocd_id: str
    title: str
    website: str | None = None
    theme_color: str = "blue"


class MyOrganization(Organization):
    @classmethod
    def from_my_civic_data_app(cls, council: Council) -> "MyOrganization":
        return cls(
            jurisdiction_id=council.city_ocd_id,
            name=council.title,
            url=council.website,
            identifiers=[
                {
                    "authority": "my_civic_data_app",
                    "id_type": "council",
                    "value": str(council.council_id),
                }
            ],
            metadata={"theme_color": council.theme_color},
            created_at=datetime.now(UTC),
        )

    def to_my_civic_data_app(self) -> Council:
        council_id = self.identifiers.get("council", authority="my_civic_data_app")
        return Council(
            council_id=int(council_id.value),
            city_ocd_id=self.jurisdiction_id,
            title=self.name,
            website=str(self.url) if self.url else None,
            theme_color=self.metadata.model_extra["theme_color"],
        )

    @classmethod
    def from_app(cls, data: Council) -> "MyOrganization":
        return cls.from_my_civic_data_app(data)

    def to_app(self) -> Council:
        return self.to_my_civic_data_app()
```

The app's own id travels in `identifiers`, and `theme_color`, which has no
field in the shared model, travels in `metadata`. Another application reading
the record sees a standard Organization; My Civic Data App gets its `Council`
back with the same values, except that URLs come back normalized
(`https://council.seattle.gov` becomes `https://council.seattle.gov/`).

### One model, several mappers

A subclass can hold as many mappers as you need, one per source or
destination. A common pattern is to import from a public dataset and export
to your own models. Here a Division is imported from a row of the Census
Bureau's Gazetteer places file and exported to My Civic Data App's `Place`
model:

```python
from datetime import UTC, datetime

from pydantic import BaseModel

from civic_schemas.division import Division


class Place(BaseModel):
    """How My Civic Data App stores a place in its own database."""

    geoid: str
    name: str
    ocd_id: str


class MyDivision(Division):
    @classmethod
    def from_census(cls, row: dict[str, str], ocdid: str) -> "MyDivision":
        """Import a row of the Census Gazetteer places file."""
        return cls(
            ocdid=ocdid,
            country="us",
            display_name=row["NAME"],
            identifiers=[
                {"authority": "census", "id_type": "geoid", "value": row["GEOID"]}
            ],
            accurate_asof=datetime.now(UTC),
            created_at=datetime.now(UTC),
        )

    def to_my_civic_data_app(self) -> Place:
        """Export to My Civic Data App's own Place model."""
        return Place(
            geoid=self.identifiers.get("geoid", authority="census").value,
            name=self.display_name,
            ocd_id=self.ocdid,
        )
```

```python
seattle = MyDivision.from_census(
    {"GEOID": "5363000", "NAME": "Seattle city", "USPS": "WA"},
    ocdid="ocd-division/country:us/state:wa/place:seattle",
)
place = seattle.to_my_civic_data_app()
```

Between the two steps `seattle` is an ordinary Division: you can validate it,
share it, or pass it to other code that uses `civic_schemas`. Add a
`from_<source>` or `to_<destination>` method for each further source or
destination (a state open data portal, another application's API), and
point `from_app` / `to_app` at whichever pair your application uses most.

The same subclass can also be made strict; see
[Making the models stricter](#making-the-models-stricter). This lets you apply
your own validation rules in your own data pipelines.

## Relationships: edges between governments

Civic data rarely fits a clean hierarchy. Two governments are often connected
without one being the parent of the other, and a place can lie in more than
one county. `relationships` records those connections as edges: each entry
names one target and the target's role.

| Record | Records edges to, for example | Roles |
|---|---|---|
| Jurisdiction, Organization | a Jurisdiction, an Organization, or a Person | the authority roles below |
| Event | a Jurisdiction, an Organization, a Person, or a Motion | the Event roles below |
| Division | another Division | the spatial roles below |

A relationship can target any `civic_schemas` record, named by two fields:

- **`target_model`**: the target's model, a `TargetModel` value. Those are
  the names of the models that have an `id`: `"Jurisdiction"`,
  `"Organization"`, `"Person"`, `"Division"`, `"Event"`, `"Motion"`, and so
  on. You can also pass the class itself, `target_model=Jurisdiction`, or
  your own subclass of it; the package model's name is stored.
- **`target_id`**: the target's OCD ID, such as
  `ocd-jurisdiction/country:us/state:ca/county:marin/government` or
  `ocd-organization/<id>`, or its `id` when it has none. An OCD ID must be
  of the type `target_model` names (see
  [Record OCD IDs](ocd_ids.md#record-ocd-ids)).

Marin City, California shows why. Marin City is a census-designated place in
Marin County: an unincorporated community with no city government.

- **The hierarchy.** Its Division,
  `ocd-division/country:us/state:ca/cdp:marin_city`, sits directly under the
  state: like a city, a census-designated place can cross county lines, so
  its OCD ID does not name a county. The County of Marin governs it as
  unincorporated county territory.
- **The government that serves it.** Local services are provided by the
  Marin City Community Services District, an independent special district
  with its own elected board. It is not part of county government, and the
  county is not its parent. The Division's `jurisdiction_id` names the
  district.
- **The edge.** The Marin Local Agency Formation Commission (LAFCo) approves
  the district's boundaries and the services it may provide. LAFCo neither
  contains the district nor is contained by it, so the connection is a
  Relationship on the district's record:

```python
from civic_schemas.jurisdiction import Jurisdiction

csd = Jurisdiction.model_validate(
    {
        "ocdid": (
            "ocd-jurisdiction/country:us/state:ca/cdp:marin_city"
            "/special_district:marin_city_community_services_district"
            "/special_purpose_district"
        ),
        "name": "Marin City Community Services District",
        "classification": "special_purpose_district",
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
        "relationships": [
            {
                "relationship_type": "boundary_authority",
                "target_model": "Jurisdiction",
                "target_id": (
                    "ocd-jurisdiction/country:us/state:ca/county:marin/boundary_authority"
                ),
                "description": "Marin LAFCo approves the district's boundaries and services.",
            },
        ],
    }
)
```

That Marin City lies in Marin County is a fact about the two areas, so it is
recorded on Marin City's Division, as a `within` edge to the county's Division
(see [Spatial edges between Divisions](#spatial-edges-between-divisions)).

- **The commission and the county.** LAFCo is itself a Jurisdiction, with
  the classification `boundary_authority`. It covers the same area as the
  County of Marin, so the two share the county's Division: LAFCo is
  `ocd-jurisdiction/country:us/state:ca/county:marin/boundary_authority`,
  beside the county's `…/county:marin/government`. The Division's
  `jurisdiction_id` names only the county. LAFCo is an independent
  commission, not a county department, yet it is tied to the county: the
  Board of Supervisors appoints two of its commissioners, and the county pays
  a share of its budget. Those ties are Relationships on LAFCo's record,
  naming the county's roles. Sharing the county's Division already says the
  two cover the same area, so no spatial edge is needed:

```python
marin_county = "ocd-jurisdiction/country:us/state:ca/county:marin/government"

lafco = Jurisdiction.model_validate(
    {
        "ocdid": "ocd-jurisdiction/country:us/state:ca/county:marin/boundary_authority",
        "name": "Marin Local Agency Formation Commission",
        "classification": "boundary_authority",
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
        "relationships": [
            {
                "relationship_type": "appointing_authority",
                "target_model": "Jurisdiction",
                "target_id": marin_county,
                "description": "The Board of Supervisors appoints two of the commissioners.",
            },
            {
                "relationship_type": "funder",
                "target_model": "Jurisdiction",
                "target_id": marin_county,
                "description": "The county pays its share of the commission's budget.",
            },
        ],
    }
)
```

- **Record the edge once**, on the record it describes. `relationship_type`
  names the target's role: LAFCo is the district's `boundary_authority`, and
  the county is LAFCo's `appointing_authority` and `funder`. Neither LAFCo
  nor the county lists these back.
- **Roles between governments and bodies**: `legislative_authority`,
  `funder`, `boundary_authority`, `appointing_authority`, and `member_of`. A
  government that both legislates for and funds another is two entries.
- **Roles on an Event**: `host`, `sponsor`, `funder`, `speaker`, `attendee`,
  `invited`, and `subject`.

### Spatial edges between Divisions

An area's place in the OCD ID hierarchy already says which areas contain it:
`…/place:seattle/council_district:1` lies in Seattle. A Division's
`relationships` record what the hierarchy cannot, comparing its area with
another Division's. Each entry names the other Division as its target, with
`target_model` `"Division"`. The spatial roles use the OGC Simple Features
predicate names that PostGIS, Shapely, and GeoPandas also use, and read
holder, type, target: `within` on a Division means its area lies within the
target's.

| Type | The holder's area |
|---|---|
| `equals` | is the same as the target's (coextensive) |
| `within` | lies entirely inside the target's |
| `contains` | entirely encloses the target's; the inverse of `within` |
| `overlaps` | shares part of the target's, and each extends beyond the other |
| `touches` | shares a boundary with the target's but no area |

- **Record only what the OCD ID does not say.** No edge is needed from a
  Division to the areas above it in its OCD ID.
- **Record the most specific type** (`equals` rather than `within`), and
  record each pair once, on one of the two Divisions: `within` on the smaller,
  or `contains` on the larger, not both.
- Spatial roles are recorded only on Divisions, and a Division records only
  spatial roles. A spatial role always targets a Division. The only other
  role that may target a Division is an Event's `subject`, as for a
  redistricting hearing about a ward.

The City of Atlanta lies mostly in Fulton County and partly in DeKalb County.
Its OCD ID, `ocd-division/country:us/state:ga/place:atlanta`, sits under the
state, because an OCD ID has one parent and cannot name both counties. The
city's Division says how its area compares with each county's. It is not
`within` either one, since part of the city lies outside each, so each edge
is `overlaps`:

```python
from civic_schemas.division import Division

atlanta = Division.model_validate(
    {
        "ocdid": "ocd-division/country:us/state:ga/place:atlanta",
        "display_name": "Atlanta",
        "country": "us",
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
        "relationships": [
            {
                "relationship_type": "overlaps",
                "target_model": "Division",
                "target_id": "ocd-division/country:us/state:ga/county:fulton",
                "description": "Most of the city lies in Fulton County.",
            },
            {
                "relationship_type": "overlaps",
                "target_model": "Division",
                "target_id": "ocd-division/country:us/state:ga/county:dekalb",
                "description": "The eastern part of the city lies in DeKalb County.",
            },
        ],
    }
)
```

A place entirely inside one county, whose OCD ID sits under the state,
records `within` that county instead. Marin City lies entirely in Marin
County:

```python
marin_city = Division.model_validate(
    {
        "ocdid": "ocd-division/country:us/state:ca/cdp:marin_city",
        "display_name": "Marin City",
        "country": "us",
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
        "relationships": [
            {
                "relationship_type": "within",
                "target_model": "Division",
                "target_id": "ocd-division/country:us/state:ca/county:marin",
            },
        ],
    }
)
```

### Adding roles, target models, and relationships on other models

The roles are an Enum, `RelationshipType`, so that every application reads
an edge the same way. Python does not allow subclassing an Enum that has
members, so an application that needs its own role defines its own Enum and
widens the model to accept it. Each model lists the roles it may record in
`relationship_roles`:

```python
from enum import Enum

from pydantic import Field

from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.shared.relationship import (
    GOVERNMENT_ROLES,
    Relationship,
    RelationshipType,
)


class MyRelationshipType(str, Enum):
    CONTRACTOR = "contractor"


class MyRelationship(Relationship):
    relationship_type: RelationshipType | MyRelationshipType


class MyJurisdiction(Jurisdiction):
    relationship_roles = GOVERNMENT_ROLES | {MyRelationshipType.CONTRACTOR}
    relationships: list[MyRelationship] = Field(default_factory=list)
```

Target models work the same way. `TargetModel` lists only package models, so
that every application can follow the edge. To target a model of your own,
such as a bill, define an Enum for it and widen `target_model`:

```python
from civic_schemas.shared.relationship import TargetModel


class MyTargetModel(str, Enum):
    BILL = "Bill"


class MyEventRelationship(Relationship):
    target_model: TargetModel | MyTargetModel
```

Other applications will not know what a `"Bill"` target is, so record such
edges for your own use.

Jurisdiction, Organization, Event, and Division get `relationships` from the
`RelationshipHolder` mixin. To give another model relationships, add the
mixin, list the roles it may record, and declare the field:

```python
from civic_schemas.person import Person
from civic_schemas.shared.relationship import RelationshipHolder


class MyPerson(RelationshipHolder, Person):
    relationship_roles = frozenset({RelationshipType.MEMBER_OF})
    relationships: list[Relationship] = Field(default_factory=list)
```

The mixin fills each relationship's `id` from the record's id and the
relationship's type, `target_id`, and `valid_from`, and checks an `id` that is
given. It rejects a role the model does not list, a relationship that targets
the record itself, and a role, target, and `valid_from` that repeat. The
record keeps copies, so a Relationship object passed in is not changed.

If a role you need is widely used in civic data, we welcome a proposal: open
an [issue](https://github.com/openstates/jurisdictions/issues) describing the
role, an example, and where it is used.

### Rules for every relationship

- **Not for nesting**: a committee inside its council uses `parent_id`, and a
  person's seat uses a Membership.
- Each relationship gets a deterministic `id`; cite it under
  `relationships.<id>` in `sourcing`. `valid_from` and `valid_to` date it.
- A relationship that ended and later began again is two entries with
  different `valid_from` dates, such as a city that left a council of
  governments and rejoined it.

## schema.org and search engines

[schema.org](https://schema.org/) is the vocabulary search engines read in
structured data. When a web page includes a record as schema.org JSON-LD in a
`<script type="application/ld+json">` tag, search engines such as Google can
tell that the page describes a government, a public body, a person, or a
meeting, not only text that mentions one. Google uses this structured data
to understand pages and to show eligible pages as rich results; events, for
example, can appear in Search's event listings with their date and location.

The models line up with schema.org wherever schema.org has a matching type,
so an export is a renaming of fields rather than a translation:

- Division → `AdministrativeArea` (or `City`, `State`, `SchoolDistrict`)
- Jurisdiction and Organization → `GovernmentOrganization`; parties →
  `PoliticalParty`
- Person → `Person`; Membership → `OrganizationRole`
- Event → `Event`, with its `location` (a `Place`), `virtual_locations`,
  `attendance_mode`, and `offers` taken from schema.org's own Event
  properties
- Image → `ImageObject`; ContactDetail → `ContactPoint`; Identifier →
  `PropertyValue`

Seats, elections, contests, and legislative votes have no schema.org type;
those models follow Open Civic Data, Popolo, and NIST instead. The
property-by-property mapping, including what each side has that the other
does not, is in
[schema_alignment/schemaorg_alignment.md](schema_alignment/schemaorg_alignment.md).

## Making the models stricter

The published models keep unknown keys and require only what identifies a
record. An application that wants more checking subclasses the models it
uses.

```python
from pydantic import ConfigDict, Field, model_validator

from civic_schemas.organization import LegislativeSession, Organization


class StrictLegislativeSession(LegislativeSession):
    model_config = ConfigDict(extra="forbid")


class StrictOrganization(Organization):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(description="How the body's seats are made up.")
    legislative_sessions: list[StrictLegislativeSession] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_sourcing(self) -> "StrictOrganization":
        self.sourcing.check_paths(type(self))
        uncited = self.sourcing.uncited_sources()
        if uncited:
            raise ValueError(f"Sources no field cites: {uncited}")
        return self
```

- **Reject unknown keys** with `model_config = ConfigDict(extra="forbid")`.
  Set it in the class body of every model you subclass. Pydantic merges the
  configs of a class's bases from left to right, so a "forbid" set on a mixin
  listed before the published model is overridden by the published model's
  "allow".
- **Strictness does not reach nested models on its own.** `StrictOrganization`
  rejects unknown keys at its top level only. To reject them inside its
  sessions, subclass `LegislativeSession` as well and re-declare the field
  that holds it (`legislative_sessions: list[StrictLegislativeSession]`).
  Repeat for each nested model you want checked:
  `Review`, `ContactDetail`, `Relationship`, and so on. Leave `Metadata`
  open. Two containers need one more step:
  - `Identifiers`: re-declare `root: list[MyIdentifier]` in a subclass.
  - `Sourcing`: set the class variable `source_model` to your `Source` and
    re-declare `sources: dict[str, MySource]`.
- **Require a field** by re-declaring it without a default, as with
  `description` above. A re-declared field keeps its place in the serialized
  order.
- **Add your own rules** with a `model_validator`. For example, calling
  `sourcing.check_paths` and `sourcing.uncited_sources` in one turns the
  provenance checks on. Those are helpers this package provides for managing
  `sourcing`; add validators for your own rules the same way.
- A strict subclass is still an instance of the published model, so code
  written against `civic_schemas` accepts it.
