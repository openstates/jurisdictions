"""Each model's JSON Schema describes the JSON the model writes."""

import json
from uuid import UUID

import jsonschema
import pytest

from civic_schemas.division import Division
from civic_schemas.election import (
    BallotMeasureContest,
    Candidacy,
    CandidateContest,
    ContestResult,
    Election,
    PartyContest,
    RetentionContest,
)
from civic_schemas.jurisdiction import Jurisdiction
from civic_schemas.membership import Membership
from civic_schemas.organization import LegislativeSession, Organization
from civic_schemas.person import Person
from civic_schemas.post import Post
from civic_schemas.proceedings import Event, Motion, Speech, Vote, VoteEvent

SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
DIVISION = "ocd-division/country:us/state:wa/place:seattle"
A = UUID("6f1c7e7e-0000-4000-8000-000000000001")
B = UUID("6f1c7e7e-0000-4000-8000-000000000002")
IDENTIFIERS = [{"authority": "census", "id_type": "geoid", "value": "5363000"}]
SOURCING = {
    "sources": {
        "tiger": {
            "source_name": "Census Bureau",
            "source_type": "programmatically_generated",
            "source_url": "https://www2.census.gov/geo/tiger/",
            "retrieval_date": "2026-01-01T00:00:00Z",
        }
    },
    "fields": {"identifiers.census.geoid": ["tiger"]},
}
SHARED = {
    "created_at": "2026-01-01T00:00:00Z",
    "identifiers": IDENTIFIERS,
    "sourcing": SOURCING,
    "metadata": {"note": "kept"},
}

RECORDS = [
    Division(
        ocdid=DIVISION,
        display_name="Seattle",
        accurate_asof="2026-01-01",
        geometries=[{"boundary": {"centroid": {"coordinates": [-122.3, 47.6]}}}],
        **SHARED,
    ),
    Jurisdiction(
        ocdid=SEATTLE,
        name="City of Seattle",
        administrative_levels=["locality"],
        organizations=[
            {
                "name": "City Council",
                "posts": [{"label": "District 1", "classification": "district", "division_id": DIVISION}],
                "legislative_sessions": [{"identifier": "2025"}],
            }
        ],
        relationships=[
            {
                "relationship_type": "funder",
                "target_model": "Jurisdiction",
                "target_id": A,
            }
        ],
        **SHARED,
    ),
    Organization(name="City Council", jurisdiction_id=SEATTLE, **SHARED),
    Person(legal_name="Jane Marie Doe", id_state="wa", name="Jane Doe", **SHARED),
    Membership(person_id=A, organization_id=B, valid_from="2024", **SHARED),
    Election(name="General Election", date="2025-11-04", division_id=DIVISION, **SHARED),
    CandidateContest(name="Council 1", election_id=A, posts=[{"post_id": B}], **SHARED),
    BallotMeasureContest(name="Prop 1", election_id=A, options=["yes", "no"], **SHARED),
    RetentionContest(
        name="Retain", election_id=A, options=["yes", "no"], membership_id=B, **SHARED
    ),
    PartyContest(name="Party", election_id=A, parties=[{"party_id": B}], **SHARED),
    Candidacy(person_id=A, ballot_name="Jane Doe", contest_id=B, post_id=B, **SHARED),
    ContestResult(
        contest_id=A,
        selections=[{"candidacy_id": B, "vote_counts": [{"count": 10}]}],
        **SHARED,
    ),
    Event(
        name="Meeting",
        start_date="2025-03-04T14:00:00-08:00",
        organizer={"jurisdiction_id": SEATTLE},
        **SHARED,
    ),
    Motion(organization_id=A, **SHARED),
    VoteEvent(organization_id=A, counts=[{"option": "yes", "value": 5}], **SHARED),
    Speech(event_id=A, **SHARED),
]
PARTS = [
    Post(label="District 1", identifiers=IDENTIFIERS),
    Vote(vote_event_id=A, voter_id=B, identifiers=IDENTIFIERS),
    LegislativeSession(identifier="2025", identifiers=IDENTIFIERS),
]


@pytest.mark.parametrize("record", RECORDS + PARTS, ids=lambda r: type(r).__name__)
@pytest.mark.parametrize("mode", ["validation", "serialization"])
def test_written_json_matches_the_models_own_schema(record, mode):
    schema = type(record).model_json_schema(mode=mode)
    written = json.loads(record.model_dump_json())
    jsonschema.validate(written, schema)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: type(r).__name__)
def test_the_serialization_schema_lists_the_records_fields(record):
    schema = type(record).model_json_schema(mode="serialization")
    assert "identifiers" in schema["properties"]
    assert "created_at" in schema["properties"]


def test_identifiers_are_described_as_a_list():
    schema = Organization.model_json_schema()
    identifiers = schema["properties"]["identifiers"]
    if "$ref" in identifiers:
        identifiers = schema["$defs"][identifiers["$ref"].rsplit("/", 1)[-1]]
    assert identifiers["type"] == "array"


def test_administrative_levels_are_described_by_their_names():
    schema = Jurisdiction.model_json_schema()
    levels = schema["properties"]["administrative_levels"]
    assert levels["type"] == "array"
    assert "locality" in json.dumps(levels)
    assert "integer" not in json.dumps(levels)


def test_ocd_ids_are_described_by_a_pattern():
    schema = Division.model_json_schema()
    assert "ocd-" in json.dumps(schema["properties"]["ocdid"])


def test_the_schema_rejects_a_malformed_ocd_id():
    schema = Division.model_json_schema()
    record = json.loads(RECORDS[0].model_dump_json())
    record["ocdid"] = "not an ocd id"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(record, schema)
