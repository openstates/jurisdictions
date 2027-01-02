# Open Civic Data Alignment

How the `civic_schemas` models map to [Open Civic Data](https://open-civic-data.readthedocs.io/)
(OCD), and what each side has that the other does not. The models and the fields
that link them are mapped in [How the models relate](../model_relationships.md).

## Specifications

- [OCD data types](https://github.com/opencivicdata/docs.opencivicdata.org/tree/master/data): Division, Jurisdiction, Organization, Person, Event, Vote, Bill
- [OCD identifiers (OCDEP 2)](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0002.rst)
- [Elections (OCDEP 20)](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0020.rst)
- [Division ID master list](https://github.com/opencivicdata/ocd-division-ids) (`identifiers/country-us.csv`)

## Summary

- **Identifiers are OCD's.** Division OCD IDs come from the master list, and
  Jurisdiction OCD IDs use OCD's form. Where the master list has no rule,
  openstates/jurisdictions defines one (see [Identifiers](#identifiers)).
- **People and organizations follow Popolo**, as OCD does; see
  [popolo_alignment.md](popolo_alignment.md) for field-level detail.
- **Structure differs.** OCD nests related data (posts inside an
  organization, sessions inside a jurisdiction, roll calls inside a vote).
  Here each record is stored on its own and points to its parent.
- **IDs differ.** OCD record IDs other than Divisions and Jurisdictions are
  random UUIDs with a type prefix (`ocd-person/<uuid>`). Here they are
  deterministic UUID5 values; see
  [Stable ids](../how_to_use_this_package.md#stable-ids-the-same-record-gets-the-same-id).
- **Dates differ.** OCD dates are partial-date strings (`2021`, `2021-01`).
  Here they are datetimes, and every record has `valid_from` / `valid_to`.
- **Provenance differs.** OCD's `sources` is a list of `{url, note}`. Here
  `sourcing` cites a dataset or document for each field path.

Legend for the tables below: **Same idea** lists fields that match in
meaning, possibly under another name. **Only in OCD** is what `civic_schemas`
does not model. **Only here** is what OCD does not have.

## Identifiers

Division OCD IDs follow OCDEP 2: `ocd-division/country:<cc>/<type>:<id>/...`,
lowercase, spaces as `_`, other punctuation as `~`. A Jurisdiction's OCD ID
is its Division's path plus its classification:
`ocd-jurisdiction/<division path>/<classification>`.

### Repeated names

When two places of the same kind in a state share a name, the master list
adds the county to the name segment, with `~` standing in for punctuation:

```
ocd-division/country:us/state:pa/place:centerville_borough_~crawford_county~
ocd-division/country:us/state:mn/place:st_anthony_~hennepin~ramsey_counties~
```

### Divisions the master list does not cover

| Kind | OCD ID here |
|---|---|
| Census-designated place | `state:<st>/cdp:<name>`, e.g. `ocd-division/country:us/state:ca/cdp:marin_city`. |

## Models derived from OCD

| Model | OCD source |
|---|---|
| **Division** | [Division](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/data/division.rst) and the master list |
| **Jurisdiction** | [Jurisdiction](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/data/jurisdiction.rst) |
| **LegislativeSession** | The `legislative_sessions` entries of a Jurisdiction |
| **Election**, **CandidateContest**, **BallotMeasureContest**, **RetentionContest**, **PartyContest**, **Candidacy** | [OCDEP 20](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0020.rst) |
| **DivisionClassificationEnum** | Segment types in the master list |
| **OCDIdParsed** | [OCDEP 2](https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0002.rst) |

## Model-by-model mapping

### Division ↔ OCD Division

| | |
|---|---|
| Same idea | `id` = `ocdid`; `country`; `display_name`; `geometries` (`start` / `end` = `valid_from` / `valid_to`; `boundary.centroid`, `boundary.extent`); master-list `validFrom` / `validThrough` = `valid_from` / `valid_to`; master-list `census_geoid` → `identifiers`; a master-list row whose `sameAs` names a Division's ID → an `identifiers` entry on that Division (authority `ocd`, ID type `alias`), except a `sameAs` between a state House (`sldl`) and Senate (`sldu`) district, which marks two Divisions with the same boundaries |
| Direction | An OCD Division lists its `children`. Here the containing Division is derived from the OCD ID (`parent_ocdid`), and children are found by prefix. |
| Only in OCD | Master-list `sameAsNote`, and the `corrections` files (IDs that were never valid) |
| Only here | `classification`, `other_names`, `identifiers` beyond the Census GEOID (FIPS codes, every county a Division intersects), `metadata.population`, `jurisdiction_id`, `sourcing` |

### Jurisdiction ↔ OCD Jurisdiction

| | |
|---|---|
| Same idea | OCD ID; `name`; `url`; `classification`; `feature_flags` |
| Classification | OCD allows `government`, `legislature`, `executive`, `school_system`, `transit_authority`. Here a Jurisdiction is a government (`government`, `school_system`, `transit_authority`, `special_purpose_district`, `advisory_board`, `boundary_authority`); legislatures and executives are Organizations. |
| Direction | An OCD Jurisdiction belongs to one Division. Here the Division names its Jurisdiction (`Division.jurisdiction_id`); several Divisions can name one Jurisdiction, and a Division can name a Jurisdiction whose OCD ID it does not share. |
| Structure | OCD nests `legislative_sessions`. Here sessions belong to Organizations, and Organizations name their Jurisdiction. |
| Only here | `administrative_levels`, `display_name`, `other_names`, `contact_details`, `identifiers` (e.g. Census GUS PID), `governing_charter`, `relationships`, validity dates, `sourcing` |

### Organization ↔ OCD Organization

| | |
|---|---|
| Same idea | `name`, `other_names`, `identifiers`, `classification`, `parent_id`, `image`, `contact_details`, `links`; `founding_date` / `dissolution_date` = `valid_from` / `valid_to`; OCD `id` (`ocd-organization/<uuid>`) = `ocdid`, whose UUID here is the deterministic `id` |
| Classification | OCD: `legislature`, `executive`, `upper`, `lower`, `party`, `committee`, `commission`, `corporation`, `agency`, `department`. Here adds `government`, `judiciary`, `legislative_body`, `authority`, `board`, `advisory_board`, and has no `corporation`. |
| Structure | OCD nests `posts`. Here Posts are records that name their Organization. |
| Only here | `jurisdiction_id`, `description`, `term_rules`, `url`, `total_seats`, `legislative_sessions`, `relationships` |

### Post ↔ OCD Organization `posts`

| | |
|---|---|
| Same idea | `label`, `role`, `contact_details`, `links`; `start_date` / `end_date` = `valid_from` / `valid_to` |
| Only here | `organization_id` (OCD nests the post instead), `division_id`, `other_labels`, `classification`, `selection`, `is_partisan`, `maximum_memberships`, `term`, `concurrent` |

### Person ↔ OCD Person

| | |
|---|---|
| Same idea | `name`, `image`, `contact_details`, `links`, `sort_name`, `family_name`, `given_name`, `gender`, `summary`, `biography`, `birth_date`, `death_date`, `identifiers`, `other_names` |
| Only in OCD | `national_identity` |
| Only here | `legal_name`, `id_state`, `id_disambiguator` (together the basis of the Person ID), `additional_name`, `honorific_prefix`, `honorific_suffix`, `nickname`, `pronouns` |

### Membership ↔ OCD memberships

OCD's data type documents do not describe memberships; OCD implementations
follow [Popolo Membership](popolo_alignment.md#membership--membership).

### LegislativeSession ↔ OCD Jurisdiction `legislative_sessions`

| | |
|---|---|
| Same idea | `name`, `identifier`, `classification` (`primary` or `special`), `start_date`, `end_date` |
| Only here | `organization_id` (OCD nests the session in the Jurisdiction), `identifiers` |

### Election and contests ↔ OCDEP 20

These models follow OCDEP 20's records and field names. Results follow NIST
instead; see [nist_alignment.md](nist_alignment.md).

| | |
|---|---|
| Same idea | Election, CandidateContest, BallotMeasureContest, RetentionContest, PartyContest, Candidacy and their links (`election_id`, `division_id`, `runoff_for_contest_id`, `posts`, `party_id`, `membership_id` for retention) |
| Only here | NIST fields added for reporting: `vote_variation`, `votes_allowed`, `number_runoff`, `ballot_title`, `ballot_subtitle`, `sequence_order`, `pre_election_status`; ContestResult |

### Event ↔ OCD Event

| | |
|---|---|
| Same idea | `name`, `description`, `classification`, `start_time` / `end_time` = `start_date` / `end_date`, `status`, `location` (`name`, `coordinates` = Venue `name`, `latitude` / `longitude`; OCD's location `url` = Venue `url`); `links` → `url` (the event's official page); `media` (recordings of the event) → `recordings` |
| Participants | OCD lists `participants` (`entity_type`, `entity_id`, `note` such as "chair"). Here `organizer` names who runs the event, and other roles (host, sponsor, funder, speaker, attendee, invited, subject) are Relationships. |
| Only in OCD | `timezone`, `all_day`, location `note`, `documents`, `agenda` (ordered items with subjects, notes, related bills and votes) |
| Only here | `parent_id` (a sitting within a series), `identifiers`, `virtual_locations`, `attendance_mode`, `maximum_attendee_capacity`, `offers` |

### VoteEvent, Count, Vote ↔ OCD Vote

| | |
|---|---|
| Same idea | `organization_id`; `session` → `legislative_session_id`; `date` → `start_date`; `motion` → Motion `text`; `type` → `classification`; `passed` → `result`; `vote_counts` (`vote_type`, `count`) = `counts` (`option`, `value`); `roll_call` entries = Vote records (`voter_id`, `option`) |
| Structure | OCD nests counts and the roll call in the vote. Here a VoteEvent holds its counts, and each Vote is its own record. |
| Only in OCD | `chamber`, `bill` (bills are not modeled here) |
| Only here | Motion as its own record; `event_id`; Vote `group_id`, `role`, `weight`, `pair_id` |

### Shared building blocks

| Model | OCD |
|---|---|
| ContactDetail, Link | Same fields: `type`, `value`, `label`, `note`; `url`, `note` |
| Image | OCD `image` (a URL) = `image.url`. Only here: `hosted_url`, `license`, `license_url`, `copyright_holder`, `credit`, `source_url`, `caption`. |
| Identifier | OCD `identifiers` (`scheme`, `identifier`). Here keyed by authority and ID type. |
| Source / Sourcing | OCD `sources` (`url`, `note`). Here per-field citations with dataset, release, and dates. |
| Record timestamps | `created_at` and `updated_at` match OCD. Only here: `accurate_asof`, `deleted_at`. |

## No OCD equivalent

Motion (OCD keeps only the motion text on the vote), Speech, ContestResult
(and SelectionResult, VoteCount), Relationship, Metadata.

## Not modeled here

OCD Bill, and bill references on votes and agenda items.
