# How to Use This Data in Your Application

This repository publishes the **stable structure** of US local government: the
geographic divisions, the governments that govern them, the bodies inside those
governments, and the seats on those bodies. These facts change when a charter,
statute, or district map changes, not with each election or meeting.

**Dynamic** data — who holds a seat, elections, meetings, sessions — is not
collected here. The models include placeholder fields for some of it so you
can populate and maintain that data in your own copy of the data, attached
to the stable records this repository maintains.

How each stable field is filled (names, dates, seats, officers, sources) is
described in [Modeling Conventions](modeling_conventions.md).

## Stable vs. dynamic

| Stable: maintained by this repository | Dynamic: you collect and maintain |
|---|---|
| **Division**: a geographic area, its boundary, and its identifiers (Census GEOID, LSAD, …) | **`Person`** / **`Membership`**: who holds a seat, and for what dates *(placeholder models)* |
| **Jurisdiction**: the government of a Division | **`Election`** / **`Contest`** / **`Candidacy`** / **`ContestResult`**: elections, what is on the ballot, who is running, and the results *(placeholder models)* |
| **Organization**: bodies within a government established by charter or statute (council, board, standing committees), with `total_seats` and a `description` of how the seats are made up | **`Event`**: meetings and hearings *(placeholder model)* |
| **Post**: a seat on a body (label, role, `classification` `district` or `at_large`, the district it represents, how many members hold it, how they are chosen) | **`Motion`** / **`VoteEvent`** / **`Vote`** / **`Speech`**: what was proposed, voted on, and said *(placeholder models)* |
| **Term rules** on each Post: `term.length_years`, `term.staggered`, `term.max_consecutive_terms`, `term.description` | **`Organization.legislative_sessions` / `LegislativeSession`**: named sessions of a body, with start and end dates *(placeholder)* |
| | **`Post.term.last_known_term_end_date`**: the end of the current term *(placeholder)* |
| | **Legislation** (bills, ordinances): not modeled |

Models and fields marked *placeholder* exist but are never filled by the
pipeline. They are there so applications can store that data alongside the
stable records without inventing a schema. Expect those fields to be empty
(`legislative_sessions: []`, `term.last_known_term_end_date: null`) in the
published files, and no Person, Membership, election, or proceedings files at
all.

