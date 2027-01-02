# Open Referral HSDS Alignment

How the `civic_schemas` models map to the **Open Referral Human Services
Data Specification (HSDS)**, the exchange format for directories of health,
human, and social services: the organizations that provide them, where, and
when. Resource directories (211 lines, referral platforms, community
information systems) publish HSDS. Government agencies appear in it as
service providers, so the overlap is the government itself, its bodies,
their contacts and offices, and the areas services cover. The models and
the fields that link them are mapped in [How the models relate](../model_relationships.md).

Compared against [HSDS 3.3.1](https://github.com/openreferral/specification/tree/v3.3.1/schema)
(released 9 September 2026), its JSON Schema object files, and the
[Identifiers](https://github.com/openreferral/specification/blob/v3.3.1/docs/hsds/identifiers.md)
and [Field and Object Guidance](https://github.com/openreferral/specification/blob/v3.3.1/docs/hsds/field_guidance.md)
pages. HSDS is published as JSON (nested objects) or as a Tabular Data
Package (one CSV per object, joined by `id`), and through an
[OpenAPI](https://github.com/openreferral/specification/blob/v3.3.1/schema/openapi.json)
API. Profiles for a country or sector adjust it by JSON Merge Patch; this
mapping is to core HSDS.

## Summary

- **Services are the center of HSDS.** Its main object is a `service`,
  delivered by an `organization` at a `location`. `civic_schemas` has no
  service model. A government and its bodies map to HSDS organizations; the
  services they offer are outside these models.
- **A government is an organization.** HSDS has no government, Division, or
  seat. A Jurisdiction and its Organizations each export as an HSDS
  `organization`, joined by `parent_organization_id`.
- **UUIDs on both sides.** Every HSDS object needs a UUID `id`. A record's
  `id` is a UUID here too, so it is used as is. Objects HSDS needs that have
  no record here (a phone, an address, an identifier entry) get a UUID5
  derived from the parent's `id` and the item, so a re-export keeps them.
- **Required text.** HSDS requires a `description` on every organization.
  A Jurisdiction has none, and an Organization's is optional, so a mapper
  writes one (for example the classification and the Division it governs).
- **Identifiers.** HSDS's `organization_identifier` asks for a register
  prefix from [org-id.guide](https://org-id.guide). org-id.guide lists
  federal registers (`US-EIN`, `US-SAM`, `US-USAGOV`) and state corporate
  registries, but no register for Census government ids, Census GEOIDs, or
  OCD IDs. Those export with `identifier_type` alone.
- **Areas.** A Division maps to an HSDS `service_area`, the area a service
  is available in, which HSDS defines only under a service. HSDS's
  `location` is a place a service is delivered from (an office, a
  building), not a territory.
- **Change history, not citations.** HSDS `metadata` records each change to
  a field: when, what kind, the old and new values, and who made it. It
  does not say where a value came from. `sourcing` has no HSDS
  equivalent, and HSDS's change log has none here.
- **Classifications are taxonomy terms.** HSDS attaches classifications as
  `attribute`s that point at a `taxonomy_term` in a named `taxonomy`. A
  classification value here becomes a term in a taxonomy for that field.

Legend for the tables below. **Same idea** lists fields that match in
meaning, possibly under another name. **Only in HSDS** is what
`civic_schemas` does not model. **Only here** is what HSDS does not have.

## Model-by-model mapping

### Division ↔ `service_area`

A `service_area` belongs to a service (`service_id`) or to a service at a
location (`service_at_location_id`). A Division exports as one whenever a
service names the area it covers.

| | |
|---|---|
| Same idea | `display_name` = `name`; `geometries[].url` → `extent` (the GeoJSON at that URL, with `extent_type` `geojson`); `uri` = an IRI for the Division (`urn:uuid:<id>`, as in the W3C ORG and DCAT mappings; OCD IDs are not URIs) |
| Only in HSDS | `description` (free text about the area) |
| Only here | `ocdid`, `classification`, `other_names`, `identifiers`, `jurisdiction_id`, relationships, a geometry's `boundary` (centroid and extent) and validity dates, `valid_from` / `valid_to`, `metadata.population`, `sourcing` |

### Jurisdiction ↔ `organization`

| | |
|---|---|
| Same idea | `id` = `id`; `name` = `name`; `display_name` or the first of `other_names` = `alternate_name` (HSDS has one); `url` = `website`; `governing_charter` = `additional_websites` (a `url` object labeled "charter"); `contact_details` = `email`, `phones`, and `locations` (see ContactDetail below); `ocdid` and `identifiers` = `organization_identifiers`; a Wikidata identifier (`wikidata` / `qid`) = `uri` as its entity IRI (`http://www.wikidata.org/entity/<qid>`), HSDS's persistent identifier for the organization; `valid_from` → `year_incorporated` (the year only) |
| Relationships | A `funder` relationship = a `funding` entry whose `source` names the funding government. HSDS has no other relationship between organizations besides `parent_organization_id`. |
| Classification | `classification` → an `attribute` with a `taxonomy_term` from a taxonomy of Jurisdiction classifications. HSDS's `legal_status` is free text about the conditions an organization operates under, not its kind. |
| Only in HSDS | `description` (required), `logo`, `legal_status`, `programs`, `funding` from non-government sources, `metadata` change records |
| Only here | `administrative_levels`, `feature_flags`, the Divisions it governs, relationships other than `funder`, `valid_to`, `accurate_asof`, `sourcing`, `reviews` |

### Organization ↔ `organization`

| | |
|---|---|
| Same idea | `id` = `id`; `name` = `name`; first of `other_names` = `alternate_name`; `description` = `description` (required in HSDS); `url` = `website`; `metadata.urls` = `additional_websites` (`url` objects, with `url_type` as the `label`); `image.url` = `logo`; `identifiers` = `organization_identifiers`; `parent_id` = `parent_organization_id`, or the Jurisdiction's `id` when the body has no parent body (HSDS has no `jurisdiction_id`, so the government is the parent organization); `contact_details` = `email`, `phones`, `locations`; a `funder` relationship = `funding` |
| Classification | `classification` → an `attribute` with a term from a taxonomy of Organization classifications. |
| People | HSDS has no people except named contacts. A Membership in one of the body's Posts can export as a `contact`: the Person's `name`; the Post's `label` or `role` = `title`; the body's `name` = `department`; the Person's or Post's email and phones. |
| Only in HSDS | `legal_status`, `programs`, `metadata` change records |
| Only here | `term_rules`, `total_seats`, `number_of_employees`, Posts naming it (structured seats), `legislative_sessions`, relationships other than `funder`, `valid_from` / `valid_to`, `sourcing` |

### Post, Person, Membership ↔ `contact` (partly)

An HSDS `contact` is a named person reachable about an organization or
service: `name`, `title`, `department`, `email`, `phones`. It has no seat,
term, or person record. Posts, People, and Memberships export only as the
contacts described under Organization; their dates, districts, selection,
and party have no HSDS equivalent.

### Event ↔ `schedule` (partly)

HSDS 3.3 gives a service `events`, an array of `schedule` objects for
events associated with the service. A body's public meetings can be
exported as a service of that body, with each Event as a schedule:

| | |
|---|---|
| Same idea | `start_date` → `dtstart`, and its time → `opens_at`; `end_date`'s time → `closes_at`; `description` = `description`; `url` = `schedule_link`; `attendance_mode` ≈ `attending_type` (free text in HSDS); `location` = the schedule's `location` with an `address` (Venue `name` = location `name`; `street_address` = `address_1`; `room` = `address_2`; `locality` = `city`; `region` = `state_province`; `postal_code`; `country`; `latitude` / `longitude`); `virtual_locations` = a location with `location_type` `virtual` and its `url`; `offers` ≈ the service's `cost_options` (`price` = `amount`, `price_currency` = `currency`, `name` = `option`, validity dates = `valid_from` / `valid_to`) |
| Only in HSDS | Recurrence (iCal RRULE fields `freq`, `interval`, `byday`, `until`, `count`), schedule `group`s, accessibility details of a location |
| Only here | `classification`, `status`, `organizer` as a record link, `recordings`, `maximum_attendee_capacity`, `parent_id`, relationships, and every proceedings record (Motion, VoteEvent, Vote, Speech) |

### LegislativeSession, Elections ↔ none

HSDS describes services, not legislative or electoral activity.

### Shared building blocks

| Model | HSDS |
|---|---|
| Identifier | `organization_identifier`: `identifier` = `value`; `identifier_scheme` = an org-id.guide prefix when the register is listed there (`US-EIN` for an EIN, `US-SAM` for a SAM.gov UEI); otherwise `identifier_type` = `authority` and `id_type` in readable form (for example "census geoid"). An `ocdid` exports with `identifier_type` "ocd-division" or "ocd-jurisdiction". A `location` has one `external_identifier` with its `external_identifier_type`. |
| ContactDetail | `email` → the organization's `email` (one; others become `contact`s); telephone types (`voice`, `fax`, `cell`, `text`) → `phone` with `number` = `value` and `type` (HSDS uses the RFC 6350 types, as here), `label` or `note` = `description`; `address` → a `location` (`location_type` `physical` or `postal`) with an `address`. HSDS requires an address's `address_1`, `city`, `state_province`, `postal_code`, and `country` separately; a ContactDetail address is one string, so a mapper parses it. `url` → `additional_websites`. |
| Link | `url` object: `url` = `url`, `note` = `label`. |
| Image | `logo` is a URL only; `Image` also carries a license and credit. |
| Source / Sourcing | None. HSDS's `metadata` is a change log, not a citation. |
| Review | None. A service's `assured_date` and `assurer_email` (when and by whom it was last checked) are the nearest, and apply only to services. |
| Record timestamps | A service's `last_modified` ≈ `updated_at` and `assured_date` ≈ `accurate_asof`; HSDS organizations carry neither. A `metadata` row's `last_action_date` dates one change. |
| Validity window | `schedule` and `cost_option` have `valid_from` / `valid_to`; organizations do not. A service's `status` (`active`, `inactive`, `defunct`, `temporarily closed`) is the nearest to a record's end date. |
| Metadata | HSDS `metadata` is a list of changes (`last_action_date`, `last_action_type`, `field_name`, `previous_value`, `replacement_value`, `updated_by`). A record's `metadata` here holds typed facts and extra keys, so the two are unrelated. |

## No HSDS equivalent

Division (except as a service area), Post, Person and Membership (except as
contacts), LegislativeSession, the election models, Motion, VoteEvent,
Vote, Speech, Relationship roles other than `funder`, Review, Source and
Sourcing.

## Not modeled here

- Services: what a government or body offers the public, with eligibility,
  fees, application process, languages, required documents, capacity, and
  status (`service`, `service_at_location`, `program`).
- Recurring opening hours and schedules (iCal RRULE fields).
- Accessibility details of a building (`accessibility`).
- Languages spoken at an office or on a phone line (`language`).
- A field-by-field change log with old and new values (`metadata`).
- Funding from sources other than a government with a record here.
