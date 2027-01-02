"""Elections, contests, candidacies, and results.

Elections are dynamic data that attach to the stable records: a contest is
held in a Division and fills Posts; a candidacy names a Person and a Post; a
result reports a contest's counts for a reporting Division.

Elections, contests, and candidacies follow Open Civic Data's elections
proposal (OCDEP 20). OCDEP 20 leaves results to a later proposal, so results
follow the NIST Election Results Common Data Format (SP 1500-100 v2), whose
vote-count types also cover the OpenElections result columns. As elsewhere in this
package, references name the referenced record by its OCD ID, or by its id
when it has none, provenance is one
``sourcing`` index, and each relationship is stored once — on the record
that points (a Contest names its Election; an Election lists no Contests).

References: https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0020.rst,
https://pages.nist.gov/ElectionResultsReporting/
"""

import datetime as dt
from enum import Enum
from typing import Annotated, Any, ClassVar, Literal
from uuid import UUID

from pydantic import Field, model_validator

from civic_schemas.ids import generate_id, key_link, key_text
from civic_schemas.shared.base import CivicEnum, CivicModel, NonEmptyStr
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.ocdid import (
    CandidacyRef,
    ContestRef,
    DivisionRef,
    ElectionRef,
    MembershipRef,
    OrganizationRef,
    PersonRef,
    PostRef,
    record_ocdid_field,
)
from civic_schemas.shared.record import Record


def _code(value: Any) -> str:
    """An open-list value as text: an Enum's value, or the string as given."""
    if value is None:
        return ""
    return str(value.value) if isinstance(value, Enum) else str(value)


class _ElectionRecord(Record):
    """Fields shared by election records.

    The lists of kinds and statuses (ElectionType, VoteVariation, and so on)
    follow NIST and also accept other values, stored as given.
    """



class ElectionType(CivicEnum):
    """Kind of election (NIST ElectionType)."""

    GENERAL = "general"
    PRIMARY = "primary"
    PARTISAN_PRIMARY_OPEN = "partisan-primary-open"
    PARTISAN_PRIMARY_CLOSED = "partisan-primary-closed"
    RUNOFF = "runoff"
    SPECIAL = "special"
    OTHER = "other"


class Election(_ElectionRecord):
    """A collection of contests held on one date, administered for one Division.
    """

    ocdid_type: ClassVar[str | None] = "election"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from division_id, date, and name. Derived when omitted, checked when given.",
    )
    ocdid: str | None = record_ocdid_field("election")
    name: NonEmptyStr = Field(description="e.g. '2025 General Election'.")
    classification: ElectionType | str | None = Field(
        default=None,
        union_mode="left_to_right", description="Kind of election, e.g. general, primary, runoff."
    )
    date: dt.date = Field(description="Election day: the last day of voting.")
    start_date: dt.date | None = Field(
        default=None,
        description="First day of voting, e.g. when early or mail voting opens. None when voting is on election day only.",
    )
    division_id: DivisionRef | None = Field(
        default=None,
        description="The broadest Division the election covers, e.g. the state: its OCD ID (recommended), or its id when it has no OCD ID.",
    )
    administrative_organization_id: OrganizationRef | None = Field(
        default=None,
        description="The Organization that administers the election, e.g. a county elections office: its OCD ID, or its id when it has none.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Election":
        if self.start_date is not None and self.start_date > self.date:
            raise ValueError("start_date cannot be after the election date")
        derived = generate_id(
            f"election:{key_link(self.division_id)}/{self.date.isoformat()}"
            f"/{key_text(self.name)}"
        )
        self._settle_id(derived)
        self._settle_ocdid(derived)
        return self


class VoteVariation(CivicEnum):
    """How votes are cast and counted in a contest (NIST VoteVariation)."""

    PLURALITY = "plurality"
    MAJORITY = "majority"
    SUPER_MAJORITY = "super-majority"
    RCV = "rcv"
    APPROVAL = "approval"
    N_OF_M = "n-of-m"
    CUMULATIVE = "cumulative"
    BORDA = "borda"
    RANGE = "range"
    PROPORTIONAL = "proportional"
    OTHER = "other"


class BallotMeasureType(CivicEnum):
    """Kind of ballot measure (NIST BallotMeasureType)."""

    BALLOT_MEASURE = "ballot-measure"
    INITIATIVE = "initiative"
    REFERENDUM = "referendum"
    RECALL = "recall"
    OTHER = "other"


class _ContestBase(_ElectionRecord):
    """Fields shared by every kind of contest.

    Every kind of contest shares one OCD ID type, ``ocd-contest/<id>``, as
    they share one id key.
    """

    ocdid_type: ClassVar[str | None] = "contest"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from election_id and name. Derived when omitted, checked when given.",
    )
    ocdid: str | None = record_ocdid_field("contest")
    name: NonEmptyStr = Field(description="Name as it appears on the ballot.")
    election_id: ElectionRef = Field(
        description="The Election the contest is part of: its OCD ID, or its id when it has none."
    )
    division_id: DivisionRef | None = Field(
        default=None,
        description="The Division voting in the contest, within the Election's division: its OCD ID (recommended), or its id when it has no OCD ID.",
    )
    runoff_for_contest_id: ContestRef | None = Field(
        default=None,
        description="The contest this one is a runoff for: its OCD ID, or its id when it has none.",
    )
    ballot_title: str | None = Field(
        default=None, description="Title as printed on the ballot."
    )
    ballot_subtitle: str | None = Field(
        default=None, description="Subtitle as printed on the ballot."
    )
    sequence_order: int | None = Field(
        default=None, ge=0, description="Position of the contest on the ballot."
    )
    vote_variation: VoteVariation | str | None = Field(
        default=None,
        union_mode="left_to_right",
        description="How votes are cast and counted, e.g. plurality, majority, rcv.",
    )

    @model_validator(mode="after")
    def derive_id(self):
        derived = generate_id(
            f"contest:{key_link(self.election_id)}/{key_text(self.name)}"
        )
        self._settle_id(derived)
        self._settle_ocdid(derived)
        return self


