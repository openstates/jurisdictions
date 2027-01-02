# Wikidata Alignment

How the `civic_schemas` models map to [Wikidata](https://www.wikidata.org/),
and what each side has that the other does not. Wikidata is a free,
collaboratively edited knowledge base. Each thing it describes is an
**item** with a Q-number (Austin, Texas is
[Q16559](https://www.wikidata.org/wiki/Q16559)), and each fact about it is a
**statement**: a property (P-number), a value, optional qualifiers, a rank,
and references. See the
[data model](https://www.mediawiki.org/wiki/Wikibase/DataModel/Primer) and
the [query service](https://query.wikidata.org/). Wikidata has no versions;
the property numbers below were checked against it in December 2026. The
models and the fields that link them are mapped in
[How the models relate](../model_relationships.md).

## Summary

- **Joining.** [P8651](https://www.wikidata.org/wiki/Property:P8651) (Open
  Civic Data Division ID) holds a Division's `ocdid`, so a Division and a
  Wikidata item join on it directly. Government codes join the same way:
  FIPS, GNIS, and NCES properties hold the values Divisions carry in
  `identifiers` (see [Identifiers](#identifiers)).
- **One item, two records.** Wikidata usually describes a place and its
  government in one item: the Austin item holds both the city's population
  and its mayor. Here the place is a Division and the government a
  Jurisdiction. The item's place statements map to the Division and its
  government statements to the Jurisdiction. Where a government has an item
  of its own, that item maps to the Jurisdiction.
- **Statements and fields.** A Wikidata property can hold several values,
  each with its own qualifiers, rank, and references. A field here holds one
  current value, the record's `valid_from` / `valid_to` say when it held, and
  `sourcing` cites each field. The preferred-rank value is the current one;
  deprecated values are not mapped.
- **References and sourcing.** A statement's references cite that one fact,
  as `sourcing` cites one field here (see [Sources](#shared-building-blocks)).
- **Relationships.** Wikidata's containment and borders (P131, P150, P47)
  are edited by anyone. Relationships between Divisions or governments here
  come only from government sources that link the two by identifier, so
  Wikidata's statements are a cross-check, never the source of a
  Relationship.
- **Seats.** Wikidata has one position item for all members of a body
  ("member of the Texas House of Representatives"), and each holder's
  district is a qualifier on their statement. Here each district seat is its
  own Post with its own Division.
- **Dates.** A Wikidata time has a precision (year, month, or day).
  `PartialDate` and `FuzzyDateTime` fields (a Person's `birth_date` and
  `death_date`, for example) keep that precision. Other date fields are
  `CivicDateTime`, which reads a year or year-month as the first moment of
  that period.

Legend for the tables below: **Same idea** lists properties that match a
field in meaning. **Only in Wikidata** lists properties with no field here.
**Only here** lists fields with no Wikidata property.

## Model-by-model mapping

### Division ↔ item for an administrative territorial entity

| | |
|---|---|
| Same idea | label → `display_name`; aliases, [P1448](https://www.wikidata.org/wiki/Property:P1448) official name, and [P1813](https://www.wikidata.org/wiki/Property:P1813) short name → `other_names`; [P8651](https://www.wikidata.org/wiki/Property:P8651) Open Civic Data Division ID = `ocdid`; [P17](https://www.wikidata.org/wiki/Property:P17) country → `country`; [P31](https://www.wikidata.org/wiki/Property:P31) instance of (city, county, school district, …) → `classification`, which here is the OCD segment type, with Census subtypes in `identifiers`; [P625](https://www.wikidata.org/wiki/Property:P625) coordinate location → a geometry's `boundary.centroid`; [P3896](https://www.wikidata.org/wiki/Property:P3896) geoshape (a Wikimedia Commons map) → `geometries` (here each geometry is a dated Census boundary); [P2046](https://www.wikidata.org/wiki/Property:P2046) area ≈ the sum of `land_area_m2` and `water_area_m2` over a Division's current geometries (Wikidata gives one total, with a unit, usually km²; 1 km² = 1,000,000 m²); [P1082](https://www.wikidata.org/wiki/Property:P1082) population, with its [P585](https://www.wikidata.org/wiki/Property:P585) point in time qualifier → `metadata.population` (`value`, `asof`); [P571](https://www.wikidata.org/wiki/Property:P571) inception / [P576](https://www.wikidata.org/wiki/Property:P576) dissolved → `valid_from` / `valid_to`; code properties → `identifiers` |
| Areas | [P131](https://www.wikidata.org/wiki/Property:P131) located in the administrative territorial entity, [P150](https://www.wikidata.org/wiki/Property:P150) contains the administrative territorial entity, and [P47](https://www.wikidata.org/wiki/Property:P47) shares border with correspond to `within`, `contains`, and `touches` Relationships. They check Relationships taken from government sources; they are not a source for them. |
| Only in Wikidata | [P36](https://www.wikidata.org/wiki/Property:P36) capital, [P242](https://www.wikidata.org/wiki/Property:P242) locator map image, Wikipedia sitelinks |
| Only here | `jurisdiction_id` (the government is the same item in Wikidata), boundaries versioned by Census series, geometry `boundary.extent`, land and water area separately, `relationships` cited to government sources, `sourcing` |

### Jurisdiction ↔ the place's item, or the government's own item

| | |
|---|---|
| Same idea | [P1448](https://www.wikidata.org/wiki/Property:P1448) official name → `name`; label → `display_name`; aliases → `other_names`; [P856](https://www.wikidata.org/wiki/Property:P856) official website → `url`; [P968](https://www.wikidata.org/wiki/Property:P968) email address, [P1329](https://www.wikidata.org/wiki/Property:P1329) phone number, and [P6375](https://www.wikidata.org/wiki/Property:P6375) street address → `contact_details`; [P194](https://www.wikidata.org/wiki/Property:P194) legislative body, [P208](https://www.wikidata.org/wiki/Property:P208) executive body, and [P209](https://www.wikidata.org/wiki/Property:P209) highest judicial authority → an Organization whose `jurisdiction_id` names this Jurisdiction; [P571](https://www.wikidata.org/wiki/Property:P571) inception / [P576](https://www.wikidata.org/wiki/Property:P576) dissolved → `valid_from` / `valid_to` |
| Heads | [P6](https://www.wikidata.org/wiki/Property:P6) head of government and [P35](https://www.wikidata.org/wiki/Property:P35) head of state name a person; [P1313](https://www.wikidata.org/wiki/Property:P1313) and [P1906](https://www.wikidata.org/wiki/Property:P1906) name the office. Here the office is a Post of one of the Jurisdiction's Organizations, and the person holds it through a Membership. |
| Only in Wikidata | [P36](https://www.wikidata.org/wiki/Property:P36) capital, [P158](https://www.wikidata.org/wiki/Property:P158) seal image, [P94](https://www.wikidata.org/wiki/Property:P94) coat of arms image |
| Only here | `classification`, `administrative_levels`, `feature_flags`, `governing_charter`, `relationships`, `sourcing` |

### Organization ↔ item for a body

| | |
|---|---|
| Same idea | label or [P1448](https://www.wikidata.org/wiki/Property:P1448) official name → `name`; aliases → `other_names`; item description → `description`; [P31](https://www.wikidata.org/wiki/Property:P31) instance of → `classification`; [P1001](https://www.wikidata.org/wiki/Property:P1001) applies to jurisdiction → `jurisdiction_id`; [P749](https://www.wikidata.org/wiki/Property:P749) parent organization or unit → `parent_id`; [P154](https://www.wikidata.org/wiki/Property:P154) logo image → `image`; [P856](https://www.wikidata.org/wiki/Property:P856) official website → `url`; [P1342](https://www.wikidata.org/wiki/Property:P1342) number of seats → `total_seats`; [P1128](https://www.wikidata.org/wiki/Property:P1128) employees → `number_of_employees`; [P571](https://www.wikidata.org/wiki/Property:P571) / [P576](https://www.wikidata.org/wiki/Property:P576) → `valid_from` / `valid_to`; [P463](https://www.wikidata.org/wiki/Property:P463) member of → a `member_of` Relationship |
| Structure | [P355](https://www.wikidata.org/wiki/Property:P355) child organization or unit lists a body's children. Here each child names its parent with `parent_id`. |
| Only in Wikidata | [P2124](https://www.wikidata.org/wiki/Property:P2124) member count (current members, which can be fewer than seats) |
| Only here | `term_rules`, Posts naming it, `legislative_sessions`, Relationship roles other than `member_of` (`legislative_authority`, `funder`, `appointing_authority`, `boundary_authority`), `sourcing` |

### Post ↔ item for a position

| | |
|---|---|
| Same idea | label → `label` and `role`; [P571](https://www.wikidata.org/wiki/Property:P571) inception / [P576](https://www.wikidata.org/wiki/Property:P576) abolished → `valid_from` / `valid_to`; [P1001](https://www.wikidata.org/wiki/Property:P1001) applies to jurisdiction → the Jurisdiction of the Post's Organization |
| Body | Wikidata names the body a position belongs to in more than one way: [P361](https://www.wikidata.org/wiki/Property:P361) part of, or [P2389](https://www.wikidata.org/wiki/Property:P2389) organization directed by the office or position for an executive office, or not at all. Here `organization_id` always names it. |
| Districts | One position item covers every seat of a body. Each holder's [P39](https://www.wikidata.org/wiki/Property:P39) statement carries a [P768](https://www.wikidata.org/wiki/Property:P768) electoral district qualifier naming the district's item. Here each district seat is its own Post, and its `division_id` is the Division that item joins to through P8651. |
| Holders | [P1308](https://www.wikidata.org/wiki/Property:P1308) position holder lists the people. Here each holder has a Membership. |
| Only here | `classification` (district or at-large), `maximum_memberships`, `selection`, `is_partisan`, `concurrent`, `term`, `other_labels` |

### Person ↔ item for a human

| | |
|---|---|
| Same idea | label → `name`; aliases → `other_names`; item description → `summary`; [P735](https://www.wikidata.org/wiki/Property:P735) given name and [P734](https://www.wikidata.org/wiki/Property:P734) family name (items; their labels) → `given_name` / `family_name`; [P1449](https://www.wikidata.org/wiki/Property:P1449) nickname → `nickname`; [P511](https://www.wikidata.org/wiki/Property:P511) honorific prefix / [P1035](https://www.wikidata.org/wiki/Property:P1035) honorific suffix → `honorific_prefix` / `honorific_suffix`; [P21](https://www.wikidata.org/wiki/Property:P21) sex or gender → `gender`; [P569](https://www.wikidata.org/wiki/Property:P569) / [P570](https://www.wikidata.org/wiki/Property:P570) → `birth_date` / `death_date`; [P18](https://www.wikidata.org/wiki/Property:P18) image → `image`; [P856](https://www.wikidata.org/wiki/Property:P856) official website → `links`; [P968](https://www.wikidata.org/wiki/Property:P968) / [P1329](https://www.wikidata.org/wiki/Property:P1329) → `contact_details`; [P1157](https://www.wikidata.org/wiki/Property:P1157) US Congress Bio ID, [P1839](https://www.wikidata.org/wiki/Property:P1839) US Federal Election Commission ID, and [P2390](https://www.wikidata.org/wiki/Property:P2390) Ballotpedia ID → `identifiers` |
| Party | [P102](https://www.wikidata.org/wiki/Property:P102) member of political party is a statement on the person. Here party is the `on_behalf_of_id` of a Membership. |
| Only in Wikidata | Education, occupation, family, and the many other facts Wikidata keeps about people |
| Only here | `legal_name`, `id_state`, `id_disambiguator` (together the basis of the Person ID), `sort_name`, `pronouns`, `biography` |

### Membership ↔ a P39 position held statement

| | |
|---|---|
| Same idea | the statement's position, with its [P768](https://www.wikidata.org/wiki/Property:P768) electoral district qualifier → `post_id` (the Post for that district); [P580](https://www.wikidata.org/wiki/Property:P580) start time / [P582](https://www.wikidata.org/wiki/Property:P582) end time → `valid_from` / `valid_to`; a [P102](https://www.wikidata.org/wiki/Property:P102) qualifier → `on_behalf_of_id`; [P1534](https://www.wikidata.org/wiki/Property:P1534) end cause → `end_reason` |
| Only in Wikidata | [P1365](https://www.wikidata.org/wiki/Property:P1365) replaces / [P1366](https://www.wikidata.org/wiki/Property:P1366) replaced by (here the predecessor and successor are the Post's other Memberships), [P2715](https://www.wikidata.org/wiki/Property:P2715) elected in (here a Candidacy in that Election), [P2937](https://www.wikidata.org/wiki/Property:P2937) legislative term |
| Only here | `organization_id` for a membership with no Post, `role`, `label`, `contact_details`, `links` |

### LegislativeSession ↔ item for a legislative term

| | |
|---|---|
| Same idea | label → `name`; [P1545](https://www.wikidata.org/wiki/Property:P1545) series ordinal → `identifier`; [P580](https://www.wikidata.org/wiki/Property:P580) / [P582](https://www.wikidata.org/wiki/Property:P582) → `start_date` / `end_date` |
| Only here | `classification` (regular or special session) |

### Election models ↔ items for elections

| | |
|---|---|
| Election | label → `name`; [P585](https://www.wikidata.org/wiki/Property:P585) point in time → `date`; [P1001](https://www.wikidata.org/wiki/Property:P1001) applies to jurisdiction → `division_id` (the Jurisdiction's Division) |
| CandidateContest | [P541](https://www.wikidata.org/wiki/Property:P541) office contested → `posts` |
| Candidacy | [P726](https://www.wikidata.org/wiki/Property:P726) candidate → `person_id`; a [P102](https://www.wikidata.org/wiki/Property:P102) qualifier → `party_id` |
| ContestResult | [P1111](https://www.wikidata.org/wiki/Property:P1111) votes received, a qualifier on each candidate → `selections`; [P991](https://www.wikidata.org/wiki/Property:P991) successful candidate → the winning Candidacies |
| Only here | Contest types beyond candidate contests, ballot order and titles, vote variation, results reporting status |

### Identifiers

The Wikidata item itself is the identifier entry authority `wikidata`,
id_type `qid` (value `Q16559`). Each external-id property becomes the
identifier entry below on the model shown.

| Wikidata property | Identifier (authority, id_type) | Model |
|---|---|---|
| [P8651](https://www.wikidata.org/wiki/Property:P8651) Open Civic Data Division ID | the Division's `ocdid` | Division |
| [P5087](https://www.wikidata.org/wiki/Property:P5087) FIPS 5-2 numeric code (US states) | `census`, `statefp` | Division (state) |
| [P882](https://www.wikidata.org/wiki/Property:P882) FIPS 6-4 ID | `census`, `geoid` (state and county code) | Division (county) |
| [P774](https://www.wikidata.org/wiki/Property:P774) FIPS 55-3 (locations in the US) | `census`, `placefp` or `cousubfp` | Division (place, county subdivision) |
| [P590](https://www.wikidata.org/wiki/Property:P590) GNIS Feature ID | `usgs`, `gnis` (padded with zeros to 8 digits) | Division |
| [P2483](https://www.wikidata.org/wiki/Property:P2483) NCES district ID | `nces`, `lea` | Division (school district) |
| [P1157](https://www.wikidata.org/wiki/Property:P1157) US Congress Bio ID | `bioguide`, `person` | Person |
| [P1839](https://www.wikidata.org/wiki/Property:P1839) US Federal Election Commission ID | `fec`, `candidate` | Person |
| [P2390](https://www.wikidata.org/wiki/Property:P2390) Ballotpedia ID | `ballotpedia`, `page` | Person, Organization, Jurisdiction |

FIPS 55-3 was withdrawn as a standard; its place and county subdivision
codes live on as the Census `placefp` and `cousubfp` codes, which are
unique only within a state.

### Shared building blocks

| Model | Wikidata |
|---|---|
| Source / Sourcing | A statement's reference: [P248](https://www.wikidata.org/wiki/Property:P248) stated in (an item for the publication) → `source_name` and `dataset`; [P854](https://www.wikidata.org/wiki/Property:P854) reference URL → `source_url`; [P577](https://www.wikidata.org/wiki/Property:P577) publication date → `publication_date`; [P813](https://www.wikidata.org/wiki/Property:P813) retrieved → `retrieval_date`. A value taken from Wikidata itself is cited to the item's URL, with the date it was read. |
| Identifier | External-id properties; see [Identifiers](#identifiers) |
| ContactDetail | [P968](https://www.wikidata.org/wiki/Property:P968) email address, [P1329](https://www.wikidata.org/wiki/Property:P1329) phone number, [P6375](https://www.wikidata.org/wiki/Property:P6375) street address |
| Link | [P856](https://www.wikidata.org/wiki/Property:P856) official website |
| Image | [P18](https://www.wikidata.org/wiki/Property:P18), [P154](https://www.wikidata.org/wiki/Property:P154), [P158](https://www.wikidata.org/wiki/Property:P158), and [P94](https://www.wikidata.org/wiki/Property:P94) name a Wikimedia Commons file → `url`. Its `license`, `license_url`, `copyright_holder`, and `credit` come from the Commons file page, not from Wikidata. |
| Validity dates | [P580](https://www.wikidata.org/wiki/Property:P580) start time / [P582](https://www.wikidata.org/wiki/Property:P582) end time qualifiers, and [P571](https://www.wikidata.org/wiki/Property:P571) / [P576](https://www.wikidata.org/wiki/Property:P576) on items, → `valid_from` / `valid_to` |
| Record timestamps | Wikidata keeps each item's revision history, not timestamps per statement. `accurate_asof`, `created_at`, `updated_at`, and `deleted_at` are only here. |
| Review | No equivalent. Wikidata's ranks and its constraint reports are the nearest. |

## No Wikidata equivalent

Jurisdiction `feature_flags` and `administrative_levels`, Post
`classification`, `maximum_memberships`, and `term`, Relationship roles
between governments and bodies, Review, and the election models beyond
candidate contests (ballot measures, retention and party contests, detailed
results reporting).

## Not modeled here

- **Capital** ([P36](https://www.wikidata.org/wiki/Property:P36)).
- **A government's seal or coat of arms**
  ([P158](https://www.wikidata.org/wiki/Property:P158),
  [P94](https://www.wikidata.org/wiki/Property:P94)). Organization has an
  `image`; Jurisdiction does not.
- **Wikipedia pages.** An item's sitelinks name its Wikipedia articles. No
  field holds them; `metadata` accepts extra keys.
- **Predecessors and successors** in an office
  ([P1365](https://www.wikidata.org/wiki/Property:P1365),
  [P1366](https://www.wikidata.org/wiki/Property:P1366)), which here are read
  from the order of a Post's Memberships.
- **Member count** ([P2124](https://www.wikidata.org/wiki/Property:P2124)).
