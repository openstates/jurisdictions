from pathlib import Path

import pytest

from src.sources.dotgov_registry import (
    DotgovRegistry,
    dotgov_spec,
    normalize_organization,
    parse_dotgov,
    parse_snapshot,
)
from src.sources.snapshot import load_snapshot

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "cisa_dotgov" / "current-full.csv"

FULL = (
    "Domain name,Domain type,Organization name,Suborganization name,City,State,"
    "Security contact email\n"
    "sausalito.gov,City,\"City of Sausalito, California\",,Sausalito,CA,someone@example.org\n"
    "austin.gov,City,City of Austin,,Austin,TX,someone@example.org\n"
    "austintexas.gov,City,City of Austin,,Austin,TX,someone@example.org\n"
    "auroratexas.gov,City,City of Aurora Texas,,Rhome,TX,(blank)\n"
    "austinmn.gov,City,City of Austin,,Austin,MN,(blank)\n"
)


@pytest.mark.parametrize(
    ("name", "state", "expected"),
    [
        ("City of Sausalito, California", "CA", "city of sausalito"),
        ("City of Aurora Texas", "TX", "city of aurora"),
        ("City of Belton, TX", "TX", "city of belton"),
        ("CITY OF AUSTIN", "TX", "city of austin"),
        ("Town of Jackson's Gap", "AL", "town of jacksons gap"),
        ("City & County of Denver", "CO", "city and county of denver"),
        ("Texas", "TX", "texas"),
    ],
)
def test_organization_names_are_normalized_without_a_trailing_state(name, state, expected) -> None:
    assert normalize_organization(name, state) == expected


def test_parse_keeps_domain_organization_and_state_only() -> None:
    registry = parse_dotgov(FULL)

    [entry] = [e for e in registry.entries if e.domain == "sausalito.gov"]
    assert entry.organization == "City of Sausalito, California"
    assert entry.state == "CA"
    assert entry.domain_type == "City"
    assert "contact" not in entry.model_dump()
    assert "someone@example.org" not in repr(registry)


def test_candidates_match_by_state_and_normalized_organization_name() -> None:
    registry = parse_dotgov(FULL)

    assert registry.candidates("TX", ["City of Austin", "CITY OF AUSTIN"]) == [
        "austin.gov",
        "austintexas.gov",
    ]
    assert registry.candidates("CA", ["City of Sausalito"]) == ["sausalito.gov"]
    assert registry.candidates("MN", ["City of Austin"]) == ["austinmn.gov"]
    assert registry.candidates("WA", ["City of Austin"]) == []


def test_an_empty_registry_has_no_candidates() -> None:
    assert DotgovRegistry().candidates("TX", ["City of Austin"]) == []


def test_the_spec_names_the_registry_file() -> None:
    spec = dotgov_spec()

    assert spec.filename == "current-full.csv"
    assert spec.url == "https://raw.githubusercontent.com/cisagov/dotgov-data/main/current-full.csv"


def test_the_fixture_excerpt_reads_from_its_snapshot() -> None:
    registry = parse_snapshot(load_snapshot(FIXTURE))

    assert registry.candidates("CA", ["City of Sausalito"]) == ["sausalito.gov"]
    assert registry.candidates("TX", ["City of Austin"]) == [
        "austin.gov",
        "austintexas.gov",
        "austintx.gov",
    ]
