# Schemas

This document describes the record schemas used in the OpenStates Jurisdictions project: each record type, its fields, and how it is identified and stored.

**For a visual overview of how these models relate to each other, see [docs/data_model_relationships.md](docs/data_model_relationships.md).**

## Quick Reference

The models follow published civic data specifications so records can be
exchanged with other projects:

- **Open Civic Data (OCD)**: [OCD alignment](schemas/docs/schema_alignment/ocd_alignment.md)
- **Popolo**: [Popolo alignment](schemas/docs/schema_alignment/popolo_alignment.md)
- **NIST Election Results Common Data Format (SP 1500-100 v2)**: [NIST alignment](schemas/docs/schema_alignment/nist_alignment.md)
- **Google Civic Information API**: [Google Civic alignment](schemas/docs/schema_alignment/google_civic_alignment.md)
- **Open States**: [Open States alignment](schemas/docs/schema_alignment/openstates_alignment.md)
- **CivicPatch** (local officials data): [CivicPatch alignment](schemas/docs/schema_alignment/civicpatch_alignment.md)
- **schema.org** (export): [schema.org alignment](schemas/docs/schema_alignment/schemaorg_alignment.md)

"Project-defined" models have no external specification.

### Core Civic Data Models

| Model | File | Specification | Description |
|---|---|---|---|
| **Division** | `schemas/src/civic_schemas/division.py` | [OCD Division](schemas/docs/schema_alignment/ocd_alignment.md#division--ocd-division) | A geo-political area identified by an OCD Division ID. Holds geometry from one Census series, its boundary (centroid and extent), and population metadata. |
| **Jurisdiction** | `schemas/src/civic_schemas/jurisdiction.py` | [OCD Jurisdiction](schemas/docs/schema_alignment/ocd_alignment.md#jurisdiction--ocd-jurisdiction) | The government that governs a Division. Has a classification (`ClassificationEnum`) and typed URLs (`URLObject`). Its OCD ID is `ocd-jurisdiction/<division>/<classification>`. |
| **Organization** | `schemas/src/civic_schemas/organization.py` | [Popolo Organization](schemas/docs/schema_alignment/popolo_alignment.md#organization--organization) | A body within a government (council, board, committee) or a political party. Uses Popolo classifications and holds its Posts and LegislativeSessions. |
| **Post** | `schemas/src/civic_schemas/post.py` | [Popolo Post](schemas/docs/schema_alignment/popolo_alignment.md#post--post) | A seat in an Organization, e.g. "District 1". Either a district seat or an at-large seat, with a `Term` set by charter or statute. |
| **Person** | `schemas/src/civic_schemas/person.py` | [Popolo Person](schemas/docs/schema_alignment/popolo_alignment.md#person--person) | A person who holds or has held a Post. Identified by legal name and `id_state`; `name` is the name as commonly written, and `OtherName`s hold alternate or former names. |
| **Membership** | `schemas/src/civic_schemas/membership.py` | [Popolo Membership](schemas/docs/schema_alignment/popolo_alignment.md#membership--membership) | A Person's membership in an Organization, usually holding one of its Posts. For people only: a government or body that belongs to another uses a `member_of` Relationship. |
| **LegislativeSession** | `schemas/src/civic_schemas/organization.py` | [OCD legislative session](schemas/docs/schema_alignment/ocd_alignment.md#legislativesession--ocd-jurisdiction-legislative_sessions) | A named period in which a body meets and acts, either regular or special. |

### Elections

| Model | File | Specification | Description |
|---|---|---|---|
| **Election** | `schemas/src/civic_schemas/election.py` | [OCDEP 20](schemas/docs/schema_alignment/ocd_alignment.md#models-derived-from-ocd) | The contests held on one date for one Division. |
| **CandidateContest** | `schemas/src/civic_schemas/election.py` | [OCDEP 20](schemas/docs/schema_alignment/ocd_alignment.md#models-derived-from-ocd) | A contest among candidates for one or more Posts (`ContestPost`). |
| **BallotMeasureContest** | `schemas/src/civic_schemas/election.py` | [OCDEP 20](schemas/docs/schema_alignment/ocd_alignment.md#models-derived-from-ocd) | A vote on a proposition, initiative, or recall. |
| **RetentionContest** | `schemas/src/civic_schemas/election.py` | [OCDEP 20](schemas/docs/schema_alignment/ocd_alignment.md#models-derived-from-ocd) | A vote on whether an officeholder keeps their seat, e.g. judicial retention. |
| **PartyContest** | `schemas/src/civic_schemas/election.py` | [OCDEP 20](schemas/docs/schema_alignment/ocd_alignment.md#models-derived-from-ocd) | A contest among parties (`ContestParty`). |
| **Candidacy** | `schemas/src/civic_schemas/election.py` | [OCDEP 20](schemas/docs/schema_alignment/ocd_alignment.md#models-derived-from-ocd) | A person running for a Post in a candidate contest, with a status before the vote. |
| **ContestResult** | `schemas/src/civic_schemas/election.py` | [NIST SP 1500-100](schemas/docs/schema_alignment/nist_alignment.md) | One contest's reported results for one reporting Division, made of `SelectionResult` and `VoteCount`. |

The enumerations in `election.py` (election type, vote variation, ballot
measure type, candidate status, results status, count type) use the NIST code
lists.

### Proceedings

| Model | File | Specification | Description |
|---|---|---|---|
| **Event** | `schemas/src/civic_schemas/proceedings.py` | [Popolo Event](schemas/docs/schema_alignment/popolo_alignment.md#event--event) | Any civic event people may attend: a meeting, hearing, town hall, campaign rally, or community event. Run by an `organizer` (a Person, Organization, or Jurisdiction); other roles are Relationships. `location` is a `Venue` (name, room, street address, coordinates) and `virtual_locations` hold online links (Zoom, livestream); `url` is the event's official page, for RSVP or adding it to a calendar. Also `attendance_mode`, `maximum_attendee_capacity`, `offers` (tickets or registration), and `recordings`. |
| **Motion** | `schemas/src/civic_schemas/proceedings.py` | [Popolo Motion](schemas/docs/schema_alignment/popolo_alignment.md#motion--motion) | A formal proposal put to a body for a decision. |
| **VoteEvent** | `schemas/src/civic_schemas/proceedings.py` | [Popolo Vote Event and Count](schemas/docs/schema_alignment/popolo_alignment.md#voteevent-and-count--vote-event-and-count) | One vote on a motion, with its tallies (`Count`). |
| **Vote** | `schemas/src/civic_schemas/proceedings.py` | [Popolo Vote](schemas/docs/schema_alignment/popolo_alignment.md#vote--vote) | One voter's vote in a VoteEvent. |
| **Speech** | `schemas/src/civic_schemas/proceedings.py` | [Popolo Speech](schemas/docs/schema_alignment/popolo_alignment.md#speech--speech) | A speech, question, or answer given at an Event. |

### Shared building blocks

| Model | File | Specification | Description |
|---|---|---|---|
| **Record** | `schemas/src/civic_schemas/shared/record.py` | Project-defined | Base class for top-level records. Holds timestamps (`created_at`, `updated_at`, `deleted_at`), ids in other systems (`identifiers`), provenance (`sourcing`), review notes (`reviews`), and open-ended `metadata`. |
| **CivicModel** | `schemas/src/civic_schemas/shared/base.py` | Project-defined | The base of every model. Keeps unknown keys (`extra="allow"`) and provides `list_fields()`: every field name, inherited ones included, in the order the model writes them. Declares no fields. |
| **AppMapping** | `schemas/src/civic_schemas/shared/mapping.py` | Project-defined | The `from_app` / `to_app` placeholders on every record and on Post, Vote, and LegislativeSession. An application subclasses a model and overrides them with its own mapping code; see [How to use this package](schemas/docs/how_to_use_this_package.md#mapping-your-own-data). |
| **Metadata** | `schemas/src/civic_schemas/shared/metadata.py` | Project-defined | Other facts a researcher wants to keep. Any keys are allowed. On Divisions, Jurisdictions, Organizations, and People, `wiki_url` is a standard key: the record's Wikipedia page, filled by an AI-assisted web search and cited as `ai_generated`. |
| **Image** | `schemas/src/civic_schemas/shared/image.py` | [schema.org ImageObject](schemas/docs/schema_alignment/schemaorg_alignment.md#shared-building-blocks) | An image a record references (a Person's photo, an Organization's logo or seal): `url`, `hosted_url` (a hosted copy, e.g. on a CDN), `license` (required; SPDX identifier, `public-domain`, `all-rights-reserved`, or `unknown`), `license_url`, `copyright_holder`, `credit`, `source_url`, `caption`. Every image field uses it; none is a bare URL. |
| **Review** | `schemas/src/civic_schemas/shared/review.py` | Project-defined; [CivicPatch review fields](schemas/docs/schema_alignment/civicpatch_alignment.md#jurisdiction--jurisdiction-jurisdictionsyml) | An issue, warning, or comment on a record, with who gave it (`reviewer`), how it was produced (`reviewer_type`: human, AI, or program), the field it is about (`field`, a dotted path as in `sourcing`), an optional proposed change (`from_value` → `to_value`, any type), and an optional link to where it is tracked (`url`, e.g. a repository issue or pull request). |
| **Source** / **Sourcing** | `schemas/src/civic_schemas/shared/source.py` | Project-defined | Where a cited dataset or document came from and when it was observed, indexed by field path. |
| **Identifier** / **Identifiers** | `schemas/src/civic_schemas/shared/identifiers.py` | Project-defined | External IDs (e.g. Census FIPS) indexed by authority and ID type. |
| **Relationship** | `schemas/src/civic_schemas/shared/relationship.py` | Project-defined | A link from a record to a Jurisdiction, Organization, Person, or Division, naming the target's role: a government or body that governs, funds, or shapes this one; a sponsor, speaker, or attendee of an Event; or, between Divisions, how two areas compare (equals, within, contains, overlaps, touches). |
| **ContactDetail** / **Link** | `schemas/src/civic_schemas/shared/contact.py` | [Popolo Contact Detail and Link](schemas/docs/schema_alignment/popolo_alignment.md#contactdetail-and-link--contact-detail-and-link) | Contact methods and related URLs. |
| **AdministrativeLevel** | `schemas/src/civic_schemas/shared/administrative_level.py` | [Google Civic Information API levels](schemas/docs/schema_alignment/google_civic_alignment.md#administrative-levels) | Administrative levels of government, ordered by depth (`country`, `administrativeArea1`, `locality`, ...). |
| **DivisionClassificationEnum** | `schemas/src/civic_schemas/shared/administrative_level.py` | [OCD Division ID master list](schemas/docs/schema_alignment/ocd_alignment.md#identifiers) | OCD Division segment types (`county`, `place`, `council_district`, ...). |
| **OCDIdParsed** | `schemas/src/civic_schemas/shared/ocdid.py` | [OCDEP 2](schemas/docs/schema_alignment/ocd_alignment.md#identifiers) | Parses a Division OCD ID into its parts: state, county, place, and so on. |

---

## Fields on Every Record

Every top-level record inherits these fields from `Record`
(`schemas/src/civic_schemas/shared/record.py`):

```python
class Record(BaseModel):
    created_at: datetime              # When the record was first created
    updated_at: datetime | None       # When the record's content last changed; None when not recorded
    deleted_at: datetime | None       # When the record was soft-deleted; None while current
    identifiers: Identifiers | None   # The record's ids in other systems
    sourcing: Sourcing                # Provenance, indexed by field path
    reviews: list[Review]             # Issues, warnings, and comments, each with its reviewer
    metadata: Metadata | None         # Other facts a researcher wants to keep
```

- **`created_at`** is required. It is set when the record is first written
  and never changes; regenerating a record carries it forward.
- **`updated_at`** changes only when the record's content changes.
  Regenerating an unchanged record keeps its existing value, so two runs on
  the same inputs produce identical files. The published model defaults it to
  None; every record this pipeline writes has a value, and the pipeline's
  records default it to the current UTC time. Applications that want the same
  default set it in a subclass; see
  [Timestamps](schemas/docs/how_to_use_this_package.md#timestamps-when-a-record-changed).
- **`deleted_at`** is None for every record this pipeline writes. It lets
  applications that keep deleted records mark them instead of removing them.
  It says nothing about the real world: a dissolved government gets
  `valid_to`, not `deleted_at`.
- `created_at` / `updated_at` use the names Open Civic Data and Popolo use for
  the same timestamps.
- **`identifiers`** holds the record's ids in other systems, each an
  authority, an id type, and a value.

Two kinds of date are declared on the models that use them rather than on
`Record`:

- **`accurate_asof`** is the date the facts were confirmed. Every record has
  it except Organization. For pipeline output it is the cited source's
  retrieval date.
- **`valid_from` / `valid_to`** describe the real world: when a government
  was established, a body dissolved, or a person held a seat. They are
  optional, and `valid_to` may not be before `valid_from`. Division,
  Geometry, Jurisdiction, Organization, Post, and Relationship declare them
  as datetimes; a date known only to the year or month is stored as the first
  day of that period, and the citation's `source_description` says so.
  Membership and ContactDetail declare them as partial dates (`YYYY`,
  `YYYY-MM`, or `YYYY-MM-DD`).
- Term dates are separate from validity. `LegislativeSession.start_date` /
  `end_date` and the dates on a Person's other names mark a period of
  activity, not when the body or seat existed.
- Every "as of" name is spelled `asof` (`accurate_asof`,
  `Population.asof`).

---

## Record IDs and Filenames

Every record's `id` is a UUID5 built from fields stored in the record, so
the same inputs always produce the same id. Each record type is stored in its
own top-level folder, one record per file, split by state:

- **OCD slug:** the record's OCD ID segments after `country:us`, joined with
  `.`, with `:` replaced by `-`. For example,
  `ocd-division/country:us/state:wa/place:seattle` → `state-wa.place-seattle`.
  Country-level records use a `us` prefix and a `us/` folder.
- **Child slug:** the parent record's slug + `.` + the record's own key.
- Records with no state (a Person, or an event or speech organized by a
  Person) go in a `people/` folder.
- Every filename ends in `_<uuid>.yaml`.

| Model | ID: UUID5 built from | Filename built from | Example filename |
|---|---|---|---|
| Division | OCD ID | OCD slug | `divisions/wa/state-wa.place-seattle_<uuid>.yaml` |
| Jurisdiction | OCD ID | OCD slug, including classification | `jurisdictions/wa/state-wa.place-seattle.government_<uuid>.yaml` |
| Organization | jurisdiction OCD ID + parent + name | Jurisdiction slug + parent names + name | `organizations/wa/state-wa.place-seattle.government.city_council_<uuid>.yaml` |
| Post | organization ID + label | Organization slug + label | `posts/wa/state-wa.place-seattle.government.city_council.district_1_<uuid>.yaml` |
| LegislativeSession | organization ID + identifier | Organization slug + identifier | `legislative_sessions/wa/state-wa.government.legislature.2025-2026_<uuid>.yaml` |
| Person | `legal_name` + `id_state` + `id_disambiguator` | Legal name + disambiguator | `people/jane_marie_doe_<uuid>.yaml` |
| Membership | person + organization + post + `valid_from` | Post slug + person name + `valid_from` | `memberships/wa/state-wa.place-seattle.government.city_council.district_1.jane_marie_doe.2024-01-01_<uuid>.yaml` |
| Election | division + date + name | Division slug + date + name | `elections/wa/state-wa.place-seattle.2025-11-04.general_election_<uuid>.yaml` |
| Contests (all four types) | election ID + name | Election slug + contest name | `contests/wa/state-wa.place-seattle.2025-11-04.general_election.council_district_1_<uuid>.yaml` |
| Candidacy | contest + post + person | Contest slug + person name | `candidacies/wa/state-wa.place-seattle.2025-11-04.general_election.council_district_1.jane_marie_doe_<uuid>.yaml` |
| ContestResult | contest + reporting Division | Contest slug + the part of the reporting Division's slug not already in the election's Division slug (omitted when they are the same) | `contest_results/wa/state-wa.place-seattle.2025-11-04.general_election.council_district_1.council_district-1_<uuid>.yaml` |
| Event | normalized name + start date and time + normalized location | First organizer's slug + date + name | `events/wa/state-wa.place-seattle.government.city_council.2025-03-04.full_council_meeting_<uuid>.yaml` |
| Motion | random UUID4 | Organization slug + date + identifier | `motions/wa/state-wa.place-seattle.government.city_council.2025-03-04.motion_12_<uuid>.yaml` |
| VoteEvent | random UUID4 | Motion slug + start date | `vote_events/wa/state-wa.place-seattle.government.city_council.2025-03-04.motion_12.2025-03-04_<uuid>.yaml` |
| Vote | vote event + voter | VoteEvent slug + voter name | `votes/wa/state-wa.place-seattle.government.city_council.2025-03-04.motion_12.2025-03-04.jane_marie_doe_<uuid>.yaml` |
| Speech | In a transcript: event + position. Otherwise: event (if any) + speaker + date + title. | In a transcript: Event slug + position + speaker. At an Event: Event slug + title. Without an Event: speaker slug + date + title. | `speeches/wa/state-wa.place-seattle.government.city_council.2025-03-04.full_council_meeting.0003.jane_marie_doe_<uuid>.yaml` |

**ID rules that need more than one field:**
- **Person:** `id = uuid5("person:<legal_name>|<id_state>|<id_disambiguator>")`,
  with the legal name lowercased and spaces collapsed. `legal_name` is the
  full legal name; `name` is the name as commonly written; other names and
  handles go in `other_names`. `id_state` is the state of the first seat the
  person held. `id_disambiguator` is empty unless a different person
  already has the same legal name and `id_state`; it is then the next number
  in that group (`2`, `3`, ...). Duplicate ids fail validation, and whether
  two records are the same person is decided by a person, not by tooling.
- **Person, Event:** the id is computed once, when the record is created,
  and stored. A later change to the name, date, or location keeps the id.
- **Vote:** `voter_id` is required. Tallies without known voters are
  `VoteEvent.counts`.
- **ContestResult:** one record per contest and reporting Division, updated
  as results move from unofficial to certified. `status` and `reported_at`
  are fields, not part of the id.

Renaming a record moves its file; its id stays the same.

---

## Division Model

**Purpose:** Represents a geographic area (a piece of land with defined boundaries).

**Related Concepts:**
- [FAQ: What is a division?](FAQ.md#what-is-a-division)
- [FAQ: Division vs Jurisdiction](FAQ.md#what-is-the-difference-between-a-jurisdiction-and-a-division)

### Key Fields

```python
class Division(Record):
    id: UUID | None                       # UUID5 derived from ocdid
    ocdid: OCDIdStr                       # Open Civic Data identifier
    country: str                          # ISO-3166 alpha-2 code; must match the ocdid
    display_name: str                     # Geographic name (e.g., "Los Angeles County")
    other_names: list[str]                # Alternate names for the same area
    classification: DivisionClassificationEnum | None  # Last ocdid segment type; derived when omitted
    geometries: list[Geometry]            # Boundary parts from one Census series
    identifiers: Identifiers | None       # External IDs (Census GEOIDs, LEA IDs, ...)
    metadata: DivisionMetadata | None     # Typed extras, e.g. population
    jurisdiction_id: OCDIdStr | None      # OCDID of the Jurisdiction that governs this Division
    relationships: list[Relationship]     # How its area compares with other Divisions' (spatial roles)
    accurate_asof: datetime               # When the facts were last confirmed
    valid_from: datetime | None           # When it began in the real world
    valid_to: datetime | None             # When it ended; None while active
    # Inherited from Record: created_at, updated_at, deleted_at, sourcing, reviews
```

Each `Geometry` carries a `boundary` (centroid and extent), an optional
retrieval `url`, and a `valid_from`/`valid_to` window. Every geometry in one
file comes from the same Census series and shares one validity window.
Boundary history is kept by versioning files, not by adding geometries to a
record.

The containing Division is not stored. `Division.parent_ocdid` derives it
from the ocdid. `relationships` records only what the OCD ID cannot express,
for example a place that lies in two counties `overlaps` each county's
Division.

### OCDID Format

Divisions use OCD IDs with the `ocd-division/` prefix:

```
ocd-division/country:us/state:ca/county:los_angeles
ocd-division/country:us/state:wa/place:seattle
```

**See also:** [OCDIdParsed Model](#ocdidparsed-model)

**What is a "place"?** A place is a U.S. Census Bureau geographic classification. See [FAQ: What is a place?](FAQ.md#what-is-a-place) or the [Census Bureau documentation](https://www.census.gov/content/dam/Census/data/developers/understandingplace.pdf).

### Examples

**State Division:**
```yaml
id: "12345678-1234-5678-1234-567812345678"
ocdid: "ocd-division/country:us/state:ca"
country: "us"
display_name: "California"
classification: "state"
geometries: [...]
```

**County Division:**
```yaml
id: "87654321-4321-8765-4321-876543218765"
ocdid: "ocd-division/country:us/state:ca/county:los_angeles"
country: "us"
display_name: "Los Angeles County"
classification: "county"
jurisdiction_id: "ocd-jurisdiction/country:us/state:ca/county:los_angeles/government"
metadata:
  population:
    value: 10014000
    asof: "2020-04-01T00:00:00Z"
```

---

## Jurisdiction Model

**Purpose:** Represents a governing entity with authority over a defined scope.

**Related Concepts:**
- [FAQ: What is a jurisdiction?](FAQ.md#what-is-a-jurisdiction)
- [FAQ: Division vs Jurisdiction](FAQ.md#what-is-the-difference-between-a-jurisdiction-and-a-division)

### Key Fields

```python
class Jurisdiction(Record):
    id: UUID | None                       # UUID5 derived from ocdid
    ocdid: OCDIdStr                       # Open Civic Data identifier (classification suffix)
    administrative_levels: list[AdministrativeLevelName]  # Google Civic levels, e.g. [locality, administrativeArea2]
    name: str                             # Official name (e.g., "City of Seattle")
    display_name: str | None              # Display name, if different
    other_names: list[str]                # Abbreviations and variant spellings
    contact_details: list[ContactDetail]  # The government's own address, phone, etc.
    url: HttpUrl | None                   # Official website
    classification: ClassificationEnum    # Kind of government; must match the ocdid suffix
    identifiers: Identifiers | None       # External IDs, e.g. Census GUS PID
    feature_flags: list[str]              # Per-jurisdiction feature flags
    governing_charter: HttpUrl | None     # Charter, constitution, or similar
    relationships: list[Relationship]     # Governments or bodies that govern, fund, or shape it
    metadata: JurisdictionMetadata | None # Typed extras, e.g. people and meetings URLs
    accurate_asof: datetime               # When the facts were last confirmed
    valid_from: datetime | None           # When it began in the real world
    valid_to: datetime | None             # When it ended; None while active
    # Inherited from Record: created_at, updated_at, deleted_at, sourcing, reviews
```

The bodies within a government are Organization records in their own files.
Each names its government in `Organization.jurisdiction_id`.

### Classification Types

A Jurisdiction is a government. Branches, bodies, and offices within it
(legislature and chambers, executive, courts, prosecutors, commissions) are
Organizations.

```python
class ClassificationEnum(str, Enum):
    GOVERNMENT = "government"                    # A city, county, or state government
    SCHOOL_SYSTEM = "school_system"              # A school or community college district
    TRANSIT_AUTHORITY = "transit_authority"      # e.g. Port Authority of New York and New Jersey
    SPECIAL_PURPOSE_DISTRICT = "special_purpose_district"  # Fire, water, or park districts
    ADVISORY_BOARD = "advisory_board"            # An elected advisory council under fiscal oversight
    BOUNDARY_AUTHORITY = "boundary_authority"    # e.g. a local agency formation commission
```

### Governed Divisions

A Jurisdiction does not list the Divisions it governs. The relationship is
recorded once, on the Division: `Division.jurisdiction_id` names the
Jurisdiction that governs it. To find everything a Jurisdiction governs,
select the Divisions whose `jurisdiction_id` equals its `ocdid`. Several
Divisions may name the same Jurisdiction (a city and each of its council
districts), and a Division may name a Jurisdiction whose OCDID it does not
share (a census-designated place governed by a special district).

### OCDID Format

Jurisdictions use OCD IDs with the `ocd-jurisdiction/` prefix and a suffix equal to their `classification`:

```
ocd-jurisdiction/country:us/state:ca/government
ocd-jurisdiction/country:us/state:ca/county:los_angeles/government
ocd-jurisdiction/country:us/state:ca/place:los_angeles/government
```

**See also:** [OCDIdParsed Model](#ocdidparsed-model)

### Examples

**State Government Jurisdiction:**
```yaml
id: "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
ocdid: "ocd-jurisdiction/country:us/state:ca/government"
name: "State of California"
classification: "government"
url: "https://www.ca.gov"
```

**County Government Jurisdiction:**
```yaml
id: "bbbbbbbb-cccc-dddd-eeee-aaaaaaaaaaaa"
ocdid: "ocd-jurisdiction/country:us/state:ca/county:los_angeles/government"
name: "Los Angeles County Board of Supervisors"
classification: "government"
url: "https://bos.lacounty.gov"
```

**City Council Jurisdiction:**
```yaml
id: "cccccccc-dddd-eeee-aaaa-bbbbbbbbbbbb"
ocdid: "ocd-jurisdiction/country:us/state:ca/place:los_angeles/government"
name: "Los Angeles City Council"
classification: "government"
url: "https://www.lacity.gov"
```

**Jurisdiction with a Governing Charter:**
```yaml
id: "dddddddd-eeee-ffff-aaaa-cccccccccccc"
ocdid: "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
name: "City of Seattle"
classification: "government"
url: "https://www.seattle.gov"
governing_charter: "https://library.municode.com/wa/seattle/codes"
```

Its departments, boards, and commissions are Organization records whose
`jurisdiction_id` is `ocd-jurisdiction/country:us/state:wa/place:seattle/government`
(see [Organization Model](#organization-model)).

---

## Organization Model

**Purpose:** Represents governing bodies and agencies within a jurisdiction (departments, committees, boards, commissions).

**Related Concepts:**
- [FAQ: Jurisdiction vs Organization](FAQ.md#what-is-the-difference-between-a-jurisdiction-and-an-organization)
- [Popolo alignment: Organization](schemas/docs/schema_alignment/popolo_alignment.md#organization--organization)

### Key Fields

```python
class Organization(Record):
    id: UUID | None                       # UUID5 from jurisdiction, parent, and name
    jurisdiction_id: OCDIdStr             # OCDID of the Jurisdiction it belongs to
    parent_id: UUID | None                # The body it sits under, e.g. a committee's council
    name: str                             # Official organization name
    classification: OrganizationClassificationEnum | None  # Popolo classification
    other_names: list[str]                # Aliases for search/matching
    description: str | None               # What the body is and how its seats are made up
    image: Image | None                   # Logo or seal, with its license and copyright holder
    number_of_employees: int | None       # Staff employed; not seats (see total_seats)
    identifiers: Identifiers | None       # External IDs, e.g. FEC committee id
    term_rules: str | None                # How terms work, in plain text
    url: HttpUrl | None                   # Official website
    contact_details: list[ContactDetail]  # Clerk's phone, board email, etc.
    total_seats: int | None               # Must equal its Posts' maximum_memberships
    legislative_sessions: list[LegislativeSession]  # Sessions this body holds
    relationships: list[Relationship]     # Bodies that legislate for, fund, or appoint it
    valid_from: datetime | None           # When it began in the real world
    valid_to: datetime | None             # When it ended; None while active
    # Inherited from Record: created_at, updated_at, deleted_at, sourcing, reviews, metadata
```

Seats are Post records in their own files. Each names its body in
`Post.organization_id`. Cross-file validation checks that seat labels are
unique within a body, that `total_seats` equals the sum of its Posts'
`maximum_memberships`, and that `parent_id` names an Organization of the
same Jurisdiction.

### When to Use Organization vs Creating a New Jurisdiction

**Create an Organization when:**
- The entity operates under a parent jurisdiction's authority
- Examples: City Parks Department, County Planning Commission, Library Board

**Create a Jurisdiction when:**
- The entity is self-chartered by statute or constitutional authority
- The entity has independent taxing authority
- Examples: Port Authority of NY/NJ (chartered by Congress), School District

### Classification Types

Valid classifications for organizations (Popolo `classification`; see [Popolo alignment](schemas/docs/schema_alignment/popolo_alignment.md#organization--organization)):

```python
class OrganizationClassificationEnum(str, Enum):
    # Government entities
    GOVERNMENT = "government"
    LEGISLATURE = "legislature"
    UPPER = "upper"   # Upper chamber, e.g. a state senate
    LOWER = "lower"   # Lower chamber, e.g. a state house
    EXECUTIVE = "executive"
    JUDICIARY = "judiciary"

    # Bodies and subdivisions
    LEGISLATIVE_BODY = "legislative_body"
    DEPARTMENT = "department"
    AGENCY = "agency"
    AUTHORITY = "authority"
    
    # Committees and boards
    COMMITTEE = "committee"
    BOARD = "board"
    COMMISSION = "commission"
    ADVISORY_BOARD = "advisory_board"

    # Political parties, referenced by Membership.on_behalf_of_id
    PARTY = "party"
```

### Examples

**Department Organization:**
```yaml
jurisdiction_id: "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
name: "Seattle Parks Department"
classification: "department"
url: "https://www.seattle.gov/parks"
other_names:
  - "Parks and Recreation"
  - "SDOT Parks"
```

**Board Organization:**
```yaml
jurisdiction_id: "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
name: "Seattle Parks and Recreation Commission"
classification: "board"
url: "https://www.seattle.gov/parks/about-us/boards-commissions"
```

**Advisory Board Organization:**
```yaml
jurisdiction_id: "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
name: "Public Safety Commission"
classification: "advisory_board"
url: "https://www.seattle.gov/government-summary/public-safety-commission"
```

**Party Organization:**

A political party is an Organization with classification `party`. A
Membership names the party in `on_behalf_of_id` to record which party a
person holds a seat for.

```yaml
jurisdiction_id: "ocd-jurisdiction/country:us/state:wa/government"
name: "Washington State Democratic Party"
classification: "party"
other_names:
  - "Washington State Democrats"
```

---

## OCDIdParsed Model

**Purpose:** Breaks down an Open Civic Data identifier into its component parts.

**Related Documentation:**
- [OCD alignment: Identifiers](schemas/docs/schema_alignment/ocd_alignment.md#identifiers)
- [OCD ID Documentation](docs/ocdid_matching_criteria.md)

### Key Fields

```python
class OCDIdParsed(BaseModel):
    type: OCDIdType | None             # "ocd-division" or "ocd-jurisdiction"; derived from raw_ocdid
    country: str                       # Country code (default "us")
    state: str | None                  # State abbreviation (e.g., "ca", "wa")
    county: str | None                 # County name/code
    place: str | None                  # Place name/code (census place, incorporated city, town, or village)
    subdivision: str | None            # Other geographic subdivision
    base_ocdid: OCDIdStr               # Division form of the ID, without a jurisdiction suffix
    raw_ocdid: OCDIdStr                # Original OCDID string
```

Always build one with `OCDIdParsed.parse_ocdid(raw)`. Do not split OCD ID
strings by hand.

**About "place":** The `place` field holds the `place:` segment of an OCD ID. It names:
- An incorporated place: a city, town, or village (e.g., "Los Angeles", "Seattle"), as `state:<st>/place:<name>`.
- A town or township that is a county subdivision, as `state:<st>/county:<county>/place:<name>`.

A census-designated place (CDP) uses a `cdp:` segment instead (`state:<st>/cdp:<name>`), so it does not populate `place`.

**For detailed information, see:**
- [FAQ: What is a place?](FAQ.md#what-is-a-place)
- [U.S. Census Bureau - Understanding Place](https://www.census.gov/content/dam/Census/data/developers/understandingplace.pdf)

### Validation

The model automatically:
- Validates that `raw_ocdid` starts with `ocd-division/` or `ocd-jurisdiction/`
- Parses the hierarchical structure
- Populates the `type` field from the raw OCDID
- Checks that explicit `type` matches the OCDID prefix

### Examples

**Division OCDID:**
```python
parsed = OCDIdParsed.parse_ocdid("ocd-division/country:us/state:ca/county:los_angeles")
parsed.type    # "ocd-division"
parsed.state   # "ca"
parsed.county  # "los_angeles"
```

**Jurisdiction OCDID:**
```python
parsed = OCDIdParsed.parse_ocdid(
    "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
)
parsed.type        # "ocd-jurisdiction"
parsed.place       # "seattle"
parsed.base_ocdid  # "ocd-division/country:us/state:wa/place:seattle"
```

---

## Source and Sourcing Models

**Purpose:** Documents the origin and reliability of data, enabling tracking of data provenance.

**Related Concepts:**
- Data quality tracking
- Attribution and citation
- Data verification status

Every top-level record inherits a `sourcing` field from `Record`. A
`Sourcing` stores each distinct `Source` once, under a readable key, and maps
dotted field paths on the record to the keys that support them:

```python
class Sourcing(BaseModel):
    sources: dict[str, Source]      # Each distinct source, keyed by a readable slug
    fields: dict[str, list[str]]    # Dotted field path → keys into sources
```

Items inside a list or dict are addressed by a stable key, not a position:
`identifiers.census.geoid`, `geometries.2024-01-01`. Every path must exist on
the model, and every source must be cited by at least one path.

### Source Key Fields

```python
class Source(BaseModel):
    source_name: str                        # e.g. "Census Bureau", "civicdata.tech"
    source_type: SourceType                 # How the data was collected (default: ai_generated)
    source_url: HttpUrl | FtpUrl | FileUrl  # Scalar URL of the cited source
    source_description: str | None          # How the data was sourced
    dataset: str | None                     # Dataset/product within the source, e.g. "TIGER/Line Shapefiles"
    release: str | None                     # Release / vintage / version, provider's own terms — one axis
    publication_date: datetime | None       # Observation time: when the provider published the release
    retrieval_date: datetime | None         # Observation time: when this pipeline retrieved it
```

`publication_date` and `retrieval_date` are **observation time** — when the
source was published and fetched. They are not real-world validity time,
which lives on the owning record (`Geometry.valid_from`/`valid_to`,
`Division.valid_from`/`valid_to`). Nothing on a `Source` participates in
entity identity. `Source.node_id` identifies a source across records from
its name, dataset, release, and URL.

### Types

```python
class SourceType(str, Enum):
    AI = "ai_generated"                # Generated/verified by AI system
    HUMAN = "human_researched"         # Researched and verified by human
    SCRAPED = "programmatically_generated"  # Automated scraping
```

### Examples

**A record's `sourcing` with a programmatic and a human-researched source:**
```yaml
sourcing:
  sources:
    census_bureau_tiger_line_shapefiles_2024:
      source_name: "Census Bureau"
      source_type: "programmatically_generated"
      source_url: "ftp://ftp2.census.gov/geo/tiger/TIGER2024/PLACE/"
      source_description: "TIGER/Line place boundaries"
      dataset: "TIGER/Line Shapefiles"
      release: "2024"
      publication_date: "2024-09-15T00:00:00Z"
      retrieval_date: "2026-08-01T14:30:05Z"
    austin_code_of_ordinances:
      source_name: "Austin Code of Ordinances"
      source_type: "human_researched"
      source_url: "https://library.municode.com/tx/austin/codes/code_of_ordinances?nodeId=CH_ARTIITHCO_S5TELI"
  fields:
    geometries: ["census_bureau_tiger_line_shapefiles_2024"]
    governing_charter: ["austin_code_of_ordinances"]
```

---

## Relationships Between Models

```
Division (geographic area)
    ↓
    └─→ has an ocdid (OCDIdParsed)
    └─→ has sourcing (Sourcing)
    └─→ has geometries from one Census series (Geometry)
    └─→ parent_ocdid: the Division that contains it (derived from the ocdid, not stored)
    └─→ jurisdiction_id: the Jurisdiction that governs it (GOVERNS, stored here only)
    └─→ relationships: how its area compares with other Divisions' (equals,
        within, contains, overlaps, touches), stored on one of the two only

Jurisdiction (governing entity)
    ↓
    └─→ has an ocdid (OCDIdParsed)
    └─→ has classification (ClassificationEnum)
    └─→ has sourcing (Sourcing)
    └─→ governs the Divisions whose jurisdiction_id names it (no list of its own)
    └─→ relationships: governments or bodies that legislate for, fund, set the
        boundaries of, or appoint it (stored here only)

Organization (body within a government)
    └─→ jurisdiction_id: the Jurisdiction it belongs to
    └─→ parent_id: the body it sits inside, e.g. a committee's council
    └─→ legislative_sessions: the sessions it holds
    └─→ relationships: same as on a Jurisdiction (stored here only)

Post (seat)
    └─→ organization_id: the body the seat belongs to

Person ─→ Membership ─→ Organization / Post

Event
    └─→ organizer: the Person, Organization, or Jurisdiction running it
    └─→ relationships: sponsors, funders, speakers, attendees, invitees, subjects
```

### Key Relationship Rules

1. **One Division = One Geographic Area**
   - Has exactly one OCDID starting with `ocd-division/`
   - Names the Jurisdiction that governs it in `jurisdiction_id`, a
     validated `ocd-jurisdiction/` OCDID. This is the only place the
     Division–Jurisdiction relationship is stored.

2. **One Jurisdiction = One Governing Entity**
   - Has exactly one OCDID starting with `ocd-jurisdiction/`
   - Governs one or more Divisions: every Division whose `jurisdiction_id`
     equals its `ocdid`. A city and each of its council districts name the
     same Jurisdiction; a census-designated place may name a special
     district whose OCDID it does not share.

3. **Relationships record a link once, on the record it describes**
   - A `Relationship` names one target (`target_jurisdiction_id`,
     `target_organization_id`, `target_person_id`, or `target_division_id`)
     and the target's role (`relationship_type`). The target's record does not
     list it back.
   - On a Jurisdiction or Organization the roles are `legislative_authority`,
     `funder`, `boundary_authority`, `appointing_authority`, and
     `member_of`. `member_of` records that the holder belongs to the target
     as a member, e.g. a city in a council of governments or a county on a
     joint powers authority. Memberships are for people only.
   - On a Division the roles are spatial: how its area compares with the
     `target_division_id` Division's, using the OGC Simple Features predicate
     names `equals` (coextensive), `within`, `contains`, `overlaps`, and
     `touches`. These read holder, type, target: `within` means the holder
     lies within the target. Spatial roles are recorded only on Divisions.
     Record only what the OCD ID does not already say, the most specific
     type, and once per pair.
   - On an Event the roles are `host`, `sponsor`, `funder`, `speaker`,
     `attendee`, `invited`, and `subject`. Who runs the event is
     `Event.organizer`, not a relationship.
   - Jurisdiction, Organization, Event, and Division get `relationships` from
     the `RelationshipHolder` mixin, which fills each relationship's `id` and
     rejects roles the model does not list in `relationship_roles`.
     Applications can add the mixin to other models, or widen
     `relationship_roles` with their own roles.
   - Example: the Council of the District of Columbia is the
     `legislative_authority` and `funder` of Advisory Neighborhood Commission
     1A, recorded on the commission.

4. **OCDID Hierarchy**
   - Division OCDIDs build hierarchy: `country → state → county → place → ...`
   - Jurisdiction OCDIDs match their governing scope plus a `/<classification>` suffix, e.g. `/government` or `/school_system`
   - See [Traversing the Hierarchy with OCDIDs](#traversing-the-hierarchy-with-ocdids)

### Example: Los Angeles

**Division (Geographic Area):**
```
ocd-division/country:us/state:ca/place:los_angeles
```

**Jurisdiction (Governing Entity):**
```
ocd-jurisdiction/country:us/state:ca/place:los_angeles/government
```

### Traversing the Hierarchy with OCDIDs

OCDIDs are paths, so they are how Divisions and Jurisdictions are traversed
up and down the hierarchy. A Jurisdiction OCDID is its Division's path plus a
classification suffix, so the same path works for both.

**The hierarchy.** OCD IDs run from broadest to most specific. Incorporated
places and CDPs sit directly under the state. Towns and townships sit under
their county, except in Connecticut, Maine, Massachusetts, New Hampshire,
Rhode Island, and Vermont, where towns sit directly under the state.

```
country → state → place | cdp → [subdivisions, e.g. council_district]
country → state → county → place (town or township)
```

```
ocd-division/country:us/state:ca                               # state
ocd-division/country:us/state:ca/county:los_angeles            # county
ocd-division/country:us/state:ca/place:los_angeles             # incorporated city
ocd-division/country:us/state:ks/county:sedgwick/place:delano  # township (county subdivision)
ocd-division/country:us/state:ca/cdp:marin_city                # census-designated place
```

**Down: everything within an area.** Select every record whose OCDID
starts with the area's path. For example, every Division and Jurisdiction in
Washington:

```
ocd-division/country:us/state:wa/...
ocd-jurisdiction/country:us/state:wa/...
```

**Up: everything above an area.** Drop segments from the end of an OCDID,
one at a time, to get each containing Division. `Division.parent_ocdid` gives
the next one up. For example, a Seattle council district's ancestors are:

```
ocd-division/country:us/state:wa/place:seattle/council_district:1
ocd-division/country:us/state:wa/place:seattle
ocd-division/country:us/state:wa
ocd-division/country:us
```

**From an address.** Geocode the address to the OCD Division IDs that contain
it, e.g. with a service such as the Google Civic Information API's divisions
lookup. Walk each Division up its ancestors, then follow each Division's
`jurisdiction_id` to find every government with authority over the address.

Parse OCDIDs with `OCDIdParsed.parse_ocdid()` rather than splitting strings
by hand.

**Limits of path traversal:**
- **Places are not nested under counties.** A place can lie in more than one
  county: Austin, Texas, spans Travis, Hays, and Williamson counties. An OCD
  ID has one parent per segment, so it cannot name several counties, and
  place IDs sit directly under the state (`state:tx/place:austin`). A county
  prefix therefore does not find the places in that county.

  The counties are recorded in the Division's `identifiers` instead. Most
  Divisions carry one `census.countyfp` identifier for each county they
  intersect (and a matching `census.county_names` entry). A county FIPS code
  is unique only within its state, so join `census.statefp` + `census.countyfp`
  to the county Division's five-digit `census.geoid` to link a place to each
  of its counties:

  ```yaml
  # Austin council district 8
  identifiers:
    - {authority: census, id_type: statefp, value: "48"}
    - {authority: census, id_type: countyfp, value: "209"}   # Hays → county GEOID 48209
    - {authority: census, id_type: countyfp, value: "453"}   # Travis → 48453
    - {authority: census, id_type: countyfp, value: "491"}   # Williamson → 48491
  ```
- **Some governments live outside the path.** A Division may be governed by
  a Jurisdiction whose OCDID it does not share, such as a census-designated
  place governed by a special district. Use `Division.jurisdiction_id` to
  find the governing Jurisdiction, not the OCDID path alone.
- **Paths do not show oversight between governments.** Links such as
  legislative or funding authority live in `relationships` on the record
  they describe.

---

## Geographic Terms Reference

### Place

A **place** is a U.S. Census Bureau geographic classification for a populated locality.

**Types of places:**
- **Incorporated cities** - Legally established municipalities with their own government (e.g., Los Angeles, Seattle)
- **Census-designated places (CDPs)** - Unincorporated communities recognized by the Census Bureau for statistical purposes
- **Towns** - In some states (especially New England), legally incorporated municipalities
- **Villages** - In some states, smaller incorporated municipalities

Census counts both incorporated places and CDPs as places. OCD IDs distinguish them:

| Kind | OCD ID pattern | Example |
|---|---|---|
| Incorporated place (city, town, village) | `state:<st>/place:<name>` | `ocd-division/country:us/state:ca/place:los_angeles` |
| Town or township (county subdivision) | `state:<st>/county:<county>/place:<name>`; in CT, MA, ME, NH, RI, and VT, `state:<st>/place:<name>` | `ocd-division/country:us/state:ks/county:sedgwick/place:delano` (Delano township) |
| Census-designated place (CDP) | `state:<st>/cdp:<name>` | `ocd-division/country:us/state:ca/cdp:marin_city` |

Incorporated places and CDPs sit directly under the state because both can span several counties. The `cdp:` segment marks an unincorporated area with no municipal government, and sets the Division's `classification` to `cdp`. When two places of the same kind in a state share a name, the county is added to the name segment, following the [Open Civic Data rule for repeated names](schemas/docs/schema_alignment/ocd_alignment.md#repeated-names), e.g. `state:pa/place:centerville_borough_~crawford_county~`. Every CDP Division records its Census place GEOID, and each county it intersects as a `census.countyfp` identifier.

When a CDP incorporates, its Division gets a `valid_to` and a new `place:` Division is created; the Census place GEOID links the two.

**Important note:** A census-designated place has no municipal government of its own, but it is governed. Its Division's `jurisdiction_id` names the county or special district that governs it; for example, Marin City is governed by the Marin City Community Services District. An incorporated city has its own Jurisdiction.

**For detailed information:**
- [FAQ: What is a place?](FAQ.md#what-is-a-place)
- [U.S. Census Bureau - Understanding Place](https://www.census.gov/content/dam/Census/data/developers/understandingplace.pdf)

### County

A county is a primary political subdivision within a state. 

**In OCD IDs:**
- Appears as `county:<county_name>` in the hierarchy
- Example: `ocd-division/country:us/state:ca/county:los_angeles`
- Counties are typically the second level in the geographic hierarchy (after state)

### State

A state is a primary political subdivision of the United States.

**In OCD IDs:**
- Appears as `state:<state_abbreviation>` in the hierarchy
- Example: `ocd-division/country:us/state:ca`
- Always the first level after country

For how these levels nest, see [Traversing the Hierarchy with OCDIDs](#traversing-the-hierarchy-with-ocdids).

---

## YAML Field Order

**Serialized YAML must list keys in the order the model declares them, not alphabetically.** This applies at every level: a nested `Geometry`, `Boundary`, `Identifier`, or `Source` follows its own model's field order too.

The declaration order is deliberate — identity first (`id`, `ocdid`), then naming, then geography, then validity dates, then provenance. Alphabetical output scatters related fields (`accurate_asof` lands next to `country`; `ocdid` lands between `metadata` and `sourcing`), which makes a file harder to scan and makes diffs noisier than the change behind them.

Pydantic's `model_dump()` already emits fields in declaration order, so preserving it is a matter of not re-sorting on the way out:

```python
data = self.model_dump(exclude_none=False, mode="json")
yaml.safe_dump(data, f, sort_keys=False)   # sort_keys defaults to True
```

`sort_keys=False` is required on every dump path that writes a model to disk. To change the order of a YAML file, change the field order in the model — the serializer follows.

Top-level records inherit `identifiers`, `sourcing`, `reviews`, and `metadata` from `Record` (`schemas/src/civic_schemas/shared/record.py`). Pydantic places inherited fields first, so `Record` moves those keys to the end when a record is serialized: every record file ends with `identifiers`, then `sourcing`, then `reviews`, then `metadata`. `list_fields()` returns the serialized order; every model has it.

---

## File Locations

| Model | File | Imports |
|-------|------|---------|
| Division | `schemas/src/civic_schemas/division.py` | `from civic_schemas.division import Division` |
| Jurisdiction | `schemas/src/civic_schemas/jurisdiction.py` | `from civic_schemas.jurisdiction import Jurisdiction` |
| Organization, LegislativeSession | `schemas/src/civic_schemas/organization.py` | `from civic_schemas.organization import Organization, OrganizationClassificationEnum, LegislativeSession` |
| Post | `schemas/src/civic_schemas/post.py` | `from civic_schemas.post import Post, Term` |
| Person | `schemas/src/civic_schemas/person.py` | `from civic_schemas.person import Person` |
| Membership | `schemas/src/civic_schemas/membership.py` | `from civic_schemas.membership import Membership` |
| Election models | `schemas/src/civic_schemas/election.py` | `from civic_schemas.election import Election, CandidateContest, Candidacy, ContestResult` |
| Proceedings models | `schemas/src/civic_schemas/proceedings.py` | `from civic_schemas.proceedings import Event, Motion, VoteEvent, Vote, Speech` |
| OCDIdParsed | `schemas/src/civic_schemas/shared/ocdid.py` | `from civic_schemas.shared.ocdid import OCDIdParsed` |
| ContactDetail, Link | `schemas/src/civic_schemas/shared/contact.py` | `from civic_schemas.shared.contact import ContactDetail, Link` |
| AdministrativeLevel | `schemas/src/civic_schemas/shared/administrative_level.py` | `from civic_schemas.shared.administrative_level import AdministrativeLevel, DivisionClassificationEnum` |
| Source, Sourcing | `schemas/src/civic_schemas/shared/source.py` | `from civic_schemas.shared.source import Source, SourceType, Sourcing` |
| Identifier, Identifiers | `schemas/src/civic_schemas/shared/identifiers.py` | `from civic_schemas.shared.identifiers import Identifier, Identifiers` |
| Metadata | `schemas/src/civic_schemas/shared/metadata.py` | `from civic_schemas.shared.metadata import Metadata` |
| Record | `schemas/src/civic_schemas/shared/record.py` | `from civic_schemas.shared.record import Record` |
| Image | `schemas/src/civic_schemas/shared/image.py` | `from civic_schemas.shared.image import Image` |
| Review | `schemas/src/civic_schemas/shared/review.py` | `from civic_schemas.shared.review import Review, ReviewKind` |
| Relationship | `schemas/src/civic_schemas/shared/relationship.py` | `from civic_schemas.shared.relationship import Relationship, RelationshipType` |

---

## Further Reading

- [FAQ.md](FAQ.md) - Conceptual questions about divisions, jurisdictions, and organizations
- [docs/data_model_relationships.md](docs/data_model_relationships.md) - Visual map of how models connect and relate
- [README.md](README.md) - Project overview and setup
- [docs/ocdid_matching_criteria.md](docs/ocdid_matching_criteria.md) - OCDID structure details
- [schemas/docs/schema_alignment/](schemas/docs/schema_alignment/) - How the models align with Open Civic Data, Popolo, Open States, CivicPatch, NIST, Google Civic Information, and schema.org
- [CONTRIBUTING.md](CONTRIBUTING.md) - How to contribute data or improvements
