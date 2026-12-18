from datetime import UTC, date, datetime
from uuid import uuid4

import yaml

from civic_schemas.election import (
    BallotMeasureContest,
    Candidacy,
    CandidateContest,
    ContestResult,
    Election,
    PartyContest,
    RetentionContest,
)
from civic_schemas.ids import generate_id
from civic_schemas.membership import Membership
from civic_schemas.person import Person
from civic_schemas.proceedings import Event, Motion, Speech, Vote, VoteEvent
from src.graph_integrity import (
    IntegrityIssue,
    IssueKind,
    check_integrity,
    load_corpus,
)
from src.models.division import Division
from src.models.jurisdiction import Jurisdiction
from src.models.organization import Organization

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)

ASOF = datetime(2026, 1, 1, tzinfo=UTC)
WA = "ocd-division/country:us/state:wa"
SEATTLE = f"{WA}/place:seattle"
DISTRICT_1 = f"{SEATTLE}/council_district:1"
WA_GOV = "ocd-jurisdiction/country:us/state:wa/government"
SEATTLE_GOV = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
TACOMA_GOV = "ocd-jurisdiction/country:us/state:wa/place:tacoma/government"


def _division(ocdid: str, jurisdiction_id: str | None) -> Division:
    return Division(
        ocdid=ocdid,
        country="us",
        display_name=ocdid.rsplit(":", 1)[-1],
        jurisdiction_id=jurisdiction_id,
        accurate_asof=ASOF, created_at=ASOF,
    )


def _jurisdiction(ocdid: str, **fields) -> Jurisdiction:
    return Jurisdiction(
        ocdid=ocdid,
        name=ocdid,
        classification="government",
        accurate_asof=ASOF, created_at=ASOF,
        **fields,
    )


def _corpus() -> tuple[list[Division], list[Jurisdiction]]:
    return (
        [
            _division(WA, WA_GOV),
            _division(SEATTLE, SEATTLE_GOV),
            _division(DISTRICT_1, SEATTLE_GOV),
        ],
        [
            _jurisdiction(WA_GOV, administrative_levels=["administrativeArea1"]),
            _jurisdiction(
                SEATTLE_GOV,
                administrative_levels=["locality"],
                organizations=[
                    {
                        "created_at": CREATED_AT, "name": "Seattle City Council",
                        "posts": [
                            {
                                "label": "District 1",
                                "classification": "district",
                                "division_id": DISTRICT_1,
                            }
                        ],
                        "legislative_sessions": [{"identifier": "2024-2027"}],
                    }
                ],
            ),
        ],
    )


def _kinds(issues) -> set[tuple[IssueKind, str]]:
    return {(issue.kind, issue.record_id) for issue in issues}


def test_a_consistent_corpus_has_no_issues() -> None:
    assert check_integrity(*_corpus()) == []


def test_relationship_targets_must_exist() -> None:
    from civic_schemas.organization import organization_id

    divisions, jurisdictions = _corpus()
    council = organization_id(SEATTLE_GOV, "Seattle City Council")
    missing = organization_id(WA_GOV, "Example Boundary Commission")
    jurisdictions[0] = _jurisdiction(
        WA_GOV,
        administrative_levels=["administrativeArea1"],
        relationships=[
            {"relationship_type": "funder", "target_model": "Organization", "target_id": str(council)},
            {"relationship_type": "funder", "target_model": "Jurisdiction", "target_id": generate_id(SEATTLE_GOV)},
        ],
    )
    assert check_integrity(divisions, jurisdictions) == []

    jurisdictions[0] = _jurisdiction(
        WA_GOV,
        administrative_levels=["administrativeArea1"],
        relationships=[
            {
                "relationship_type": "boundary_authority",
                "target_model": "Organization",
                "target_id": str(missing),
            },
            {"relationship_type": "funder", "target_model": "Jurisdiction", "target_id": generate_id(TACOMA_GOV)},
        ],
    )
    issues = check_integrity(divisions, jurisdictions)
    assert {
        (issue.kind, issue.record_id, issue.reference) for issue in issues
    } == {
        (IssueKind.MISSING_RELATIONSHIP_TARGET, WA_GOV, str(missing)),
        (IssueKind.MISSING_RELATIONSHIP_TARGET, WA_GOV, str(generate_id(TACOMA_GOV))),
    }


