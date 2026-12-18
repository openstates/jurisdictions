# Administrative levels

An administrative level places a government in the hierarchy, from country
down to precinct. Levels are defined in `civic_schemas.shared.administrative_level`
and use the [Google Civic Information API](https://developers.google.com/civic-information)
`levels` vocabulary. A Jurisdiction lists its levels in `administrative_levels`.

## The levels

| Depth | `AdministrativeLevel` | Written as | Governing unit | US OCD segment types |
|---|---|---|---|---|
| 0 | `INTERNATIONAL` | `international` | No | |
| 1 | `COUNTRY` | `country` | Yes | `country` |
| 2 | `ADMINISTRATIVE_AREA_1` | `administrativeArea1` | Yes | `state`, `territory`, `district` directly under the country (D.C.) |
| 3 | `REGIONAL` | `regional` | Yes | `regional` |
| 4 | `ADMINISTRATIVE_AREA_2` | `administrativeArea2` | Yes | `county`, `parish`, `borough`, `census_area`, `municipio` |
| 5 | `LOCALITY` | `locality` | Yes | `place`, `cdp`, `subdivision`, `municipality`, `anc` |
| 6 | `SUB_LOCALITY_1` | `subLocality1` | No | `ward`, `council_district`, `commissioner_district`, `executive_district` |
| 7 | `SUB_LOCALITY_2` | `subLocality2` | No | `precinct` |
| 8 | `SPECIAL` | `special` | No | Legislative, judicial, school, and special-purpose districts (`cd`, `sldu`, `sldl`, `school_district`, `water`, ...), and any other `district` |

- **Depth** is the enum's integer value, so levels compare directly:
  `COUNTRY < LOCALITY`. `SPECIAL` sorts last because its districts lie across
  the hierarchy rather than below it.
- **Written as** is the Civic name used in YAML and JSON. Reading accepts any
  case, with or without `-`, `_`, or spaces: `administrativeArea1`,
  `administrative_area_1`, and `ADMINISTRATIVE-AREA-1` are the same level.
- **Governing unit** is `is_governing_unit`: whether a Division at that level
  can have a government of its own. Wards, precincts, and the districts at
  `special` subdivide a government or overlay the hierarchy; they elect seats
  in a government rather than form one.
- **US OCD segment types** map to levels in `US_SEGMENT_LEVELS`. A type whose
  level depends on its parent is in `US_SEGMENT_PARENT_LEVELS`: `district` is
  `administrativeArea1` directly under `country:us` (D.C.) and `special`
  anywhere else.

## A Jurisdiction's levels

`administrative_levels` is a list, each level listed once.

- **The first level** is the level of the governing unit the Jurisdiction's
  OCD ID names: `locality` for `place:seattle/government`,
  `administrativeArea2` for `county:king/government`. A government whose OCD
  ID ends below a governing unit, such as a school system or a special
  district, takes the level of the governing unit it sits in.
- **A city that also governs a county** lists `locality`, then
  `administrativeArea2`. That is a consolidated city-county identified by
  the city's OCD ID, such as Indianapolis's `place:indianapolis/government`,
  or an independent city, which belongs to no county and is its own county
  equivalent, such as Baltimore. A consolidated government identified by its
  county's OCD ID, such as San Francisco's `county:san_francisco/government`
  or Nashville's `county:davidson/government`, lists `administrativeArea2`,
  then `locality`.
- **A Post has no level of its own.** Its levels are those of the Jurisdiction
  whose Organization holds it, whatever Division the seat is elected from: a
  city council member elected from a ward is at `locality`.

`administrative_levels` is optional, and the package does not fill it from the
OCD ID. To find the first level for an OCD ID, look up the type of its deepest
governing segment in `US_SEGMENT_LEVELS`: a city ward's government is at
`locality`, and a county commissioner district's at `administrativeArea2`.

## In code

```python
from civic_schemas.shared.administrative_level import (
    AdministrativeLevel,
    DivisionClassificationEnum,
    US_SEGMENT_LEVELS,
)

level = AdministrativeLevel.from_civic_name("administrativeArea2")
level.civic_name  # "administrativeArea2"
level.is_governing_unit  # True
US_SEGMENT_LEVELS[DivisionClassificationEnum.PLACE]  # AdministrativeLevel.LOCALITY
AdministrativeLevel.LOCALITY > AdministrativeLevel.ADMINISTRATIVE_AREA_2  # True: deeper
```

Fields typed `AdministrativeLevelName` are read from and written as the Civic
name.

How the levels compare with the API's `levels` on an office is in
[Google Civic Information API alignment](schema_alignment/google_civic_alignment.md#administrative-levels).
