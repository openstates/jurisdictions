# Special cases

Most governments map to Divisions by one rule: a municipal government in the
Census Government Units listing resolves to its Census place, and a county
government to its county. The locations below are handled differently. This
page lists each kind of location, how the pipeline recognizes it, and where
the rule or list lives.

Some cases are recognized from Census codes, so a location the Census
reclassifies is handled without a change here. Others are listed by hand in
`config/`, because no Census file records them; each entry there cites the
government source that does.

`config/special_cases.yaml` records the same kinds in machine-readable form:
for each, what recognizes it, the code or list that handles it, the
exception name the OCD ID rule engine records on its candidates, and what a
newly found location of the kind needs. Its tests fail when a kind is added
to one of this table, that file, or the rule engine's exceptions without
the others, or when a Census code it lists is not the one the code uses.

| Case | Example | Recognized by | Rule or list |
|---|---|---|---|
| OCD ID alias | `place:nashville` is an alias of `county:davidson` | `sameAs` in the Open Civic Data roster, and `config/ocd_aliases.yaml` | `src/sources/ocd_master.py`, `src/sources/ocd_aliases.py` |
| Coterminous legislative districts | `state:az/sldl:1` and `state:az/sldu:1` have the same boundaries | `sameAs` between an `sldl` and an `sldu` id in the Open Civic Data roster | `src/sources/ocd_master.py` |
| Legislative district name spelled differently | Open States `Barnstable, Dukes and Nantucket` is Census `Barnstable-Dukes-Nantucket`; `Belknap 1` is `Belknap 01` | No exact name match within the chamber | `district_name_key` in `src/legislative_districts.py` |
| Legislative district Census does not publish | New Hampshire's floterial districts, Maine's tribal seats | An Open States district with no Census district | `match_legislative_districts` in `src/legislative_districts.py` |
| Legislative district with designated seats | Idaho House district `1` elects Position A and Position B, which Open States lists as `1A` and `1B` | `config/legislative_seats.yaml` | `src/sources/legislative_seats.py` |
| Unicameral legislature's House district id | Open Civic Data's `state:ne/sldl:1` names Nebraska's `sldu:1` | A coterminous `sldl` id in a state with one chamber | `build_legislative_district_divisions` in `src/legislative_districts.py` |
| Corrected OCD ID | `place:st._helens` validates as `place:st_helens` | `corrections/country-us.csv` in Open Civic Data | `src/sources/ocd_master.py` |
| Roster addition | Census-designated places upstream lacks, as `state:<st>/cdp:<name>` | `config/ocd_master_overrides.yaml` | `src/sources/ocd_master_overrides.py` |
| Census-designated place | Unincorporated communities the Census delineates | TIGER place class `U1`/`U2`, or LSAD `57` | `place_layer_key` in `src/sources/census_tiger.py` |
| Independent city | Baltimore, St. Louis, Carson City, Virginia's cities | TIGER county class `C7` | `CITY_GOVERNED_COUNTY_CLASS_CODES` in `src/sources/census_tiger.py` |
| County governed by a city | San Francisco County, Philadelphia County | TIGER county class `H6` | `CITY_GOVERNED_COUNTY_CLASS_CODES` in `src/sources/census_tiger.py` |
| Consolidated government | A city-county government | Government Units political code, such as `CITY AND COUNTY` or `CONSOLIDATED GOVERNMENT` | `CONSOLIDATED_POLITICAL_CODES` in `src/sources/government_units.py` |
| Consolidated city balance | Nashville-Davidson metropolitan government (balance) | TIGER place class `C8` | `CONSOLIDATED_CITY_BALANCE_CLASS_CODE` in `src/sources/census_tiger.py` |
| Listed consolidation | Duval County and Jacksonville; Marion County and Indianapolis | `config/consolidated_governments.yaml` | `src/sources/consolidated_governments.py` |
| Listed division relationship | Philadelphia city `equals` Philadelphia County; New York City's five counties lie `within` the city | `config/division_relationships.yaml` | `src/sources/division_relationships.py` |
| Louisiana parish | `state:la/parish:terrebonne` | Government state `LA` | `_county_segment` in `src/ocdid_rule_engine.py` |
| Alaska borough or census area | `state:ak/borough:juneau`, `state:ak/census_area:bethel` | Government state `AK` and the county's TIGER LSAD code | `_county_segment` in `src/ocdid_rule_engine.py` |
| District of Columbia | Washington, DC | Government state `DC` | `_dc_candidate` in `src/ocdid_rule_engine.py` |
| Council district's Jurisdiction | `place:seattle/council_district:1` is governed by Seattle's government | A `council_district` segment ends the Division's OCD ID | `derive_jurisdiction_candidate` in `src/ocdid_rule_engine.py` |
| School district named by NCES | TIGER "Austin Independent School District" is `county:travis/school_district:austin_isd` | The roster's `census_geoid` equals the district's TIGER GEOID | `validate_candidate` in `src/ocdid_validation.py` |
| Quarantined government | — | A generated OCD ID that is not in the roster | `src/ocdid_validation.py` |

