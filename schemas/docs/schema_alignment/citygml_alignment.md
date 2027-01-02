# CityGML and CityJSON Alignment

How the `civic_schemas` models map to **OGC CityGML 3.0**, the standard for
3D city models, and **CityJSON 2.0**, its JSON encoding. Cities and national
mapping agencies use CityGML to publish buildings, roads, land use,
vegetation, water, and terrain. The models and the fields that link them are
mapped in [How the models relate](../model_relationships.md).

Compared against:
- [OGC City Geography Markup Language (CityGML) 3.0 Conceptual Model](https://docs.ogc.org/is/20-010/20-010.html)
  (OGC 20-010, version 3.0.0, 2021-09-13), chiefly the Core, Generics,
  CityObjectGroup, LandUse, Versioning, and Dynamizer modules.
- [CityJSON Specifications 2.0.1](https://www.cityjson.org/specs/2.0.1/)
  (2024-04-11), which implements a subset of the CityGML 3.0 model.

## Summary

- **No administrative areas.** CityGML models physical city objects and
  has no class for a municipality, district, or government. The closest is
  a *logical space*, which the standard defines as a space "defined
  according to thematic considerations", and gives as an example "city
  districts which are bounded by virtual vertically extruded administrative
  boundaries". A Division exports as a `GenericLogicalSpace` (CityJSON:
  `GenericCityObject`) or as a `CityObjectGroup` of the city objects in it.
- **Geometry is stored, not referenced.** A CityGML object carries its
  geometry, in 3D and in the model's coordinate reference system. A
  Division here carries its boundary's centroid and bounding box (in
  longitude and latitude) and a URL to retrieve the boundary.
- **Two timelines.** CityGML 3.0 gives every feature real-world time
  (`validFrom` / `validTo`) and database time (`creationDate` /
  `terminationDate`). Real-world time is `valid_from` / `valid_to` here;
  database time is `created_at` / `deleted_at`. CityJSON core has neither.
- **Versions.** CityGML's Versioning module holds several versions of a
  feature in one model, linked by version transitions with a reason. Here a
  Division keeps one record, and a redrawn boundary is a new `Geometry` with
  its own validity window.
- **Identifiers.** A CityGML feature has a document-local `featureID` and an
  optional global `identifier`. References to other systems are
  `ExternalReference`s made of URIs. Here `id` is a global UUID, `ocdid` is
  the Open Civic Data ID, and `identifiers` holds other systems' ids as
  authority, id type, and value.

Legend for the tables below. **Same idea** lists attributes that match in
meaning, possibly under another name. **Only in CityGML** is what
`civic_schemas` does not model. **Only here** is what CityGML does not have.

## Model-by-model mapping

### Division ↔ `GenericLogicalSpace` or `CityObjectGroup`

| | |
|---|---|
| Same idea | `id` ≈ `identifier` (global; CityJSON: the City Object's key); `display_name` and `other_names` = `name` (a list in CityGML); `classification` ≈ `class` (a code list each model defines); `valid_from` / `valid_to` = `validFrom` / `validTo`; `ocdid` and `identifiers` = `externalReference`s; `geometries` ≈ `lod0MultiSurface` (the area at Level of Detail 0); `geometries[].boundary.extent` ≈ CityJSON `geographicalExtent`; a `within` relationship ≈ membership in the containing Division's group (`groupMember`; CityJSON `children`), or `relatedTo` with a CityObjectRelation |
| Geometry | A Geometry here is a reference: centroid, extent, a retrieval URL, its source, and its own validity window. CityGML stores the surface itself. CityJSON's `geographicalExtent` is six numbers (minimum and maximum x, y, z) in the file's coordinate reference system; an Extent here is four (west, south, east, north) in longitude and latitude. |
| Only in CityGML | 3D geometry at Levels of Detail 0 to 3; `function` and `usage` code lists; `relativeToTerrain`; `appearance`; `generalizesTo` (the same object at a coarser Level of Detail); a group's member roles (CityJSON `children_roles`) |
| Only here | `jurisdiction_id`, `metadata.population`, `contains` / `overlaps` / `touches` / `equals` relationships between areas, a separate validity window for each geometry, `sourcing` |

### Jurisdiction, Organization, Post, Person, Membership ↔ none

CityGML has no governments, bodies, seats, or people. A city model's
publisher appears only in its metadata (see Source below).

### LegislativeSession, Elections, Proceedings ↔ none

### Shared building blocks

| Model | CityGML / CityJSON |
|---|---|
| Identifier | `ExternalReference`: `targetResource` (a URI to the object in the other system, required), `informationSystem` (a URI for the system), `relationType` (a URI qualifying the link, for example OWL `sameAs`). An Identifier here is `authority`, `id_type`, and `value`, not URIs: `authority` ≈ `informationSystem`, `value` ≈ `targetResource`. A mapper builds the URIs. CityJSON core has no external references; a file carries them in `attributes` or through an Extension. |
| ContactDetail (address) | `Address`: an OASIS xAL address with an optional MultiPoint locating it (CityJSON: `address`, on buildings and bridges only). A ContactDetail address here is one line of text. |
| Source / Sourcing | None per object. CityJSON `metadata` describes the whole file: `title` ≈ `source_name`; `identifier` ≈ `dataset`; `referenceDate` ≈ `publication_date`; `pointOfContact` (name, email, role, organization, website) is the publisher. |
| Record timestamps | `created_at` = `creationDate` ("the date at which a CityGML feature was added to the CityModel"); `deleted_at` = `terminationDate` (removed from the model). Only here: `updated_at`, `accurate_asof`. |
| Validity window | `valid_from` / `valid_to` = `validFrom` / `validTo` ("started to exist in the real world" / "ended to exist"). |
| Metadata | Generic attributes (CityGML `genericAttribute`; CityJSON `attributes`) hold any extra values, as `metadata` does here. A Dynamizer replaces an attribute's value with a time series; here a value such as population carries one as-of date. |

## Linking a city model to Divisions

A city model's objects (buildings, parcels, roads) are not records here.
To say which Division an object belongs to, the city model gives the object
an `ExternalReference` whose `targetResource` is the Division's OCD ID or
`id`, or makes the object a member of a `CityObjectGroup` that stands for
the Division. A relationship between two Divisions comes from a government
source that links them by identifier, never from comparing their
geometries, so a city model's geometry can check a Division's boundary but
does not change its relationships.

## No CityGML equivalent

Jurisdiction, Organization, Post, Person, Membership, LegislativeSession,
the election models, Event, Motion, VoteEvent, Vote, Speech, Review.

## Not modeled here

- City objects: buildings, bridges, tunnels, roads and railways, vegetation,
  water bodies, terrain, city furniture, and land use (`LandUse` is an area
  of land cover or land use, not an administrative area).
- 3D geometry, Levels of Detail, textures and materials.
- Several versions of one feature in one model, and the transitions between
  them (Versioning).
- Time series that override attribute values (Dynamizer).
- Application Domain Extensions (ADEs) and CityJSON Extensions.
