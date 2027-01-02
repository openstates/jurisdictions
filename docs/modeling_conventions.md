# Modeling Conventions

The rules used to decide what goes into each field of the stable records:
Divisions, Jurisdictions, Organizations, and Posts. They apply to the
pipeline's output and to the hand-checked sample files in
`tests/sample_output/`. Field definitions live in the model docstrings; this
page records the choices the models leave open.

## Pipeline Scope

The pipeline fills only structural data: the areas, governments, bodies, and
seats that change rarely. It defines models for dynamic data but never fills
them. Applications built on this data populate those records.

| Populated by the pipeline | Not populated by the pipeline |
|---|---|
| Division | Person |
| Jurisdiction | Membership |
| Organization | LegislativeSession |
| Post | Elections: Election, CandidateContest, BallotMeasureContest, RetentionContest, PartyContest, Candidacy, ContestResult |
| | Proceedings: Event, Motion, VoteEvent, Vote, Speech |

The shared building blocks (`Sourcing`, `Identifiers`, `Relationship`,
`ContactDetail`, `Metadata`) are filled wherever the record holding them is.
See [SCHEMAS.md](../SCHEMAS.md) for what each model describes.

## General

- **Every stable field is filled.** Research the value from an authoritative
  source. If none can be found, use the last known valid-as-of value and say
  so in the source's description. A field is left empty only when the fact
  does not exist (for example, no term limit).
- **Prefer government sources.** Use the government's own site, its statute
  or charter, the Census Bureau, or an oversight body (for example, a Local
  Agency Formation Commission). Use other sources only when no government
  source exists. When an official site blocks automated access, an archived
  or mirrored copy may be cited; its source description names the copy used.
- **Contact details live only in `contact_details`.** Phone numbers, emails,
  and addresses are never stored in another field, in `metadata`, or in a
  source's description.
- **Do not invent labels or names.** If an official source does not name
  something (for example, numbered seats), do not create a name for it.

## Provenance

- Every populated stable field is cited in its record's `sourcing`. A
  citation's `source_description` quotes or summarizes what the source says.
- Each record carries its own `sourcing`. An Organization cites its own fields
  and its sessions (`legislative_sessions.<session id>`). A Post and a
  Jurisdiction each cite only their own fields.

## Divisions

- **`display_name`**:
  - Incorporated places, census-designated places, consolidated cities,
    county subdivisions, and school districts: the TIGER/Line name (`NAME`),
    such as "Sausalito" rather than Open Civic Data's "Sausalito city".
  - A school district whose NCES Common Core of Data directory name
    (`LEA_NAME`, found by its NCES `LEAID`) differs from its TIGER/Line
    name: the directory name, cited to the directory. It is written without
    the state district number NCES appends ("(4244)"), with the
    abbreviations `ISD`, `CISD`, `USD`, `SD` and `Dist` spelled out, and in
    title case when NCES writes it in capitals (keeping `JUSD`, `CUSD`,
    `UFSD`, `CSD`, `ESD`, `HSD`, `RSD` and `PK` in capitals). The names
    agree when the spelled-out directory name is the TIGER/Line name or its
    first words, ignoring case: "AUSTIN ISD" spells out to TIGER/Line's
    "Austin Independent School District", so that name stays. NCES lists
    district 0636000 as "Sausalito Marin City" and TIGER/Line as "Sausalito
    Elementary School District", so its `display_name` is "Sausalito Marin
    City".
  - Other divisions: the Open Civic Data name when OCD has one, otherwise
    the TIGER/Line name. Notes in parentheses in OCD names, such as
    "(effective Jan 2015)", are removed.
- **`other_names`**: other names from official sources that differ from
  `display_name`, such as the Census legal name ("Tacoma city" for
  "Tacoma") or a government's own label ("SMD 1A01"). The TIGER/Line names
  come first, cited to TIGER/Line, then each name listed for the Division in
  `config/division_names.yaml`: a name a person found on a government's own
  page, cited to that page. The Sausalito school district lists its
  TIGER/Line name, "Sausalito Elementary School District", then its site's
  "Sausalito Marin City School District".
- **`valid_from`**: the date the division came into existence, such as an
  incorporation date, a charter or charter-amendment date, or the date a
  district plan was adopted.