def test_a_relationship_target_of_the_wrong_model_is_missing() -> None:
    divisions, jurisdictions = _corpus()
    jurisdictions[0] = _jurisdiction(
        WA_GOV,
        administrative_levels=["administrativeArea1"],
        relationships=[
            {"relationship_type": "funder", "target_model": "Organization", "target_id": generate_id(SEATTLE_GOV)},
        ],
    )

    assert {
        (issue.kind, issue.record_id, issue.reference)
        for issue in check_integrity(divisions, jurisdictions)
    } == {(IssueKind.MISSING_RELATIONSHIP_TARGET, WA_GOV, str(generate_id(SEATTLE_GOV)))}


def test_organization_relationship_targets_must_exist() -> None:
    from civic_schemas.organization import organization_id

    divisions, jurisdictions = _corpus()
    missing = organization_id(WA_GOV, "Example Boundary Commission")
    data = jurisdictions[1].model_dump(mode="json")
    data["organizations"][0]["relationships"] = [
        {"relationship_type": "funder", "target_model": "Organization", "target_id": str(missing)}
    ]
    jurisdictions[1] = Jurisdiction.model_validate(data)
    council = jurisdictions[1].organizations[0]
    assert (
        IssueKind.MISSING_RELATIONSHIP_TARGET,
        str(council.id),
        str(missing),
    ) in {
        (issue.kind, issue.record_id, issue.reference)
        for issue in check_integrity(divisions, jurisdictions)
    }


def test_division_pointing_at_a_missing_jurisdiction() -> None:
    divisions, jurisdictions = _corpus()
    divisions.append(_division(f"{WA}/place:tacoma", TACOMA_GOV))
    assert (IssueKind.MISSING_JURISDICTION, f"{WA}/place:tacoma") in _kinds(
        check_integrity(divisions, jurisdictions)
    )


def test_division_pointing_at_a_government_on_another_branch() -> None:
    divisions, jurisdictions = _corpus()
    divisions.append(_division(f"{WA}/place:tacoma", SEATTLE_GOV))
    jurisdictions.append(_jurisdiction(TACOMA_GOV))
    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, f"{WA}/place:tacoma") in _kinds(
        check_integrity(divisions, jurisdictions)
    )


CA = "ocd-division/country:us/state:ca"
MARIN = f"{CA}/county:marin"
SONOMA = f"{CA}/county:sonoma"
MARIN_CITY = f"{CA}/cdp:marin_city"
SAUSALITO = f"{CA}/place:sausalito"
CA_GOV = "ocd-jurisdiction/country:us/state:ca/government"
MARIN_GOV = "ocd-jurisdiction/country:us/state:ca/county:marin/government"
SONOMA_GOV = "ocd-jurisdiction/country:us/state:ca/county:sonoma/government"
SAUSALITO_GOV = "ocd-jurisdiction/country:us/state:ca/place:sausalito/government"


def _census_division(
    ocdid: str,
    jurisdiction_id: str | None,
    statefp: str,
    *countyfp: str,
    classfp: str | None = None,
) -> Division:
    return Division(
        ocdid=ocdid,
        country="us",
        display_name=ocdid.rsplit(":", 1)[-1],
        jurisdiction_id=jurisdiction_id,
        identifiers=[
            {"authority": "census", "id_type": "statefp", "value": statefp},
            *(
                {"authority": "census", "id_type": "countyfp", "value": code}
                for code in countyfp
            ),
            *(
                [{"authority": "census", "id_type": "classfp", "value": classfp}]
                if classfp
                else []
            ),
        ],
        accurate_asof=ASOF,
        created_at=ASOF,
    )


