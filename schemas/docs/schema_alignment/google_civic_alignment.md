# Google Civic Information API Alignment

How the `civic_schemas` models map to the
[Google Civic Information API](https://developers.google.com/civic-information),
and what each side has that the other does not. The models and the fields that link them are
mapped in [How the models relate](../model_relationships.md).

Compared against the API's v2 discovery document
(`https://civicinfo.googleapis.com/$discovery/rest?version=v2`). The
discovery document also lists internal fields that public responses do not
return; only fields in public responses are mapped here.

## Summary

- **Division IDs are shared.** The API identifies divisions by OCD ID, so a
  Division's `ocdid` is the key the API returns for it.
- **Administrative levels** use the API's `levels` vocabulary exactly. The API
  puts levels on an office; here a Jurisdiction lists its
  `administrative_levels` (see [Administrative levels](#administrative-levels)).
- **Offices are Posts.** An API office corresponds to a Post, or to a group of
  at-large Posts that share a Division.
- **Structure differs.** The API returns flat lists keyed by index (an office
  lists `officialIndices`; a division lists `officeIndices`). Here each
  record is stored on its own and points to its parent.

## API surface

The API has four methods: `elections.electionQuery`,
`elections.voterInfoQuery`, `divisions.search`, and
`divisions.queryDivisionByAddress`. The representatives methods, which
returned offices and officials, are no longer part of the API; their
`Office` and `Official` types are still mapped below because applications
built on them expect that shape.

`divisions.queryDivisionByAddress` returns the divisions containing an
address. From there, walk each Division up its ancestors and follow its
governing Jurisdiction to find every government over the address
([Traversing the hierarchy](../ocd_ids.md#traversing-the-hierarchy)).

## Administrative levels

| API `levels` value | `AdministrativeLevel` | Governing unit | Typical OCD segment types |
|---|---|---|---|
| `international` | `INTERNATIONAL` | No | |
| `country` | `COUNTRY` | Yes | `country` |
| `administrativeArea1` | `ADMINISTRATIVE_AREA_1` | Yes | `state`, `territory`, `district` (D.C., directly under the country) |
| `regional` | `REGIONAL` | Yes | `regional` |
| `administrativeArea2` | `ADMINISTRATIVE_AREA_2` | Yes | `county`, `parish`, `borough`, `census_area`, `municipio` |
| `locality` | `LOCALITY` | Yes | `place`, `cdp`, `subdivision`, `municipality`, `anc` |
| `subLocality1` | `SUB_LOCALITY_1` | No | `ward`, `council_district`, `commissioner_district`, `executive_district` |
| `subLocality2` | `SUB_LOCALITY_2` | No | `precinct` |
| `special` | `SPECIAL` | No | Legislative, judicial, school, and special-purpose districts (`cd`, `sldu`, `sldl`, `school_district`, `water`, ...) |

The segment-to-level map is `US_SEGMENT_LEVELS`.

| | API | Here |
|---|---|---|
| Where levels live | On each office | On the Jurisdiction, as `administrative_levels`. A Post's level is its government's. |
| How many | One or more per office | Zero or more per Jurisdiction, each listed once. The first is the level of the unit the Jurisdiction's OCD ID names; a consolidated city-county lists `locality`, then `administrativeArea2`. |
| Order | Unordered | Ordered by depth (`country` = 1), so levels can be compared and Posts ordered from the broadest government to the narrowest. `special` sorts last because it lies across the hierarchy rather than below it. |
| Governing unit | Not present | Each level records whether a Division at that level can have a government of its own (`is_governing_unit`). |

`administrative_levels` is optional, and the package does not fill it from the
OCD ID. To find the level for an OCD ID, look up the type of its deepest
governing segment in `US_SEGMENT_LEVELS`: a city ward's government is at
`locality`, and a county council district's at `administrativeArea2`.

## Model-by-model mapping

Legend: "Same idea" lists fields that match in meaning, possibly under
another name. "Only in the API" is what `civic_schemas` does not model.
"Only here" is what the API does not return.

### Division ↔ `GeographicDivision` / `DivisionSearchResult`

| | |
|---|---|
| Same idea | `ocdId` = `ocdid`; `name` = `display_name` |
| Only in the API | `alsoKnownAs` / `aliases`: other OCD IDs for the same division (Open Civic Data's `sameAs`; see [ocd_alignment.md](ocd_alignment.md)) |
| Direction | A division lists the offices elected from it (`officeIndices`). Here a Post names its Division (`Post.division_id`). |
| Only here | `classification`, `geometries`, `identifiers` (Census GEOIDs, FIPS codes), `metadata.population`, `jurisdiction_id`, validity dates, `sourcing` |

### Jurisdiction ↔ no API type

The API has no record for a government. Its level appears only on offices,
and its other facts (name, website, contact details) do not appear at all.

| | |
|---|---|
| Same idea | `administrative_levels` = an office's `levels` |
| Only here | Everything else: `ocdid`, `name`, `classification`, `url`, `contact_details`, `identifiers` (Census GUS PID), `governing_charter`, `relationships` |

### Organization ↔ `AdministrativeBody` (election administration only)

The API has no type for a council, board, or other governing body. It
describes election offices as `AdministrativeBody`, returned by
`voterInfoQuery`. Here an election office is an Organization, named by
`Election.administrative_organization_id`.

| | |
|---|---|
| Same idea | `name`; `physicalAddress`, `correspondenceAddress`, `electionOfficials` → `contact_details` |
| Only in the API | Voter-service URLs: `electionInfoUrl`, `electionRegistrationUrl`, `electionRegistrationConfirmationUrl`, `absenteeVotingInfoUrl`, `votingLocationFinderUrl`, `ballotInfoUrl`, `electionRulesUrl`; `hoursOfOperation`; `voter_services` |
| Only here | Governing bodies of every kind, `classification`, `parent_id`, `total_seats`, `legislative_sessions`, `relationships` |

### Post ↔ `Office`

| | |
|---|---|
| Same idea | `name` = `role` and `label` (e.g. "Seattle City Council Member, District 1"); `divisionId` = `division_id`; `sources` = `sourcing` |
| Levels | An office carries `levels`. A Post has no level of its own; its level is its Organization's Jurisdiction's `administrative_levels`. |
| Seats | One office can stand for several seats: an at-large office lists every official holding it. Here that is several Posts, or one Post with `maximum_memberships` above 1. |
| Only in the API | `roles`, a fixed vocabulary (`headOfState`, `headOfGovernment`, `deputyHeadOfGovernment`, `governmentOfficer`, `executiveCouncil`, `legislatorUpperBody`, `legislatorLowerBody`, `highestCourtJudge`, `judge`, `schoolBoard`, `specialPurposeOfficer`, `otherRole`). A Post's `role` is free text. |
| Only here | `organization_id`, `classification` (district or at-large), `selection` (elected, appointed, or another value), `is_partisan`, `maximum_memberships`, `term`, `concurrent`, validity dates |

### Person and Membership ↔ `Official`

| | |
|---|---|
| Same idea | `name`; `photoUrl` = `image.url`; `phones`, `emails`, `address` → `contact_details`; `urls` → `links`; `channels` (`type`, `id`, e.g. Twitter or YouTube) → `identifiers` |
| Party | An official's `party` is a name. Here it is a Membership whose `on_behalf_of_id` names a party Organization. |
| Holding an office | An office lists its officials (`officialIndices`). Here a Membership links a Person to a Post, with `valid_from` / `valid_to`. |
| Only here | Legal name and name parts (`given_name`, `family_name`, ...), `other_names`, `birth_date`, `biography`, term dates, and a Person's history across offices |

### Election ↔ `Election`

| | |
|---|---|
| Same idea | `name`; `electionDay` = `date`; `ocdDivisionId` = `division_id` |
| Different ID | The API's `id` is its own number. Here the ID is a UUID5 (see [Stable ids](../how_to_use_this_package.md#stable-ids-the-same-record-gets-the-same-id)). |
| Only here | `classification` (NIST election type), `start_date`, `administrative_organization_id` |

### Contests ↔ `Contest`

One API type covers every contest; `type` and the `referendum*` fields tell
them apart. Here they are CandidateContest, BallotMeasureContest,
RetentionContest, and PartyContest.

| | |
|---|---|
| Same idea | `ballotTitle` = `ballot_title`; `district.id` (an OCD ID) = `division_id`; `numberElected` = `number_elected`; `numberVotingFor` = `votes_allowed`; `ballotPlacement` = `sequence_order`; `primaryParties` → `primary_party_ids`; `special` → `previous_term_unexpired`; `office` → `posts` |
| Ballot measures | `referendumTitle` = `name`; `referendumSubtitle` = `ballot_subtitle`; `referendumText` = `description`; `referendumBrief` = `summary_text`; `referendumPassageThreshold` = `passage_threshold`; `referendumBallotResponses` = `options` |
| Retention | A retention contest is a `Contest` with a judge's office. Here it is a RetentionContest naming the Membership being retained. |
| Levels and roles | A contest carries `level` and `roles`. Here the level comes from the government of the contest's Posts; a Post's `role` is free text. |
| Only in the API | `district.scope` (`statewide`, `congressional`, `cityCouncil`, ...; Divisions are classified by OCD segment type instead); `referendumProStatement`, `referendumConStatement`, `referendumEffectOfAbstain`, `referendumUrl` |
| Only here | `runoff_for_contest_id`, `number_runoff`, `vote_variation`, PartyContest, results (`ContestResult`; the API returns no results) |

### Candidacy ↔ `Candidate`

| | |
|---|---|
| Same idea | `name` = `ballot_name`; `party` (a name) → `party_id` |
| Contact | `candidateUrl`, `phone`, `email`, `photoUrl`, `channels` belong to the Person here, not the Candidacy |
| Only in the API | `orderOnBallot` |
| Only here | `person_id` (the same Person across contests), `post_id`, `filed_date`, `pre_election_status`, `is_incumbent`, `top_ticket_candidacy_id` |

### Shared building blocks

| Model | API |
|---|---|
| ContactDetail | An official's `phones`, `emails`, `address`; a body's `physicalAddress`, `correspondenceAddress` |
| Link | An official's `urls`; a candidate's `candidateUrl` |
| Identifier | An official's or candidate's `channels` (`type`, `id`); the OCD ID of a division |
| Source / Sourcing | `sources` (`name`, `official`) on offices and contests. Here per-field citations with URL, dataset, release, and dates. |

## No API equivalent

LegislativeSession, ContestResult (and SelectionResult, VoteCount; the API
returns no results), Event, Motion, VoteEvent, Vote, Speech, Relationship,
Metadata.

## Not modeled here

- **Voter information**: polling locations, early-vote sites, drop-off
  locations, precincts, mail-only status, and other voter services returned
  by `voterInfoQuery`.
- **Election administration regions** (`AdministrationRegion`): the state and
  local areas that run an election, beyond the Organization named on the
  Election.
