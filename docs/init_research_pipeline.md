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

