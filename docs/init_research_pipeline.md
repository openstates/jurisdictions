# MAIN PIPELINE (main.py) = orchestrator 
    - Takes a state as an argument (run by state)
    - calls parent pipeline (ocdid_pipline.py)
        - parent pipeline calls child pipeline (generate_pipeline.py)

[Special cases](special_cases.md) lists every kind of location the pipeline
handles differently from the general rule, and where each rule or list lives.

## Corrections to the Open Civic Data roster

The upstream roster can lag behind official changes, such as a redistricting
that ends some ids. `config/ocd_master_overrides.yaml` lists temporary
corrections, each tied to an open upstream issue that makes the same change:

- `retire` sets `validThrough` on an id upstream still lists as current.
- `add` puts an id upstream lacks into the roster, with its name,
  `census_geoid` and `validFrom`, the columns an upstream pull request needs.
  Census-designated places, which upstream lacks, are added here as they are
  found, in the state-level form `state:<st>/cdp:<name>`.

The pipeline (`src/init_migration/main.py`) passes the file to
`DownloadManager`, which applies it to `master_ocdids` after each load.
`OCDMasterIndex.from_snapshots` applies the overrides it is given. Neither
applies overrides unless they are passed in. Once upstream carries a change, the entry is skipped and logged as
`ocd master override redundant`; delete it from the file then. The model and
loader are in `src/sources/ocd_master_overrides.py`.

## Open Civic Data aliases

Some ids in the upstream roster name the same division as another id. The
roster marks each with `sameAs`, compiled from upstream's
`identifiers/country-us/aliases.csv`: `place:san_francisco` is
`county:san_francisco`, and `county:baltimore_city` is `place:baltimore`.
`config/ocd_aliases.yaml` records further aliases upstream does not mark,
each with its source: Open Civic Data keeps `place:nashville` as its own id
but advises `county:davidson` for the government, so the pipeline records
`place:nashville` as an alias of `county:davidson`. `OCDMasterIndex` reads
both; a generated id that is an alias validates as its canonical id, and
each Division lists its aliases as `ocd` / `alias` identifiers. An entry
whose ids are not both in the roster, or whose alias upstream already marks,
is skipped and logged as `ocd alias skipped`. The model and loader are in
`src/sources/ocd_aliases.py`.

A `sameAs` between a state House district and a state Senate district is not
an alias. In Arizona, Idaho, Maryland, Nebraska, New Jersey, North Dakota,
South Dakota and Washington, the roster marks House districts with the Senate
district of the same number, as `state:az/sldl:1` names `state:az/sldu:1`:
the two chambers' districts have the same boundaries. Each validates as
itself, and the validation result lists the other chamber's district as
`coterminous`, cited to the roster (`OCDMasterIndex.coterminous_of`).

## Corrected Open Civic Data ids

Upstream's `corrections/country-us.csv` maps ids that were never valid to the
id they should have been, such as `place:st._helens` to `place:st_helens`.
`OCDMasterIndex.from_snapshots` reads it when given the corrections snapshot
(`corrections_spec` in `src/sources/ocd_master.py`). A generated id that is a
corrected id validates as the id it was corrected to. The invalid id is not an
alias: it is never written to a Division. A correction whose id is not in the
roster is skipped and logged as `ocd correction skipped`.

## Consolidated governments Census codes do not identify

When several municipal governments in the Government Units listing name a
consolidated county, the pipeline takes the one Census marks as consolidated,
by political code or by a consolidated city's balance place.
`config/consolidated_governments.yaml` names the governing government of a
county where neither code does, by county GEOID and Government Units id, and
cites the government publication that records the consolidation. An entry
can also hold its government on a TIGER consolidated city, by that city's
GEOID: the Government Units listing gives such a government its balance's
place code, which no Census file links to the consolidated city. The entries
are Duval County and the City of Jacksonville, and Marion County and the City
of Indianapolis, held on the consolidated city Indianapolis city (1836000).
Both are cited to the Census Bureau's Individual State Descriptions: 2022
Census of Governments. The model and loader are in
`src/sources/consolidated_governments.py`.

## Division relationships no Census file states

