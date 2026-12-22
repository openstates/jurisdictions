from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from civic_schemas.election import (
    BallotMeasureContest,
    Candidacy,
    CandidateContest,
    Contest,
    ContestParty,
    ContestPost,
    ContestResult,
    CountType,
    Election,
    ElectionType,
    PartyContest,
    PreElectionStatus,
    ResultsStatus,
    RetentionContest,
    SelectionResult,
    VoteCount,
)
from civic_schemas.ids import generate_id

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
WA ="ocd-division/country:us/state:wa"
SEATTLE = f"{WA}/place:seattle"
DISTRICT_1 = f"{SEATTLE}/council_district:1"
SEAT = uuid4()
PERSON = uuid4()
PARTY = uuid4()


def _election() -> Election:
    return Election(created_at=CREATED_AT, 
        name="2025 General Election", date=date(2025, 11, 4), division_id=WA
    )


def test_election_id_is_derived_from_division_date_and_name() -> None:
    assert _election().id == _election().id
    assert (
        _election().id
        != Election(created_at=CREATED_AT, name="2025 Primary", date=date(2025, 8, 5), division_id=WA).id
    )


def test_election_division_must_be_a_division_ocdid() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        Election(created_at=CREATED_AT, 
            name="x",
            date=date(2025, 11, 4),
            division_id="ocd-jurisdiction/country:us/state:wa/government",
        )


def test_candidate_contest_names_its_posts() -> None:
    contest = CandidateContest(created_at=CREATED_AT, 
        name="Seattle City Council District 1",
        election_id=_election().id,
        division_id=DISTRICT_1,
        posts=[ContestPost(post_id=SEAT)],
    )
    assert contest.number_elected == 1
    assert contest.previous_term_unexpired is False
    assert CandidateContest(
        name="x", election_id=_election().id, division_id=DISTRICT_1
    ).posts == []


def test_ballot_measure_contest_needs_two_options() -> None:
    contest = BallotMeasureContest(created_at=CREATED_AT, 
        name="Proposition 1",
        election_id=_election().id,
        division_id=SEATTLE,
        options=["yes", "no"],
        passage_threshold="50% plus one vote",
    )
    assert contest.options == ["yes", "no"]
    with pytest.raises(ValidationError):
        BallotMeasureContest(created_at=CREATED_AT, 
            name="x", election_id=_election().id, division_id=SEATTLE, options=["yes"]
        )


def test_retention_contest_names_the_membership() -> None:
    membership = uuid4()
    contest = RetentionContest(created_at=CREATED_AT, 
        name="Retain Judge Doe",
        election_id=_election().id,
        division_id=WA,
        options=["yes", "no"],
        membership_id=membership,
    )
    assert contest.membership_id == membership


def test_party_contest_names_its_parties() -> None:
    contest = PartyContest(created_at=CREATED_AT, 
        name="Party preference",
        election_id=_election().id,
        division_id=WA,
        parties=[ContestParty(party_id=PARTY, is_incumbent=True)],
    )
    assert contest.parties[0].party_id == PARTY


def test_contests_load_by_type() -> None:
    adapter = TypeAdapter(list[Contest])
    election_id = _election().id
    loaded = adapter.validate_python(
        [
            {
                "contest_type": "candidate",
                "created_at": CREATED_AT,
                "name": "District 1",
                "election_id": election_id,
                "division_id": DISTRICT_1,
                "posts": [{"post_id": SEAT}],
            },
            {
                "contest_type": "ballot_measure",
                "created_at": CREATED_AT,
                "name": "Prop 1",
                "election_id": election_id,
                "division_id": SEATTLE,
                "options": ["yes", "no"],
            },
        ]
    )
    assert [type(contest) for contest in loaded] == [
        CandidateContest,
        BallotMeasureContest,
    ]
    assert adapter.validate_python(adapter.dump_python(loaded, mode="json")) == loaded


def test_candidacy_links_a_person_to_a_contest_and_post() -> None:
    contest_id = uuid4()
    candidacy = Candidacy(created_at=CREATED_AT, 
        person_id=PERSON,
        ballot_name="Jane Doe",
        contest_id=contest_id,
        post_id=SEAT,
        party_id=PARTY,
        pre_election_status="qualified",
        filed_date=date(2025, 5, 16),
    )
    assert candidacy.pre_election_status is PreElectionStatus.QUALIFIED
    assert (
        candidacy.id
        == Candidacy(created_at=CREATED_AT, 
            person_id=PERSON,
            ballot_name="J. Doe",
            contest_id=contest_id,
            post_id=SEAT,
        ).id
    )


