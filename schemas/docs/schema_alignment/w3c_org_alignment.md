# W3C Organization Ontology Alignment

How the `civic_schemas` models map to the **W3C Organization Ontology
(ORG)**, the linked-data vocabulary for organizations, their units, posts,
and memberships. ORG is an RDF vocabulary: records become resources with
IRIs, and fields become properties. [Popolo](popolo_alignment.md) builds on
ORG, so these models follow ORG's structure through Popolo. The models and
the fields that link them are mapped in [How the models relate](../model_relationships.md).

Compared against [The Organization Ontology](https://www.w3.org/TR/vocab-org/),
W3C Recommendation, 16 January 2014. Namespace `http://www.w3.org/ns/org#`,
prefix `org:`. ORG reuses SKOS for labels and classifications, FOAF for
agents and people, vCard for addresses, OWL-Time for intervals, and PROV-O
for change events.

## Summary

- **Same structure.** An Organization with Posts, held through Memberships,
  is ORG's own pattern: `org:Organization`, `org:Post`, `org:Membership`.
  `parent_id` is `org:subOrganizationOf`.
- **Governments are formal organizations.** ORG names a government as an
  example of `org:FormalOrganization`. A Jurisdiction is one; its bodies are
  its sub-organizations or units.
- **No areas.** ORG has no geographic areas. `org:Site` is a premises (an
  office or building), not a territory. Divisions, and the Division a Post
  or Jurisdiction covers, have no ORG equivalent.
- **IRIs.** Every exported resource needs an IRI. A record's UUID `id`
  becomes `urn:uuid:<id>`. OCD IDs are not IRIs; they are exported as
  identifiers.
- **Identifiers.** `org:identifier` is a literal whose datatype names the
  identifier scheme. An Identifier's `authority` and `id_type` become that
  datatype's IRI, and `value` the literal.
- **Dates.** ORG dates only memberships (`org:memberDuring`, an OWL-Time
  interval). An organization's founding and dissolution are change events
  (`org:ChangeEvent`, a PROV activity). Posts carry no dates in ORG.
- **Labels.** Names are SKOS labels: `skos:prefLabel` for the name and
  `skos:altLabel` for other names.

Legend for the tables below. **Same idea** lists fields that match in
meaning, possibly under another name. **Only in ORG** is what
`civic_schemas` does not model. **Only here** is what ORG does not have.

## Model-by-model mapping

### Division ↔ none

ORG has no class for an area. A Division can be exported with a
geographic vocabulary (for example GeoSPARQL) and linked to the
Jurisdiction that governs it; ORG itself does not cover it.

### Jurisdiction ↔ `org:FormalOrganization`

| | |
|---|---|
| Same idea | `name` = `skos:prefLabel`; `display_name` and `other_names` = `skos:altLabel`; `classification` ≈ `org:classification` (a SKOS concept; a mapper publishes the classification values as a concept scheme); `ocdid` and `identifiers` = `org:identifier`; `org:hasSubOrganization` (or `org:hasUnit` for a department) = the Organizations whose `jurisdiction_id` names this Jurisdiction, the inverse of their `jurisdiction_id` (`org:subOrganizationOf`, or `org:unitOf`); `contact_details` (address) ≈ `org:hasPrimarySite` with a vCard `org:siteAddress` |
| Relationships | `member_of` = `org:memberOf` (an organization is an agent in ORG, so it can be a member). The other government roles (`legislative_authority`, `funder`, `boundary_authority`, `appointing_authority`) are specializations of `org:linkedTo`, which ORG leaves to applications. |
| Only in ORG | `org:purpose`; `org:hasRegisteredSite`; `org:changedBy` / `org:resultedFrom` (mergers and reorganizations as change events) |
| Only here | `administrative_levels`, `url`, `governing_charter`, `feature_flags`, the Divisions it governs, `valid_from` / `valid_to` (ORG: the change events that created and ended it), `metadata`, `sourcing` |

### Organization ↔ `org:Organization` / `org:OrganizationalUnit`

A body that exists only inside its government (a department, a committee)
is an `org:OrganizationalUnit`; a body with its own legal standing (a
legislature, an authority) is an `org:FormalOrganization`.

| | |
|---|---|
| Same idea | `name` = `skos:prefLabel`; `other_names` = `skos:altLabel`; `classification` ≈ `org:classification`; `identifiers` = `org:identifier`; `parent_id` = `org:subOrganizationOf` (`org:unitOf` for a unit); `jurisdiction_id` ≈ `org:subOrganizationOf` the Jurisdiction; Posts naming it in `organization_id` ≈ `org:hasPost`; `contact_details` (address) ≈ `org:hasSite` with `org:siteAddress`; a `member_of` relationship = `org:memberOf` |
| Only in ORG | `org:purpose`; `org:hasMember` for members without a Membership record; change events |
| Only here | `description` (ORG names no description property), `image`, `url`, `term_rules`, `total_seats`, `number_of_employees`, `legislative_sessions`, `valid_from` / `valid_to`, `sourcing` |

### Post ↔ `org:Post`

ORG and this package agree that a post exists whether or not anyone holds
it.

| | |
|---|---|
| Same idea | `label` = `skos:prefLabel`; `other_labels` = `skos:altLabel`; `organization_id` = `org:postIn`; `role` ≈ `org:role` (an `org:Role`, a SKOS concept, here a text value); `identifiers` = `org:identifier` (ORG defines `org:identifier` on organizations; applying it to a post goes beyond its stated domain) |
| Holders | ORG's `org:heldBy` lists a post's holders. Here each holder is a Membership naming the Post (`post_id`); `org:heldBy` is derived from them. |
| Only in ORG | `org:reportsTo` (a post's reporting line); `org:remuneration` on its role |
| Only here | `division_id` (the area the seat represents), `classification`, `selection`, `is_partisan`, `maximum_memberships`, `concurrent`, `term`, `contact_details`, `links`, `valid_from` / `valid_to` |

### Person ↔ `foaf:Person`

ORG leaves people to FOAF: `name` = `foaf:name`; `given_name` =
`foaf:givenName`; `family_name` = `foaf:familyName`; `image.url` =
`foaf:img`. ORG adds `org:basedAt` (the Site a person works at) and
`org:location` (a free-text location such as a mail stop), which have no
equivalent here.

### Membership ↔ `org:Membership`

| | |
|---|---|
| Same idea | `person_id` = `org:member`; `organization_id` = `org:organization`; `role` ≈ `org:role`; `valid_from` / `valid_to` = `org:memberDuring` (an OWL-Time interval with its beginning and end) |
| Post | ORG's Membership does not name a post. ORG entails a Membership from `org:holds` with the post's organization and role; here `post_id` names it directly. A Membership with a `post_id` exports as both an `org:Membership` and `org:holds`. |
| Only in ORG | `org:headOf` (a shortcut for the head of an organization) |
| Only here | `post_id`, `on_behalf_of_id` (party), `label`, `end_reason`, `contact_details`, `links`, `sourcing` |

### LegislativeSession, Elections, Proceedings ↔ none

ORG covers organizational structure only.

### Shared building blocks

| Model | ORG |
|---|---|
| Identifier | `org:identifier`, a sub-property of `skos:notation`: "The particular identifier scheme should be indicated by the datatype of the identifier value." A datatype IRI per `authority` and `id_type` carries what an Identifier's two keys carry here. |
| ContactDetail | An address is an `org:Site` with a vCard `org:siteAddress`, which can also carry email and telephone. ORG has no other contact property. |
| Venue | `org:Site` with `org:siteAddress` is an organization's premises; an Event's Venue can be exported the same way. |
| Source / Sourcing | None in ORG. PROV-O, which ORG uses for change events, can carry citations (`prov:wasDerivedFrom` a source). |
| Validity window | Only Memberships have one in ORG (`org:memberDuring`). |
| Record timestamps | None in ORG. |

## No ORG equivalent

Division, LegislativeSession, the election models, Event, Motion,
VoteEvent, Vote, Speech, Relationship roles other than `member_of`,
Review, Metadata.

## Not modeled here

- Reporting lines between posts (`org:reportsTo`).
- Pay for a role (`org:remuneration`).
- Mergers, splits, and reorganizations as change events, with the
  organizations before and after (`org:ChangeEvent`,
  `org:originalOrganization`, `org:resultingOrganization`).
- An organization's purpose (`org:purpose`) and registered site.
