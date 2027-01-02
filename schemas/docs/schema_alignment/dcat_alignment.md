# DCAT and DCAT-US Alignment

How the `civic_schemas` models map to the **W3C Data Catalog Vocabulary
(DCAT)** and **DCAT-US**, its U.S. federal profile, used by data.gov and
federal agency data catalogs to describe datasets: who publishes them,
where to get them, which release, and under what license. DCAT describes
datasets, not the records in them, so the mapping is mostly about
provenance (`Source` and `Sourcing`) and about describing the data these
models hold. The models and the fields that link them are mapped in [How the models relate](../model_relationships.md).

Compared against:
- [Data Catalog Vocabulary (DCAT) Version 3](https://www.w3.org/TR/vocab-dcat-3/),
  W3C Recommendation, 22 August 2024. Namespace `http://www.w3.org/ns/dcat#`,
  prefix `dcat:`; DCAT reuses Dublin Core terms (`dct:`), PROV-O, vCard,
  and FOAF.
- [DCAT-US v3.0](https://resources.data.gov/resources/dcat-us3/), the
  federal application profile of DCAT 3, and its
  [JSON Schema](https://github.com/GSA/dcat-us). It replaces
  [DCAT-US v1.1](https://resources.data.gov/resources/dcat-us/) (the
  Project Open Data metadata schema), which is noted where it differs.

## Summary

- **A Source is a cited dataset.** A Source names a provider, a dataset,
  and a release, and how it was retrieved. In DCAT that is a `dcat:Dataset`
  (the release), its `dct:publisher`, and a `dcat:Distribution` (where it
  was downloaded). A series of releases, such as yearly TIGER/Line files,
  is a `dcat:DatasetSeries`.
- **Citations are per field here.** `Sourcing` says which source supports
  which field of a record. DCAT describes whole datasets and has no
  field-level citation; PROV-O, which DCAT uses, can carry one
  (`prov:wasDerivedFrom`).
- **Observation time and real-world time.** A Source's dates are when the
  release was published and retrieved. DCAT's `dct:issued` and
  `dct:modified` are publication dates too. Real-world dates (`valid_from`
  / `valid_to`) belong to records here and are `dct:temporal` (temporal
  coverage) when the records are described as a dataset.
- **Places.** A Division's boundary reference (centroid and bounding box)
  matches DCAT's `dct:Location` with `dcat:centroid` and `dcat:bbox`, so a
  Division can be the spatial coverage of a dataset.
- **Agents.** A Source's provider is a name here. When the provider is a
  government or body with a record, that Jurisdiction or Organization is
  the DCAT publisher.

Legend for the tables below. **Same idea** lists fields that match in
meaning, possibly under another name. **Only in DCAT** is what
`civic_schemas` does not model. **Only here** is what DCAT does not have.

## Model-by-model mapping

### Source ↔ `dcat:Dataset` with its `dcat:Distribution`

| | |
|---|---|
| Same idea | `dataset` ≈ `dct:title` of the Dataset; `source_name` ≈ `dct:publisher` (a name here; an agent in DCAT), or the catalog the dataset is listed in when the name is a portal (e.g. "City of Seattle Open Data Portal"); `release` = `dcat:version` (new in DCAT 3: "the version indicator (name or identifier) of a resource"); `publication_date` = `dct:issued` ("date of formal issuance"); `source_url` = the Distribution's `dcat:downloadURL` or `dcat:accessURL`, or the Dataset's `dcat:landingPage`; `source_description` ≈ DCAT-US `provenance` (a statement of how the data came about); `license` and `license_url` = `dct:license` (a `dct:LicenseDocument`: the license's IRI, from `license_url` or the SPDX license IRI for an SPDX `license`); `credit` ≈ `dct:rights` (a statement of the rights holder's terms) |
| Releases | A dataset published repeatedly is a `dcat:DatasetSeries`; each release is a `dcat:Dataset` with `dcat:inSeries` and its `dcat:version`, ordered by `dcat:prev`. A Source names one release. |
| Identity | A Source's `node_id` (from `source_name`, `dataset`, `release`, `source_url`) identifies one release of one dataset, as a versioned `dcat:Dataset` does. Exported as `urn:uuid:<node_id>`. |
| Only in DCAT | `dct:description`, `dcat:keyword`, `dcat:theme`, `dct:accessRights`, `dcat:contactPoint`, `dct:spatial` and `dct:temporal` coverage, `dct:accrualPeriodicity`, `dct:conformsTo`, `dct:modified`; on a Distribution, `dcat:mediaType`, `dct:format`, `dcat:byteSize`, `spdx:checksum` |
| Only here | `retrieval_date` (when this copy was fetched; DCAT describes the dataset, not one retrieval of it), `source_type` (how the value was collected: AI, human research, or a program) |

### Sourcing ↔ none

`Sourcing` maps a record's field paths to the Sources that support them.
DCAT has no field-level citation. In RDF, each cited field can be a PROV
derivation: the record `prov:wasDerivedFrom` the Source's Dataset, with a
qualified derivation naming the field.

### Division ↔ `dct:Location`

| | |
|---|---|
| Same idea | `display_name` ≈ the Location's label; `geometries[].boundary.centroid` = `dcat:centroid`; `geometries[].boundary.extent` = `dcat:bbox`; `geometries[].url` ≈ a link to the full geometry (`locn:geometry` holds the geometry itself) |
| Use | A dataset about a Division has the Division as its `dct:spatial` coverage. DCAT-US v3.0 has a `Location` class for this. |
| Encoding | DCAT leaves the literal's encoding open and gives WKT as an example. A centroid here is a GeoJSON position; an Extent is `[west, south, east, north]`. |
| Only here | Everything else on a Division: `ocdid`, `classification`, `jurisdiction_id`, relationships, validity dates, `sourcing` |

### Jurisdiction, Organization ↔ `foaf:Agent` (as publisher)

A government or body that publishes a dataset is its `dct:publisher` (or a
`prov:qualifiedAttribution` with a role). When a Source's provider has a
Jurisdiction or Organization record, the export uses that record's IRI as
the publisher, with `name` = `foaf:name` and `contact_details` ≈ the
dataset's `dcat:contactPoint` (vCard). DCAT-US v1.1's `publisher` has
`subOrganizationOf`, which is `parent_id` here.

### Person, Membership, Post, LegislativeSession, Elections, Proceedings ↔ none

DCAT describes datasets, not their content. A Person can be a dataset's
`dct:creator` or `dcat:contactPoint`.

### Shared building blocks

| Model | DCAT / DCAT-US |
|---|---|
| Identifier | `dct:identifier` is one literal. DCAT-US v3.0 `otherIdentifier` is an `adms:Identifier`: `notation` = `value`; `schemaAgency` ("the name of the agency that issued the identifier") = `authority`; there is no slot for `id_type`, which a mapper puts in the identifier's type. |
| ContactDetail | `dcat:contactPoint` is a vCard (DCAT-US v1.1 requires `fn` and `hasEmail`). |
| Link | `dcat:landingPage`, `foaf:page`. |
| Record timestamps | When records are described as a dataset: `dct:issued` ≈ the earliest `created_at`; `dct:modified` ≈ the latest `updated_at` ("most recent date on which the resource was changed"). `accurate_asof` (last checked and found correct) has no DCAT equivalent. |
| Validity window | `dct:temporal`, a `dct:PeriodOfTime` with `dcat:startDate` / `dcat:endDate`, for the period a dataset's records cover. |
| Review | None. DCAT-US v3.0 `hasQualityMeasurement` records quality metrics for a whole dataset. |

## Describing these records as a DCAT dataset

A set of records (for example one state's Divisions and Jurisdictions)
described as a `dcat:Dataset`:

| DCAT / DCAT-US v3.0 | From |
|---|---|
| `title`, `description` (both required in DCAT-US v3.0) | Written for the set, e.g. "Texas local government Divisions and Jurisdictions" |
| `identifier` (required) | A stable IRI for the set |
| `contactPoint` (required) | The publisher's contact |
| `publisher` | The organization that publishes the records |
| `spatial` | The broadest Division covered, as a `dct:Location` with its centroid and bounding box |
| `temporal` | The earliest `valid_from` to the latest `valid_to` among the records |
| `issued`, `modified` | The earliest `created_at`; the latest `updated_at` |
| `version` | The release of the records, e.g. a git tag |
| `conformsTo` | The `civic_schemas` version the records validate against |
| `distribution` | Each published file, with its `downloadURL` and `mediaType` (e.g. `application/yaml`) |
| `source` / `wasGeneratedBy` | The Sources the records cite |

## No DCAT equivalent

Person (except as creator or contact), Post, Membership,
LegislativeSession, the election models, Event, Motion, VoteEvent, Vote,
Speech, Relationship, Review, Metadata.

## Not modeled here

- Access restrictions on a Source.
- A Source's media type, format, size, and checksum.
- Keywords, themes, and update frequency of a cited dataset.
- Data services (APIs) as their own resources (`dcat:DataService`).
- DCAT-US v1.1 federal fields: `bureauCode`, `programCode`, `accessLevel`,
  `primaryITInvestmentUII`, `systemOfRecords` (not in v3.0 core).