def test_candidacy_requires_a_person() -> None:
    """A Person id tells apart people who share a name, and follows one person across offices."""
    with pytest.raises(ValidationError, match="person_id"):
        Candidacy(created_at=CREATED_AT, ballot_name="Jane Doe", contest_id=uuid4(), post_id=SEAT)


def test_same_ballot_name_different_people_are_different_candidacies() -> None:
    contest_id = uuid4()
    first = Candidacy(created_at=CREATED_AT, 
        person_id=uuid4(),
        ballot_name="Jane Doe",
        contest_id=contest_id,
        post_id=SEAT,
    )
    second = Candidacy(created_at=CREATED_AT, 
        person_id=uuid4(),
        ballot_name="Jane Doe",
        contest_id=contest_id,
        post_id=SEAT,
    )
    assert first.id != second.id


def test_election_models_keep_unknown_fields() -> None:
    assert "results" not in Election.model_fields
    election = Election(
        created_at=CREATED_AT, name="x", date=date(2025, 1, 1), division_id=WA, results=[]
    )
    assert election.model_extra == {"results": []}


# --- Results ---

KING_COUNTY = f"{WA}/county:king"


def _contest() -> CandidateContest:
    return CandidateContest(created_at=CREATED_AT, 
        name="District 1",
        election_id=_election().id,
        division_id=DISTRICT_1,
        posts=[ContestPost(post_id=SEAT)],
    )


def test_contest_result_reports_counts_by_selection_and_type() -> None:
    candidacy = Candidacy(created_at=CREATED_AT, 
        person_id=PERSON,
        ballot_name="Jane Doe",
        contest_id=_contest().id,
        post_id=SEAT,
    )
    result = ContestResult(created_at=CREATED_AT, 
        contest_id=_contest().id,
        division_id=DISTRICT_1,
        status="unofficial-partial",
        ballots_cast=1200,
        undervotes=14,
        selections=[
            SelectionResult(
                candidacy_id=candidacy.id,
                vote_counts=[
                    VoteCount(type="total", count=700),
                    VoteCount(type="election-day", count=400),
                    VoteCount(type="absentee-mail", count=300),
                ],
                post_election_status="projected-winner",
            ),
            SelectionResult(is_write_in=True, vote_counts=[VoteCount(count=12)]),
        ],
    )
    assert result.status is ResultsStatus.UNOFFICIAL_PARTIAL
    assert result.selections[1].vote_counts[0].type is CountType.TOTAL
    assert ContestResult.model_validate(result.model_dump(mode="json")) == result


def test_results_for_a_reporting_unit_are_one_record_updated_in_place() -> None:
    first = ContestResult(created_at=CREATED_AT,
        contest_id=_contest().id,
        division_id=KING_COUNTY,
        status="unofficial-partial",
        reported_at="2025-11-04T22:00:00Z",
    )
    later = ContestResult(created_at=CREATED_AT,
        contest_id=_contest().id,
        division_id=KING_COUNTY,
        status="certified",
        reported_at="2025-11-25T12:00:00Z",
    )
    assert first.id == later.id == generate_id(
        f"result:{_contest().id}/{generate_id(KING_COUNTY)}"
    )
    assert first.id == ContestResult.model_validate(first.model_dump()).id


def test_ballot_measure_and_party_selections() -> None:
    assert SelectionResult(ballot_selection="yes", vote_counts=[VoteCount(count=5)])
    assert SelectionResult(party_id=PARTY, vote_counts=[VoteCount(count=5)])


def test_selection_names_exactly_one_choice() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        SelectionResult(vote_counts=[VoteCount(count=1)])
    with pytest.raises(ValidationError, match="exactly one"):
        SelectionResult(candidacy_id=uuid4(), party_id=PARTY)


def test_selection_counts_each_type_once() -> None:
    with pytest.raises(ValidationError, match="total"):
        SelectionResult(
            ballot_selection="yes",
            vote_counts=[VoteCount(count=1), VoteCount(count=2)],
        )


