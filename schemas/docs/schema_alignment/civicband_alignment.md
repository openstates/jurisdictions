# Civic Band Alignment

How the `civic_schemas` models map to **Civic Band**, an archive of local
government meeting agendas and minutes, plus campaign finance data, for
over a thousand cities, counties, school districts, and special districts
in the United States and Canada. Civic Band downloads each government's
published PDFs, reads their text with OCR, and serves each government as its
own [Datasette](https://datasette.io/) site at `<slug>.<state>.civic.band`.
The models and the fields that link them are mapped in [How the models relate](../model_relationships.md).

Compared against Civic Band's site directory and meeting tables as defined
in its source code:
[civicband/clerk](https://github.com/civicband/clerk) (the `sites` table and
the per-site `minutes` and `agendas` tables) and
[civicband/corkboard](https://github.com/civicband/corkboard) (the
civic.band site). Data access: [civic.band/researchers](https://civic.band/researchers).

## Summary

- **Two kinds of data.** A directory of sites, one per government, and on
  each site the pages of its meeting documents. A site is a Jurisdiction
  here; a meeting is an Event.
- **No shared identifiers.** Civic Band carries no OCD IDs, FIPS codes, or
  other government identifiers. A site joins a Jurisdiction by its state,
  name, and kind, checked against its map point (see
  [Joining a site to a Jurisdiction](#joining-a-site-to-a-jurisdiction)).
- **The site is the identifier.** A site's subdomain is stable and unique,
  so it becomes an identifier entry on the Jurisdiction: authority
  `civicband`, id type `site`, value the subdomain without `.civic.band`
  (for example `alameda.ca`).
- **Pages, not records.** Civic Band stores one row per page of a document,
  with its OCR text and a scan image. A meeting is the set of pages that
  share a body name and a date; it has no row or id of its own.
- **Body names are folder names.** A page's `meeting` value is the name of
  the body as Civic Band's fetcher saved it (for example `CityCouncil`), not
  a link to a record of the body.
- **Free-text kinds.** A site's `kind` is free text (`city`, `county`,
  `school_district`, `Water_District`, and dozens of special-district
  kinds), not a code list.
- **Provenance.** A page's source is the PDF the government published. The
  page tables store the page's scan image and OCR text, not the PDF's URL.

Legend for the tables below. **Same idea** lists fields that match in
meaning, possibly under another name. **Only in Civic Band** is what
`civic_schemas` does not model. **Only here** is what Civic Band does not
have.

## Model-by-model mapping

### Division ↔ none

Civic Band has no areas. A site's `lat` / `lng` is one map point for the
government, which can confirm which Division a site belongs to but does not
describe the Division.

### Jurisdiction ↔ site (`sites` table)

| | |
|---|---|
| Same idea | `name` ≈ `name` (Civic Band's display name, e.g. "Alameda" or "Citrus County"); `classification` ≈ `kind` (see below); the state in the OCD ID ≈ `state`; `identifiers` ∋ `subdomain`; `urls` ∋ the site URL, with `url_type` `meetings` |
| `kind` | `city`, `town`, `village`, `borough`, `county`, and `parish` → `government`; `school_district` → `school_system`; `transit_agency` and `transit_district` → `transit_authority`; water, fire, sanitation, park, library, port, and other district kinds → `special_purpose_district`. Kinds for bodies that are not governments (for example `planning_commission`, `senate`, `health_department`) are Organizations within a Jurisdiction, not Jurisdictions. Civic Band's kinds vary in case and spelling, so a mapper normalizes them before matching. |
| Only in Civic Band | `pages` (page count), `start_year` (earliest year archived), `lat` / `lng`, `scraper` (which fetcher reads the government's site), `has_finance_data` and the `finance_*` coverage fields, `extra`, and pipeline state (`current_stage`, fetch and OCR counters, errors) |
| Only here | `ocdid`, `administrative_levels`, `organizations`, `contact_details`, `url` (the government's own site), `governing_charter`, `relationships`, `sourcing` |

### Organization ↔ the page `meeting` value

| | |
|---|---|
| Same idea | `name` ≈ the body name in a page's `meeting` value (e.g. `CityCouncil` → "City Council"; `PlanningCommission` → "Planning Commission") |
| Only here | Everything else: Civic Band records a body only as the name on its meeting pages. |

### Post, Person, Membership ↔ none

Civic Band does not list officials or seats. The `entities_json` column on
each page holds people, organizations, and places named on the page, and is
empty in the current pipeline.

### LegislativeSession ↔ none

### Event ↔ a meeting (pages sharing `meeting` and `date`)

| | |
|---|---|
| Same idea | `organizer.organization_id` ≈ the body in `meeting`; `start_date` ≈ `date` (a date with no time) |
| Only in Civic Band | The OCR text and scan image of every page of the agenda and the minutes (`minutes` and `agendas` tables: `text`, `page`, `page_image`); `content_hash` |
| Only here | `id` (Civic Band has no meeting id; a page `id` hashes the document kind, body, date, page number, and site), `name`, `description`, `classification`, `end_date`, `location`, `virtual_locations`, `url`, `status`, `recordings`, `relationships` |

### Motion, VoteEvent, Vote, Speech ↔ none

The `votes_json` column on each page holds votes found on the page and is
empty in the current pipeline. A vote recorded in minutes is text on a page.

### Elections ↔ none

Civic Band's campaign finance data has no equivalent here.

### Shared building blocks

| Model | Civic Band |
|---|---|
| Identifier | Site `subdomain`; page `id` (a 20-character hash that includes the site, so unique across sites). |
| Link | The site URL; page URLs `https://<subdomain>.civic.band/meetings/<table>/<id>`. |
| Source / Sourcing | None per page. A record built from Civic Band cites the site or page URL. |
| Record timestamps | None. A site's `updated_at` is when Civic Band's pipeline last ran for it, not when the government's data changed. |

## Joining a site to a Jurisdiction

Civic Band has no government identifiers, so a site is matched to a
Jurisdiction by:

1. **State.** `state` (two-letter postal code) matches the `state:` segment
   of the Jurisdiction's OCD ID. Canadian sites (`country` other than US)
   have no Jurisdiction here.
2. **Kind.** `kind`, normalized as above, matches the Jurisdiction's
   `classification`.
3. **Name.** `name`, compared with the Jurisdiction's `name`,
   `display_name`, and `other_names` after removing kind words ("County",
   "City of", "Unified School District").
4. **Check.** The site's `lat` / `lng` lies in the Jurisdiction's Division.
   This confirms a match; it never makes one.

A match is recorded as the `civicband` / `site` identifier on the
Jurisdiction, cited to the Civic Band site directory. Sites that match no
Jurisdiction, or more than one, are left unmatched. Civic Band sometimes
has two sites for one government (for example, two spellings of a county
name); both identifiers go on the one Jurisdiction.

## No Civic Band equivalent

Division, Post, Person, Membership, LegislativeSession, Motion, VoteEvent,
Vote, Speech, Election and the other election models, Relationship, Review,
Metadata.

## Not modeled here

- Meeting document text and page images (agendas and minutes).
- Campaign finance data.
- Civic Band's archive coverage (`pages`, `start_year`) and pipeline state.