def _county_corpus(cdp_jurisdiction: str, *cdp_counties: str):
    divisions = [
        _division(CA, CA_GOV),
        _census_division(MARIN, MARIN_GOV, "06", "041"),
        _census_division(SONOMA, SONOMA_GOV, "06", "097"),
        _census_division(SAUSALITO, SAUSALITO_GOV, "06", "041"),
        _census_division(MARIN_CITY, cdp_jurisdiction, "06", *cdp_counties),
    ]
    jurisdictions = [
        _jurisdiction(CA_GOV, administrative_levels=["administrativeArea1"]),
        _jurisdiction(MARIN_GOV, administrative_levels=["administrativeArea2"]),
        _jurisdiction(SONOMA_GOV, administrative_levels=["administrativeArea2"]),
        _jurisdiction(SAUSALITO_GOV, administrative_levels=["locality"]),
    ]
    return divisions, jurisdictions


def test_a_county_governs_a_cdp_the_census_places_in_it() -> None:
    assert check_integrity(*_county_corpus(MARIN_GOV, "041")) == []


def test_a_county_does_not_govern_a_cdp_in_another_county() -> None:
    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, MARIN_CITY) in _kinds(
        check_integrity(*_county_corpus(SONOMA_GOV, "041"))
    )


def test_a_county_does_not_govern_a_cdp_with_no_county_identifiers() -> None:
    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, MARIN_CITY) in _kinds(
        check_integrity(*_county_corpus(MARIN_GOV))
    )


def test_a_place_does_not_govern_a_cdp_that_shares_its_county() -> None:
    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, MARIN_CITY) in _kinds(
        check_integrity(*_county_corpus(SAUSALITO_GOV, "041"))
    )


def test_a_county_code_matches_only_within_its_own_state() -> None:
    divisions, jurisdictions = _county_corpus(MARIN_GOV, "041")
    divisions[-1] = _census_division(MARIN_CITY, MARIN_GOV, "48", "041")

    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, MARIN_CITY) in _kinds(
        check_integrity(divisions, jurisdictions)
    )


SF_COUNTY = f"{CA}/county:san_francisco"
SF_PLACE = f"{CA}/place:san_francisco"
SF_GOV = "ocd-jurisdiction/country:us/state:ca/place:san_francisco/government"


def _consolidated_corpus(
    *,
    county_class: str = "H6",
    place_counties: tuple[str, ...] = ("075",),
    levels: tuple[str, ...] = ("locality", "administrativeArea2"),
):
    divisions = [
        _division(CA, CA_GOV),
        _census_division(SF_COUNTY, SF_GOV, "06", "075", classfp=county_class),
        _census_division(SF_PLACE, SF_GOV, "06", *place_counties),
    ]
    jurisdictions = [
        _jurisdiction(CA_GOV, administrative_levels=["administrativeArea1"]),
        _jurisdiction(SF_GOV, administrative_levels=list(levels)),
    ]
    return divisions, jurisdictions


def test_a_city_governs_the_consolidated_county_it_lies_in() -> None:
    assert check_integrity(*_consolidated_corpus()) == []


def test_an_independent_city_governs_the_county_it_lies_in() -> None:
    assert check_integrity(*_consolidated_corpus(county_class="C7")) == []


def test_a_city_does_not_govern_an_ordinary_county() -> None:
    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, SF_COUNTY) in _kinds(
        check_integrity(*_consolidated_corpus(county_class="H1"))
    )


def test_a_city_does_not_govern_a_consolidated_county_it_does_not_lie_in() -> None:
    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, SF_COUNTY) in _kinds(
        check_integrity(*_consolidated_corpus(place_counties=("081",)))
    )


def test_a_city_governing_a_county_lists_the_county_level() -> None:
    assert (IssueKind.JURISDICTION_DOES_NOT_GOVERN, SF_COUNTY) in _kinds(
        check_integrity(*_consolidated_corpus(levels=("locality",)))
    )


def test_division_with_a_missing_parent() -> None:
    divisions, jurisdictions = _corpus()
    divisions = [d for d in divisions if d.ocdid != SEATTLE]
    assert (IssueKind.MISSING_PARENT_DIVISION, DISTRICT_1) in _kinds(
        check_integrity(divisions, jurisdictions)
    )


