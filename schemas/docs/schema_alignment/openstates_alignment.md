# Open States Alignment

How the `civic_schemas` models map to the records Open States publishes, and
what each side has that the other does not. The models and the fields that link them are mapped in
[How the models relate](../model_relationships.md).

Compared against [openstates-core](https://github.com/openstates/openstates-core):
`openstates/models/people.py` (people YAML in
[openstates/people](https://github.com/openstates/people)),
`openstates/models/committees.py` (committee YAML), and
`openstates/metadata/models.py` (state, chamber, and district metadata).
Open States' bills, votes, and events use the Open Civic Data types; see
[ocd_alignment.md](ocd_alignment.md).

## Summary

- **Shared foundations.** Open States and `civic_schemas` both use
  [Open Civic Data](ocd_alignment.md) identifiers and
  [Popolo](popolo_alignment.md) people and organizations, so the record
  types correspond one to one or one to a few.
- **Structure differs.** Open States nests related facts in one record: a
  person's party and roles live in the person file, and a committee's members
  live in the committee file. `civic_schemas` stores each record on its own
  (Person, Membership, Organization, Post) and links them by ID.
- **IDs differ.** Open States IDs are random UUIDs with a type prefix
  (`ocd-person/<uuid>`, `ocd-organization/<uuid>`). IDs here are
  deterministic UUID5 values; see
  [Stable ids](../how_to_use_this_package.md#stable-ids-the-same-record-gets-the-same-id). Jurisdiction and
  Division OCD IDs are the same in both. A record's `ocdid` here has the
  same `ocd-<type>/<uuid>` form (`ocd-organization/<uuid>`,
  `ocd-person/<uuid>`), but its UUID is the deterministic `id`, so it
  differs from Open States' id. Keep the Open States id in `identifiers` with
  authority `openstates` and its type (`organization`, `person`), and link
  records here by their own `ocdid`; see
  [Record OCD IDs](../ocd_ids.md#record-ocd-ids).
- **Dates differ.** Open States dates are partial-date strings (`2021`,
  `2021-01`, `2021-01-04`). Here they are `valid_from` / `valid_to`
  datetimes.
- **Scope differs.** Open States covers state legislatures, governors and
  statewide officers, and some city and county offices. `civic_schemas`
  models every kind of U.S. local government as well.

Legend for the tables below: **Same idea** lists fields that match in
meaning, possibly under another name. **Only in Open States** is what `civic_schemas`
does not model. **Only here** is what Open States does not have.

## Model-by-model mapping

### Division ↔ `State.division_id`, `District.division_id`

Open States has no Division record; it names Divisions by OCD ID.

| | |
|---|---|
| Same idea | `State.division_id`, `District.division_id` = Division `ocdid`; `State.fips` → `identifiers` (`census.statefp`) |
| Only here | The Division record: `display_name`, `classification`, `geometries`, `identifiers`, `metadata.population`, `jurisdiction_id`, validity dates, `sourcing` |

### Jurisdiction ↔ `State` and local jurisdiction IDs

| | |
|---|---|
| Same idea | `State.jurisdiction_id`, `name`, `url` = Jurisdiction `ocdid`, `name`, `url` |
| Local governments | Open States accepts local Jurisdiction IDs of the form `ocd-jurisdiction/country:us/state:<st>/(place\|county):<name>/government`, the same IDs openstates/jurisdictions generates for city and county governments |
| Only in Open States | `capital`, `capital_tz`, `unicameral` (derived here from the legislature's chambers) |
| Only here | Every other kind of government (school systems, special districts, transit authorities), `administrative_levels`, `classification`, `contact_details`, `identifiers`, `governing_charter`, `relationships`, validity dates, `sourcing` |

### Organization ↔ `State` bodies, `Chamber`, `Committee`

| | |
|---|---|
| Legislature and executive | `legislature_name` / `legislature_organization_id` and `executive_name` / `executive_organization_id` = Organizations with classification `legislature` and `executive` |
| Chambers | `Chamber` (`upper`, `lower`, or unicameral `legislature`) = an Organization with that classification, `parent_id` naming the legislature; `Chamber.name` = `name`; `Chamber.num_seats` = `total_seats` |
| Committees | `Committee.id` = `id` (UUID5 here); `name`, `other_names`, `links`; `jurisdiction` = `jurisdiction_id`; `chamber` → `parent_id` naming the chamber; `classification` `subcommittee` with `parent` → classification `committee` with `parent_id` naming the parent committee; `sources` → `sourcing`; `extras` → `metadata` |
| Party | Open States' `PartyName` is a fixed list of names. Here a party is an Organization with classification `party`. |
| Only in Open States | `Chamber.title` (the title of a member, e.g. "Senator") |
| Only here | Local bodies of every kind (councils, boards, commissions, departments), `description`, `term_rules`, `contact_details`, `legislative_sessions`, `relationships` |

### Post ↔ `District`

| | |
|---|---|
| Same idea | `District.name` = `label`; `District.division_id` = `division_id`; `District.num_seats` = `maximum_memberships`; `District.chamber_type` → `organization_id` (the chamber) |
| Executive offices | Open States has no record for an executive office; a person's role `type` (`governor`, `mayor`, ...) names it. Here each executive office is a Post. |
| Only in Open States | `title_override` (a member title for one district) |
| Only here | `role`, `classification`, `selection`, `is_partisan`, `term`, `concurrent`, `contact_details`, validity dates |

### Person ↔ `Person`

| | |
|---|---|
| Same idea | `id` (UUID5 from `legal_name`, `id_state`, and `id_disambiguator` here); `name`, `given_name`, `family_name`, `gender`, `biography`, `birth_date`, `death_date`; `image` = `image.url` (Open States has no license or copyright holder); `middle_name` = `additional_name`; `suffix` = `honorific_suffix`; `other_names`; `links` |
| Contact | `email` → a `contact_details` entry of type `email`; `offices` (`classification`, `address`, `voice`, `fax`, `name`) → `contact_details` entries of type `address`, `voice`, and `fax`, labeled by office |
| Identifiers | `ids` (`twitter`, `youtube`, `instagram`, `facebook`, `wikidata`) and `other_identifiers` (`scheme`, `identifier`) → `identifiers`, keyed by authority and ID type |
| Provenance | `sources` → `sourcing`; `extras` → `metadata` |
| Only here | Legal name, `sort_name`, `honorific_prefix`, `nickname`, `pronouns`, `summary` |

### Membership ↔ `Person.party`, `Person.roles`, `Committee.members`

| | |
|---|---|
| Party | `party` (`name`, `start_date`, `end_date`) = a Membership whose `on_behalf_of_id` names a party Organization |
| Roles | `roles` (`type`, `jurisdiction`, `district`, `start_date`, `end_date`, `end_reason`) = a Membership with `post_id`, `valid_from`, `valid_to`, `end_reason`. `type` is the Post's `role`, `district` its `label`, and `jurisdiction` its Organization's `jurisdiction_id`. |
| Committee members | `members` (`name`, `role`, `person_id`) = Memberships with `person_id`, `organization_id`, `role` |
| Only here | `label`, `contact_details`, `links`; a Membership in any Organization, not only legislatures and committees |

### LegislativeSession ↔ Open Civic Data sessions

Open States stores sessions as Open Civic Data legislative sessions; see
[ocd_alignment.md](ocd_alignment.md#legislativesession--ocd-jurisdiction-legislative_sessions).

### Elections, contests, candidacies, results ↔ none

Open States does not publish elections or candidates.

### Event, Motion, VoteEvent, Vote, Speech ↔ Open Civic Data events and votes

Open States publishes legislative events and votes in Open Civic Data form;
see [ocd_alignment.md](ocd_alignment.md). It has no speech records.

### Shared building blocks

| Model | Open States |
|---|---|
| ContactDetail | `offices` and `email` on a Person |
| Link | `links` (`url`, `note`) |
| Identifier | `ids` and `other_identifiers` |
| Source / Sourcing | `sources` (`url`, `note`) |

## No Open States equivalent

Division records (geometry, population), the election models, Speech,
Relationship, and Jurisdictions other than states and some cities and
counties.

## Not modeled here

Bills, and Open States' bill-centered event agendas and vote links.
