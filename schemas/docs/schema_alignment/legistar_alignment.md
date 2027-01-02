# Legistar Alignment

How the `civic_schemas` models map to the **Legistar Web API**, the public
REST API of Granicus Legistar, the legislative management system many city
and county councils use to publish their meetings, agendas, legislation,
and votes. The models and the fields that link them are mapped in [How the models relate](../model_relationships.md).

Compared against the fields of the API's Body, Person, OfficeRecord, Event,
EventItem, Vote, RollCall, and Matter resources, served at
`https://webapi.legistar.com/v1/{client}/...`. API reference:
[webapi.legistar.com/Help](https://webapi.legistar.com/Help).

## Summary

- **One API per government.** Each Legistar client is one government (for
  example `seattle` or `chicago`), named in the URL path. Every id is an
  integer unique only within that client. A Legistar id is an identifier
  entry here: authority `legistar`, id type the entity (`body`, `person`,
  `event`, `event_item`, `matter`), value the id. The client slug goes in
  the value with the id (`seattle:1234`), so ids from different clients
  never collide.
- **Bodies, people, and seats.** A Legistar Body is an Organization
  (council, committee, board), and an OfficeRecord is a Membership: a
  Person on a Body, with a title and start and end dates. Legistar has no
  seats or districts, so there is no Post or Division to map; a council
  member's district appears, if at all, in the OfficeRecord title or
  extra text.
- **Meetings and votes.** A Legistar Event is an Event. An EventItem (an
  agenda line) on which the body acts is a Motion with a VoteEvent; its
  Votes are Vote records and its RollCalls are attendance.
- **Legislation.** Legistar Matters (ordinances, resolutions, and the like)
  and their sponsors, histories, texts, and attachments are bills, which
  are not modeled here.
- **Names, not ids, in some places.** Most links are ids
  (`EventBodyId`, `OfficeRecordPersonId`, `VotePersonId`), but Legistar
  also repeats the linked record's name next to each id. Only the id is
  kept here.
- **Change tracking.** Every entity has `…LastModifiedUtc`, which is
  `updated_at` here, and a `…Guid` and `…RowVersion`, which have no
  equivalent.

[Councilmatic](https://www.councilmatic.org/) sites read Legistar through
Open Civic Data scrapers and serve the result as Open Civic Data records;
for those, see [ocd_alignment.md](ocd_alignment.md).

Legend for the tables below. **Same idea** lists fields that match in
meaning, possibly under another name. **Only in Legistar** is what
`civic_schemas` does not model. **Only here** is what Legistar does not
have.

## Model-by-model mapping

### Division ↔ none

Legistar has no geographic areas. The client is a government, not an area.

### Jurisdiction ↔ the Legistar client

A Legistar client (the `{client}` in the URL) is one government, which is a
Jurisdiction here. The API publishes nothing about the client itself; its
slug is an identifier on the Jurisdiction (authority `legistar`, id type
`client`).

### Organization ↔ `Body`

| | |
|---|---|
| Same idea | `name` = BodyName; `classification` ≈ BodyTypeName (Legistar's types are each client's own, e.g. "City Council", "Standing Committee"); `description` = BodyDescription; `total_seats` ≈ BodyNumberOfMembers; `contact_details` ≈ BodyContactPhone and BodyContactEmail; `identifiers` ∋ BodyId; `updated_at` = BodyLastModifiedUtc |
| Only in Legistar | BodyActiveFlag; BodyMeetFlag; BodySort; BodyContactNameId / BodyContactFullName (the body's staff contact); BodyUsedControlFlag, BodyUsedActingFlag, BodyUsedTargetFlag, BodyUsedSponsorFlag (which roles the body plays on legislation) |
| Only here | `jurisdiction_id`, `parent_id` (Legistar does not link a committee to its council), Posts naming it, `legislative_sessions`, `term_rules`, `image`, `url`, `relationships`, `sourcing` |

### Post ↔ none

Legistar has no seats. An OfficeRecord's title (for example "Councilmember,
District 3") may name one, as text.

### Person ↔ `Person`

| | |
|---|---|
| Same idea | `name` = PersonFullName; `given_name` = PersonFirstName; `family_name` = PersonLastName; `contact_details` ≈ PersonAddress1/City1/State1/Zip1, PersonPhone, PersonFax, PersonEmail (and the second set, …2); `links` ≈ PersonWWW and PersonWWW2; `identifiers` ∋ PersonId; `updated_at` = PersonLastModifiedUtc |
| Only in Legistar | PersonActiveFlag; PersonCanViewFlag; PersonUsedSponsorFlag. Legistar Persons can include staff and offices that sponsor legislation, not only officeholders. |
| Only here | `legal_name`, `additional_name`, honorifics, `other_names`, `birth_date`, `death_date`, `gender`, `pronouns`, `image`, `summary`, `biography` |

### Membership ↔ `OfficeRecord`

| | |
|---|---|
| Same idea | `person_id` ≈ OfficeRecordPersonId; `organization_id` ≈ OfficeRecordBodyId; `valid_from` / `valid_to` = OfficeRecordStartDate / OfficeRecordEndDate; `role` ≈ OfficeRecordMemberType (e.g. "Member", "Chair", "Vice Chair"); `label` ≈ OfficeRecordTitle; `identifiers` ∋ OfficeRecordId |
| Only in Legistar | OfficeRecordVoteDivider (the weight of the member's vote); OfficeRecordExtendFlag; OfficeRecordSort; OfficeRecordSupportNameId / OfficeRecordSupportFullName (the member's staff); OfficeRecordExtraText; the member's name and email repeated on the record |
| Only here | `post_id`, `on_behalf_of_id` (party), `end_reason`, `contact_details`, `links` |

### LegislativeSession ↔ none

Legistar has no sessions. Matters and events are dated, not grouped.

### Event ↔ `Event`

| | |
|---|---|
| Same idea | `organizer.organization_id` ≈ EventBodyId; `start_date` ≈ EventDate with EventTime (Legistar gives the date and a local time without a time zone); `location` ≈ EventLocation (a free-text name and address here split into Venue fields); `url` = EventInSiteURL; `recordings` ≈ EventVideoPath; `description` ≈ EventComment; `identifiers` ∋ EventId; `updated_at` = EventLastModifiedUtc |
| Only in Legistar | EventAgendaFile and EventMinutesFile (documents), with their status and publish times; EventVideoStatus; EventMedia; EventItems (the agenda) |
| Only here | `name` (Legistar names a meeting by its body and date), `classification`, `end_date`, `status`, `virtual_locations`, `attendance_mode`, `parent_id`, `relationships` |

### Motion ↔ `EventItem` (when acted on)

| | |
|---|---|
| Same idea | `event_id` ≈ EventItemEventId; `text` ≈ EventItemActionText or EventItemTitle; `classification` ≈ EventItemActionName (e.g. "adopted", "referred"); `result` ≈ EventItemPassedFlagName ("Pass", "Fail"); `creator_id` ≈ EventItemMoverId; `identifier` ≈ EventItemAgendaNumber; `identifiers` ∋ EventItemId |
| Only in Legistar | EventItemSeconderId; EventItemConsent (on the consent agenda); EventItemAgendaSequence and EventItemMinutesSequence; EventItemAgendaNote and EventItemMinutesNote; EventItemVideoIndex; EventItemMatterId and its file, name, type, and status (the legislation acted on) |
| Only here | `legislative_session_id`, `requirement` |

### VoteEvent, Count, Vote ↔ `EventItem` tally and `Vote`

| | |
|---|---|
| Same idea | A VoteEvent for an EventItem with a roll call (EventItemRollCallFlag): `motion_id` = the Motion from the EventItem; `result` ≈ EventItemPassedFlagName; `counts` ≈ EventItemTally (a text tally such as "8-1" here split into counts). Each Legistar Vote is a Vote: `voter_id` ≈ VotePersonId; `option` ≈ VoteValueName (each client's own values, e.g. "Affirmative", "Negative", "Absent", mapped to `yes`, `no`, `absent`). |
| Attendance | Legistar RollCalls (RollCallPersonId, RollCallValueName such as "Present") record attendance for an item. They have no equivalent here; an absence can be a Vote with option `absent`. |
| Weight | Vote `weight` ≈ the member's OfficeRecordVoteDivider. |
| Only in Legistar | VoteSort; VoteResult (1 affirmative, 2 negative) alongside the value; VoteTypes (each client's vote values, with plural names) |
| Only here | `organization_id`, `legislative_session_id`, `start_date` / `end_date`, Vote `group_id`, `role`, `pair_id` |

### Speech ↔ none

Legistar has no transcripts; it links video (EventVideoPath) and indexes
agenda items into it (EventItemVideoIndex).

### Elections ↔ none

Legistar has no election data.

### Shared building blocks

| Model | Legistar |
|---|---|
| Identifier | `…Id` integers, unique within a client; `…Guid` strings. Here authority `legistar` with the client slug in the value. |
| ContactDetail | Flat fields on Person (`PersonEmail`, `PersonPhone`, `PersonAddress1`, …) and Body (`BodyContactPhone`, `BodyContactEmail`). Each is one `type`/`value` entry here. |
| Source / Sourcing | None. A record built from Legistar cites the API URL it was read from. |
| Record timestamps | `updated_at` = `…LastModifiedUtc`. Legistar has no created time. |

## No Legistar equivalent

Division, Post, LegislativeSession, Speech, Election and the other election
models, Relationship, Review, Metadata.

## Not modeled here

- Legislation: Matter, MatterType, MatterStatus, MatterSponsor,
  MatterHistory, MatterText, MatterAttachment, MatterIndex, and the
  matter-related fields on EventItem.
- Meeting documents: agendas and minutes files, and their publish status.
- Roll calls for attendance.
- A motion's seconder and its place on the consent agenda.
- Each client's code tables: BodyTypes, VoteTypes, Actions, Indexes.