The Census place-by-county file lists every county a place lies in, so a city
in one county lies within it. No Census file says that a county lies wholly
inside a city, or that a city and a county cover the same area.
`config/division_relationships.yaml` records such relationships between two
Census geographies, named by GEOIDFQ, each cited to the government source
that states it. Philadelphia city equals Philadelphia County, cited to the
Pennsylvania Historical and Museum Commission, and each of New York City's
five counties lies within the city, cited to the Census Bureau's Individual
State Descriptions: 2022 Census of Governments. A Division records an entry
it holds when the other geography's Division is written in the same build.
The model and loader are in `src/sources/division_relationships.py`.

## Government Units Survey run

`src/survey_run.py` runs the canonical path over every record of the Census
Government Units Survey for one or more states, or for every state:

```sh
uv run python -m src.survey_run --state TX --out build/survey
```

It reads only snapshots on disk; it makes no request. `src/survey_inputs.py`
names each file in the snapshot store layout from its source's snapshot spec,
under `--snapshot-root` (default `data/raw`):

| Input | Path | Required |
|---|---|---|
| Government Units Survey workbook | `census_gus/<gus year>/gov_units_<gus year>.zip` | yes |
| TIGER/Line state and county | `tiger/<tiger year>/tl_<tiger year>_us_{state,county}.zip` | yes |
| TIGER/Line place, county subdivision, unified school district | `tiger/<tiger year>/tl_<tiger year>_<fips>_<layer>.zip` | yes |
| TIGER/Line consolidated city, secondary and elementary school district, state legislative districts | same | when published for the state |
| Open Civic Data roster | `ocd_master/master/country-us.csv` | yes |
| Open Civic Data corrections | `ocd_master/master/corrections-country-us.csv` | no |
| Census place-by-county | `census_codes/2020/national_place_by_county2020.txt` | no |
| NCES LEA-to-county | `nces_edge/<tiger year>/GRF<yy>.zip` | no |
| Census state legislative district to place relationship files | `census_rel2020/2024/tab20_sld{u,l}202420_place20_st<fips>.txt` | no |
| NCES LEA directory | `nces_ccd/2024-2025/ccd_lea_029_2425_w_1a_073025.zip` | no |
| USA.gov state government directory | `usagov/current/state_government_websites.csv` | no |
| CISA `.gov` registry | `cisa_dotgov/main/current-full.csv` | no |
| Census school finance crosswalk (`PID6`, `NCESID`) | `--school-crosswalk` | no |
| Recorded website check run | `--website-checks` | no |

The roster gets `config/ocd_master_overrides.yaml` and `config/ocd_aliases.yaml`.
Without the crosswalk, school districts do not resolve. A Jurisdiction's
`url` comes from `config/jurisdiction_websites.yaml`, the USA.gov directory
(state and District of Columbia governments), or a listed address whose
recorded website check loads; without a check run, no listed address is
written. A Division's `other_names` add the names listed for it in
`config/division_names.yaml` after its TIGER/Line names. Without a state's
relationship files, its places list no state
legislative districts. A missing required file stops the run with status 2
and lists every missing path.

The USA.gov snapshot is taken with
`uv run python -m src.sources.usagov_state_governments --snapshot-root data/raw`,
which reads the directory's index and each state's page. A website check run
is recorded with
`uv run python -m src.sources.website_checks --out website_checks.csv URL ...`
(`--recheck <csv>` checks every address of a recorded run again).

Each survey record ends in exactly one terminal state:

| State | When | Written to |
|---|---|---|
| `written` | Its Division OCD ID verifies and its records build | `divisions/<state>/local/`, `jurisdictions/<state>/local/` |
| `quarantined` | The OCD ID generated for it is not in the roster | `quarantine/<state>/local/<name>_<census id>_<geoid>.yaml` |
| `unresolved` | No single TIGER geography matches it (`division_not_found`, `ambiguous`), its OCD ID cannot be generated (`ocdid_generation_failed`), or its records do not build (`build_failed`) | `unresolved/<state>/local/<name>_<census id>.yaml` |
| `out_of_scope` | Its sheet is one the path does not build: special districts, dependent school systems, public pension systems | the run summary |