class ContestPost(CivicModel):
    """A Post filled by a candidate contest."""

    post_id: PostRef = Field(
        description="The Post: its OCD ID, or its id when it has none."
    )
    sort_order: int | None = Field(
        default=None, description="Order of the post among the contest's posts."
    )


class CandidateContest(_ContestBase):
    """A contest among candidates for one or more Posts.
    """

    contest_type: Literal["candidate"] = "candidate"
    posts: list[ContestPost] = Field(
        default_factory=list, description="The Posts this contest fills."
    )
    primary_party_ids: list[OrganizationRef] = Field(
        default_factory=list,
        description="The party Organizations whose primary this is, each by OCD ID, or by id when it has none; empty for a nonpartisan or general contest.",
    )
    previous_term_unexpired: bool = Field(
        default=False,
        description="True when filling the rest of a term someone else left early.",
    )
    number_elected: int = Field(
        default=1, ge=1, description="How many candidates are elected."
    )
    votes_allowed: int = Field(
        default=1, ge=1, description="How many candidates a voter may choose."
    )
    number_runoff: int | None = Field(
        default=None, ge=0, description="How many candidates advance to a runoff."
    )


class BallotMeasureContest(_ContestBase):
    """A contest on a ballot measure, e.g. a proposition, initiative, or recall.
    """

    contest_type: Literal["ballot_measure"] = "ballot_measure"
    options: list[str] = Field(
        default_factory=list,
        description="Choices on the ballot, e.g. ['yes', 'no']. Empty when not yet known; never a single choice.",
    )
    description: str | None = Field(default=None, description="Text of the measure.")
    summary_text: str | None = Field(
        default=None, description="Summary of the measure as given to voters."
    )
    passage_threshold: str | None = Field(
        default=None, description="Vote needed to pass, e.g. 'two-thirds'."
    )
    classification: BallotMeasureType | str | None = Field(
        default=None,
        union_mode="left_to_right",
        description="Kind of measure, e.g. initiative, referendum, recall.",
    )

    @model_validator(mode="after")
    def check_options(self) -> "BallotMeasureContest":
        if len(self.options) == 1:
            raise ValueError(
                "A ballot measure's options list two or more choices, or none when "
                "they are not yet known"
            )
        return self


class RetentionContest(BallotMeasureContest):
    """A vote on whether an officeholder keeps their seat, e.g. judicial retention.
    """

    contest_type: Literal["retention"] = "retention"  # type: ignore[assignment]
    membership_id: MembershipRef | None = Field(
        default=None,
        description="The Membership (the officeholder's term) being decided: its OCD ID, or its id when it has none.",
    )


class ContestParty(CivicModel):
    """A party on the ballot in a party contest."""

    party_id: OrganizationRef = Field(
        description="The party Organization: its OCD ID, or its id when it has none."
    )
    is_incumbent: bool | None = None


class PartyContest(_ContestBase):
    """A contest among parties, e.g. a party-list or party-preference vote.
    """

    contest_type: Literal["party"] = "party"
    parties: list[ContestParty] = Field(default_factory=list)