- **Towns and townships**: a town or township government's Division is the
  TIGER/Line county subdivision whose code the Census Government Units
  listing gives it, and its OCD ID is
  `state:<st>/county:<county>/place:<name>`, as Open Civic Data names towns
  and townships. A city and a township with the same name are separate
  Divisions: Austin, Minnesota is `state:mn/place:austin` and Austin township
  is `state:mn/county:mower/place:austin`.
- **Special districts**: a special district's Division is the Census
  geography of its area only when a government source links the two by
  identifier. The Government Units listing gives a special district its state
  and county but no geography of its own, so the pipeline writes no Division
  or Jurisdiction for one from the listing.
- **Geometry**: one Census or government series per file. A geometry's
  `valid_from` is the series' as-of date; `valid_to` stays empty while the
  boundary is current.
- **Census identifiers**:
  - `namelsad` is the TIGER/Line `NAMELSAD`: the name with its legal or
    statistical area description, such as "Sausalito city" or "Marin City
    CDP" or "Travis County". It is recorded, cited to TIGER/Line, for every
    Census-defined area whose TIGER/Line layer has it: incorporated places,
    census-designated places, consolidated cities, county subdivisions,
    counties, state legislative districts, and congressional districts.
    School district layers have no `NAMELSAD`. It is also listed in
    `other_names` when it differs from `display_name`. It is not recorded
    for council districts or single-member districts.
  - `countyfp` and `county_names` list every county a division lies in, one
    identifier per county, sorted by county FIPS code. Places, including
    census-designated places, take their counties from the Census national
    place-by-county file; school districts from the NCES EDGE school district
    geographic relationship file (LEA to county); county subdivisions from
    their own TIGER/Line record. A county is listed only when a government
    source links it to the division by identifier; a boundary overlap alone
    never adds one. Every county the source lists is recorded, however small
    the division's part in it: the place-by-county file lists Austin in
    Bastrop County for about 0.001% of the city's area, so Austin records
    Bastrop, Hays, Travis and Williamson. No minimum share is applied;
    consumers that want only a place's main counties filter by area.
    `county_names` are the TIGER/Line county names,
    such as "Travis" rather than "Travis County". A county records its own
    `countyfp` and no `county_names`.
  - State legislative districts (`sldust` for the upper chamber, `sldlst`
    for the lower) are recorded on places, including census-designated
    places, from the Census 2020 state legislative district to place
    relationship files, which link the 2024 district plans to the 2020
    places. Every pair a file lists is recorded, slivers included; no area
    threshold is applied. Each district is one identifier, sorted by code
    and cited to the state's file for that chamber. The code is the last
    three characters of the district GEOID, kept as text because some
    states use letters (Vermont's `A-1`). Area where no district is defined
    (`ZZZ`) is not recorded. A place created after 2020 is not in the files
    and records no districts.
- **Population**:
  - Places: the Census Government Units listing's population and its source
    year.
  - Census-designated places: the 2020 Census count.
  - Council districts: the government's published figure for the current
    district. Otherwise, the sum of the 2020 Census block counts for blocks
    whose internal point lies inside the current district boundary.

## Jurisdictions

- **`name`**: the official legal name, for example "City of Sausalito". The
  Census Government Units listing writes names in capitals without
  punctuation, so the pipeline builds `name` from it and TIGER/Line:
  - A state government: its official name in
    `config/state_government_names.yaml` ("State of Texas", "Commonwealth of
    Virginia"), cited to a publication of the state. The listing names a
    state government only by the state's name, and the pipeline stops for a
    state the file does not list.
  - The District of Columbia government, which the listing names "CITY OF
    WASHINGTON DC": its legal name in the same file, "District of
    Columbia", cited to D.C. Code § 1-102. The listing's name is kept in
    `other_names`.
  - A county: its TIGER/Line legal name (`NAMELSAD`), such as "Travis
    County" for the listing's "COUNTY OF TRAVIS".
  - A school district: the name its Division's `display_name` takes. That
    is the TIGER/Line name, such as "Austin Independent School District" for
    "AUSTIN IND SCH DIST 901", or the NCES directory name when the two
    differ, cited to the directory: "Sausalito Marin City" for "SAUSALITO
    MARIN CITY SCHOOL DIST". The TIGER/Line name is then the first of
    `other_names`, cited to TIGER/Line.
  - A city, town, village, borough or township: the listing's form of
    government followed by the TIGER/Line place name, such as "City of
    Austin" or "Town of Jackson's Gap" for "TOWN OF JACKSONS GAP". When the
    rest of the listing's name is not the TIGER/Line name, the listing's
    name in title case.
- **`display_name`**: the name the government uses for itself.
- **`other_names`**: abbreviations and variant spellings found in official
  sources, including the Census Government Units spelling when it differs
  from `name` by more than capitals and punctuation ("COUNTY OF TRAVIS").
- **`url`**: the government's official website, from the first of these
  that has one:
  1. `config/jurisdiction_websites.yaml`: a website a person loaded and
     reviewed, cited only to that entry's source (the page itself, with the
     date it was read). Sausalito's listing address
     `http://www.ci.sausalito.ca.us/` serves a stock IIS page, so the file
     lists `https://www.sausalito.gov/`. An entry only corrects the
     Government Units Survey: one whose address the survey already lists
     (same host and path) is skipped and logged as `jurisdiction website
     redundant`.
  2. For a state government and the District of Columbia government, the
     USA.gov state government directory, cited to the state's USA.gov page
     (`https://www.usa.gov/states/texas` for `https://www.texas.gov/`). An
     entry is matched by the USPS code the Jurisdiction's OCD ID names
     (`state:tx`, `district:dc`); each state is uniquely named, so the code
     identifies it. When the website was checked, it is written only if the
     check loads, at its final address, and is also cited to the check.
  3. A listed address whose website check loads: the NCES Common Core of
     Data LEA directory's website for a school district (found by its NCES
     `LEAID`, which is the TIGER/Line GEOID), then the Census Government
     Units listing's website. The final address is written: the listing's
     `http://www.co.travis.tx.us/` is written as
     `https://www.traviscountytx.gov/`. `url` is cited to the source that
     listed the address and to the address it loaded at, with the check
     time.

  A check requests the address, following redirects, and retries once with
  a longer timeout when it times out. A page that answers but is a web
  server's default page (IIS, nginx, Apache) or an empty page-builder
  placeholder does not load. An address that was not checked or did not load
  is not written; with no other source, `url` stays empty and uncited, and
  the survey run lists the Jurisdiction in `missing_urls.csv`.
