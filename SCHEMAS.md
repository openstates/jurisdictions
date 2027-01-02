# Schemas

The OpenStates Jurisdictions project writes its records with the
[`civic_schemas`](schemas/README.md) package. This document covers what the
project adds on top of the package: which models it writes, the stricter rules
its output follows, how records are stored, and the US local-government
concepts behind them.

## The `civic_schemas` documentation

The models themselves are documented in the package:

| Topic | Where |
|---|---|
| Why use the models, the list of models, install, versioning | [schemas/README.md](schemas/README.md) |
| A visual map of the models and the fields that link them | [How the models relate](schemas/docs/model_relationships.md) |
| Shared fields (`identifiers`, `sourcing`, `reviews`, `metadata`), stable ids and what each is built from, timestamps, subclassing, mapping your own data, relationships | [How to use this package](schemas/docs/how_to_use_this_package.md) |
| OCD ID formats, where they are published, parsing with `OCDIdParsed`, traversing the hierarchy | [Open Civic Data IDs](schemas/docs/ocd_ids.md) |
| Field-by-field mappings to Open Civic Data, Popolo, NIST, Google Civic Information, Open States, CivicPatch, schema.org, Wikidata, the Voting Information Project, Legistar, Civic Band, CityGML, the W3C Organization Ontology, DCAT, and Open Referral HSDS; the identifier entries for GNIS, FEC, and ISO 3166-2 ids | [schemas/docs/schema_alignment/](schemas/docs/schema_alignment/) |
| Every field, its type, and its description | The model's docstring and field descriptions in `schemas/src/civic_schemas/` |

---

## Models this project writes

The pipeline writes Divisions, Jurisdictions, and the Organizations, Posts,
and LegislativeSessions of each Jurisdiction. It writes them with stricter
subclasses in `src/models/`, which share the published models' names:

