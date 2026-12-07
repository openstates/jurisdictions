# CivicPatch Alignment

How this repository's models map to the records
[CivicPatch](https://civicpatch.org/) publishes, and what each side has that
the other does not. Record schemas are described in
[SCHEMAS.md](../../SCHEMAS.md). This document describes the models as
planned; where the code does not match yet, see
[Planned Changes](../../SCHEMAS.md#planned-changes).

CivicPatch publishes scraped records of local elected officials as YAML in
[CivicPatch/open-data](https://github.com/CivicPatch/open-data), under
CC0-1.0. Compared against that repository's `main` branch as of 2026-12-06:

- Officials: `data/<state>/local/<place or county>.yml`, e.g.
  `data/wa/local/county_adams.yml`. Each file is a list of officials for one
  jurisdiction.
- Jurisdictions: `data_source/<state>/{local,counties,state}/jurisdictions.yml`,
  whose header documents each field, and `schemas.py` (`Jurisdiction`).

The repository README describes an `Official` with `office.name` and
`office.division_ocdid`, and `schemas.py` defines only `Jurisdiction`. The
published files instead nest a `roles` list in each official. This document
follows the published files.

## Summary

- **Shared identifiers.** CivicPatch keys jurisdictions and divisions by Open
  Civic Data IDs (`ocd-jurisdiction/.../government`,
  `ocd-division/...`), the same IDs this repository generates for city and
  county governments. Records can be joined on them directly.
- **Record shape follows Open States.** An official is one record with
  contact details and a `roles` list, like an
  [Open States person](openstates_alignment.md#person--person); CivicPatch's
  validator checks records against an Open States person schema. This
  repository stores the same facts as separate Person, Membership, Post, and
  Organization records linked by ID.
- **Scope differs.** CivicPatch covers people: who holds local offices now,
  with contact details. This repository covers the stable structure those
  people sit in (Divisions, Jurisdictions, Organizations, Posts) for every
  kind of U.S. local government, and models people only so applications such
  as CivicPatch can attach to it.
- **Coverage of places differs.** CivicPatch lists incorporated places
  (Census FUNCSTAT A, B, C, G) and skips census-designated places
  (FUNCSTAT S). Here a census-designated place is a Division whose
  `jurisdiction_id` names the government that serves it, such as a
  community services district.
- **IDs differ.** CivicPatch official `id`s are random UUIDs. Person IDs
  here are UUID5 values from `legal_name`, `id_state`, and
  `id_disambiguator`; see
  [SCHEMAS.md](../../SCHEMAS.md#record-ids-and-filenames).

Legend for the tables below: **Same idea** lists fields that match in
meaning, possibly under another name. **Only in CivicPatch** is what this
repository does not model. **Only here** is what CivicPatch does not have.

## Model-by-model mapping

### Division ↔ jurisdiction `geoid`, `population`, `parent_ocdids`; role `division_ocdid`

CivicPatch has no Division record. It names divisions by OCD ID on each role
and carries a few Census facts on its jurisdiction records.

| | |
|---|---|
| Same idea | role `division_ocdid` = Division `ocdid`; jurisdiction `geoid` (Census FIPS GEOID) → `identifiers` (`census.geoid`); `population` (ACS 5-year estimate) → `metadata.population` |
| Containing areas | `parent_ocdids` lists every county a place materially overlaps, largest share first, then the state. Here the parent is derived from the OCD ID (`parent_ocdid`), and every county a Division intersects is recorded as a `census.countyfp` identifier. |
| Lifecycle | `status: inactive` (dropped from the Census) → `valid_to` |
| Only here | The Division record: `display_name`, `classification`, `geometries`, `jurisdiction_id`, validity dates, `sourcing`; census-designated places and other non-incorporated areas |

### Jurisdiction ↔ `Jurisdiction` (`jurisdictions.yml`)

| | |
|---|---|
| Same idea | `id` = `ocdid`; `url` |
| Name | CivicPatch `name` is the Census name with its LSAD suffix (`Newark city`). Here that is a Division `other_names` entry (Census NAMELSAD); Jurisdiction `name` is the government's official name from the Census Government Units Survey (`City of Newark`). |
| Review notes | `reviews` (shared Review model, on every record). `issues` (e.g. `ocdid_collision`, `no_wiki_match`, `geoid_mismatch`) → Reviews of kind `issue` with that `code`; `comments` → kind `comment`; `generated_comments` → kind `comment` with `reviewer_type` `ai_generated` or `programmatically_generated`; file-level `warnings` → kind `warning` on each record in the file. `reviewer` records who gave each note (e.g. `civicpatch`). |
| Wikipedia | `wiki_url` → `metadata.wiki_url`, a default metadata key on Division, Jurisdiction, Organization, and Person that the pipeline fills by AI-assisted web search (#247) |
| Only here | Every other kind of government (school systems, special districts, transit authorities), `classification`, `administrative_levels`, `organizations`, `contact_details`, `identifiers` (Census GUS ID), `governing_charter`, `relationships`, `feature_flags`, validity dates |

### Organization ↔ none

CivicPatch has no record for a council, board, or department. A role names
only its jurisdiction. Here each body is an Organization, and a seat on it is
a Post.

### Post ↔ role `name`, `role_id`, `division_ocdid`

| | |
|---|---|
| Same idea | role `name` (e.g. `Commissioner, District 1`) → Post `label` and `role`; `division_ocdid` → `division_id` for a district seat |
| Office type | `role_id` is a short code for the office (`member`, `clerk`, `assessor`). Here Post `role` is free text, and the office's place in the government comes from its Organization. |
| At-large and countywide offices | CivicPatch sets `division_ocdid` to the jurisdiction's own division (for a county clerk, the county). Here an at-large Post has no `division_id`; it represents the whole jurisdiction. |
| Only here | The Post record and its ID, `classification`, `selection`, `is_partisan`, `maximum_memberships`, `term`, `concurrent`, `other_labels`, `links`, `contact_details` for the office itself |

### Person ↔ official

| | |
|---|---|
| Same idea | `name`; `other_names` (strings there, `OtherName` objects here); `image` → `image.url`; `cdn_image` (CivicPatch's hosted copy) → `image.hosted_url`; `updated_at`. `metadata.wiki_url` (#247) has no CivicPatch counterpart on officials. |
| ID | CivicPatch `id` (random UUID) → `identifiers` (authority `civicpatch`, id_type `person`). Person `id` here is UUID5 from the legal name, so the CivicPatch ID is kept as an external identifier. |
| Contact | `phones` → `contact_details` of type `voice`; `emails` → type `email`; `urls` → `links` |
| Provenance | `source_urls` → `sourcing`, one source per URL. CivicPatch cites sources for the whole record; here each field cites its own sources. |
| Only here | `legal_name`, `id_state`, `id_disambiguator`, name parts (`given_name`, `family_name`, ...), `nickname`, `pronouns`, `birth_date`, `biography`, `created_at`, `accurate_asof` |

### Membership ↔ official `roles`

| | |
|---|---|
| Same idea | Each entry in `roles` = a Membership: the official is `person_id`; the role's office is `post_id`; `jurisdiction_ocdid` = the `jurisdiction_id` of the Membership's Organization |
| Dates | `start_date` → `valid_from`. CivicPatch `end_date` is the scheduled end of the current term (`2028-12-31`). Here `valid_to` is set when the membership actually ends; the scheduled end belongs to the Post's `term` (`last_known_term_end_date`). |
| Only here | `organization_id`, `on_behalf_of_id` (party), `end_reason`, `label`, `contact_details` |

### Elections, contests, candidacies, results ↔ none

CivicPatch lists municipal candidates as planned scope; it publishes none
yet.

### Event, Motion, VoteEvent, Vote, Speech ↔ none

CivicPatch publishes no meetings or votes.

### Shared building blocks

| Model | CivicPatch |
|---|---|
| ContactDetail | `phones`, `emails` on an official |
| Link | `urls` on an official |
| Identifier | Jurisdiction `geoid`; official `id` |
| Source / Sourcing | `source_urls` on an official; a jurisdiction file's header comments name its Census and Wikipedia sources |
| Record timestamps | Official `updated_at` = `updated_at`. CivicPatch has no `created_at`, `accurate_asof`, or `deleted_at`. |
| Review | Jurisdiction `issues`, `generated_comments`, `comments`; file-level `warnings` |
| Image | Official `image` = `url`; `cdn_image` = `hosted_url`. CivicPatch records no license or copyright holder; imported images get `license: unknown` until cleared. |

## No CivicPatch equivalent

Division records (geometry, classification), Organizations, Posts as
records, governments other than cities, towns, counties, and states, the
election models, proceedings, Relationship, and per-field sourcing.

## Not modeled here

Nothing beyond what is listed above. `wiki_url` is planned as
`metadata.wiki_url` (#247).