- **Member roster and meeting pages** belong to the governing body, not the
  Jurisdiction: see the Organization's `metadata.urls`.
- **`valid_from`**: the date the government was established: incorporation,
  formation, or charter ratification. For a charter city, use the date
  voters ratified the current charter.
- **`contact_details`**: the government's main office (address, main phone,
  general email).
- **`governing_charter`**: the legal document that sets how the governing
  body is composed and how its members and presiding officer are chosen.
  - A charter city or county: its charter.
  - A general law city: the state code division covering city officers (in
    California, Government Code Title 4, Division 3).
  - A special district: its principal act (for example, California's
    Community Services District Law).
  - The District of Columbia: the Home Rule Act.
- **Bodies that are not separate legal entities**: a body set up by statute
  inside a larger government, without its own corporate status, is an
  Organization of that government, not a Jurisdiction. For example, a District
  of Columbia Advisory Neighborhood Commission is an Organization of the
  District of Columbia government.
- **Governments that share a Division**: a separate government covering the
  same area as another one uses the same Division with its own
  classification. A California local agency formation commission covers its
  county, so Marin's is
  `ocd-jurisdiction/country:us/state:ca/county:marin/boundary_authority`,
  beside the county's own `…/county:marin/government`. The Division's
  `jurisdiction_id` still names only the general-purpose government.
- **File name**: a slug of `name`, followed by the record's `id`. A Post's is
  its Organization's slug, then its `label`'s, then its `id`.

## Relationships

- **`relationships`** on a Jurisdiction or an Organization record another
  government or body that legislates for it, funds it, sets its boundaries, or
  appoints its members. Each entry names one target, by Jurisdiction OCD ID or
  Organization id.
- **Direction**: record the relationship only on the record it describes. The
  `relationship_type` names the target's role: the council that sets a
  commission's powers is the commission's `legislative_authority`, recorded on
  the commission. The council's record does not list it back.