| Model | Pipeline subclass | Published model | Specification |
|---|---|---|---|
| **Division** | `src/models/division.py` | `civic_schemas.division` | [OCD Division](schemas/docs/schema_alignment/ocd_alignment.md#division--ocd-division) |
| **Jurisdiction** | `src/models/jurisdiction.py` | `civic_schemas.jurisdiction` | [OCD Jurisdiction](schemas/docs/schema_alignment/ocd_alignment.md#jurisdiction--ocd-jurisdiction) |
| **Organization**, **LegislativeSession** | `src/models/organization.py` | `civic_schemas.organization` | [Popolo Organization](schemas/docs/schema_alignment/popolo_alignment.md#organization--organization), [OCD legislative session](schemas/docs/schema_alignment/ocd_alignment.md#legislativesession--ocd-jurisdiction-legislative_sessions) |
| **Post** | `src/models/post.py` | `civic_schemas.post` | [Popolo Post](schemas/docs/schema_alignment/popolo_alignment.md#post--post) |

`src/models/shared/` holds strict versions of the parts these records nest:
`Source` and `Sourcing`, `Identifiers`, `Review`, `Image`, `ContactDetail`,
and `Relationship`. The pipeline does not tighten the other models (Person,
Membership, elections, proceedings); import them from `civic_schemas`.

### Rules on pipeline output

Every record the pipeline writes follows these rules, in addition to the
package's own:

- **No extra fields.** Every pipeline model and the parts it nests set
  `extra="forbid"`, so a misspelled or unknown key fails validation.
- **OCD IDs are required.** Every Division and Jurisdiction has an `ocdid`,
  and every `jurisdiction_id` on a Division or Organization is a
  Jurisdiction OCD ID, not a UUID. Every Organization has the `ocdid`
  `ocd-organization/<id>` and every Post the `ocdid` `ocd-post/<id>`, each
  derived from the record's `id`.
- **Every link is an OCD ID.** A Post's `organization_id`, an Organization's
  `parent_id`, and a LegislativeSession's `organization_id` hold the
  Organization's `ocd-organization/<id>`, and a Relationship's `target_id`
  holds the target's OCD ID (`ocd-division/…`, `ocd-jurisdiction/…`, or
  `ocd-organization/<id>`). A bare UUID fails validation. The rules for
  record OCD IDs are in
  [Record OCD IDs](schemas/docs/ocd_ids.md#record-ocd-ids).
- **Other systems' OCD IDs are identifiers.** An Open States
  `ocd-organization/<uuid>` is recorded in `identifiers` with authority
  `openstates`, never as the record's `ocdid`.
- **Fields the package leaves optional are required**: `created_at` on every
  record; `country` and `accurate_asof` on a Division; `classification` and
  `accurate_asof` on a Jurisdiction; `classification` on a Post; a `slug`,
  a `source_url`, one of the package's `source_type` values, and a `license`
  on every Source (`unknown` when it was looked for and not found);
  `reviewer`, `reviewer_type`, and `created_at` on every Review; and a
  `license` on every Image.
- **An Organization's `parent_id`** names another Organization of the same
  Jurisdiction.
- **A stale id is kept and flagged, not rejected.** When a record's `id`, or
  that of a session or relationship inside it, does not match the id
  its key fields give, the record keeps the stored id and gains an `issue`
  review with code `id_mismatch`, naming the field, the stored id
  (`from_value`), and the derived id (`to_value`), from reviewer
  `openstates/jurisdictions`. A maintainer then updates the records that
  point at the old id.
- **Every citation is checked.** Each `sourcing` path, and each review's
  `field`, names a field the record has, including identifier and geometry
  items that exist. Every source is cited by at least one path and is
  stored under its own `slug`. A Jurisdiction's Organizations, and an
  Organization's Posts, are cited in their own `sourcing`.
- **One geometry series per Division.** Every geometry in a Division file
  comes from the same Census series and shares one validity window. Boundary
  history is kept by versioning files, not by adding geometries to a record.
- **A Jurisdiction's first administrative level** is the level of the unit
  that governs its OCD ID (`locality` for a city government). A school
  system or special-purpose district takes the level of the governing unit
  its OCD ID sits in, never `special`: the Marin City Community Services
  District is at `locality`, from `cdp:marin_city`. The levels are listed in
  [Administrative levels](schemas/docs/administrative_levels.md).
- **A city that governs its county lists `administrativeArea2` second.** A
  county with Census class code `H6` has its government functions in a
  municipal government, and a county equivalent with class code `C7` is an
  independent city. When the Government Units listing has no county
  government for that county and exactly one municipal government names it,
  or several do and exactly one of them is marked as consolidated (by a
  political code such as `UNIFIED GOVERNMENT` or `CITY-PARISH`, or by a
  place that is a consolidated city's balance, class `C8`, as Indianapolis's
  is), the county's Division points at that city's Jurisdiction, and no county
  Jurisdiction is written: `county:marion` points at
  `place:indianapolis/government`, which lists `locality`,
  `administrativeArea2`. The city's Division must list the county in
  `census.countyfp`. Where no code marks the governing city,
  `config/consolidated_governments.yaml` names it and its link is also cited
  to the publication the entry cites: `county:duval` points at
  `place:jacksonville/government`.
- **A Division is written under its canonical Open Civic Data ID and lists
  its aliases.** The OCD roster marks an ID that names the same division as
  another with `sameAs` (upstream's `aliases.csv`), and
  `config/ocd_aliases.yaml` adds aliases upstream does not mark, each with
  its source. A generated ID that is an alias validates as its canonical ID,
  and a Division lists every alias of its ID as an `ocd` / `alias`
  identifier, cited to the roster or the entry's source. An ID the roster's
  corrections file lists as never valid, such as `place:st._helens`,
  validates as its corrected ID and is not listed. When a city and the
  county it governs have the same canonical ID, one Division is written for
  both, from the Census record whose GEOID the roster gives that ID, and its
  link to the city's Jurisdiction is cited to the county's TIGER record too.
  San Francisco is `county:san_francisco/government`, listing
  `administrativeArea2`, then `locality`, with alias `place:san_francisco`;
  Baltimore is `place:baltimore/government`, listing `locality`, then
  `administrativeArea2`, with alias `county:baltimore_city`.
- **A city can govern several counties.** The Government Units listing names
  one county per government. A city-governed county that no government
  names is governed by the city whose place, by the Census place-by-county
  file, is the only active incorporated place in it, and its link is also
  cited to that file. New York City names New York County, and also governs
  Bronx, Kings, Queens and Richmond counties.
- **A consolidated government with no Census place is held on its county.**
  When the government that governs a county has no active Census place of
  its own, its Division is the county and its Jurisdiction is the county's:
  the Metropolitan Government of Nashville-Davidson County is
  `county:davidson/government`, listing `administrativeArea2`, then
  `locality`. Open Civic Data advises the county ID for these governments,
  and `config/ocd_aliases.yaml` records the city's ID as an alias:
  `county:davidson` lists `place:nashville`. The City of Washington DC is
  held on the District of Columbia's county equivalent: it is
  `district:dc/government`, listing `administrativeArea1`,
  `administrativeArea2`, then `locality`, with alias `state:dc`.
- **A consolidated government can be held on its consolidated city.** A
  Census consolidated city (TIGER `CONCITY`) is the incorporated place whose
  government is consolidated with its county's. When
  `config/consolidated_governments.yaml` holds a government on one, its
  Division is the consolidated city, its OCD ID is the place ID, and it lists
  the county the entry names in `census.countyfp`, cited to the publication
  the entry cites, and its own code in `census.concityfp`. Indianapolis is
  `place:indianapolis/government`, listing `locality`, then
  `administrativeArea2`, and `county:marion` points at it. The Government
  Units listing gives Indianapolis its balance's place code, 36003, which no
  Census file links to the consolidated city, 1836000.
- **A city and the counties it governs record how their areas compare.**
  `config/division_relationships.yaml` lists relationships no Census file
  states, between two Census geographies named by GEOIDFQ, each cited to
  the government source that states it. Two divisions that cover the same
  area are `equals`: `place:philadelphia` equals `county:philadelphia`.
  Each of New York City's five counties lies `within` `place:new_york`.
  Otherwise, when the city's Division lists exactly one county in
  `census.countyfp` and the city governs that county under a separate
  Division, the city's Division lies `within` the county's, cited to the
  source of that county list: `place:indianapolis` lies within
  `county:marion` (the consolidation's publication), and
  `place:jacksonville` within `county:duval` (the Census place-by-county
  file). A city and county written as one Division record no relationship.
- **An independent city's county ID is `county:<name>_city`** when another
  county in its state has the same name, and `county:<name>` otherwise, as
  in Open Civic Data: `county:baltimore_city` beside Baltimore County's
  `county:baltimore`, and `county:alexandria`. Open Civic Data marks these
  IDs as aliases of the city's place ID, so they validate as the place.
- **A Post's levels are its government's.** `post_levels` in
  `src/admin_levels.py` returns the `administrative_levels` of the
  Jurisdiction whose Organization holds the Post. The Division a seat is
  elected from does not change it: a U.S. senator is at `country`, a state
  legislator at `administrativeArea1`.
- **`feature_flags`** on a Jurisdiction lists the eligible top-level fields
  (`url`, `metadata`, `sourcing`, `governing_charter`, `identifiers`) the record has had populated since it was first written,
  sorted. Flags are never removed, so a record that loses a flagged field
  fails validation.
- **A district Post names its Division** in `division_id`.
- **A stored Division has a Census GEOID** in
  `identifiers` (`census` / `geoid`).
- **`metadata.wiki_url`** on Divisions, Jurisdictions, and Organizations is
  filled by an AI-assisted web search and cited as `ai_generated`.

### Timestamps and dates in pipeline output

The package defines these fields; see
[Timestamps](schemas/docs/how_to_use_this_package.md#timestamps-when-a-record-changed).
The pipeline fills them this way:

- **`created_at`** is set when the record is first written and never
  changes; regenerating a record carries it forward.
- **`updated_at`** changes only when the record's content changes.
  Regenerating an unchanged record keeps its existing value, so two runs on
  the same inputs produce identical files. The record timestamps and each
  source's `retrieval_date` are not content: a newer snapshot that confirms
  the same facts advances `accurate_asof` and leaves `updated_at` alone.
  Every record a run creates takes the run's one as-of time for both
  `created_at` and `updated_at`.
- **`deleted_at`** is None for every record the pipeline writes.
- **`accurate_asof`** is the cited source's retrieval date.
- **`valid_from` / `valid_to`**: a date known only to the year or month is
  stored as the first day of that period, and the citation's
  `source_description` says so.

### Ordering from the broadest government to the narrowest

`src/administrative_ordering.py` gives sort keys that list records the way
representatives are usually shown: federal, state, regional, county, city.
The pipeline builds a Jurisdiction's Organizations, and their Posts, in this
order. See [Display Order](docs/display_order.md) for the rules.

---

## Record Filenames

Every record type has a UUID5 `id` built from its key fields; see
[What each id is built from](schemas/docs/how_to_use_this_package.md#what-each-id-is-built-from).
No two record files share an `id`: `scripts/check_duplicate_ids.py` checks
this in CI and names every file that carries a repeated `id`.

### Records the pipeline writes

`src/render_yaml.py` computes each path from the record itself:

```
<kind>/<area>/<slug>_<uuid>.yaml            an area's own records
<kind>/<area>/<folder>/<slug>_<uuid>.yaml   everything inside the area
```

- **`kind`**: `divisions`, `jurisdictions`, `organizations` or `posts`.
- **`area`**: the state or district postal code from the OCD ID (`tx`,
  `dc`), or `us` for a record above the states. A state's, the District of
  Columbia's or the country's own Division, Jurisdiction and Organizations
  sit at the area root.
- **`folder`**: a Division's TIGER/Line layer, from its `census` / `mtfcc`
  identifier (`place`, `cdp`, `county`, `county_subdivision`,
  `school_district`, `sldu`, `sldl`), else the type of its OCD ID's last
  segment (`council_district`, `anc`); a Jurisdiction's Government Units
  Survey type, from its `census` / `gus_unit_type` identifier (`county`,
  `municipal`, `township`, `special_district`, `school_district`), else the
  type of its Division's last OCD ID segment; an Organization's
  Jurisdiction's folder; a Post's Organization's folder.
- **`slug`**: the Division's `display_name`, the Jurisdiction's or
  Organization's `name`, or the Post's Organization name followed by its
  `label`, lowercased with spaces as `_`.

| Model | Example path |
|---|---|
| Division | `divisions/tx/place/austin_<uuid>.yaml`, `divisions/tx/texas_<uuid>.yaml` |
| Jurisdiction | `jurisdictions/tx/municipal/city_of_austin_<uuid>.yaml` |
| Organization | `organizations/tx/municipal/austin_city_council_<uuid>.yaml` |
| Post | `posts/tx/house_49_<uuid>.yaml` |

### Other record types

Records the pipeline does not write are named from OCD slugs, each type in
its own top-level folder, one record per file, split by state:

- **OCD slug:** the record's OCD ID segments after `country:us`, joined with
  `.`, with `:` replaced by `-`. For example,
  `ocd-division/country:us/state:wa/place:seattle` → `state-wa.place-seattle`.
  Country-level records use a `us` prefix and a `us/` folder.
- **Child slug:** the parent record's slug + `.` + the record's own key.
- Records with no state (a Person, or an event or speech organized by a
  Person) go in a `people/` folder.
- Every filename ends in `_<uuid>.yaml`.

| Model | Filename built from | Example filename |
|---|---|---|
| LegislativeSession | Organization slug + identifier | `legislative_sessions/wa/state-wa.government.legislature.2025-2026_<uuid>.yaml` |
| Person | Legal name + disambiguator | `people/jane_marie_doe_<uuid>.yaml` |
| Membership | Post slug + person name + `valid_from` | `memberships/wa/state-wa.place-seattle.government.city_council.district_1.jane_marie_doe.2024-01-01_<uuid>.yaml` |
| Election | Division slug + date + name | `elections/wa/state-wa.place-seattle.2025-11-04.general_election_<uuid>.yaml` |
| Contests (all four types) | Election slug + contest name | `contests/wa/state-wa.place-seattle.2025-11-04.general_election.council_district_1_<uuid>.yaml` |
| Candidacy | Contest slug + person name | `candidacies/wa/state-wa.place-seattle.2025-11-04.general_election.council_district_1.jane_marie_doe_<uuid>.yaml` |
| ContestResult | Contest slug + the part of the reporting Division's slug not already in the election's Division slug (omitted when they are the same) | `contest_results/wa/state-wa.place-seattle.2025-11-04.general_election.council_district_1.council_district-1_<uuid>.yaml` |
| Event | First organizer's slug + date + name | `events/wa/state-wa.place-seattle.government.city_council.2025-03-04.full_council_meeting_<uuid>.yaml` |
| Motion | Organization slug + date + identifier | `motions/wa/state-wa.place-seattle.government.city_council.2025-03-04.motion_12_<uuid>.yaml` |
| VoteEvent | Motion slug + start date | `vote_events/wa/state-wa.place-seattle.government.city_council.2025-03-04.motion_12.2025-03-04_<uuid>.yaml` |
| Vote | VoteEvent slug + voter name | `votes/wa/state-wa.place-seattle.government.city_council.2025-03-04.motion_12.2025-03-04.jane_marie_doe_<uuid>.yaml` |
| Speech | In a transcript: Event slug + position + speaker. At an Event: Event slug + title. Without an Event: speaker slug + date + title. | `speeches/wa/state-wa.place-seattle.government.city_council.2025-03-04.full_council_meeting.0003.jane_marie_doe_<uuid>.yaml` |

Renaming a record moves its file; its id stays the same.

---

## Division Model

**Purpose:** Represents a geographic area (a piece of land with defined boundaries).

**Related Concepts:**
- [FAQ: What is a division?](FAQ.md#what-is-a-division)
- [FAQ: Division vs Jurisdiction](FAQ.md#what-is-the-difference-between-a-jurisdiction-and-a-division)

Each `Geometry` carries a `boundary` (centroid and extent), its
`land_area_m2` and `water_area_m2` in square meters, an optional retrieval
`url`, and a `valid_from`/`valid_to` window. The pipeline fills the areas
from the Census TIGER/Line `ALAND` and `AWATER` of the boundary it cites;
a geometry from another provider leaves them null.

The containing Division is not stored. `Division.parent_ocdid` derives it
from the ocdid. `relationships` records only what the OCD ID cannot express,
for example a place that lies in two counties `overlaps` each county's
Division.

Divisions use OCD IDs with the `ocd-division/` prefix, e.g.
`ocd-division/country:us/state:wa/place:seattle`. See
[Open Civic Data IDs](schemas/docs/ocd_ids.md).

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

Jurisdictions use OCD IDs with the `ocd-jurisdiction/` prefix and a suffix
equal to their `classification`, e.g.
`ocd-jurisdiction/country:us/state:ca/county:los_angeles/government`. See
[Open Civic Data IDs](schemas/docs/ocd_ids.md).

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

Seats are Post records in their own files. Each names its body in
`Post.organization_id`, and its `id` is derived from that id and its
`label`, so two Posts of one body with the same label share an id. The graph
integrity check (`src/graph_integrity.py`) reports a Post whose Organization
is missing, a district Post whose Division is missing or not governed by the
body's Jurisdiction, and a body whose non-concurrent Posts'
`maximum_memberships` add up to more than its `total_seats`. Pipeline output
also requires that `parent_id` names an Organization of the same
Jurisdiction.

### When to Use Organization vs Creating a New Jurisdiction

**Create an Organization when:**
- The entity operates under a parent jurisdiction's authority
- Examples: City Parks Department, County Planning Commission, Library Board

**Create a Jurisdiction when:**
- The entity is self-chartered by statute or constitutional authority
- The entity has independent taxing authority
- Examples: Port Authority of NY/NJ (chartered by Congress), School District

A political party is an Organization with classification `party`. A
Membership names the party in `on_behalf_of_id` to record which party a
person holds a seat for. The other classifications are in
`OrganizationClassificationEnum` (`civic_schemas.organization`).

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
```yaml
jurisdiction_id: "ocd-jurisdiction/country:us/state:wa/government"
name: "Washington State Democratic Party"
classification: "party"
other_names:
  - "Washington State Democrats"
```

---

## Sourcing in Pipeline Output

`sourcing` is described in
[Provenance](schemas/docs/how_to_use_this_package.md#provenance-sourcing).
In pipeline output every path must exist on the model and every source must
be cited (see [Rules on pipeline output](#rules-on-pipeline-output)).
Every source has a `slug`, and `sourcing.sources` keys the source by it. The
adapter that reads a source names it: a snapshot source by provider, product,
layer or sheet, and release (`census_tiger_place_2025`,
`census_gus_2026_general_purpose`, `census_sldu_place_2024`); a checked
website by its host without `www.` (`traviscountytx_gov`); and an entry in a
`config/` file by the `slug` the entry lists. The long file name stays in
`source_url`. Two different sources cannot share a slug in one record; a
source listed with the same fields in several config files keeps one slug,
so a record cites it once.
`publication_date` and `retrieval_date` are when the source was published and
when the pipeline fetched it. Real-world validity lives on the record
(`Geometry.valid_from` / `valid_to`, `Division.valid_from` / `valid_to`).
`license`, `license_url`, and `credit` give the terms the source's data is
offered under. The pipeline fills them from a registry of the sources it
reads (`src/sources/licenses.py`): works of the U.S. federal government are
`public-domain`, Open Civic Data is `CC0-1.0`, and `openstates-metadata` is
`MIT`.

**A record's `sourcing` with a programmatic and a human-researched source:**
```yaml
sourcing:
  sources:
    census_tiger_place_2024:
      slug: "census_tiger_place_2024"
      source_name: "Census Bureau"
      source_type: "programmatically_generated"
      license: "public-domain"
      license_url: "https://www.copyright.gov/title17/92chap1.html#105"
      source_url: "ftp://ftp2.census.gov/geo/tiger/TIGER2024/PLACE/"
      source_description: "TIGER/Line place boundaries"
      dataset: "TIGER/Line Shapefiles"
      release: "2024"
      publication_date: "2024-09-15T00:00:00Z"
      retrieval_date: "2026-08-01T14:30:05Z"
    austin_code_of_ordinances:
      slug: "austin_code_of_ordinances"
      source_name: "Austin Code of Ordinances"
      source_type: "human_researched"
      license: "unknown"
      source_url: "https://library.municode.com/tx/austin/codes/code_of_ordinances?nodeId=CH_ARTIITHCO_S5TELI"
  fields:
    geometries: ["census_tiger_place_2024"]
    governing_charter: ["austin_code_of_ordinances"]
```

---

## Relationships Between Models

```
Division (geographic area)
    └─→ parent_ocdid: the Division that contains it (derived from the ocdid, not stored)
    └─→ jurisdiction_id: the Jurisdiction that governs it (GOVERNS, stored here only)
    └─→ relationships: how its area compares with other Divisions' (equals,
        within, contains, overlaps, touches), stored on one of the two only

Jurisdiction (governing entity)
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

- **One Division = one geographic area**, with one `ocd-division/` OCDID. It
  names the Jurisdiction that governs it in `jurisdiction_id`, the only place
  the Division–Jurisdiction link is stored.
- **One Jurisdiction = one governing entity**, with one `ocd-jurisdiction/`
  OCDID. It governs every Division whose `jurisdiction_id` equals its `ocdid`.
- **Relationships** record a link once, on the record it describes. Roles,
  targets, and spatial rules are in
  [Relationships](schemas/docs/how_to_use_this_package.md#relationships-edges-between-governments).
  Example: the Council of the District of Columbia is the
  `legislative_authority` and `funder` of Advisory Neighborhood Commission
  1A, recorded on the commission.
- **Hierarchy:** OCD IDs are paths. Select records by an area's path prefix
  to go down, and drop segments (or use `Division.parent_ocdid`) to go up.
  Places sit under the state, not their county. See
  [Traversing the hierarchy](schemas/docs/ocd_ids.md#traversing-the-hierarchy).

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

Incorporated places and CDPs sit directly under the state because both can span several counties. The `cdp:` segment marks an unincorporated area with no municipal government, and sets the Division's `classification` to `cdp`.

**Important note:** A census-designated place has no municipal government of its own, but it is governed. Its Division's `jurisdiction_id` names the county or special district that governs it; for example, Marin City is governed by the Marin City Community Services District. A CDP's OCD ID does not name its county, so when the county governs it, the CDP's `census.countyfp` and `census.statefp` identifiers must match the county's own. An incorporated city has its own Jurisdiction. A consolidated city-county has one Jurisdiction: Indianapolis's is on the city, and Marion County's Division points at it; San Francisco's city and county are one Division, `county:san_francisco`, which its Jurisdiction governs.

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

For how these levels nest, see [Traversing the hierarchy](schemas/docs/ocd_ids.md#traversing-the-hierarchy).

---

## YAML Field Order

**Serialized YAML must list keys in the order the model declares them, not alphabetically.** This applies at every level: a nested `Geometry`, `Boundary`, `Identifier`, or `Source` follows its own model's field order too.

The declaration order is deliberate — identity first (`id`, `ocdid`), then naming, then geography, then validity dates, then provenance. Alphabetical output scatters related fields (`accurate_asof` lands next to `country`; `ocdid` lands between `metadata` and `sourcing`), which makes a file harder to scan and makes diffs noisier than the change behind them.

Pydantic's `model_dump()` already emits fields in declaration order, so preserving it is a matter of not re-sorting on the way out:

```python
data = self.model_dump(exclude_none=False, mode="json")
yaml.safe_dump(data, f, sort_keys=False)   # sort_keys defaults to True
```

`sort_keys=False` is required on every dump path that writes a model to disk. To change the order of a YAML file, change the field order in the model — the serializer follows. Every record file ends with `identifiers`, `sourcing`, `reviews`, and `metadata`; `list_fields()` returns a model's serialized order.

---

## Further Reading

- [schemas/README.md](schemas/README.md) and [schemas/docs/](schemas/docs/) - The `civic_schemas` package and its guides
- [FAQ.md](FAQ.md) - Conceptual questions about divisions, jurisdictions, and organizations
- [schemas/docs/model_relationships.md](schemas/docs/model_relationships.md) - Visual map of how the models connect
- [README.md](README.md) - Project overview and setup
- [CONTRIBUTING.md](CONTRIBUTING.md) - How to contribute data or improvements