#: Any contest, loaded by its ``contest_type``.
Contest = Annotated[
    CandidateContest | BallotMeasureContest | RetentionContest | PartyContest,
    Field(discriminator="contest_type"),
]


class PreElectionStatus(CivicEnum):
    """A candidacy's status before the vote (NIST CandidatePreElectionStatus, plus write-in)."""

    FILED = "filed"
    QUALIFIED = "qualified"
    WITHDRAWN = "withdrawn"
    WRITE_IN = "write-in"


class Candidacy(_ElectionRecord):
    """A person running for a Post in a candidate contest.

    ``person_id`` is required: names do not identify people. Two candidates
    can share a name, and one person can run for different offices over
    time under different ballot names; the Person id keeps them apart and
    links one person's candidacies and memberships together.
    """

    ocdid_type: ClassVar[str | None] = "candidacy"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from contest_id, post_id, and person_id. Derived when omitted, checked when given.",
    )
    ocdid: str | None = record_ocdid_field("candidacy")
    person_id: PersonRef = Field(
        description="The Person running: their OCD ID, or their id when they have none."
    )
    ballot_name: NonEmptyStr = Field(
        description="Name as printed on the ballot, which may differ from the Person's name."
    )
    contest_id: ContestRef = Field(
        description="The CandidateContest: its OCD ID, or its id when it has none."
    )
    post_id: PostRef | None = Field(
        default=None,
        description="The Post sought: its OCD ID, or its id when it has none.",
    )
    party_id: OrganizationRef | None = Field(
        default=None,
        description="The party Organization: its OCD ID, or its id when it has none.",
    )
    filed_date: dt.date | None = None
    pre_election_status: PreElectionStatus | str | None = Field(
        default=None,
        union_mode="left_to_right",
        description="Status before the vote: filed, qualified, withdrawn, or write-in.",
    )
    is_incumbent: bool | None = None
    top_ticket_candidacy_id: CandidacyRef | None = Field(
        default=None,
        description="The top-of-ticket Candidacy, for a running mate: its OCD ID, or its id when it has none.",
    )

    @model_validator(mode="after")
    def derive_id(self) -> "Candidacy":
        derived = generate_id(
            f"candidacy:{key_link(self.contest_id)}/{key_link(self.post_id)}"
            f"/{key_link(self.person_id)}"
        )
        self._settle_id(derived)
        self._settle_ocdid(derived)
        return self


class ResultsStatus(CivicEnum):
    """How final a set of results is (NIST ResultsStatus)."""

    PRE_ELECTION = "pre-election"
    UNOFFICIAL_PARTIAL = "unofficial-partial"
    UNOFFICIAL_COMPLETE = "unofficial-complete"
    RECOUNT = "recount"
    CORRECTION = "correction"
    CERTIFIED = "certified"


class CountType(CivicEnum):
    """How a set of votes was cast or counted (NIST CountItemType).

    OpenElections columns map to: ``votes`` → total, ``election_day`` →
    election-day, ``early_voting`` → early, ``absentee`` → absentee,
    ``provisional`` → provisional.
    """

    TOTAL = "total"
    ELECTION_DAY = "election-day"
    EARLY = "early"
    ABSENTEE = "absentee"
    ABSENTEE_MAIL = "absentee-mail"
    ABSENTEE_IN_PERSON = "absentee-in-person"
    ABSENTEE_FWAB = "absentee-fwab"
    UOCAVA = "uocava"
    PROVISIONAL = "provisional"
    WRITE_IN = "write-in"
    SEATS = "seats"
    OTHER = "other"


class CandidatePostElectionStatus(CivicEnum):
    """A selection's outcome (NIST CandidatePostElectionStatus)."""

    WINNER = "winner"
    PROJECTED_WINNER = "projected-winner"
    ADVANCED_TO_RUNOFF = "advanced-to-runoff"
    DEFEATED = "defeated"
    WITHDRAWN = "withdrawn"


class VoteCount(CivicModel):
    """Votes of one type for one selection (NIST VoteCounts)."""

    type: CountType | str = Field(default=CountType.TOTAL, union_mode="left_to_right")
    count: int = Field(ge=0)
    is_suppressed_for_privacy: bool = Field(
        default=False,
        description="True when the count is withheld to protect ballot secrecy.",
    )
    round: int | None = Field(
        default=None,
        ge=1,
        description="Tabulation round, for ranked-choice contests. None for a single-round count.",
    )


