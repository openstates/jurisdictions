# Identifier Schemes Alignment

Which `identifiers` entries three published U.S. identifier schemes
become, on which models, and how to join on them: **USGS GNIS** feature
ids, **FEC** committee and candidate ids, and **ISO 3166-2** subdivision
codes. These are not record schemas, so there are no field tables; each
section gives the entry's `authority` and `id_type`, the form of its
`value`, and the joins it supports. How `identifiers` work is described in
[Identity: `identifiers`](../how_to_use_this_package.md#identity-identifiers).

Compared against:
- [Geographic Names Information System (GNIS)](https://www.usgs.gov/tools/geographic-names-information-system-gnis),
  U.S. Geological Survey, with the
  [Domestic Names](https://www.usgs.gov/us-board-on-geographic-names/domestic-names)
  and [feature class](https://www.usgs.gov/us-board-on-geographic-names/gnis-domestic-names-feature-classes)
  pages, and the Census Bureau's
  [ANSI codes](https://www.census.gov/library/reference/code-lists/ansi.html)
  page.
- The Federal Election Commission's
  [committee master file](https://www.fec.gov/campaign-finance-data/committee-master-file-description/)
  and [candidate master file](https://www.fec.gov/campaign-finance-data/candidate-master-file-description/)
  descriptions, and the [OpenFEC API](https://api.open.fec.gov/developers/).
- [ISO 3166-2:US](https://www.iso.org/obp/ui/#iso:code:3166:US), the
  subdivision codes for the United States.

## Summary

| Scheme | Identifier (authority, id_type) | Model | Value |
|---|---|---|---|
| GNIS feature id | `usgs`, `gnis` | Division | 8-digit text with leading zeros, e.g. `02411856` |
| FEC committee id | `fec`, `committee` | Organization | 9 characters as published, e.g. `C00100005` |
| FEC candidate id | `fec`, `candidate` | Person; Candidacy | 9 characters as published, e.g. `H8VA01233` |
| ISO 3166-2 code | `iso`, `3166_2` | Division (state, district, territory) | Uppercase with the `US-` prefix, e.g. `US-CA` |

- **Values are text, never numbers**, so leading zeros survive. Where one
  id is published in two forms, the entry uses the fixed-width form: GNIS
  ids are stored as 8 digits with leading zeros, as the Census Bureau
  publishes them, and an unpadded id from another source is padded to 8
  digits before it is stored or compared (see below).
- **One entry per id.** A record that has several ids of one kind (a
  Person with FEC candidate ids for two offices) has one entry for each;
  `identifiers.get_all("candidate", authority="fec")` returns them all.
- **The entry goes on the record the id names.** A GNIS feature is an
  area, so its id goes on the Division, not on the Jurisdiction that
  governs it. An FEC committee is an organization; an FEC candidate id
  names a person running for one office.

## USGS GNIS feature ids

GNIS is the federal register of geographic names. Its codes "are American
National Standards Institute standards as specified in ANSI INCITS
446-2008". GNIS holds "civil, census, and military features that are
maintained via an agreement between the Census Bureau and USGS"; its Civil
class is "a political division formed for administrative purposes"
(counties, incorporated places, minor civil divisions), and CDPs are in its
Census class.

| | |
|---|---|
| Entry | authority `usgs`, id_type `gnis` |
| Model | Division: states, counties, county subdivisions, places (incorporated places and CDPs), and consolidated cities |
| Value | Text of exactly 8 digits, with leading zeros: `02411856` for Seattle. Never store it as an integer, which drops the zeros. |
| Census form | The Census Bureau calls these the National Standards (NS) codes: "GNIS codes, referred to as the National Standards (NS) codes, were established by the United States Geological Survey". TIGER/Line publishes them as 8-character values with leading zeros in `STATENS`, `COUNTYNS`, `COUSUBNS`, `PLACENS`, and `CONCTYNS` (Seattle's `PLACENS` is `02411856`). Store them as read. |
| Other forms | Wikidata and the GNIS downloads write the same id without leading zeros (`2411856`). Pad such a value with zeros to 8 digits before storing or comparing it. |
| Not GNIS | `PLACEFP` and `COUSUBFP` are FIPS (INCITS) codes, not GNIS ids; they are `census` entries (`placefp`, `cousubfp`). TIGER/Line school district files carry no NS code. |
| Joining | Wikidata ([P590](https://www.wikidata.org/wiki/Property:P590)) and the GNIS downloads use the same id. GNIS can hold more than one feature for one community: its Civil feature (the government's area) and a Populated Place feature, and a Wikidata item for a city can list both ids. Only the Civil (or, for a CDP, the Census) feature is the Division: it is the one whose id matches the Census NS code. Seattle's Wikidata item lists `2411856`, which padded to `02411856` matches its `PLACENS`, and `1512650`, which does not. |

## FEC committee and candidate ids

The FEC assigns ids to the federal candidates and the committees it
regulates. Both are "a 9-character alpha-numeric code". Treat them as
opaque: the office, state, and district a candidate runs in are separate
fields in FEC data (`CAND_OFFICE`, `CAND_OFFICE_ST`,
`CAND_OFFICE_DISTRICT`), not something to parse from the id.

| | |
|---|---|
| Committee entry | authority `fec`, id_type `committee`, on the Organization for the committee: a party committee (classification `party`) or a campaign committee or PAC recorded as an Organization. "Committee IDs are unique and an ID for a specific committee always remains the same." |
| Candidate entry | authority `fec`, id_type `candidate`, on the Person. A candidate id "remains the same across election cycles as long as the candidate is running for the same office", so a Person who has run for two federal offices can have two entries. A Candidacy in a federal contest can carry the one id that applies to that office. |
| Joining | OpenFEC API paths take these ids (`/candidate/{candidate_id}/`, `/committee/{committee_id}/`), and Wikidata's [P1839](https://www.wikidata.org/wiki/Property:P1839) holds candidate ids. |
| Scope | Federal offices only (President, Senate, House). State and local candidates and committees are registered with state and local agencies, whose ids use those agencies as the authority. |

## ISO 3166-2 subdivision codes

ISO 3166-2:US codes the 50 states, the District of Columbia (category
"district"), and six outlying areas: American Samoa, Guam, the Northern
Mariana Islands, Puerto Rico, the U.S. Minor Outlying Islands, and the
U.S. Virgin Islands. Each code is `US-` followed by the postal
abbreviation, except `US-UM`: the Minor Outlying Islands have no postal
abbreviation.

| | |
|---|---|
| Entry | authority `iso`, id_type `3166_2` |
| Model | Division: a state, the District of Columbia, or a territory |
| Value | Uppercase, with the prefix: `US-CA`, `US-DC`, `US-PR` |
| From the OCD ID | The code is the uppercased `state`, `district`, or `territory` segment of the Division's `ocdid` with `US-` before it: `ocd-division/country:us/state:ca` is `US-CA`, `ocd-division/country:us/district:dc` is `US-DC`, `ocd-division/country:us/territory:pr` is `US-PR`. A Division with an `ocdid` does not need the entry; a mapper derives it. |
| Not in OCD | Open Civic Data has no id for the U.S. Minor Outlying Islands (`US-UM`). Its historical territories (Dakota Territory, Orleans Territory, the Philippine Islands) have no ISO 3166-2 code. |
| `country` | A Division's `country` is the ISO 3166-1 alpha-2 code in lowercase. The outlying areas also have their own ISO 3166-1 codes (`AS`, `GU`, `MP`, `PR`, `UM`, `VI`), but OCD places them under `country:us`, so their Divisions have `country` `us`. |
| Census | The Census Bureau's `STUSPS` (the state file's postal abbreviation) is the part after `US-`. |

## Not modeled here

- GNIS feature classes other than Civil and Census (streams, summits,
  populated places as communities), and GNIS names history.
- The link between an FEC candidate and their committees (principal
  campaign committee, authorized committees), and committee types and
  designations.
- ISO 3166-2 codes below the state level; ISO does not code U.S. counties
  or places.
