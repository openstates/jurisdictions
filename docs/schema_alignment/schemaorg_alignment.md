# schema.org Alignment

How this repository's models map to [schema.org](https://schema.org/) types,
and what each side has that the other does not. Record schemas are described
in [SCHEMAS.md](../../SCHEMAS.md). This document describes the models as
planned; where the code does not match yet, see
[Planned Changes](../../SCHEMAS.md#planned-changes).

## Summary

- **Export only.** Records can be published as schema.org JSON-LD so search
  engines and civic apps can index them. The mapping is done when exporting;
  the models do not change. The models themselves follow
  [Open Civic Data](ocd_alignment.md), [Popolo](popolo_alignment.md), and
  [NIST SP 1500-100](nist_alignment.md).
- **Places and organizations map well.** Divisions, Jurisdictions,
  Organizations, People, and Events have direct schema.org types.
- **Seats and elections do not.** schema.org has no type for a seat, an
  election, a contest, or a legislative vote.

Legend for the tables below: **Same idea** lists properties that match in
meaning. **Only in schema.org** lists properties of the target type that
have no source field here. **Only here** lists fields with no schema.org
property; an export leaves them out or puts them in `additionalProperty`.

## Model-by-model mapping

### Division → `AdministrativeArea` (or `Country`, `State`, `City`, `SchoolDistrict`)

The type follows `classification`: [`Country`](https://schema.org/Country),
[`State`](https://schema.org/State), [`City`](https://schema.org/City),
[`SchoolDistrict`](https://schema.org/SchoolDistrict), otherwise
[`AdministrativeArea`](https://schema.org/AdministrativeArea).

| | |
|---|---|
| Same idea | `display_name` → `name`; `other_names` → `alternateName`; `parent_ocdid` → `containedInPlace`; centroid → `geo` (`GeoCoordinates`); extent → `geo` (`GeoShape` box); `identifiers` and the OCD ID → `identifier` (`PropertyValue`); `geometries[].url` → `hasMap` |
| Spatial links | Containment and overlap between Divisions use [`geoWithin`](https://schema.org/geoWithin), [`geoCoveredBy`](https://schema.org/geoCoveredBy), and [`geoOverlaps`](https://schema.org/geoOverlaps). |
| Only in schema.org | `address`, `telephone`, `photo`, `review`, opening hours, and other properties for visitable places |
| Only here | `classification` (beyond the choice of type), `metadata.population`, `jurisdiction_id` (exported on the Jurisdiction as `areaServed` instead), validity dates, `sourcing` |

### Jurisdiction → [`GovernmentOrganization`](https://schema.org/GovernmentOrganization)

| | |
|---|---|
| Same idea | `name` → `legalName`; `display_name` → `name`; `other_names` → `alternateName`; `url`; `contact_details` → `contactPoint`; governed Divisions → `areaServed`; its Organizations → `subOrganization`; `valid_from` / `valid_to` → `foundingDate` / `dissolutionDate`; `governing_charter` → a [`Legislation`](https://schema.org/Legislation) linked by `subjectOf`; `identifiers` → `identifier` |
| Only in schema.org | `logo`, `foundingLocation`, `numberOfEmployees`, `department`, `parentOrganization` (a government's oversight is a Relationship here) |
| Only here | `classification`, `administrative_levels`, `feature_flags`, `relationships`, `sourcing` |

### Organization → `GovernmentOrganization`, or [`PoliticalParty`](https://schema.org/PoliticalParty)

| | |
|---|---|
| Same idea | `name`; `other_names` → `alternateName`; `description`; `image` → `logo` (an `ImageObject`); `url`; `parent_id` → `parentOrganization`; `contact_details` → `contactPoint`; `valid_from` / `valid_to` → `foundingDate` / `dissolutionDate`; `identifiers` → `identifier`; `number_of_employees` → `numberOfEmployees`; a `member_of` Relationship → `memberOf` |
| Only in schema.org | `member` (memberships are exported from the Person side), `department` (departments are Organizations with a `parent_id` here) |
| Only here | `jurisdiction_id`, `classification` (beyond the choice of type), `term_rules`, `total_seats`, `legislative_sessions`, other relationships |

### Post → none

schema.org has no type for a seat. A Post is exported only as the
`roleName` of an [`OrganizationRole`](https://schema.org/OrganizationRole)
on a Person's `memberOf`.

### Person → [`Person`](https://schema.org/Person)

| | |
|---|---|
| Same idea | `given_name` → `givenName`; `family_name` → `familyName`; `additional_name` → `additionalName`; `honorific_prefix` / `honorific_suffix` → `honorificPrefix` / `honorificSuffix`; `birth_date` / `death_date` → `birthDate` / `deathDate`; `gender`; `image` (an `ImageObject`); `other_names` → `alternateName`; `biography` → `description`; `contact_details` → `contactPoint`, `email`, `telephone`; `links` → `sameAs`; `identifiers` → `identifier` |
| Only in schema.org | `jobTitle`, `worksFor`, `alumniOf`, `nationality`, `birthPlace` |
| Only here | Legal name as a separate field, `sort_name`, `nickname`, `pronouns`, `summary` |

### Membership → [`OrganizationRole`](https://schema.org/OrganizationRole)

| | |
|---|---|
| Same idea | Post label → `roleName`; `valid_from` / `valid_to` → `startDate` / `endDate`; party (`on_behalf_of_id`) → Person `affiliation` |
| Only here | `end_reason`, `contact_details` |

### LegislativeSession → [`EventSeries`](https://schema.org/EventSeries)

| | |
|---|---|
| Same idea | `name`; `start_date` / `end_date` → `startDate` / `endDate`; its sittings (Events) → `subEvent` |
| Only here | `identifier` (the session slug), `classification` |

### Event → [`Event`](https://schema.org/Event)

| | |
|---|---|
| Same idea | `name`, `description`, `start_date` / `end_date` → `startDate` / `endDate`, `location` → `location` ([`Place`](https://schema.org/Place) / [`EventVenue`](https://schema.org/EventVenue): `name`; address parts → `address` ([`PostalAddress`](https://schema.org/PostalAddress) `streetAddress`, `addressLocality`, `addressRegion`, `postalCode`, `addressCountry`); `latitude` / `longitude` → `geo` (`GeoCoordinates`); `url`), `virtual_locations` → `location` ([`VirtualLocation`](https://schema.org/VirtualLocation): `url`, `name`), `attendance_mode` → `eventAttendanceMode` (`in_person` / `online` / `mixed` = `OfflineEventAttendanceMode` / `OnlineEventAttendanceMode` / `MixedEventAttendanceMode`), `maximum_attendee_capacity` → `maximumAttendeeCapacity`, `offers` → `offers` ([`Offer`](https://schema.org/Offer): `name`, `price`, `priceCurrency`, `url`, `availability`, `validFrom`, `validThrough`), `recordings` → `recordedIn`, `url`, `status` → `eventStatus`, `organizer`; Relationships → `sponsor`, `funder`, `performer` (speakers), `attendee`; `parent_id` → `superEvent` |
| Only here | `classification`, Relationship roles with no schema.org property (`host` beyond `organizer`, `invited`, `subject`), VirtualLocation `note` |

### Speech → [`CreativeWork`](https://schema.org/CreativeWork)

| | |
|---|---|
| Same idea | Speaker → `author`; `title` → `name`; `text`; `date` → `dateCreated`; Event → `recordedAt`; audio and video → `associatedMedia` |
| Only here | `role`, `attribution_text`, `audience_id`, `type`, `position` |

### Shared building blocks

| Model | schema.org |
|---|---|
| ContactDetail | [`ContactPoint`](https://schema.org/ContactPoint) (`contactType`, `telephone`, `email`, `faxNumber`) |
| Identifier | [`PropertyValue`](https://schema.org/PropertyValue): authority and type → `propertyID`; `value` |
| Link | `url` or `sameAs` |
| Image | [`ImageObject`](https://schema.org/ImageObject): `url` → `contentUrl`; `license`, `license_url` → `license`, `acquireLicensePage`; `copyright_holder` → `copyrightHolder`; `credit` → `creditText`; `source_url` → `isBasedOn`; `caption`. `hosted_url` is exported as `url` (where the file is served). |
| `created_at` / `updated_at` | `dateCreated` / `dateModified` |
| `deleted_at` | No equivalent; a deleted record is not exported |
| Source / Sourcing | `isBasedOn` (one source per record; per-field citations do not carry over) |

## No schema.org equivalent

Post, the election models (Election, the contest types, Candidacy,
ContestResult), Motion, VoteEvent, Vote, Relationship. schema.org has no
`Election` type and no type for a seat. Its `VoteAction` describes one
person voting. These models keep their Popolo, Open Civic Data, and NIST
definitions.