Each kind of government the path builds resolves to one TIGER/Line geography
by Census codes alone:

| Government (`UNIT_TYPE`) | TIGER/Line geography | Matched on | Division OCD ID |
|---|---|---|---|
| State (parent reference) | state | `FIPS_STATE` | `state:<st>` |
| County (`1 - COUNTY`) | county | `FIPS_STATE`, `FIPS_COUNTY` | `state:<st>/county:<name>` |
| Municipal (`2 - MUNICIPAL`) | active incorporated place | `FIPS_STATE`, `FIPS_PLACE` (`PLACEFP`) | `state:<st>/place:<name>` |
| Township (`3 - TOWNSHIP`) | functioning county subdivision | `FIPS_STATE`, `FIPS_COUNTY`, `FIPS_PLACE` (`COUSUBFP`) | `state:<st>/county:<county>/place:<name>` |
| School district | unified, secondary or elementary school district | the school finance crosswalk's NCES id (GEOID) | `state:<st>/county:<county>/school_district:<name>`, found by the roster's `census_geoid` |

The District of Columbia, consolidated governments, and the county segments
of Louisiana and Alaska take the forms listed in [Special
cases](special_cases.md).

The Government Units listing gives a town or township the county subdivision
code of its area in `FIPS_PLACE`, as Austin township, Minnesota (168165) has
`02926`: TIGER/Line county subdivision `2709902926`, Austin township. Only a
county subdivision whose `FUNCSTAT` marks an active government (`A`, `B`,
`C`, `G`) matches, so a census county division never does. Its Division OCD
ID names the county from the listing's `COUNTY_AREA_NAME` and the township
from the TIGER/Line `NAME`, the form Open Civic Data uses for towns and
townships, so Austin township is `state:mn/county:mower/place:austin`
beside the city `state:mn/place:austin`. Its counties are its own TIGER/Line
`COUNTYFP`, named from the TIGER/Line county file, and its Jurisdiction is
`…/place:austin/government`, named `Township of Austin`.

Special districts are `out_of_scope`. The listing's Special District sheet
gives each district only `FIPS_STATE` and `FIPS_COUNTY`, and no Census file
links a special district to a geography of its own area: the Census of
Governments listing adds only its Government Integrated Directory id, and the
Annual Survey of State and Local Government Finances unit file leaves its
place code blank. The Marin City Community Services District (205945), for
example, is listed in Marin County with no code for the Marin City census
designated place it serves. A district's Division is not linked by name or by
boundary overlap.

A written city that governs a county whose OCD ID does not verify also gets a
quarantine record for that county. A row the listing could not parse is an
`unresolved` record (`source_row_error`) under
`unresolved/source_row_errors/`; it names no state, so every run carries it.

The listing has no row for a state government. Each state government a state
unit (`UNIT_TYPE` `0 - STATE`) names as its parent is a survey record of its
own, with source sheet `parent_reference`, and is built with its legislature
from the installed Open States metadata (`--openstates-retrieved-at` dates
the read; default today).

Each state runs against its own TIGER records and its own Government Units
listing. `--namespace` inserts a directory after each top directory, as the
golden files use `test`. The run writes `survey_run_summary.yaml`, with
input, written, quarantined, unresolved and out-of-scope counts per
government type and in total, and `survey_run_outcomes.csv`, one row per
survey record with its terminal state, reason and the files written for it.
The summary's `balanced` is true when each type's terminal states add up to
its input; the command exits with status 1 when they do not.

