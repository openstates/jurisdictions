# How the models relate

A visual map of the `civic_schemas` models and the fields that link them.
Each record names the records it belongs to by id; the record it points at
does not list it back, except where a record nests its children (an
Organization's Posts and LegislativeSessions, a Jurisdiction's
Organizations).

## Overview

The stable structure: areas, the governments that govern them, their bodies,
and their seats.

```
Division (an area)
    └── jurisdiction_id ──► Jurisdiction (the government that governs it)

Organization (a body within a government, or a party)
    ├── jurisdiction_id ──► Jurisdiction
    ├── parent_id ────────► Organization (e.g. a committee's council)
    ├── posts ────────────► Post (its seats; each names it in organization_id)
    │                         └── division_id ──► Division (a district seat's area)
    └── legislative_sessions ► LegislativeSession (each names it in organization_id)
```

People and elections attach to that structure:

```
Person ◄── person_id ── Membership ──► Organization, Post
                            └── on_behalf_of_id ──► Organization (a party)

Election ── division_id ──► Division
   ▲
   └── election_id ── Contest ── division_id ──► Division
                        ▲   └── posts ──► Post (CandidateContest)
                        │
                        ├── contest_id ── Candidacy ──► Person, Post, party Organization
                        └── contest_id ── ContestResult ── division_id ──► Division (reporting area)
```

Proceedings attach to the same records:

```
Event ── organizer ──► Person | Organization | Jurisdiction
  │
  └── parent_id ──► Event (the event it is part of)

Motion ─────► Organization, LegislativeSession, Event, creator (Person)
VoteEvent ──► Motion, Organization, LegislativeSession, Event
Vote ───────► VoteEvent, voter (Person), group (Organization, e.g. a party)
Speech ─────► Event, creator (Person speaking), audience (Person addressed)
```

## Relationships

The link fields below record the hierarchy: what an area's government is, which
body a seat belongs to. A `Relationship` records the other connections, such as
a county that funds a district, a city that belongs to a council of
governments, two Divisions whose areas overlap, or a speaker at an Event.

Division, Jurisdiction, Organization, and Event hold a `relationships` list.
Each entry names its target by model and id, and names the target's role:

```
holder ── relationships[] ──► Relationship
                                 ├── relationship_type   the target's role, e.g. funder
                                 ├── target_model        the target's model, e.g. Jurisdiction
                                 ├── target_id           the target's id
                                 └── valid_from / valid_to
```

The target can be any model with an `id`. The link is recorded once, on the
holder; the target does not list it back. A Division's or Jurisdiction's `id`
is built from its OCD ID, so `civic_schemas.ids.generate_id(ocdid)` gives its
`target_id`.

| Holder | Roles it can record | Target |
|---|---|---|
| Jurisdiction, Organization | `legislative_authority`, `funder`, `boundary_authority`, `appointing_authority`, `member_of` | Any model, except a Division |
| Event | `host`, `sponsor`, `funder`, `speaker`, `attendee`, `invited`, `subject` | Any model, except a Division |
| Division | `equals`, `within`, `contains`, `overlaps`, `touches` (how the two areas compare) | A Division |

Applications can add roles, target models, or the `relationships` list to
other models; see
[Relationships](how_to_use_this_package.md#relationships-edges-between-governments).

## Link fields

| Record | Field | Points at |
|---|---|---|
| Division | `jurisdiction_id` | The Jurisdiction that governs it: its OCD ID, or its `id` |
| Division | `parent_ocdid` (derived, not stored) | The Division that contains it, from the OCD ID path |
| Organization | `jurisdiction_id` | The Jurisdiction it belongs to |
| Organization | `parent_id` | The Organization it sits under, e.g. a committee's council |
| Post | `organization_id` | The Organization the seat belongs to |
| Post | `division_id` | The Division a district seat represents |
| LegislativeSession | `organization_id` | The Organization that holds the session |
| Membership | `person_id`, `organization_id`, `post_id` | The Person, and the body or seat they belong to |
| Membership | `on_behalf_of_id` | The party Organization they hold the seat for |
| Election | `division_id` | The Division the election is held in |
| Election | `administrative_organization_id` | The Organization that runs it |
| Contest (all four types) | `election_id`, `division_id` | The Election, and the Division voting in the contest |
| CandidateContest | `posts[].post_id`, `primary_party_ids` | The Posts at stake, and the parties of a partisan primary |
| PartyContest | `parties[].party_id` | The party Organizations on the ballot |
| RetentionContest | `membership_id` | The Membership being retained |
| Candidacy | `person_id`, `contest_id`, `post_id`, `party_id` | Who runs, in which contest, for which seat, for which party |
| ContestResult | `contest_id`, `division_id` | The contest, and the Division reporting the results |
| Event | `organizer`, `parent_id` | Who runs it, and the Event it is part of |
| Motion, VoteEvent | `organization_id`, `legislative_session_id`, `event_id` | Where the motion or vote took place |
| VoteEvent | `motion_id` | The Motion voted on |
| Vote | `vote_event_id`, `voter_id`, `group_id` | The VoteEvent, the voter, and the group they voted with |
| Speech | `event_id`, `creator_id`, `audience_id` | The Event, the Person speaking, and the Person addressed |
| Division, Jurisdiction, Organization, Event | `relationships[].target_model`, `relationships[].target_id` | Any record, with its role (see [Relationships](#relationships)) |

Fields that point at a Division or Jurisdiction take its OCD ID, or its `id`
when it has none; see [Open Civic Data IDs](ocd_ids.md). Every other link is
an `id`, including a Relationship's `target_id`, even when the target is a
Division or Jurisdiction.

## Shared parts

Every top-level record also carries the shared fields from `Record`
(`identifiers`, `sourcing`, `reviews`, `metadata`, and the timestamps); see
[Fields for interoperability](how_to_use_this_package.md#fields-for-interoperability).
`Post`, `Vote`, and `LegislativeSession` carry `identifiers` only.