def test_jurisdiction_whose_own_division_is_missing() -> None:
    divisions, jurisdictions = _corpus()
    jurisdictions.append(_jurisdiction(TACOMA_GOV))
    assert (IssueKind.MISSING_JURISDICTION_DIVISION, TACOMA_GOV) in _kinds(
        check_integrity(divisions, jurisdictions)
    )


def _with_levels(jurisdiction: Jurisdiction, levels: list[str]) -> Jurisdiction:
    data = jurisdiction.model_dump(mode="json")
    data["administrative_levels"] = levels
    return Jurisdiction.model_validate(data)


def test_first_administrative_level_must_match_the_ocdid() -> None:
    divisions, jurisdictions = _corpus()
    jurisdictions[1] = _with_levels(jurisdictions[1], ["administrativeArea2", "locality"])
    assert (IssueKind.ADMINISTRATIVE_LEVEL_MISMATCH, SEATTLE_GOV) in _kinds(
        check_integrity(divisions, jurisdictions)
    )


def test_a_consolidated_government_lists_its_other_levels_after_the_first() -> None:
    divisions, jurisdictions = _corpus()
    jurisdictions[1] = _with_levels(jurisdictions[1], ["locality", "administrativeArea2"])
    assert check_integrity(divisions, jurisdictions) == []


def test_post_district_must_exist_and_be_governed_by_its_jurisdiction() -> None:
    divisions, jurisdictions = _corpus()
    tacoma_district = f"{WA}/place:tacoma/council_district:1"
    jurisdictions[1] = _jurisdiction(
        SEATTLE_GOV,
        administrative_levels=["locality"],
        organizations=[
            {
                "created_at": CREATED_AT, "name": "Seattle City Council",
                "posts": [
                    {
                        "label": "District 1",
                        "classification": "district",
                        "division_id": tacoma_district,
                    }
                ],
            }
        ],
    )
    kinds = _kinds(check_integrity(divisions, jurisdictions))
    assert (IssueKind.MISSING_POST_DIVISION, SEATTLE_GOV) in kinds
    assert (IssueKind.POST_DIVISION_NOT_GOVERNED, SEATTLE_GOV) in kinds


def test_duplicate_records_are_reported() -> None:
    divisions, jurisdictions = _corpus()
    divisions.append(_division(SEATTLE, SEATTLE_GOV))
    assert (IssueKind.DUPLICATE_RECORD, SEATTLE) in _kinds(
        check_integrity(divisions, jurisdictions)
    )


def test_load_corpus_reads_divisions_and_jurisdictions(tmp_path) -> None:
    divisions, jurisdictions = _corpus()
    for kind, records in (("divisions", divisions), ("jurisdictions", jurisdictions)):
        for index, record in enumerate(records):
            path = tmp_path / kind / "wa" / f"{index}.yaml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(yaml.safe_dump(record.model_dump(mode="json")))

    loaded_divisions, loaded_jurisdictions = load_corpus(tmp_path)

    assert {d.ocdid for d in loaded_divisions} == {d.ocdid for d in divisions}
    assert {j.ocdid for j in loaded_jurisdictions} == {j.ocdid for j in jurisdictions}


# --- People and memberships (populated by applications, not the pipeline) ---


def _seat_ids(jurisdictions):
    council = jurisdictions[1].organizations[0]
    return council.id, council.posts[0].id


def test_memberships_resolve_to_people_organizations_and_posts() -> None:
    divisions, jurisdictions = _corpus()
    council_id, seat_id = _seat_ids(jurisdictions)
    person = Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe")
    membership = Membership(created_at=CREATED_AT, 
        person_id=person.id, organization_id=council_id, post_id=seat_id
    )
    assert (
        check_integrity(
            divisions, jurisdictions, persons=[person], memberships=[membership]
        )
        == []
    )


def test_membership_with_missing_person_organization_and_post() -> None:
    divisions, jurisdictions = _corpus()
    membership = Membership(created_at=CREATED_AT, person_id=uuid4(), organization_id=uuid4(), post_id=uuid4())
    kinds = {
        issue.kind
        for issue in check_integrity(
            divisions, jurisdictions, persons=[], memberships=[membership]
        )
    }
    assert {
        IssueKind.MISSING_PERSON,
        IssueKind.MISSING_ORGANIZATION,
        IssueKind.MISSING_POST,
    } <= kinds


