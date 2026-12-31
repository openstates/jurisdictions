# Open Civic Data IDs (OCD IDs)

An Open Civic Data ID (OCD ID) names a civic area, or a government, as a path
from the country down:

```
ocd-division/country:us/state:wa/place:seattle
ocd-jurisdiction/country:us/state:wa/place:seattle/government
```

OCD IDs are a widely used, long-standing standard for naming civic areas.
They were first defined in the
[Open Civic Data](https://open-civic-data.readthedocs.io/) schema, an open
standard for government data started by the Sunlight Foundation around 2013,
and were formalized in 2014 as
[OCDEP 2](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0002.rst).
Civic data projects such as Open States, the Google Civic Information API,
and Open Elections use them to identify areas, so an OCD ID lets your
records line up with theirs.

OCD Division IDs are published and maintained in the
[ocd-division-ids](https://github.com/opencivicdata/ocd-division-ids)
repository. Use an id from there rather than inventing one.

OCD Jurisdiction IDs are published and maintained in
[openstates/jurisdictions](https://github.com/openstates/jurisdictions). Use
an id from there rather than inventing one.

See [Where OCD IDs are published](#where-ocd-ids-are-published) below for how
to find an id, and
[What to do when you can't find a published OCD ID](#what-to-do-when-you-cant-find-a-published-ocd-id)
for the options when there is none.

## Optional, and recommended

Every OCD ID field in `civic_schemas` is optional. Many applications do not
use OCD IDs and can still map the rest of their data to these models. A
Division or Jurisdiction without an OCD ID needs an `id` instead:

```python
from uuid import uuid4

from civic_schemas.division import Division

division = Division.model_validate(
    {
        "id": str(uuid4()),
        "display_name": "Sausalito",
        "country": "us",
    }
)
```

**RECOMMENDATION** Give an OCD ID whenever you have one. It brings:

- **A shared key.** Open civic data projects, including Open States and the
  Google Civic Information API, identify areas by OCD Division ID. Two
  applications that record the same OCD ID are talking about the same place,
  without a lookup table between them.
- **The same record id everywhere.** A Division's or Jurisdiction's `id` is a
  UUID5 derived from its OCD ID, so every application that builds the record
  gets the same `id`. Without an OCD ID the `id` is whatever you give it, and
  another application's copy of the record has a different one.
- **The hierarchy.** The path says which areas contain an area, so
  `Division.parent_ocdid` and prefix queries work (see
  [Traversing the hierarchy](#traversing-the-hierarchy)), and a Division's
  `classification` is derived from it.
- **Links any application can follow.** Records point at Divisions and
  Jurisdictions by OCD ID (see
  [Fields that hold an OCD ID](#fields-that-hold-an-ocd-id)). Every such link
  also accepts the target's `id`, but another application can follow an `id`
  only if it has the same record.

| Without an OCD ID | Effect |
|---|---|
| Division, Jurisdiction | `id` is required; it is not derived. |
| Division | `country` and `classification` are not derived; `parent_ocdid` is None. |
| Jurisdiction | `classification` is not derived. Its Organizations name it by its `id` in `jurisdiction_id`, and derive their ids from that `id`. |
| Post with `classification` `district` | `division_id` may be None. |
| Records that link to it | Name it by its `id` in the same field that would hold its OCD ID. |

## Formats

A Division OCD ID starts with `ocd-division/`, followed by `type:name`
segments from the country down:

```
ocd-division/country:us/state:ca/county:los_angeles
ocd-division/country:us/state:wa/place:seattle
ocd-division/country:us/state:wa/place:seattle/council_district:1
```

A Jurisdiction OCD ID is the path of the Division it governs, with the
`ocd-jurisdiction/` prefix and the Jurisdiction's `classification` as a final
segment:

```
ocd-jurisdiction/country:us/state:ca/government
ocd-jurisdiction/country:us/state:ca/county:los_angeles/government
ocd-jurisdiction/country:us/state:ca/place:los_angeles/government
```

The first segment is always the country (`country:us`). A Division's
`country` is derived from its OCD ID when left out and must match it when
given; a Jurisdiction's `classification` is derived from its suffix the same
way. The suffix must be a kind of government (`government`,
`school_system`, and the other `ClassificationEnum` values): a legislature or
council is an Organization within a government, not a Jurisdiction.

OCD IDs are lowercase. Every field that holds one stores it in that form: the
value is trimmed, converted to Unicode NFC and lowercase, and a trailing `/`
is dropped, so `OCD-DIVISION/country:us/state:WA/place:Seattle/` is stored as
`ocd-division/country:us/state:wa/place:seattle`. This changes how an id is
written, never which id it is, and the record's `id` is derived from the
stored form. Each segment's characters are then checked against the rules
below.

A `place:` segment names an incorporated place (a city, town, or village), as
`state:<st>/place:<name>`, or a town or township that is a county
subdivision, as `state:<st>/county:<county>/place:<name>`. A census-designated
place (CDP) uses a `cdp:` segment instead (`state:<st>/cdp:<name>`). See the
Census Bureau's [Understanding Place](https://www.census.gov/content/dam/Census/data/developers/understandingplace.pdf).

## Fields that hold an OCD ID

| Field | Names |
|---|---|
| `Division.ocdid` | the Division |
| `Jurisdiction.ocdid` | the Jurisdiction |
| `Division.jurisdiction_id` | the Jurisdiction that governs the Division |
| `Organization.jurisdiction_id` | the Jurisdiction the body belongs to |
| `Post.division_id` | the district a seat represents |
| `Election.division_id`, contest `division_id` | the Division voting |
| `ContestResult.division_id` | the reporting unit |
| `Organizer.jurisdiction_id` | a Jurisdiction running an Event |

All are optional. Each holds the target's OCD ID, or its `id` when it has no
OCD ID; a value that is neither gives one error naming both forms. A field
that holds a Division OCD ID rejects a Jurisdiction OCD ID, and the reverse.
A link by OCD ID and a link by `id` derive the same ids, so an Organization
whose `jurisdiction_id` is Seattle's `id` gets the same `id` as one that names
Seattle's OCD ID. Give the OCD ID when the target has one, so that other
applications can resolve the link.

A Relationship is the exception: it names any target by `target_model` and
`target_id`, the target's `id`. To target a Division or Jurisdiction, use
`civic_schemas.ids.generate_id(ocdid)`, which gives the `id` derived from its
OCD ID (see
[Relationships](how_to_use_this_package.md#relationships-edges-between-governments)).

## Parsing: `OCDIdParsed`

`civic_schemas.shared.ocdid.OCDIdParsed` breaks a Division or Jurisdiction
OCD ID into its parts. These are the only two types it supports, because
they are the only OCD IDs built from `type:id` segments. Other OCD IDs, such
as `ocd-person/<uuid>`, are a prefix and a UUID with nothing to parse (see
[Other OCD IDs](#other-ocd-ids)). Build one with `OCDIdParsed.parse_ocdid(raw)`
rather than splitting the string by hand:

```python
from civic_schemas.shared.ocdid import OCDIdParsed

parsed = OCDIdParsed.parse_ocdid("ocd-division/country:us/state:ca/county:los_angeles")
parsed.type    # "ocd-division"
parsed.state   # "ca"
parsed.county  # "los_angeles"

parsed = OCDIdParsed.parse_ocdid(
    "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
)
parsed.type        # "ocd-jurisdiction"
parsed.place       # "seattle"
parsed.base_ocdid  # "ocd-jurisdiction/country:us/state:wa/place:seattle"
```

| Field | Holds |
|---|---|
| `type` | `"ocd-division"` or `"ocd-jurisdiction"`, from the prefix |
| `country` | Country code |
| `state` | State abbreviation, e.g. `"ca"` |
| `county` | The `county:` segment |
| `place` | The `place:` segment; a CDP's `cdp:` segment does not fill it |
| `subdivision` | Another geographic subdivision |
| `base_ocdid` | The id without a Jurisdiction's classification suffix; the id itself for a Division |
| `raw_ocdid` | The id in its stored form: trimmed, lowercase, without a trailing `/` |

Every segment, including one whose type is not a named field (`anc`,
`council_district`, or even `type`), is in `parsed.get_segments()` as a
`(type, id)` pair. `parse_ocdid` raises `civic_schemas.errors.OCDIdParsingError`,
a `ValueError`, for an id that does not start with `ocd-division/` or
`ocd-jurisdiction/` followed by its country segment.

## Traversing the hierarchy

OCD IDs are paths, so they are how Divisions and Jurisdictions are traversed
up and down the hierarchy. A Jurisdiction OCD ID is its Division's path plus
a classification suffix, so the same path works for both.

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

**Down: everything within an area.** Select every record whose OCD ID starts
with the area's path. For example, every Division and Jurisdiction in
Washington:

```
ocd-division/country:us/state:wa/...
ocd-jurisdiction/country:us/state:wa/...
```

**Up: everything above an area.** Drop segments from the end of an OCD ID,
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

**Limits of path traversal:**

- **Places are not nested under counties.** A place can lie in more than one
  county: Austin, Texas, spans Travis, Hays, and Williamson counties. An OCD
  ID has one parent per segment, so it cannot name several counties, and
  place IDs sit directly under the state (`state:tx/place:austin`). A county
  prefix therefore does not find the places in that county. A Division's
  `relationships` can record that it `overlaps` each county's Division (see
  [Spatial edges between Divisions](how_to_use_this_package.md#spatial-edges-between-divisions)),
  and its `identifiers` can carry one `census.countyfp` entry per county it
  intersects. A county FIPS code is unique only within its state, so join
  `census.statefp` + `census.countyfp` to the county Division's five-digit
  `census.geoid`:

  ```yaml
  # Austin council district 8
  identifiers:
    - {authority: census, id_type: statefp, value: "48"}
    - {authority: census, id_type: countyfp, value: "209"}   # Hays → county GEOID 48209
    - {authority: census, id_type: countyfp, value: "453"}   # Travis → 48453
    - {authority: census, id_type: countyfp, value: "491"}   # Williamson → 48491
  ```
- **Some governments live outside the path.** A Division may be governed by
  a Jurisdiction whose OCD ID it does not share, such as a census-designated
  place governed by a special district. Use `Division.jurisdiction_id` to
  find the governing Jurisdiction, not the OCD ID path alone. Record the
  rest of the connection with:
  - **`identifiers`**, for the ids other sources use for each record, such
    as the place's Census GEOID on the Division and the district's Census
    government unit id on its Jurisdiction, so each can be matched to those
    sources (see
    [Identity: `identifiers`](how_to_use_this_package.md#identity-identifiers)).
  - **`relationships`**, for how the records relate: on the Division, how
    its area compares with the special district's Division (`within`,
    `overlaps`); on the special district's Jurisdiction, the governments
    that shape it, such as a county that is its `boundary_authority` (see
    [Relationships](how_to_use_this_package.md#relationships-edges-between-governments)).
- **Paths do not show oversight between governments.** Links such as
  legislative or funding authority live in `relationships` on the record
  they describe.

## Where OCD IDs are published

Division OCD IDs are published in
[ocd-division-ids](https://github.com/opencivicdata/ocd-division-ids), and
Jurisdiction OCD IDs in
[openstates/jurisdictions](https://github.com/openstates/jurisdictions). If
you cannot find the one you need, see
[What to do when you can't find a published OCD ID](#what-to-do-when-you-cant-find-a-published-ocd-id).

### Division OCD IDs

The [ocd-division-ids](https://github.com/opencivicdata/ocd-division-ids)
repository is the reference list, and
[OCDEP 2](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0002.rst)
defines the format. For the United States, use
[`identifiers/country-us.csv`](https://github.com/opencivicdata/ocd-division-ids/blob/master/identifiers/country-us.csv);
its URL is stable. Each row has an `id` and a `name`, and most rows for Census
areas have a `census_geoid`, e.g. `place-5363000` for Seattle. Look an area up
by its Census GEOID when you have one, since names vary. A row with a
`validThrough` date is a Division that no longer exists, such as a district
abolished by redistricting. When two rows name the same area, the `sameAs`
column links them; prefer the row whose `sameAs` is empty.

### Jurisdiction OCD IDs

Jurisdiction OCD IDs are published in openstates/jurisdictions, not in
ocd-division-ids. Use the id published there; see
[OpenStates Jurisdictions](#openstates-jurisdictions).

### OpenStates Jurisdictions

The [openstates/jurisdictions](https://github.com/openstates/jurisdictions)
repository, where `civic_schemas` is developed, publishes Division and
Jurisdiction records for US local governments as YAML files that validate
against these models. Open Civic Data does not maintain Jurisdiction OCD
IDs, so they are published and maintained here, alongside Division OCD IDs
taken from Open Civic Data:

- **Division OCD IDs are imported from Open Civic Data.** It reads the
  ocd-division-ids master list, `identifiers/country-us.csv`, and the
  per-state `state-<st>-local_gov.csv` files, and gives each Division its OCD
  ID from them rather than creating its own. Its Divisions therefore carry
  the same OCD IDs as every other application that uses the master list.
- **Jurisdiction OCD IDs are generated by `openstates/jurisdictions` and
  intended to be canonical.** The repository generates one for each
  government it publishes from the OCD ID of the Division it governs (see
  [Building a Jurisdiction OCD ID](#building-a-jurisdiction-ocd-id)). When it
  covers a government, use its Jurisdiction OCD ID rather than building your
  own.
- **Every record and link has an OCD ID.** Every Division and Jurisdiction it
  publishes has an OCD ID, and every link from one of its records to a
  Division or Jurisdiction is an OCD ID, including the `division_id` on every
  district seat.

### Other OCD IDs

The [Open Civic Data schema](https://open-civic-data.readthedocs.io/en/latest/data/datatypes.html)
also defines ids for people, organizations, bills, events, and votes, such as
`ocd-person/<uuid>`. Each is a random UUID assigned by whoever first created
the record, so another application that builds the same record gets a
different one. `civic_schemas` records do not use them as their `id`; record
one in `identifiers` when you have it, so the record can be matched to its
Open Civic Data counterpart (see
[Stable ids](how_to_use_this_package.md#stable-ids-the-same-record-gets-the-same-id)).

## What to do when you can't find a published OCD ID

Some areas and governments are not in either list yet: a council district
created by redistricting, a special district's service area, or a government
openstates/jurisdictions does not cover. You have three options:

1. **Leave `ocdid` empty and give the record an `id`.** The record is valid
   without an OCD ID (see [Optional, and recommended](#optional-and-recommended)).
   Other applications will not compute the same `id`, so send it along when
   you exchange the record.
2. **Build the OCD ID** by the rules the published lists follow, below. An id
   you build is not published, so other applications may not recognize it.
3. **Propose it upstream** so that it is published: a Division to
   [ocd-division-ids](https://github.com/opencivicdata/ocd-division-ids), a
   Jurisdiction to
   [openstates/jurisdictions](https://github.com/openstates/jurisdictions).
   Until it is listed, use option 1 or 2.

### Building a Division OCD ID

Add a `type:type_id` segment to the OCD ID of the area that contains it,
following
[OCDEP 2](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0002.rst):

- **`type`:** use a type already in the list where one fits
  (`council_district`, `ward`, `school_district`, `precinct`, and so on).
  Types are lowercase letters, hyphens, and underscores.
- **`type_id`:** lowercase, with spaces as underscores. Valid characters are
  letters, digits, `.`, `-`, `_`, and `~`; replace any other character with
  `~`. Drop leading zeros unless they change the meaning.

```
ocd-division/country:us/state:wa/county:king/fire_district:10
```

### Building a Jurisdiction OCD ID

Start from the OCD ID of the Division the government governs, published or
built: replace the `ocd-division/` prefix with `ocd-jurisdiction/`, and add
the Jurisdiction's `classification` (`government`, `school_system`,
`transit_authority`, `special_purpose_district`, or `advisory_board`) as a
final segment:

```
ocd-division/country:us/state:wa/place:seattle
ocd-jurisdiction/country:us/state:wa/place:seattle/government

ocd-division/country:us/state:wa/county:king/school_district:seattle_public_schools
ocd-jurisdiction/country:us/state:wa/county:king/school_district:seattle_public_schools/school_system
```