`missing_urls.csv` lists every written Jurisdiction without a `url`: its
state, classification, name, OCD ID, Census government id, the survey's
website for it and why that was not written (`no website listed`, `not
checked`, or the check's failure, such as `ConnectError`, `HTTP 403` or `IIS
default page`). When the `.gov` registry snapshot is on disk,
`dotgov_name_candidates` lists the domains registered in the same state whose
organization name, normalized, matches the Jurisdiction's name. They are
name-based candidates for a person to review and are never written to a
record. The summary's `missing_url_counts` counts the rows by state and
classification.

## OCDid Pipeline: 
1. Fetch data from Open Civic Data repo (ocd_pipeline.py)
    Pipeline will run by state:
    - Pull Master list of OCDids form Open Civic Data (us.csv) (divisons)
    - Pull OCDids from Open Civic Data (use the state directory "local" .csv)
    - For each record in the local list, pull the full data from master list.
        - We will work from the master list.
        - Convert this into a stub for a Division record.
            Sourcing:  "Initial ingest of master OCDids maintained by the Open Civic Data project."
        - Generate a UUID (timestamp) 
            - as of 1/31 agreed we are going to store uuid/ocd-id in DuckDB
              lookup table
        - Map fields in master list to Division model
        - convert the  model to .yaml and store the .yaml file with the UUID
          only as the name
        - Parse the OCDid in the OCDIdParsed model
        - Generate a UUID
        - Store OCDid and UUID in DuckDB lookup table for re-runs. 

    - NOTE: Because we are storing this in DuckDB this can be run once... and
      skipped in future runs. 
    - @Matt: It might be helpful to backup to a .csv file as well... once we
      have the master list of OCDids we are good to go for future runs.
    - In the future we're going to have to run this pipeline but hopefully we
      can add the cousub and other missing ocdIDs to the civic data repo.
        - Generate a UUID
        - Store OCDid and UUID in DuckDB lookup table for re-runs. 

    - NOTE: Because we are storing this in DuckDB this can be run once... and
      skipped in future runs. 
    - @Matt: It might be helpful to backup to a .csv file as well... 

    -Return:
        OCDidIngestResp() model
            - UUID # id of the stub Division object
            - OCDIdParsed # OCDID from Open Civic Data master list
            - raw record from Open Civic Data master list

    - Calls Child Pipeline (GeneratorReq ->)
        - Processes each individual OCDid record
        - returns (GeneratorResp)

## Generate Divisions, Jurisdictions Pipeline
2. For each Open Civic Data request - run the GeneratorPipeline 
    - Request  = GeneratorReq 
    - Response = GeneratorResp 
    - Runs the generator which will perform the following tasks:
        1. Log to a file
        2. Load  Creyton's csv (# Master Validation Set for initial load DIVISIONS_SHEET_CSV_URL = "https://docs.google.com/spreadsheets/d/139NETp-iofSoHtl_-IdSSph6xf_ePFVtR8l6KWYadSI/export?format=csv&gid=1481694121")
        2. Setup quarantine to store records did not match
            - tab in Creyton's file with a run date.
            - can be a tab in Creyton's file with a run date.
        3. Given the parsed OCDid, find a "place" match in the research 
            - Match defined by state + place_name (.to_lower())
            - Fuzzy string matching. 
            - If more than one match, fail 
            - If no match fail 
        4. If match... 
                - Generate a DivisonObj 
                    - ai call to generate arcGIS request
                - Generate a JurisdictionObj 
                    - ai call to return website for jurisdiction (wikipedia?)
                - include gnis identifier (geoid)
                - Store the .yaml files in the Division, Jurisdiction
                    - /<state>/<local>/<identifier.yaml>
                - Commit file to github? faster?
                - Update Creyton's spreadsheet with the OCDid, github path (with
                UUID) for the record
                    - Indicates we found a 
                    - update OCDID add UUID 
           If fail to match... 
            - Create a stub Division record, Jurisdiction record 
                - Update Creyton's spreadsheet with the OCDid for the record
                    - Indicates we found a 
                    - update OCDID add UUID 
           If fail to match... 
            - Store in quarantine tab of Creyton spreadsheet with error message / reason code

        7. Return status in GeneratorResp

## Generate Stats 
3. Resolve Match Pipeline 
- Request object: 
    - Once all of the child workflows have completed 
    - Determine which records are in Creyton's sheet that were not in an OCDid
    - Add them to the quarantine ("missing OCDid, not found in Open Civic Data")
    - Run stats: 
        - Total files 
3. Resolve Match Pipeline 
    - Once all of the child workflows have completed 
    - Determine which records are in Creyton's sheet that were not in an OCDid
    - Add them to the quarantine 

