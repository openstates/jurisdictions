# Census Identifiers

Divisions and Jurisdictions record external identifiers in
`identifiers` as `authority` / `id_type` / `value` entries. Values
are strings so leading zeros are preserved. This page describes the Census
entries.

## GEOID and GEOIDFQ

A **GEOID** is the Census code for a geography *within one summary level*
(one TIGER layer). It is the state FIPS code followed by the codes of the
geography's parents and itself:

| Layer | GEOID length | Example | Name |
|---|---|---|---|
| State | 2 | `06` | California |
| County | 5 | `06041` | Marin |
| County subdivision | 10 | `0604193140` | Southeast Marin |
| Place | 7 | `0670364` | Sausalito |
| Consolidated city | 7 | `1836000` | Indianapolis city |
| Elementary school district | 7 | `0636000` | Sausalito Elementary School District |
| Secondary school district | 7 | `0638790` | Tamalpais Union High School District |
| Unified school district | 7 | `4808940` | Austin Independent School District |

Because a place, a consolidated city and a school district all use a 7-digit
GEOID, the same GEOID value can name two different geographies. **GEOID is
not unique on its own.** A consolidated city's code, `census.concityfp`
(TIGER column CONCTYFP), is a FIPS place code.

A **GEOIDFQ** (fully qualified GEOID) adds a prefix that names the summary
level, which makes it unique across all layers:

```
GEOIDFQ = <summary level: 3 digits> <geographic variant: 2> <geographic component: 2> "US" <GEOID>

1600000US0670364
└┬┘└┬┘└┬┘└┬┘└──┬──┘
 │  │  │  │    └─ GEOID: 0670364 (state 06, place 70364)
 │  │  │  └────── literal "US"
 │  │  └───────── geographic component: 00
 │  └──────────── geographic variant: 00
 └─────────────── summary level: 160 (place)
```

| Summary level | Layer | Example GEOIDFQ |
|---|---|---|
| `040` | State | `0400000US06` |
| `050` | County | `0500000US06041` |
| `060` | County subdivision | `0600000US0604193140` |
| `160` | Place | `1600000US0670364` |
| `170` | Consolidated city | `1700000US1836000` |
| `950` | Elementary school district | `9500000US0636000` |
| `960` | Secondary school district | `9600000US0638790` |
| `970` | Unified school district | `9700000US4808940` |

### Getting the GEOID from a GEOIDFQ

The GEOID is everything after the literal `US`. The first seven characters
are the prefix, and the summary level is the first three of them:

| Part | Characters | `1600000US0670364` |
|---|---|---|
| Summary level | 1–3 | `160` |
| Prefix | 1–7 | `1600000` |
| Separator | 8–9 | `US` |
| GEOID | 10 to end | `0670364` |

Split on the first `US`; do not cut at a fixed width after it, since GEOID
length depends on the summary level.

### Which to join on

Use `census.geoidfq` to join records across datasets or to key Census
geographies in a graph. Use `census.geoid` only together with the layer it
came from.

## Classification codes

TIGER records also carry codes that describe what kind of geography a
Division is. They refine a Division's OCD `classification` (for example, a
`place` can be an incorporated city or a census-designated place).

| `id_type` | TIGER column | Meaning | Example |
|---|---|---|---|
| `lsad` | LSAD | Legal/statistical area description: the legal type, e.g. city, town, CDP. | `25` (city) |
| `classfp` | CLASSFP | FIPS class code; distinguishes incorporated places (`C1`) from CDPs (`U1`). | `C1` |
| `mtfcc` | MTFCC | MAF/TIGER feature class code. | `G4110` (incorporated place) |
| `funcstat` | FUNCSTAT | Functional status: whether a government is active. | `A` (active government) |

## GNIS feature id

TIGER/Line state, county, county subdivision, place, and consolidated city
files carry the geography's USGS GNIS feature id, which the Census Bureau
calls its National Standards (NS) code, in `STATENS`, `COUNTYNS`,
`COUSUBNS`, `PLACENS`, or `CONCTYNS`. The Division records it as `usgs` /
`gnis`: text of exactly 8 digits with its leading zeros, as TIGER/Line
publishes it (Seattle's is `02411856`). A value that has lost its leading
zeros is padded back to 8 digits. School district files have no NS code,
so school district Divisions have no `gnis` entry. Wikidata and the GNIS
downloads write the same id without leading zeros; pad it to 8 digits to
join on it. See
[identifier_schemes_alignment.md](../schemas/docs/schema_alignment/identifier_schemes_alignment.md).

## School district identifiers

A school district Division records its NCES local education agency id as
`nces` / `lea`: the 7-digit `LEAID`, which is the state FIPS code followed
by the district's TIGER/Line LEA code (`UNSDLEA`, `SCSDLEA` or `ELSDLEA`),
and so equals its GEOID (Austin ISD's is `4808940`). It is cited to
TIGER/Line, and also to the NCES Common Core of Data LEA directory when the
directory lists that `LEAID`.

The directory also gives the state's own id for the district, `ST_LEAID`,
which the Division records as `nces` / `st_leaid`, as the directory
publishes it with the state's USPS code (`TX-227901`), cited to the
directory. A district the directory does not list has no `st_leaid` entry.

## Government identifier

Jurisdictions carry the Census of Governments / Government Units ID of the
government entity as `census` / `gus_pid`.

References:
[Understanding Geographic Identifiers (GEOIDs)](https://www.census.gov/programs-surveys/geography/guidance/geo-identifiers.html),
[TIGER/Line technical documentation](https://www.census.gov/programs-surveys/geography/technical-documentation/complete-technical-documentation/tiger-geo-line.html).