def test_membership_post_must_belong_to_its_organization() -> None:
    divisions, jurisdictions = _corpus()
    _council_id, seat_id = _seat_ids(jurisdictions)
    party = Organization(created_at=CREATED_AT, name="Example Party", classification="party")
    person = Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe")
    membership = Membership(created_at=CREATED_AT, 
        person_id=person.id, organization_id=party.id or uuid4(), post_id=seat_id
    )
    issues = check_integrity(
        divisions,
        jurisdictions,
        organizations=[party.model_copy(update={"id": membership.organization_id})],
        persons=[person],
        memberships=[membership],
    )
    assert {issue.kind for issue in issues} == {IssueKind.POST_NOT_IN_ORGANIZATION}


def test_on_behalf_of_must_be_a_known_organization() -> None:
    divisions, jurisdictions = _corpus()
    _council_id, seat_id = _seat_ids(jurisdictions)
    person = Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe")
    membership = Membership(created_at=CREATED_AT, 
        person_id=person.id, post_id=seat_id, on_behalf_of_id=uuid4()
    )
    assert {
        issue.kind
        for issue in check_integrity(
            divisions, jurisdictions, persons=[person], memberships=[membership]
        )
    } == {IssueKind.MISSING_ORGANIZATION}


# --- Every record reachable from Divisions and Jurisdictions ---