def test_counts_cannot_be_negative() -> None:
    with pytest.raises(ValidationError):
        VoteCount(count=-1)
    with pytest.raises(ValidationError):
        ContestResult(created_at=CREATED_AT, contest_id=uuid4(), division_id=WA, ballots_cast=-1)


def test_result_reporting_unit_must_be_a_division() -> None:
    with pytest.raises(ValidationError, match="division_id"):
        ContestResult(created_at=CREATED_AT, 
            contest_id=uuid4(),
            division_id="ocd-jurisdiction/country:us/state:wa/government",
        )


# --- Election type and voting period ---

NIST_ELECTION_TYPES = [
    "general",
    "primary",
    "partisan-primary-open",
    "partisan-primary-closed",
    "runoff",
    "special",
    "other",
]


@pytest.mark.parametrize("value", NIST_ELECTION_TYPES)
def test_election_classification_uses_nist_election_types(value) -> None:
    election = Election(created_at=CREATED_AT, 
        name="x", date=date(2025, 11, 4), division_id=WA, classification=value
    )
    assert election.classification == ElectionType(value)


def test_election_classification_keeps_other_values() -> None:
    election = Election(
        name="x", date=date(2025, 11, 4), division_id=WA, classification="municipal"
    )
    assert election.classification == "municipal"
    assert Election(
        name="x", date=date(2025, 11, 4), classification="Partisan_Primary_Open"
    ).classification.value == "partisan-primary-open"


def test_election_classification_and_start_date_are_optional() -> None:
    election = _election()
    assert election.classification is None
    assert election.start_date is None


def test_election_start_date_cannot_follow_election_day() -> None:
    assert Election(created_at=CREATED_AT, 
        name="x", date=date(2025, 11, 4), division_id=WA, start_date=date(2025, 10, 17)
    )
    assert Election(created_at=CREATED_AT, 
        name="x", date=date(2025, 11, 4), division_id=WA, start_date=date(2025, 11, 4)
    )
    with pytest.raises(ValidationError, match="start_date"):
        Election(created_at=CREATED_AT, 
            name="x",
            date=date(2025, 11, 4),
            division_id=WA,
            start_date=date(2025, 11, 5),
        )


def test_classification_and_start_date_do_not_change_the_election_id() -> None:
    enriched = Election(created_at=CREATED_AT, 
        name="2025 General Election",
        date=date(2025, 11, 4),
        division_id=WA,
        classification="general",
        start_date=date(2025, 10, 17),
    )
    assert enriched.id == _election().id


def test_election_round_trips_with_classification_and_start_date() -> None:
    election = Election(created_at=CREATED_AT, 
        name="2025 General Election",
        date=date(2025, 11, 4),
        division_id=WA,
        classification="general",
        start_date=date(2025, 10, 17),
    )
    assert Election.model_validate(election.model_dump(mode="json")) == election


# --- Without OCD IDs ---


def test_election_division_is_optional() -> None:
    election = Election(
        created_at=CREATED_AT, name="2025 General Election", date=date(2025, 11, 4)
    )
    assert election.division_id is None
    assert election.id is not None
    assert election.id != _election().id


def test_election_id_with_a_division_is_unchanged() -> None:
    assert _election().id == Election.model_validate(_election().model_dump()).id


def test_contest_division_is_optional() -> None:
    contest = CandidateContest(
        created_at=CREATED_AT,
        name="District 1",
        election_id=_election().id,
        posts=[ContestPost(post_id=SEAT)],
    )
    assert contest.division_id is None
    assert contest.id == _contest().id


def test_election_records_can_name_a_division_by_id() -> None:
    district = uuid4()
    election = Election(
        created_at=CREATED_AT,
        name="2025 General Election",
        date=date(2025, 11, 4),
        division_id=str(district),
    )
    contest = CandidateContest(
        created_at=CREATED_AT,
        name="District 1",
        election_id=election.id,
        division_id=district,
        posts=[ContestPost(post_id=SEAT)],
    )
    result = ContestResult(
        created_at=CREATED_AT, contest_id=contest.id, division_id=district
    )
    assert election.division_id == contest.division_id == result.division_id == district
    assert election.id != _election().id
    assert Election.model_validate(election.model_dump(mode="json")) == election


def test_contest_result_division_is_optional() -> None:
    result = ContestResult(created_at=CREATED_AT, contest_id=_contest().id)
    assert result.division_id is None
    assert result.id is not None