`Person` and `Membership` follow the [Popolo](https://www.popoloproject.com/)
and [Open Civic Data](https://open-civic-data.readthedocs.io/) field names
used by Open States and similar projects, so existing data maps onto them
directly:

- **Person**: `name`, `given_name`, `family_name`, `additional_name`
  (Open States `middle_name`), `honorific_suffix` (Open States `suffix`),
  `other_names`, `birth_date`, `image`, `contact_details`, `links`,
  `identifiers`. Store another system's id (e.g. an Open States
  `ocd-person/…` id) in `identifiers`. Phone numbers, emails, and addresses
  are stored only in `contact_details`, on every model.
- **Images** (a Person's photo, an Organization's logo or seal) are `Image`
  objects, not bare URLs: the other standards' image URL goes in
  `image.url`, and `license` is required. Record `license: unknown` for an
  image whose terms you have not checked, and fill in `copyright_holder`
  and `credit` before republishing it. A copy you host goes in
  `image.hosted_url`.
- **Membership**: `person_id`, `organization_id`, `post_id`,
  `on_behalf_of_id` (the party Organization), `role`, `valid_from`,
  `valid_to` (Popolo and Open States `start_date` / `end_date`),
  `end_reason`. An Open States role becomes a Membership in the Post for its
  `district`; its party becomes `on_behalf_of_id`.
- Dates may be partial (`YYYY`, `YYYY-MM`, or `YYYY-MM-DD`), as public records
  often give only a year.

The other placeholder models follow published specifications in the same way:

| Module | Models | Follows | Attaches to the stable graph through |
|---|---|---|---|
| `schemas/src/civic_schemas/election.py` | `Election`; `CandidateContest`, `BallotMeasureContest`, `RetentionContest`, `PartyContest` (loaded by `contest_type`); `Candidacy` | Open Civic Data [OCDEP 20: Elections](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0020.rst) | `Election.division_id`, `Contest.division_id`, a candidate contest's `posts[].post_id`, `Candidacy.post_id` and `person_id`, party `Organization` ids, `RetentionContest.membership_id` |
| `schemas/src/civic_schemas/election.py` | `ContestResult` (with `SelectionResult` and `VoteCount`) | [NIST SP 1500-100 Election Results Common Data Format](https://pages.nist.gov/ElectionResultsReporting/); its vote-count types cover the [OpenElections](https://github.com/openelections/specs/blob/master/DataRepo.md) columns (`votes` → `total`, `election_day`, `early_voting` → `early`, `absentee`, `provisional`) | `ContestResult.contest_id`; `division_id`, the reporting unit (precinct, county, or the contest's whole division); `selections[].candidacy_id` or `party_id` |
| `schemas/src/civic_schemas/proceedings.py` | `Event`, `Motion`, `VoteEvent` (with `Count` tallies), `Vote`, `Speech` | [Popolo](https://www.popoloproject.com/specs/); Event also follows [schema.org Event](https://schema.org/Event) | an Event's `organizer` (a Person, Organization, or Jurisdiction) and its `relationships` (hosts, sponsors, speakers, attendees, ...); `organization_id` on motions and vote events; Person ids on voters and speakers |

Where the specifications allow either an embedded object or an id, these
models use the id, and each relationship is stored on the record that points:
a `Contest` names its `Election`, a `Vote` names its `VoteEvent`, and neither
parent lists its children. OCDEP 20 leaves results to a later proposal, so
`ContestResult` follows NIST instead. There is one record per contest and
reporting Division, updated in place as the results move from
`unofficial-partial` to `certified`; earlier reports are in the file's git
history.

The pipeline populates a local government's governing body from
`config/governing_bodies.yaml`: its name, classification, seat count, and term
rules, each cited to the charter, code, or official page that states them. A
local Jurisdiction that file does not list is published with no
Organizations. A state government's legislature, its chambers, and their
district Posts come from Open States.

Each model's docstring states, directly under its one-line summary, whether
this pipeline populates it.

## Records and how they connect

| Record | Key | Links to |
|---|---|---|
| Division | `ocdid` (`ocd-division/…`); `id` is a UUID derived from it | its Jurisdiction via `jurisdiction_id`; its parent Division, derived from its `ocdid` |
| Jurisdiction | `ocdid` (`ocd-jurisdiction/…/<classification>`); `id` derived from it | the Division its `ocdid` is built on |
| Organization | `ocdid` (`ocd-organization/<id>`); `id` derived from the Jurisdiction and name | its Jurisdiction via `jurisdiction_id`; a parent body via `parent_id` |
| Post | `ocdid` (`ocd-post/<id>`); `id` derived from the Organization and label | its Organization via `organization_id`; the Division it represents via `division_id` |
| Person *(placeholder)* | `id`, derived from `legal_name`, `id_state`, and `id_disambiguator` | — |
| Membership *(placeholder)* | `id`, derived from the person, organization, post, and start date | its Person via `person_id`; its Post via `post_id`; its Organization via `organization_id`; its party via `on_behalf_of_id` |

Every link holds the target's OCD ID, so a Post's `organization_id` is its
Organization's `ocd-organization/<id>`. Match records across datasets by
`ocdid`.

Each relationship is stored on one side only. For example, a Jurisdiction does
not list its Divisions; find them by `Division.jurisdiction_id`.

### Reaching every record from Divisions and Jurisdictions

Every model links back to a Division or Jurisdiction through a chain of
references. Following references in either direction, you can start at a
Division or Jurisdiction and reach any record. Each row below is one hop; the
arrow points the way the reference is stored.

**Stable records**

| Record | Reference | Leads to |
|---|---|---|
| Division | parent, derived from its `ocdid` | Division |
| Division | `jurisdiction_id` | Jurisdiction |
| Jurisdiction | its `ocdid` is built on a Division | Division |
| Jurisdiction | `relationships[]` | Jurisdiction, Organization, or Person |
| Organization | `jurisdiction_id` | Jurisdiction |
| Organization | `parent_id` | Organization |
| Post | `organization_id` | Organization |
| Organization | `relationships[]` | Jurisdiction, Organization, or Person |
| Post | `division_id` | Division |

A Relationship names the target's role toward the record that holds it, e.g.
the commission that approves a district's boundaries (`boundary_authority`)
or a council of governments the body belongs to (`member_of`).

**People**

| Record | Reference | Leads to |
|---|---|---|
| Membership | `person_id` | Person |
| Membership | `post_id` | Post |
| Membership | `organization_id`, `on_behalf_of_id` | Organization |

**Elections**

| Record | Reference | Leads to |
|---|---|---|
| Election | `division_id` | Division |
| Contest | `election_id` | Election |
| Contest | `division_id` | Division |
| Contest | `posts[].post_id` (candidate contests) | Post |
| Contest | `party_id`, `parties[].party_id` | Organization (party) |
| Contest | `membership_id` (retention contests) | Membership |
| Candidacy | `contest_id` | Contest |
| Candidacy | `post_id` | Post |
| Candidacy | `person_id` | Person |
| ContestResult | `contest_id` | Contest |
| ContestResult | `division_id` (reporting unit) | Division |
| ContestResult | `selections[].candidacy_id` | Candidacy |

**Proceedings**

| Record | Reference | Leads to |
|---|---|---|
| Event | `organizer` | Person, Organization, or Jurisdiction |
| Event | `relationships[]` | Person, Organization, or Jurisdiction |
| Event | `parent_id` | Event |
| LegislativeSession | `organization_id` (nested in its Organization) | Organization |
| Motion | `organization_id`, `legislative_session_id`, or `event_id` | Organization, LegislativeSession, or Event |
| VoteEvent | `motion_id`, `organization_id`, `legislative_session_id`, or `event_id` | Motion, Organization, LegislativeSession, or Event |
| Vote | `vote_event_id` | VoteEvent |
| Vote | `voter_id` | Person |
| Speech | `event_id`, `creator_id` | Event, Person |

Each model requires the reference that connects it: an `Event` must name its
organizer, a `Speech` its Event, its speaker, or (for a speaker who is not a
known Person) its `attribution_text`, a `Motion` its Organization, session, or
Event, a `VoteEvent` its Motion, Organization, session, or Event, and a `Vote`
its VoteEvent. A session (e.g. "2025-2026") is the period a body acts in; an
Event is one sitting within it.
A Person is reached through the Memberships, Candidacies, Events, and
Relationships that name them.

The integrity check below reports any record you add that has no such path
(`unreachable_record`).

To attach your own data, reference these stable keys:

- a person's term in a seat → a **Membership** naming the **Post** `id`
- a meeting → an **Event** whose `organizer` is the **Organization** `id` (or a Person or Jurisdiction)
- a motion or vote → the **Organization** `id`
- an election contest → the **Division** `ocdid` it is held in, and the **Post** `id`s it fills
- a session → a **LegislativeSession** in the **Organization**'s `legislative_sessions` (for a bicameral legislature, the parent legislature, not a chamber)

## Identifiers

`identifiers` holds external IDs for joining to other datasets. For
Census data, join on `census.geoidfq`, not `census.geoid`: a GEOID is unique
only within one Census layer. See [Census Identifiers](census_identifiers.md).

## Provenance

Every record has one `sourcing` field: its sources, keyed by a readable
slug, and an index from each field path (e.g. `display_name`,
`identifiers.census.geoid`) to the sources that support it. Each
Organization carries its own `sourcing`, which also cites its sessions under
`legislative_sessions.<session id>` and its relationships under
`relationships.<relationship id>`; a Post's and a Jurisdiction's `sourcing`
cover only their own fields. Drop `sourcing` if you
only need the data;
keep it to show where a value came from or whether it was AI-generated.

## Before loading into a database

`src/graph_integrity.py` checks a set of records for references that would
dangle in a graph — a `jurisdiction_id` with no Jurisdiction, a Division whose
parent is missing, a Post whose district does not exist, a Membership whose
Person or Post is missing, a record with no path to a Division or
Jurisdiction — and returns each problem it finds:

```python
from src.graph_integrity import check_integrity, load_corpus

divisions, jurisdictions, organizations = load_corpus(".")
issues = check_integrity(
    divisions,
    jurisdictions,
    organizations=[*organizations, *my_parties],  # parties: bodies outside any government
    persons=my_people,            # optional: your Person records
    memberships=my_memberships,   # optional: your Membership records
    records=my_other_records,     # optional: elections, contests, candidacies, results, events, votes, speeches
)
for issue in issues:
    print(issue.kind, issue.record_id, issue.reference)
```