class SelectionResult(CivicModel):
    """The counts for one choice in a contest (NIST ContestSelection with its VoteCounts).

    Names exactly one choice: a Candidacy, a ballot-measure selection, or a
    party. Aggregated write-ins set ``is_write_in`` and name no candidacy.
    """

    candidacy_id: CandidacyRef | None = Field(
        default=None,
        description="The Candidacy, in a candidate contest: its OCD ID, or its id when it has none.",
    )
    ballot_selection: str | None = Field(
        default=None,
        description="The ballot-measure option, e.g. 'yes'; one of the contest's options.",
    )
    party_id: OrganizationRef | None = Field(
        default=None,
        description="The party Organization, in a party contest: its OCD ID, or its id when it has none.",
    )
    is_write_in: bool = Field(default=False, description="True for write-in votes.")
    endorsement_party_ids: list[OrganizationRef] = Field(
        default_factory=list,
        description="Other party Organizations the candidate also appears under (fusion voting), each by OCD ID, or by id when it has none.",
    )
    sequence_order: int | None = Field(
        default=None, ge=0, description="Position of the selection on the ballot."
    )
    vote_counts: list[VoteCount] = Field(default_factory=list)
    post_election_status: CandidatePostElectionStatus | str | None = Field(
        default=None,
        union_mode="left_to_right", description="Outcome for this selection, e.g. winner."
    )

    @model_validator(mode="after")
    def check_selection(self) -> "SelectionResult":
        chosen = [
            value
            for value in (self.candidacy_id, self.ballot_selection, self.party_id)
            if value is not None
        ]
        if len(chosen) > 1 or (not chosen and not self.is_write_in):
            raise ValueError(
                "A selection names exactly one of candidacy_id, ballot_selection, "
                "or party_id (or is an aggregated write-in)"
            )
        keys = [(count.type, count.round) for count in self.vote_counts]
        repeated = sorted(
            {
                _code(count_type) + (f" round {rnd}" if rnd else "")
                for count_type, rnd in keys
                if keys.count((count_type, rnd)) > 1
            }
        )
        if repeated:
            raise ValueError(
                f"Each count type appears once per round; repeated: {repeated}"
            )
        return self


class ContestResult(_ElectionRecord):
    """The reported results of one contest for one reporting Division.

    Results for a precinct, county, or the whole contest are separate records
    (NIST reports counts per GpUnit; here the reporting unit is an OCD
    Division). There is one record per contest and Division, updated in
    place as the results move from unofficial to certified; ``status`` and
    ``reported_at`` describe the latest report.
    """

    ocdid_type: ClassVar[str | None] = "contest_result"

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from contest_id and division_id. Derived when omitted, checked when given.",
    )
    ocdid: str | None = record_ocdid_field("contest_result")
    contest_id: ContestRef = Field(
        description="The Contest: its OCD ID, or its id when it has none."
    )
    division_id: DivisionRef | None = Field(
        default=None,
        description="The reporting unit: the Division these counts cover, e.g. a precinct, county, or the contest's whole division. Its OCD ID (recommended), or its id when it has no OCD ID.",
    )
    status: ResultsStatus | str | None = Field(
        default=None,
        union_mode="left_to_right",
        description="How final the results are, e.g. unofficial-partial or certified. None when not reported.",
    )
    reported_at: CivicDateTime | None = Field(
        default=None, description="When these results were published."
    )
    sub_units_reported: int | None = Field(
        default=None,
        ge=0,
        description="Reporting sub-units (e.g. precincts) counted so far.",
    )
    total_sub_units: int | None = Field(
        default=None, ge=0, description="Reporting sub-units in total."
    )
    ballots_cast: int | None = Field(default=None, ge=0)
    ballots_outstanding: int | None = Field(
        default=None, ge=0, description="Ballots not yet counted."
    )
    ballots_rejected: int | None = Field(default=None, ge=0)
    overvotes: int | None = Field(default=None, ge=0)
    undervotes: int | None = Field(default=None, ge=0)
    write_ins: int | None = Field(
        default=None, ge=0, description="Total write-in votes, when not itemized."
    )
    selections: list[SelectionResult] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_sub_units(self) -> "ContestResult":
        if (
            self.sub_units_reported is not None
            and self.total_sub_units is not None
            and self.sub_units_reported > self.total_sub_units
        ):
            raise ValueError("sub_units_reported exceeds total_sub_units")
        return self

    @model_validator(mode="after")
    def derive_id(self) -> "ContestResult":
        derived = generate_id(
            f"result:{key_link(self.contest_id)}/{key_link(self.division_id)}"
        )
        self._settle_id(derived)
        self._settle_ocdid(derived)
        return self