## OCD ID aliases

Some roster ids name the same division as another id. A generated id that is
an alias validates as its canonical id, and the Division lists its aliases as
`ocd` / `alias` identifiers. See
[Open Civic Data aliases](init_research_pipeline.md#open-civic-data-aliases).
A `sameAs` between a state House district and a state Senate district marks
two districts with the same boundaries, not an alias; each validates as
itself.

An id Open Civic Data lists as corrected, such as `place:st._helens`,
validates as the id it was corrected to and is not recorded on the Division.
See
[Corrected Open Civic Data ids](init_research_pipeline.md#corrected-open-civic-data-ids).

## State legislative districts

Each district Open States lists (from the `openstates-metadata` package) is
paired with the Census district of the same chamber, by name. A unicameral
legislature's districts are Census's upper-chamber districts, as Nebraska's
are. Names that match exactly are paired first; otherwise the two names are
compared by a key that treats commas, `and` and hyphens between place names
alike, ignores spacing and case, and ignores leading zeros in numbers. The
key is only for comparing: both names are kept as published. Each paired
district's OCD ID is validated against the roster.

Some chambers elect several members from each district to designated seats.
Idaho's House districts each elect a Position A and a Position B
representative, and Open States lists each seat as its own district (`1A`,
`1B`), while Census and Open Civic Data publish one district (`1`).
`config/legislative_seats.yaml` names each such chamber's seats and cites the
law that designates them. A seat's district is its name without the seat
(`1A` is district `1`, seat `A`); the seats of one district are paired with
its Census district together, and its OCD ID is generated from the Census
district's name (`state:id/sldl:1`).

What cannot be paired is reported, not guessed: a district Census does not
publish (New Hampshire's floterial districts, Maine's tribal seats), a Census
district Open States does not list, and a paired district whose OCD ID the
roster does not verify.

Each paired district is written as a Division with its Census boundary. The
state governs the district's area, so the Division's `jurisdiction_id` is the
state government Jurisdiction, cited to Open States. A House district and a
Senate district the roster lists as coterminous each `equals` the other.
Nebraska's legislature has one chamber, so the `sldl` id the roster lists as
coterminous with a Nebraska district is an `ocd` / `alias` identifier of that
district.

The legislature is an Organization of the state government Jurisdiction,
with its Senate (`upper`) and House (`lower`) as Organizations under it;
Nebraska's is one Organization that holds its seats itself. Each paired
district is a `district` Post of its chamber, naming the district's Division,
with the member's title as its `role` and the district's seat count as its
`maximum_memberships` (two for each Washington House district). Each of
Idaho's designated seats is its own Post, so House district `1` has Posts
`1A` and `1B`. A district that was not paired, such as a New Hampshire
floterial district or a Maine tribal seat, has no Post; its seats still count
in its chamber's `total_seats`. Every Organization and Post is cited to Open
States (see `src/legislature_organizations.py`). `src/build_state_models.py`
builds a state government's Jurisdiction with its legislature, and the
state's district Divisions; it stops when the Jurisdiction Open States names
for the legislature is not the one generated for the state.

## Roster additions and Census-designated places

A Census-designated place is an unincorporated community the Census
delineates for statistics; it has no government of its own. Its boundary is
served from TIGERweb's census-designated-place layer, not the incorporated
place layer. Upstream Open Civic Data lacks most of them, so each one found is
added to the roster in `config/ocd_master_overrides.yaml`. See
[Corrections to the Open Civic Data roster](init_research_pipeline.md#corrections-to-the-open-civic-data-roster).

## Counties a city governs

An independent city (`C7`) is its own county equivalent. A `H6` county's
government functions are part of a municipal government. In both, the city's
government also governs the county. The city governs the county when the
Government Units listing has no county government there and the city is the
only municipal government naming it. When several municipal governments name
the county, the one Census marks as consolidated governs it: by its political
code, or by a place that is a consolidated city's balance (`C8`).

The Government Units listing names one county per government, so a city that
spans several counties names only one. A city-governed county that no
government names is governed by the city whose place the Census
place-by-county file puts in it, when that is the only active incorporated
place there. This is how New York City governs its five counties.

Open Civic Data names an independent city `county:<name>_city` when another
county in its state has the same name (`county:baltimore_city` beside
`county:baltimore`), and `county:<name>` otherwise.

## Listed consolidations

`config/consolidated_governments.yaml` names the governing government of a
county where no Census code does, and can hold that government on a TIGER
consolidated city. See
[Consolidated governments Census codes do not identify](init_research_pipeline.md#consolidated-governments-census-codes-do-not-identify).

## Relationships between a city and its counties

A city that governs exactly one county records that it lies `within` that
county, cited to the source that links the two: the Census place-by-county
file, or the listed consolidation.
`config/division_relationships.yaml` records relationships no Census file
states: two coextensive divisions are related by `equals`, and a county wholly
inside a city lies `within` it. See
[Division relationships no Census file states](init_research_pipeline.md#division-relationships-no-census-file-states).

## Louisiana parishes

Open Civic Data names every Louisiana county equivalent `parish:<name>`, so a
Louisiana county, and a school district or town filed under one, takes a
`parish:` segment instead of `county:`. The Consolidated Government of
Terrebonne is held on Houma, a nonfunctioning place, so it resolves to the
parish it governs and takes `state:la/parish:terrebonne`.

## Alaska boroughs and census areas

Open Civic Data names an Alaska county equivalent by its kind, which its
TIGER LSAD code records: a borough (`04`), city and borough (`03`) or
municipality (`12`) is `borough:<name>`, and a census area (`05`) is
`census_area:<name>`. An Alaska county takes that segment instead of
`county:`. A school district or town filed under an Alaska county equivalent
still takes `county:`, because the government listing names its county
without an LSAD code.

## The District of Columbia

Open Civic Data names the District of Columbia `district:dc`, with
`state:dc` as its alias, and lists no county or place id for it. Its Census
state equivalent (11) and county equivalent (11001, class `H6`) cover the same
area, and its Census place, Washington city, is nonfunctioning. The city's
government resolves to the county equivalent. Any government in DC held on its
state or county equivalent takes the id `district:dc`. The city's Jurisdiction
lists `administrativeArea1`, `administrativeArea2`, then `locality`.

## School districts

Open Civic Data names a school district after its NCES name, which differs from
the TIGER name by state (`austin_isd` for TIGER "Austin Independent School
District"). The roster's `census_geoid` column gives each district's TIGER
GEOID without a type prefix (`4808940`), so a school district's generated id
validates as the roster id with its GEOID. A district whose GEOID no roster row
gives validates by its generated id, and a GEOID two roster rows give is
quarantined.

A school district Division's `display_name` is its TIGER name, not the
roster's lowercase NCES name.

## Quarantined governments

A government whose generated OCD ID is not in the roster is quarantined for
review rather than written.
