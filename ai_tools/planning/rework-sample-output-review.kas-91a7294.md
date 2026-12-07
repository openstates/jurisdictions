
DIVISIONS
Structural issues: 

- id: PASS
- ocdid: PASS
- country: PASS
- display_name: PASS
- geometries: FAIL 
    - Sourcing should not be included in each "Geometry" object. Sourcing should
      only be included in the top level "sourcing" field in the Divisions model.
      Within "sourcing" the source data should be structured as a nested
      dictionary object that mirrors the structure of the rest of the model
      (dotted field path). The data 
      - STATUS: DONE in model (cc621c5) and generator (4ba274a). Geometry has
        no sourcing field (extra fields forbidden); provenance is cited in the
        Division's Sourcing index under the dotted path `geometries`.
    - If the source for all fields is the same, the top-level "source" field can
    include only one source object per top level field on the SourceObj. 
      - STATUS: DONE. SourceObj list replaced by Sourcing (one Source cited
        by many field paths). Verify in regenerated output.
    - Identifiers are also listed as nested objects. Identifier data  should be stored in the
  top-level model field "government_identifiers" as a list of associated government identifiers. 
      - STATUS: DONE. `government_identifiers` renamed to top-level
        `identifiers` (shared Identifier model); per-Identifier source dropped.
    - Within the geometries.identifiers is a SourceObj, that should not be
    there. Sourcing should only be included in the top level "sourcing" field in
    the Divisions model. 
      - STATUS: DONE. Geometry has no identifiers or source.
    - centroid null - can we fill?  
      - STATUS: OPEN. No ticket yet. Model allows null (Boundary.centroid).
    - extent null - can we fill? 
      - STATUS: OPEN. No ticket yet. Model allows null (Boundary.extent).
government_identifiers 
 - add country code (ISO) to the list of identifiers (first identifier)
   - STATUS: OPEN. No ticket yet; not in SCHEMAS.md or census_identifiers.md.
 - (added) every county a Division intersects as countyfp identifiers: #231
   (blocks #142).

Data Issues: 
- file: tests/sample_output/updated_output_for_review/divisions/test/ca/local/marin_city_90ae7478-23af-54cb-b444-aa8e5e1d8db5.yaml

    - authority: census
        id_type: placefp
        value: '46420' WRONG 
    - The correct value is 
    - STATUS: OPEN. Correct value still to fill in; no ticket yet.

    - jurisdiction_id: 
    - Current:
    ocd-jurisdiction/country:us/state:ca/county:marin/cdp:marin_city/special_district:marin_city_community_services_district/governing_board
    - Expected: 
    Correct in Jurisdiction .yaml: 
    ocdid:
    ocd-jurisdiction/country:us/state:ca/county:marin/cdp:marin_city/special_district:marin_city_community_services_district/special_purpose_district
    - The jurisdiction_id should match the ocd_id in the corresponding jurisdiction
      .yaml file. 
    - STATUS: DONE in code, verify at regeneration. jurisdiction_id now comes
      from the jurisdiction seed (5e1aa60) and the pipeline warns when it
      differs from the seeded Jurisdiction (ace97db). A statistical CDP or an
      unclassified special district gets jurisdiction_id None until the
      special district classifier lands (#214), so this file may come out
      None rather than the expected id. Related: CDP OCD ID rule #232,
      cardinality research #225.
   
Sourcing issues: 

JURISDICTIONS

Structural issues: 

- filename incorrect: CREYTON CHECKING IF GOVERNING BOARD IS CORRECT LEGAL NAME??
    - current:
      tests/sample_output/updated_output_for_review/jurisdictions/test/ca/local/marin_city_community_services_district_governing_board_b862068b-5a1f-5610-bc35-1b97b53f2d9a.yaml
    - expected: 
      tests/sample_output/updated_output_for_review/jurisdictions/test/ca/local/marin_city_community_services_district_b862068b-5a1f-5610-bc35-1b97b53f2d9a.yaml
    - STATUS: OPEN. Waiting on Creyton. Jurisdiction `name` is the official
      name from the Government Units Survey; filenames are name + UUID5
      (SCHEMAS.md "Record IDs and Filenames").

Data issues: 

Structural issues: 


CHANGES SINCE THIS REVIEW STARTED (2026-12-06)

Expect these in the regenerated output, beyond the items above.

Implemented and pushed:
- Every record: required created_at, updated_at (replaces last_updated),
  deleted_at, sourcing, reviews, metadata; shared fields serialize last
  (cc621c5, 872252e).
- Review model: issues / warnings / comments with reviewer and
  reviewer_type, maps CivicPatch issues, comments, generated_comments,
  warnings (872252e).
- Image model: url, hosted_url (CivicPatch cdn_image), required license,
  license_url, copyright_holder, credit, source_url, caption. Person.image
  and Organization.image use it (0105c4b).
- Relationships stored once on the holder; Jurisdiction.relationships,
  Organization.relationships, Event relationships.
- Jurisdiction: legislative_sessions and term removed (sessions on
  Organizations, terms on Posts); other_names added; boundary_authority
  classification.
- Organization: LegislativeSession, image, number_of_employees,
  description, term_rules text; seat counts come from Posts.
- Post: classification, term, selection, concurrent, other_labels, links.
- Person: UUID5 id from legal_name, id_state, id_disambiguator.
- OCD master validFrom / validThrough mapped to valid_from / valid_to
  (7ce0ce8). One Census series per Division file.
- Census source named Government Units Survey (c7431ab).
- Docs: SCHEMAS.md, how_to_use_this_data.md, modeling_conventions.md,
  census_identifiers.md, seven schema alignment docs. Agreed-but-unbuilt
  schema is documented as built (a87c2fe).

Documented as built, not yet in code:
- wiki_url as a standard metadata key on Division, Jurisdiction,
  Organization, Person: #247.
- Each record type in its own output folder (Organizations link by
  jurisdiction_id, Posts by organization_id): #222.
- Jurisdiction administrative_levels as a list: #236.

LEFT BEFORE #142 REGENERATES

Blocking tickets:
- #213 Schema alignment docs (mine)
- #225 Division-to-Jurisdiction cardinality
- #226 Timestamps and shared validity model
- #227 UUID5 ids for every record type
- #231 countyfp for every intersecting county
- #232 state-level cdp: OCD ID rule
- #234 OCD ID generation rules
- #236 Administrative levels for Posts, several per Jurisdiction
- #238 Broadest-to-narrowest ordering
- #240 OCD sameAs and corrected IDs
- #244 Jurisdiction capital
- #153 Division timezones
- #210 Seed feature flags
- #215 Division population

Open review items with no ticket:
- centroid / extent nulls
- ISO country code identifier
- Marin City placefp value
- Marin City CSD jurisdiction filename (Creyton)

Then: maintainer approval to regenerate tests/sample_output (#142 Task
11.3); golden drift #218 is resolved by that regeneration.