def _full_graph():
    """One record of every model, linked the way an application would link them."""
    divisions, jurisdictions = _corpus()
    council = jurisdictions[1].organizations[0]
    seat = council.posts[0]
    session = council.legislative_sessions[0]
    party = Organization(created_at=CREATED_AT, 
        name="Example Party", classification="party", jurisdiction_id=WA_GOV
    )
    party = party.model_copy(update={"id": uuid4()})
    person = Person(created_at=CREATED_AT, legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe")
    membership = Membership(created_at=CREATED_AT, 
        person_id=person.id,
        organization_id=council.id,
        post_id=seat.id,
        on_behalf_of_id=party.id,
    )
    election = Election(created_at=CREATED_AT, name="General", date=date(2025, 11, 4), division_id=WA)
    contest = CandidateContest(created_at=CREATED_AT, 
        name="District 1",
        election_id=election.id,
        division_id=DISTRICT_1,
        posts=[{"post_id": seat.id}],
    )
    measure = BallotMeasureContest(created_at=CREATED_AT, 
        name="Prop 1",
        election_id=election.id,
        division_id=SEATTLE,
        options=["yes", "no"],
    )
    retention = RetentionContest(created_at=CREATED_AT, 
        name="Retain",
        election_id=election.id,
        division_id=WA,
        options=["yes", "no"],
        membership_id=membership.id,
    )
    party_contest = PartyContest(created_at=CREATED_AT, 
        name="Party preference",
        election_id=election.id,
        division_id=WA,
        parties=[{"party_id": party.id}],
    )
    candidacy = Candidacy(created_at=CREATED_AT, 
        person_id=person.id,
        ballot_name="Pat Example",
        contest_id=contest.id,
        post_id=seat.id,
    )
    result = ContestResult(created_at=CREATED_AT, 
        contest_id=contest.id,
        division_id=DISTRICT_1,
        selections=[
            {"candidacy_id": candidacy.id, "vote_counts": [{"count": 700}]},
        ],
    )
    meeting = Event(
        created_at=CREATED_AT,
        name="Council meeting",
        organizer={"organization_id": council.id},
        relationships=[
            {"relationship_type": "speaker", "target_model": "Person", "target_id": person.id},
            {"relationship_type": "host", "target_model": "Organization", "target_id": party.id},
        ],
    )
    motion = Motion(created_at=CREATED_AT, legislative_session_id=session.id)
    vote_event = VoteEvent(created_at=CREATED_AT, motion_id=motion.id, event_id=meeting.id)
    vote = Vote(vote_event_id=vote_event.id, voter_id=person.id, option="yes")
    speech = Speech(created_at=CREATED_AT, event_id=meeting.id, creator_id=person.id)
    records = [
        election,
        contest,
        measure,
        retention,
        party_contest,
        candidacy,
        result,
        meeting,
        motion,
        vote_event,
        vote,
        speech,
    ]
    return divisions, jurisdictions, [party], [person], [membership], records


def test_every_model_is_reachable_from_divisions_and_jurisdictions() -> None:
    divisions, jurisdictions, orgs, persons, memberships, records = _full_graph()
    assert (
        check_integrity(
            divisions,
            jurisdictions,
            organizations=orgs,
            persons=persons,
            memberships=memberships,
            records=records,
        )
        == []
    )


def test_records_with_no_path_to_the_stable_graph_are_reported() -> None:
    divisions, jurisdictions = _corpus()
    lonely_person = Person(created_at=CREATED_AT, legal_name="No Body", id_state="wa", name="Nobody")
    stray_meeting = Event(created_at=CREATED_AT, organizer={"organization_id": uuid4()})
    issues = check_integrity(
        divisions, jurisdictions, persons=[lonely_person], records=[stray_meeting]
    )
    unreachable = {
        issue.record_id
        for issue in issues
        if issue.kind is IssueKind.UNREACHABLE_RECORD
    }
    assert unreachable == {str(lonely_person.id), str(stray_meeting.id)}


def test_an_event_organized_by_a_jurisdiction_is_reachable() -> None:
    divisions, jurisdictions = _corpus()
    town_hall = Event(
        created_at=CREATED_AT,
        name="Budget town hall",
        organizer={"jurisdiction_id": jurisdictions[0].ocdid},
    )

    assert check_integrity(divisions, jurisdictions, records=[town_hall]) == []


def test_event_relationship_targets_must_exist() -> None:
    divisions, jurisdictions = _corpus()
    jurisdiction = jurisdictions[0]
    missing_speaker = uuid4()
    meeting = Event(
        created_at=CREATED_AT,
        name="Budget town hall",
        organizer={"jurisdiction_id": jurisdiction.ocdid},
        relationships=[
            {"relationship_type": "speaker", "target_model": "Person", "target_id": missing_speaker}
        ],
    )

    issues = check_integrity(divisions, jurisdictions, records=[meeting])

    assert IntegrityIssue(
        kind=IssueKind.MISSING_RELATIONSHIP_TARGET,
        record_id=str(meeting.id),
        reference=str(missing_speaker),
    ) in issues


def test_the_full_graph_covers_every_record_model() -> None:
    """Adding a record model means showing how it reaches the stable graph."""
    import importlib
    import inspect
    import pkgutil

    from pydantic import BaseModel

    import src.models

    record_models = set()
    for info in pkgutil.iter_modules(src.models.__path__):
        module = importlib.import_module(f"src.models.{info.name}")
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(cls, BaseModel)
                and cls.__module__ == module.__name__
                and not name.startswith("_")
                and "id" in cls.model_fields
            ):
                record_models.add(cls.__name__)

    divisions, jurisdictions, orgs, persons, memberships, records = _full_graph()
    covered = {
        type(record).__name__
        for record in [
            *divisions,
            *jurisdictions,
            *orgs,
            *persons,
            *memberships,
            *records,
        ]
    }
    covered |= {"Organization", "Post", "LegislativeSession"}  # nested records
    assert record_models <= covered


def test_records_without_ids_are_reported_not_merged() -> None:
    divisions, jurisdictions = _corpus()
    first = Organization(created_at=CREATED_AT, name="Party A", classification="party")
    second = Organization(created_at=CREATED_AT, name="Party B", classification="party")
    issues = check_integrity(divisions, jurisdictions, organizations=[first, second])
    missing = [issue for issue in issues if issue.kind is IssueKind.MISSING_ID]
    assert [issue.reference for issue in missing] == ["Organization", "Organization"]
    assert {issue.record_id for issue in missing} == {"Party A", "Party B"}
