# NIST Election Results Format Alignment

How this repository's models map to the NIST **Election Results Common Data
Format** (SP 1500-100, version 2), and what each side has that the other does
not. Record schemas are described in [SCHEMAS.md](../../SCHEMAS.md). This
document describes the models as planned; where the code does not match yet,
see [Planned Changes](../../SCHEMAS.md#planned-changes).

Compared against the version 2 JSON schema:
[NIST_V2_election_results_reporting.json](https://raw.githubusercontent.com/usnistgov/ElectionResultsReporting/version2/NIST_V2_election_results_reporting.json).
Class reference: [pages.nist.gov/ElectionResultsReporting](https://pages.nist.gov/ElectionResultsReporting/).

## Summary

- **Results** (`ContestResult`, `SelectionResult`, `VoteCount`) follow NIST:
  results status, vote-count types, and post-election status use NIST's code
  lists exactly. Election type, vote variation, ballot measure type, and
  pre-election status do too.
- **Everything else** follows [Open Civic Data](ocd_alignment.md) and
  [Popolo](popolo_alignment.md), the vocabularies Open States uses. Names
  differ from NIST.
- **Structure differs.** NIST is a report document: one `ElectionReport`
  contains every election, contest, candidate, party, and reporting unit, and
  parents list their children (`Election.Contest`). Here each record is
  stored on its own, and a child points to its parent
  (`Contest.election_id`). NIST attribute names are `CamelCase`; ours are
  `snake_case`.

A NIST export translates records into an `ElectionReport`; the models keep
their Open Civic Data and Popolo names.

Legend for the tables below: **bold** = required in NIST. **Same idea**
lists attributes that match in meaning, possibly under another name. **Only
in NIST** is what this repository does not model. **Only here** is what NIST
does not have.

## Model-by-model mapping

### Division ↔ `ReportingUnit`

| | |
|---|---|
| Same idea | `display_name` = Name; `classification` ≈ **Type** (OCD segment types vs. NIST's ReportingUnitType); `geometries` ≈ SpatialDimension; `identifiers` and the OCD ID = ExternalIdentifier (NIST has an `ocd-id` identifier type) |
| Only in NIST | ElectionAdministration (election office name, contact, officials); IsDistricted; IsMailOnly; Number; ComposingGpUnitIds (here children are found by OCD ID prefix); VotersRegistered / VotersParticipated; ReportingDevice units |
| Only here | `metadata.population`, `jurisdiction_id`, validity dates, `sourcing` |

### Jurisdiction ↔ none

NIST has no record for a government. The closest is a ReportingUnit of type
`city`, `county`, or `state`, which describes the area, not its government.

### Organization ↔ `Party` / `Coalition`, and election administration

| | |
|---|---|
| Same idea | A party Organization: `name` = **Name**; `image.url` = LogoUri; `identifiers` = ExternalIdentifier; `contact_details` ≈ ContactInformation. An election office (`Election.administrative_organization_id`) ≈ ReportingUnit ElectionAdministration. |
| Only in NIST | Party Abbreviation, Color, IsRecognizedParty, LeaderPersonIds, PartyScopeGpUnitIds, Slogan; **Coalition** (parties that run together) |
| Only here | Every non-party body (councils, boards, committees), `jurisdiction_id`, `parent_id`, `total_seats`, `legislative_sessions`, `relationships` |

### Post ↔ `Office`

| | |
|---|---|
| Same idea | `label` ≈ **Name**; `division_id` = ElectionDistrictId; `is_partisan` = IsPartisan; `contact_details` = ContactInformation |
| Term | NIST's Term describes one term of an Office (type `full-term` or `unexpired-term`, start and end dates). A Post's `term` describes its term rules (length, staggering, limits). One term's dates are a Membership's `valid_from` / `valid_to` here. |
| Only in NIST | Description; FilingDeadline; OfficeHolderPersonIds (holders are Memberships here) |
| Only here | `role`, `organization_id`, `classification`, `selection`, `maximum_memberships`, `concurrent`, validity dates |

### Person ↔ `Person`

| | |
|---|---|
| Same idea | `given_name` = FirstName; `family_name` = LastName; `additional_name` ≈ MiddleName (a list in NIST); `honorific_prefix` = Prefix; `honorific_suffix` = Suffix; `name` = FullName; `nickname` = Nickname; `birth_date` = DateOfBirth; `gender` = Gender; `contact_details` ≈ ContactInformation; `identifiers` ≈ ExternalIdentifier |
| Only in NIST | Profession; Title; PartyId (party is on the Membership here) |
| Only here | Legal name, `other_names`, `biography`, `summary`, `image` (with its license and copyright holder), `links`, `pronouns`, `death_date` |

### Membership ↔ none

NIST links an Office to its holders by OfficeHolderPersonIds, with no dates.
Here a Membership links a Person to a Post with `valid_from` / `valid_to`,
and records party through `on_behalf_of_id`.

### LegislativeSession ↔ none

### Election ↔ `Election`

| | |
|---|---|
| Same idea | `name` = **Name**; `division_id` = **ElectionScopeId**; `classification` = **Type** (same values); `start_date` = **StartDate**; `date` (election day) = **EndDate**; `identifiers` = ExternalIdentifier. NIST requires Type and StartDate; here they are optional, so an export supplies them when missing. |
| Only in NIST | ContactInformation; BallotCounts and CountStatus for the whole election |
| Only here | `administrative_organization_id` (NIST puts election administration on the reporting unit) |

### Contests ↔ NIST contest classes

| | |
|---|---|
| Same idea | `name` = **Name**; `division_id` = **ElectionDistrictId**; `ballot_title` = BallotTitle; `ballot_subtitle` = BallotSubTitle; `sequence_order` = SequenceOrder; `vote_variation` = VoteVariation; `identifiers` = ExternalIdentifier |
| Only in NIST | Abbreviation; HasRotation |
| Only here | `runoff_for_contest_id` (from Open Civic Data) |

**CandidateContest ↔ `CandidateContest`**

| | |
|---|---|
| Same idea | `number_elected` = NumberElected; `votes_allowed` = **VotesAllowed**; `number_runoff` = NumberRunoff; `primary_party_ids` = PrimaryPartyIds; `posts` ≈ OfficeIds |
| Only here | `previous_term_unexpired` (NIST records this as an Office term of type `unexpired-term`) |

**BallotMeasureContest ↔ `BallotMeasureContest`**

| | |
|---|---|
| Same idea | `classification` = Type (same values); `description` = FullText; `summary_text` = SummaryText; `passage_threshold` = PassageThreshold |
| Only in NIST | ProStatement / ConStatement; EffectOfAbstain; InfoUri |
| Only here | `options` (NIST makes each option a BallotMeasureSelection) |

**RetentionContest ↔ `RetentionContest`**

| | |
|---|---|
| Only in NIST | **CandidateId**; OfficeId |
| Only here | `membership_id` (Open Civic Data names the officeholder's term instead of a candidate) |

**PartyContest ↔ `PartyContest`**

| | |
|---|---|
| Only here | `parties[].is_incumbent` (from Open Civic Data) |

### Candidacy ↔ `Candidate`

| | |
|---|---|
| Same idea | `ballot_name` = **BallotName**; `person_id` = PersonId; `party_id` = PartyId; `filed_date` = FileDate; `is_incumbent` = IsIncumbent; `pre_election_status` = PreElectionStatus; `top_ticket_candidacy_id` ≈ IsTopTicket (a link here, a flag in NIST) |
| Only in NIST | CampaignSlogan; ContactInformation (on the Person here); PostElectionStatus (on the SelectionResult here) |
| Only here | `contest_id`, `post_id` (NIST links a candidate to a contest through a selection) |

### SelectionResult ↔ `CandidateSelection` / `BallotMeasureSelection` / `PartySelection`

| | |
|---|---|
| Same idea | `ballot_selection` = **Selection**; `is_write_in` = IsWriteIn; `endorsement_party_ids` = EndorsementPartyIds; `sequence_order` = SequenceOrder; `vote_counts` = VoteCounts |
| Only in NIST | CandidateIds and PartyIds as **lists** (tickets, coalitions); here one `candidacy_id` or `party_id`, with running mates linked by `top_ticket_candidacy_id` |
| Only here | `post_election_status` (NIST puts it on the Candidate) |

### VoteCount ↔ `VoteCounts`

| | |
|---|---|
| Same idea | `type` = **Type**; `count` = **Count**; `is_suppressed_for_privacy` = IsSuppressedForPrivacy; `round` = Round |
| Only in NIST | DeviceClass; OtherType; **GpUnitId** on each count (the reporting unit is on the ContestResult here) |

### ContestResult ↔ contest counts and `ElectionReport`

| | |
|---|---|
| Same idea | `status` = ElectionReport **Status**; `reported_at` ≈ **GeneratedDate**; `sub_units_reported` / `total_sub_units` = SubUnitsReported / TotalSubUnits; `ballots_cast`, `ballots_outstanding`, `ballots_rejected` = BallotCounts; `overvotes`, `undervotes`, `write_ins` = OtherCounts |
| Only in NIST | CountStatus per count type (`completed`, `in-process`, `not-processed`, `unknown`); ballot counts broken down by count type; Issuer |
| Only here | One record per contest, reporting Division, status, and report time |

### Proceedings ↔ none

Event, Motion, VoteEvent, Vote, and Speech have no NIST equivalent; NIST
covers elections only.

### Shared building blocks

| Model | NIST |
|---|---|
| Identifier | `ExternalIdentifier`: `value` = **Value**. NIST's **Type** is a code list (`fips`, `ocd-id`, `local-level`, `state-level`, `national-level`, `other`); here `authority` + `id_type` are more specific. NIST also has Label. |
| ContactDetail | `ContactInformation`: address, email, phone, fax, and URL details (flat `type`/`value` entries here; AddressLine, Email, Phone, Fax, Uri lists grouped in one object in NIST). NIST also has Directions, Schedule, LatLng. |
| Source / Sourcing | None per record; NIST has one Issuer and GeneratedDate per report |

## No NIST equivalent

Jurisdiction, Membership, LegislativeSession, Event, Motion, VoteEvent, Vote,
Speech, Relationship, Metadata.

## Not modeled here

NIST BallotStyle, Header, ReportingDevice, and Coalition.
