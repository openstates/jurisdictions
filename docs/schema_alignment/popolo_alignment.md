# Popolo Alignment

How this repository's models map to the [Popolo specification](https://www.popoloproject.com/specs/),
and what each side has that the other does not. Open Civic Data uses Popolo
for people and organizations, so these models also match Open States (see
[openstates_alignment.md](openstates_alignment.md)). Record schemas are
described in [SCHEMAS.md](../../SCHEMAS.md). This document describes the
models as planned; where the code does not match yet, see
[Planned Changes](../../SCHEMAS.md#planned-changes).

## Summary

- **Attribute names are Popolo's**, in `snake_case`.
- **Dates.** Popolo's `start_date` / `end_date`, `founding_date` /
  `dissolution_date`, and `valid_until` are `valid_from` / `valid_to`
  datetimes here. A Person's `birth_date` and `death_date` keep their Popolo
  names.
- **Identifiers.** Popolo's `identifiers` list of `{scheme, identifier}` is
  an `Identifiers` map here, keyed by authority and ID type.
- **IDs.** Record IDs are deterministic UUID5 values; see
  [SCHEMAS.md](../../SCHEMAS.md#record-ids-and-filenames).
- **Structure.** Each record is stored in its own file and points to its
  parent (`Post.organization_id`, `Organization.parent_id`). Parents do not
  list their children.
- **Provenance.** Popolo's `sources` are `sourcing` here, indexed by field
  path.
- **Areas.** Popolo's Area is a Division here, identified by OCD ID.

Legend for the tables below: **Same idea** lists fields that match in
meaning, possibly under another name. **Only in Popolo** is what this
repository does not model. **Only here** is what Popolo does not have.

## Models derived from Popolo

| Model | Popolo class |
|---|---|
| **Organization** | [Organization](https://www.popoloproject.com/specs/organization.html) |
| **Post** | [Post](https://www.popoloproject.com/specs/post.html) |
| **Person** | [Person](https://www.popoloproject.com/specs/person.html) |
| **Membership** | [Membership](https://www.popoloproject.com/specs/membership.html) |
| **Event** | [Event](https://www.popoloproject.com/specs/event.html) |
| **Motion** | [Motion](https://www.popoloproject.com/specs/motion.html) |
| **VoteEvent**, **Count** | [Vote Event](https://www.popoloproject.com/specs/vote-event.html), [Count](https://www.popoloproject.com/specs/count.html) |
| **Vote** | [Vote](https://www.popoloproject.com/specs/vote.html) |
| **Speech** | [Speech](https://www.popoloproject.com/specs/speech.html) |
| **ContactDetail**, **Link** | [Contact Detail](https://www.popoloproject.com/specs/contact-detail.html), [Link](https://www.popoloproject.com/specs/) |

## Model-by-model mapping

### Division ↔ Area

| | |
|---|---|
| Same idea | `name` = `display_name`; `classification`; `parent_id` → `parent_ocdid` (derived from the OCD ID); `geometry` → `geometries`; `identifiers`; `other_names` |
| Only here | The OCD ID as the identifier, `country`, boundaries versioned by Census series, `metadata.population`, `jurisdiction_id`, `sourcing` |

### Jurisdiction ↔ no Popolo class

Popolo has no class for a government as distinct from its bodies. The
closest is an Organization with an `area_id`. Everything on Jurisdiction is
only here.

### Organization ↔ Organization

| | |
|---|---|
| Same idea | `name`, `other_names`, `identifiers`, `classification`, `parent_id`, `description`, `image`, `contact_details`, `links`; `founding_date` / `dissolution_date` = `valid_from` / `valid_to` |
| Area | Popolo's `area_id` names the area the organization serves. Here an Organization names its government (`jurisdiction_id`, the Open Civic Data addition), and the government's Divisions give the area. |
| Only in Popolo | `abstract` |
| Only here | `jurisdiction_id`, `term_rules`, `url`, `total_seats`, `legislative_sessions`, `relationships` |

### Post ↔ Post

| | |
|---|---|
| Same idea | `label`, `role`, `organization_id`, `contact_details`, `links`; `other_label` = `other_labels` (plain strings here, without dates); `area_id` = `division_id`; `start_date` / `end_date` = `valid_from` / `valid_to` |
| Only here | `classification` (district or at-large), `selection`, `is_partisan`, `maximum_memberships` (Open Civic Data), `concurrent`, `term` |

### Person ↔ Person

| | |
|---|---|
| Same idea | `name`, `other_names`, `identifiers`, `sort_name`, `given_name`, `family_name`, `additional_name`, `honorific_prefix`, `honorific_suffix`, `gender`, `birth_date`, `death_date`, `image`, `summary`, `biography`, `contact_details`, `links` |
| Only in Popolo | `patronymic_name`, `national_identity`, `email` (an email is a contact detail here) |
| Only here | `legal_name`, `id_state`, `id_disambiguator` (together the basis of the Person ID), `nickname`, `pronouns` |

### Membership ↔ Membership

| | |
|---|---|
| Same idea | `person_id`, `organization_id`, `post_id`, `on_behalf_of_id` (a party Organization), `role`, `label`, `contact_details`, `links`; `start_date` / `end_date` = `valid_from` / `valid_to` |
| Organization as member | Popolo's `member` can be an organization. Here a Membership is always a Person; an organization or government that belongs to another records a `member_of` Relationship on itself. |
| Only in Popolo | `area_id` (taken from the Post here) |
| Only here | `end_reason` |

### LegislativeSession ↔ no Popolo class

Popolo references a `legislative_session_id` from Motion and VoteEvent but
does not define the class; this model follows Open Civic Data (see
[ocd_alignment.md](ocd_alignment.md#legislativesession--ocd-jurisdiction-legislative_sessions)).

### Event ↔ Event

| | |
|---|---|
| Same idea | `name`, `description`, `classification`, `start_date`, `end_date`, `location` (a string in Popolo; a Venue here, whose `name` maps to it), `status`, `parent_id`, `identifiers` |
| Participants | Popolo's `organization_id` is `organizer` here, which can be a Person, Organization, or Jurisdiction. Popolo's `attendees` and other roles (host, sponsor, funder, speaker, invited, subject) are Relationships. |
| Only here | Validity dates, `sourcing` |

### Motion ↔ Motion

| | |
|---|---|
| Same idea | `organization_id`, `legislative_session_id`, `creator_id`, `text`, `identifier`, `classification`, `date`, `requirement`, `result` |
| Direction | A Popolo Motion lists its `vote_events`. Here a VoteEvent names its Motion. |
| Only here | `event_id` |

### VoteEvent and Count ↔ Vote Event and Count

| | |
|---|---|
| Same idea | `identifier`, `motion_id`, `start_date`, `end_date`, `result`, `organization_id`, `legislative_session_id`, `classification`; `counts` (`option`, `value`, `group_id`) |
| Structure | Popolo nests `votes`. Here each Vote is its own record. |
| Only in Popolo | `group_results` (results by party or group) |
| Only here | `event_id` |

### Vote ↔ Vote

| | |
|---|---|
| Same idea | `vote_event_id`, `voter_id` (required here), `option`, `group_id`, `role`, `weight`, `pair_id` |

### Speech ↔ Speech

| | |
|---|---|
| Same idea | `creator_id`, `role`, `attribution_text`, `audience_id`, `text`, `audio`, `video`, `date`, `title`, `type`, `position`, `event_id` |

### ContactDetail and Link ↔ Contact Detail and Link

| | |
|---|---|
| Same idea | `type`, `value`, `label`, `note`; Link `url`, `note` |
| Differs | Popolo's `valid_from` / `valid_until` are `valid_from` / `valid_to` |

### Shared building blocks

| Model | Popolo |
|---|---|
| Identifier | `identifiers` (`scheme`, `identifier`). Here keyed by authority and ID type. |
| Source / Sourcing | `sources` (`url`, `note`). Here per-field citations with dataset, release, and dates. |
| Record timestamps | `created_at` and `updated_at` match Popolo. Only here: `accurate_asof`, `deleted_at`. |
| Image | `image` (a URL) = `image.url`. Only here: `hosted_url`, `license`, `license_url`, `copyright_holder`, `credit`, `source_url`, `caption`. |

## No Popolo equivalent

Jurisdiction, LegislativeSession, the election models (Election, the contest
types, Candidacy, ContestResult), Relationship, Metadata.
