"""Builders for Open States legislatures, Census districts and roster entries in tests."""

import re
from datetime import UTC, datetime
from pathlib import Path

from civic_schemas.shared.source import SourceType
from src.models.shared.source import Source
from src.sources.census_tiger import TigerRecord
from src.sources.legislative_seats import LegislativeSeats
from src.sources.ocd_master import OCDMasterIndex, parse_master_csv
from src.sources.openstates_metadata import (
    OpenStatesChamber,
    OpenStatesDistrict,
    OpenStatesLegislature,
)
from src.sources.snapshot import load_snapshot

ROSTER_FIXTURE = Path("tests/fixtures/ocd_master/country-us.csv")
UPPER = "state_legislative_district_upper"
LOWER = "state_legislative_district_lower"
_CHAMBER_DIGIT = {"upper": 2, "lower": 3, "unicameral": 4}


def roster(*ids_and_same_as: tuple[str, str]) -> OCDMasterIndex:
    """A roster listing each ``(id, sameAs)`` pair."""
    rows = "".join(f"{ocdid},name,{same_as}\n" for ocdid, same_as in ids_and_same_as)
    entries, _ = parse_master_csv("id,name,sameAs\n" + rows)
    return OCDMasterIndex(entries, metadata=load_snapshot(ROSTER_FIXTURE).metadata)


def district(
    name: str, division_id: str | None, seats: int = 1, title: str = "Member"
) -> OpenStatesDistrict:
    return OpenStatesDistrict(
        name=name, division_id=division_id, seats=seats, title=title, voting=True
    )


def chamber(
    chamber_type: str, *districts: OpenStatesDistrict, name: str | None = None
) -> OpenStatesChamber:
    return OpenStatesChamber(
        chamber_type=chamber_type,
        name=name or chamber_type.title(),
        title="Member",
        seats=sum(d.seats for d in districts),
        organization_id=f"ocd-organization/00000000-0000-0000-0000-00000000000{_CHAMBER_DIGIT[chamber_type]}",
        districts=districts,
    )


def legislature(
    state: str, *chambers: OpenStatesChamber, name: str = "Legislature"
) -> OpenStatesLegislature:
    return OpenStatesLegislature(
        state=state,
        name=name,
        organization_id="ocd-organization/00000000-0000-0000-0000-000000000001",
        division_id=f"ocd-division/country:us/state:{state}",
        jurisdiction_id=f"ocd-jurisdiction/country:us/state:{state}/government",
        unicameral=any(c.chamber_type == "unicameral" for c in chambers),
        chambers=chambers,
    )


MTFCC = {UPPER: "G5210", LOWER: "G5220"}


def census(layer: str, statefp: str, code: str, name: str) -> TigerRecord:
    return TigerRecord(
        layer=layer,
        geography="state_legislative_district",
        geoid=statefp + code,
        name=name,
        statefp=statefp,
        mtfcc=MTFCC[layer],
    )


def source(name: str, dataset: str, license: str = "public-domain") -> Source:
    return Source(
        slug="_".join(re.findall(r"[a-z0-9]+", f"{name} {dataset} 2025".lower())),
        source_name=name,
        source_type=SourceType.SCRAPED,
        source_url="https://example.org/",
        dataset=dataset,
        release="2025",
        retrieval_date=datetime(2026, 12, 1, tzinfo=UTC),
        license=license,
    )


def idaho_house_seats() -> LegislativeSeats:
    """Idaho's House districts, each electing Position A and Position B."""
    return LegislativeSeats.model_validate(
        {
            "seated_districts": [
                {
                    "state": "id",
                    "chamber": "lower",
                    "seats": ["A", "B"],
                    "reason": "Each district's seats are Position A and Position B.",
                    "source": {
                        "slug": "idaho_code_34_614a",
                        "source_name": "Idaho Legislature",
                        "source_type": "human_researched",
                        "source_url": "https://legislature.idaho.gov/",
                        "retrieval_date": "2026-12-25",
                        "license": "public-domain",
                    },
                }
            ]
        }
    )
