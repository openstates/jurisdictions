# Voting Information Project Alignment

How the `civic_schemas` models map to the **Voting Information Project (VIP)
specification**, version 6.0, and what each side has that the other does not.
VIP is the XML feed format states and counties use to publish voter
information: elections, contests on the ballot, polling places, and election
offices. The models and the fields that link them are mapped in [How the models relate](../model_relationships.md).

Compared against the version 6.0 XML schema:
[vip_spec.xsd](https://raw.githubusercontent.com/votinginfoproject/vip-specification/master/vip_spec.xsd).
Element reference: [vip-specification.readthedocs.io](https://vip-specification.readthedocs.io/en/latest/xml.html).

## Summary

- **Contests, candidates, parties, and people** in VIP use the same element
  names as the [NIST election results format](nist_alignment.md), and map to
  the election models the same way.
- **Where to vote** is most of VIP and is not modeled here: precincts' street
  segments, polling places and drop boxes, opening hours, ballot styles, and
  election office services and web links.
- **Areas.** VIP has three area elements: `State`, `Locality` (a county or
  town that runs elections), and `ElectoralDistrict` (an area that votes for
  an office or contest). Each is a Division here; VIP links a precinct to the
  districts it lies in, and here a Division's relationships do the same.
- **One feed, one election.** A VIP feed is one XML document for one
  election and one state, with exactly one `Election` and one `Source`.
  Elements refer to each other by ids that are unique only within the feed.
  Here each record is stored on its own, with an id that does not depend on
  a feed.
- **Language.** Many VIP text elements are `InternationalizedText`: the same
  text in several languages. Text fields here hold one string.
- **Joining.** VIP's `ExternalIdentifier` with type `ocd-id` carries a
  Division's OCD ID, so a VIP area joins a Division by `ocdid`.

A VIP export builds one feed from the records for one election. VIP ids are
XML ids, which cannot start with a digit, so an export prefixes the records'
UUIDs.

Legend for the tables below: **bold** = required in VIP. **Same idea** lists
elements that match in meaning, possibly under another name. **Only in VIP**
is what `civic_schemas` does not model. **Only here** is what VIP does not
have.

## Model-by-model mapping

### Division ↔ `State`, `Locality`, `ElectoralDistrict`, `Precinct`

| | |
|---|---|
| Same idea | `display_name` = **Name**; `classification` ≈ **Type** (OCD segment types vs. VIP's DistrictType: `sldu` = `state-senate`, `sldl` = `state-house`, `cd` = `congressional`, `county` = `county`, `place` ≈ `city`, `town`, `village`, or `municipality`); `ocdid` = ExternalIdentifier of type `ocd-id`; `identifiers` = ExternalIdentifiers; a `precinct` Division = **Precinct**; a precinct's `within` relationships ≈ Precinct ElectoralDistrictIds and **LocalityId**; a Locality's state ≈ **StateId** (here found from the OCD ID) |
| Geometry | VIP 6.0 points a Precinct at a feature in a separate shapefile (SpatialBoundary). Here `geometries` holds the boundary and its source. |
| Only in VIP | ElectoralDistrict Number; Precinct Number, Ward, PrecinctSplitName, BallotStyleId, PollingLocationIds; Locality and Precinct IsMailOnly; State and Locality ElectionAdministrationId and PollingLocationIds |
| Only here | `other_names`, `metadata.population`, `jurisdiction_id`, relationships other than `within`, validity dates, `sourcing` |

### Jurisdiction ↔ none

VIP has no record for a government. A `Locality` is the area whose election
office runs the election, not its government.

### Organization ↔ `Party`, and `ElectionAdministration`

| | |
|---|---|
| Same idea | A party Organization: `name` = **Name**; `image.url` = LogoUri; `identifiers` = ExternalIdentifiers. An election office (`Election.administrative_organization_id`) ≈ ElectionAdministration: its `contact_details` = Department ContactInformation, and its `url` ≈ ElectionsUri. |
| Only in VIP | Party Abbreviation, Color, IsWriteIn, LeaderPersonIds; ElectionAdministration's voter web links (registration, absentee ballots, ballot tracking, "am I registered", "where do I vote", "what is on my ballot", rules), Department VoterServices, ElectionOfficialPersonId, and ElectionNotice |
| Only here | Every non-party body other than election offices (councils, boards, committees), `jurisdiction_id`, `parent_id`, `total_seats`, `legislative_sessions`, `relationships` |

### Post ↔ `Office`

| | |
|---|---|
| Same idea | `label` ≈ **Name**; `division_id` = **ElectoralDistrictId**; `is_partisan` = IsPartisan; `contact_details` = ContactInformation; `identifiers` = ExternalIdentifiers |
| Term | VIP's Term is the current term of an Office (type `full-term` or `unexpired-term`, start and end dates). A Post's `term` describes its term rules (length, staggering, limits). One term's dates are a Membership's `valid_from` / `valid_to` here. |
| Only in VIP | Description; FilingDeadline; OfficeHolderPersonIds (holders are Memberships here) |
| Only here | `role`, `organization_id`, `classification`, `selection`, `maximum_memberships`, `concurrent`, `other_labels`, `links`, validity dates |

### Person ↔ `Person`

| | |
|---|---|
| Same idea | `given_name` = FirstName; `family_name` = LastName; `additional_name` ≈ MiddleName (a list in VIP); `honorific_prefix` = Prefix; `honorific_suffix` = Suffix; `name` = FullName; `nickname` = Nickname; `birth_date` = DateOfBirth; `gender` = Gender; `contact_details` ≈ ContactInformation; `identifiers` = ExternalIdentifiers |
| Only in VIP | Profession; Title; PartyId (party is on the Membership here) |
| Only here | Legal name, `other_names`, `biography`, `summary`, `image`, `links`, `pronouns`, `death_date` |

### Membership ↔ none

VIP links an Office to its current holders by OfficeHolderPersonIds, and
gives the current term's dates on the Office. Here a Membership links a
Person to a Post with `valid_from` / `valid_to`, and records party through
`on_behalf_of_id`.

### LegislativeSession ↔ none

### Election ↔ `Election`

| | |
|---|---|
| Same idea | `name` = Name; `date` = **Date**; `classification` ≈ ElectionType (free text in VIP); `division_id` ≈ **StateId** (VIP's election always covers one state; here it can cover any Division) |
| Only in VIP | Voter deadlines and rules: RegistrationDeadline, AbsenteeRequestDeadline, HasElectionDayRegistration, RegistrationInfo, AbsenteeBallotInfo; polling hours (HoursOpenId); IsStatewide; ResultsUri |
| Only here | `start_date`, `administrative_organization_id` (VIP links election offices from State and Locality), `identifiers` |

### Contests ↔ VIP contest elements

| | |
|---|---|
| Same idea | `name` = **Name**; `division_id` = **ElectoralDistrictId**; `ballot_title` = BallotTitle; `ballot_subtitle` = BallotSubTitle; `sequence_order` = SequenceOrder; `vote_variation` = VoteVariation (VIP's `1-of-m` has no value here and is stored as given); `identifiers` = ExternalIdentifiers |
| Only in VIP | Abbreviation; HasRotation; ElectorateSpecification (who may vote, as text); BallotSelectionIds (here a result names its contest) |
| Only here | `election_id` (a VIP feed holds one election), `runoff_for_contest_id` |

**CandidateContest ↔ `CandidateContest`**

| | |
|---|---|
| Same idea | `number_elected` = NumberElected; `votes_allowed` = VotesAllowed; `primary_party_ids` = PrimaryPartyIds; `posts` ≈ OfficeIds |
| Only here | `number_runoff`; `previous_term_unexpired` (VIP records this as an Office term of type `unexpired-term`) |

**BallotMeasureContest ↔ `BallotMeasureContest`**

| | |
|---|---|
| Same idea | `classification` = Type (VIP has no `recall`); `description` = FullText; `summary_text` = SummaryText; `passage_threshold` = PassageThreshold |
| Only in VIP | ProStatement / ConStatement; EffectOfAbstain; InfoUri |
| Only here | `options` (VIP makes each option a BallotMeasureSelection) |

**RetentionContest ↔ `RetentionContest`**

| | |
|---|---|
| Only in VIP | **CandidateId**; OfficeId |
| Only here | `membership_id` (the officeholder's term instead of a candidate) |

**PartyContest ↔ `PartyContest`**

| | |
|---|---|
| Only here | `parties` (VIP lists parties as PartySelections), `parties[].is_incumbent` |

### Candidacy ↔ `Candidate`

| | |
|---|---|
| Same idea | `ballot_name` = **BallotName**; `person_id` = PersonId; `party_id` = PartyId; `filed_date` = FileDate; `is_incumbent` = IsIncumbent; `pre_election_status` = PreElectionStatus; `top_ticket_candidacy_id` ≈ IsTopTicket (a link here, a flag in VIP); `identifiers` = ExternalIdentifiers |
| Only in VIP | ContactInformation (on the Person here); PostElectionStatus (on the SelectionResult here) |
| Only here | `contest_id`, `post_id` (VIP links a candidate to a contest through a CandidateSelection) |

### SelectionResult ↔ `CandidateSelection` / `BallotMeasureSelection` / `PartySelection`

VIP selections list the choices on the ballot and carry no counts.

| | |
|---|---|
| Same idea | `candidacy_id` ≈ **CandidateIds**; `ballot_selection` = **Selection**; `party_id` ≈ **PartyIds**; `is_write_in` = IsWriteIn; `endorsement_party_ids` = EndorsementPartyIds; `sequence_order` = SequenceOrder; `post_election_status` ≈ Candidate PostElectionStatus (VIP has no `defeated`) |
| Only in VIP | CandidateIds and PartyIds as **lists** (tickets); here one `candidacy_id` or `party_id`, with running mates linked by `top_ticket_candidacy_id` |
| Only here | `vote_counts` |

### ContestResult and VoteCount ↔ none

VIP carries no results; Election ResultsUri links to where they are
published.

### Proceedings ↔ none

Event, Motion, VoteEvent, Vote, and Speech have no VIP equivalent; VIP
covers elections only.

### Shared building blocks

| Model | VIP |
|---|---|
| Identifier | `ExternalIdentifier`: `value` = **Value**. VIP's **Type** is a code list (`fips`, `ocd-id`, `local-level`, `state-level`, `national-level`, `other`, with OtherType); here `authority` + `id_type` are more specific. A FIPS code is `census` + `geoid` (or `statefp` for a state) here. |
| ContactDetail | `ContactInformation`: address, email, phone, fax, and URL details (flat `type`/`value` entries here; AddressLine, Email, Phone, Fax, Uri lists grouped in one object in VIP). `label` = Email, Phone, or Uri annotation. VIP also has Name, Directions, LatLng, and HoursOpenId. |
| Source / Sourcing | VIP `Source` describes the whole feed: `source_name` = **Name**; `retrieval_date` ≈ **DateTime** (when the feed was made); `source_description` = Description; `source_url` ≈ OrganizationUri. VIP has no per-element sources. |
| Image | Party LogoUri and PollingLocation PhotoUri are URLs only; `Image` also carries a license. |

## No VIP equivalent

Jurisdiction, Membership, LegislativeSession, ContestResult, VoteCount,
Event, Motion, VoteEvent, Vote, Speech, Relationship (other than a
precinct's districts), Review, Metadata.

## Not modeled here

- Polling places and drop boxes (`PollingLocation`) and their hours
  (`HoursOpen`).
- Street segments (`StreetSegment`): the address ranges that assign a voter
  to a precinct.
- Ballot styles (`BallotStyle`, `OrderedContest`): which contests appear on
  which ballot, in what order.
- Election office voter services, web links, and notices
  (`ElectionAdministration`, `Department`, `VoterService`, `ElectionNotice`).
- Voter registration and absentee deadlines and rules on `Election`.
- Text in several languages (`InternationalizedText`).