- **One entry per role**: a council that both legislates for and funds a
  commission is two entries, each cited and dated on its own.
- **Not for nesting**: a committee inside its council, or a department inside
  a body, uses `parent_id`. A person's seat uses Membership.
- **Citations**: cite each entry under `relationships.<relationship id>`.
- **Targets outside the dataset** are allowed; the graph integrity check
  reports them so the target can be added later.

## Organizations

- **Source**: a local government's governing body comes from
  `config/governing_bodies.yaml`, one entry per body, cited to the charter,
  code, or official page that states its facts, with the date each was read.
  Every field the pipeline writes from an entry (`name`, `classification`,
  `jurisdiction_id`, `total_seats`, `term_rules`) is cited to every source of
  the entry, and the Organization's `accurate_asof`, `created_at`, and
  `updated_at` are the latest of those dates and of its listed pages' dates.
- **`ocdid`**: `ocd-organization/<id>`, derived from the Organization's
  deterministic `id`. Every record that links to the Organization (a Post's
  `organization_id`, a chamber's `parent_id`, a Relationship's `target_id`)
  holds this OCD ID.
- **`metadata.urls`**: the body's member roster (`people`) and meeting agendas
  or calendar (`meetings`) pages, from the entry's `urls` in
  `config/governing_bodies.yaml`, in the order listed there. Each page is
  cited under `metadata.urls` to its own source, with the date it was read. A
  city council, school board, or other representative body lists them; a body
  the file lists without pages has no `metadata`.
- **`name`**: the full official name of the body, including whose body it is,
  for example "Marin City Community Services District Board of Directors".
  The kind of body (board, council, commission) is its `classification`.
- **`description`**: how the body's seats are made up (district and at-large
  seats, how many are elected at each election) and how its presiding officer
  is chosen.
- **`contact_details`**: the body's own contact, usually its clerk. If the
  body has none of its own, use the office phone of the government it
  belongs to. Each detail, and the body's own website in `url`, is listed
  with the entry in `config/governing_bodies.yaml` and cited to the page
  that shows it, with the date it was read.
- **`term_rules`**: plain text describing how terms work for the body, from
  the charter or statute. Each Post's `term` carries the structured
  definition.
- **`total_seats`**: the number of members. It equals the sum of the Posts'
  `maximum_memberships`, not counting concurrent Posts.
- **`legislative_sessions`**: on the body that holds the sessions. For a
  bicameral legislature, sessions are listed on the parent legislature, not on
  either chamber.

## Posts

- **A record of its own**: each Post is its own file, naming its
  Organization by OCD ID (`ocd-organization/<id>`) in `organization_id`, with
  its own `sourcing` and timestamps. Its `id` is derived from the
  Organization's id and its `label`, and its `ocdid` is `ocd-post/<id>`. A state
  legislative seat's fields are cited to Open States (and to the seated
  listing for a chamber of designated seats), dated by Open States' retrieval.
  A local body's seats are listed with the body in
  `config/governing_bodies.yaml`; each seat's fields are cited to every source
  of the body's entry, and the seats not held concurrently add up to the
  body's `total_seats`.
- **`classification`**: `district` when the seat represents a district (the
  Post's `division_id` names it), `at_large` when it represents the whole
  jurisdiction (no `division_id`).
- **Interchangeable at-large seats** are one Post with `maximum_memberships`
  set to the number of seats, for example one "At-Large" Post with
  `maximum_memberships: 5`. They are split into separate Posts only when the
  government itself numbers or names them.
- **District seats** are one Post per district, labelled as the government
  labels them.
- **Presiding and vice-presiding officers** that a body chooses from its own
  members (Mayor and Vice Mayor, Chair and Vice Chair) are Posts with
  `concurrent: true` and `selection: appointed`. Other officers chosen from
  the members, such as a secretary or treasurer, are mentioned only in the
  Organization's `description`.
- **`is_partisan`**: `false` when a constitution, charter, or statute makes the
  office nonpartisan, cited in `sourcing`.
- **`term`**: the structured definition of the seat's term (length,
  staggering, limits), from the charter or statute, or from the government's
  own description when no statute states them.
  `term.last_known_term_end_date` is a placeholder for applications to fill.
