# Open Civic Data IDs (OCD IDs)

An Open Civic Data ID (OCD ID) names a civic area, or a government, as a path
from the country down:

```
ocd-division/country:us/state:wa/place:seattle
ocd-jurisdiction/country:us/state:wa/place:seattle/government
```

OCD Division IDs are published and maintained in the
[ocd-division-ids](https://github.com/opencivicdata/ocd-division-ids)
repository. Use an id from there rather than inventing one.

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
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
    }
)
```

Give an OCD ID whenever you have one. It brings:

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
| Division | `classification` is not derived; `parent_ocdid` is None. |
| Jurisdiction | Its organizations name it by its `id`, and derive their ids from that `id`. An organization of a Jurisdiction that has an OCD ID must name it by that OCD ID. |
| Post with `classification` `district` | `division_id` may be None. |
| Records that link to it | Name it by its `id` in the same field that would hold its OCD ID. |

The OpenStates Jurisdictions pipeline requires OCD IDs on every Division and
Jurisdiction it writes, and every link it writes to a Division or
Jurisdiction is an OCD ID, including a `division_id` on every district seat.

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

A Division's `country` must match its OCD ID, and a Jurisdiction's
`classification` must match its suffix.

A `place:` segment names an incorporated place (a city, town, or village), as
`state:<st>/place:<name>`, or a town or township that is a county
subdivision, as `state:<st>/county:<county>/place:<name>`. A census-designated
place (CDP) uses a `cdp:` segment instead (`state:<st>/cdp:<name>`). See
[What is a place?](../../FAQ.md#what-is-a-place) and the Census Bureau's
[Understanding Place](https://www.census.gov/content/dam/Census/data/developers/understandingplace.pdf).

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
| `Relationship.target_jurisdiction_id`, `Relationship.target_division_id` | the target of a relationship |
| `Organizer.jurisdiction_id` | a Jurisdiction running an Event |

All are optional. Each holds the target's OCD ID, or its `id` when it has no
OCD ID. A field that holds a Division OCD ID rejects a Jurisdiction OCD ID,
and the reverse. Give the OCD ID when the target has one, so that other
applications can resolve the link.

## Parsing: `OCDIdParsed`

`civic_schemas.shared.ocdid.OCDIdParsed` breaks an OCD ID into its parts.
Build one with `OCDIdParsed.parse_ocdid(raw)` rather than splitting the
string by hand:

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
| `raw_ocdid` | The id as given |

`parse_ocdid` rejects an id that does not start with `ocd-division/` or
`ocd-jurisdiction/`.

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
  find the governing Jurisdiction, not the OCD ID path alone.
- **Paths do not show oversight between governments.** Links such as
  legislative or funding authority live in `relationships` on the record
  they describe.
