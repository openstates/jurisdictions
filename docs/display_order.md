# Display Order

Lists of representatives are usually shown from the broadest government to
the narrowest: federal, state, regional, county, city. Within one government
the executive comes first, then the legislature by chamber, then the courts.

`src/administrative_ordering.py` gives sort keys that produce this order for
Divisions, Jurisdictions, Organizations, Posts, and People. Each record is
its own file, so the order between records is computed when they are
listed. The pipeline builds a Jurisdiction's Organizations in this order,
and their Posts by their Organization's place, then their own.

- **Jurisdiction:** a government sorts at the first of its
  `administrative_levels`, the level its OCD ID names, so San Francisco
  (`locality`, `administrativeArea2`) sorts with the cities. Within a level a
  general government comes first, then a school system, transit authority,
  special-purpose district, advisory board and boundary authority. A school
  district filed under its county sorts right after the county.
- **Division:** a Division sorts at its government's level, parent before
  child, then by name in natural order (`District 2` before `District 10`).
  A Division without a government takes the level of the unit that governs
  its OCD ID, so a council district sorts with its city and `sldu:43` with
  its state.
- **Organization:** Organizations sort by their Jurisdiction, then by kind:
  the whole government, executive, legislature, upper chamber, lower
  chamber, judiciary, then the other bodies (legislative body, department,
  agency, authority, board, commission, advisory board, committee). Unknown
  kinds go last.
- **Post:** a Post sorts by its Organization, then by the Google Civic
  Information API role its `role` title maps to (`Mayor` and `Governor` are
  `headOfGovernment`, `Lieutenant Governor` is `deputyHeadOfGovernment`,
  unlisted titles are `otherRole`), then seats for the whole jurisdiction
  before district seats, then by label. The government's level decides where
  a seat sorts, not the district it is elected from: a U.S. senator sorts
  with the federal government.
- **Person:** a Person sorts by the highest-ranked Post they hold on a given
  date, then by `sort_name` (else `name`). People holding no Post on that
  date sort last.

Display groups such as "Federal" and "State" are not part of the order.
