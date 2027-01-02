"""The from_app / to_app hooks, and the Popolo example from the how-to guide."""

import importlib
import inspect
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, HttpUrl

import civic_schemas
from civic_schemas.division import Division
from civic_schemas.organization import LegislativeSession, Organization
from civic_schemas.post import Post
from civic_schemas.proceedings import Vote
from civic_schemas.shared.record import Record


def _public_models() -> list[type[BaseModel]]:
    root = Path(civic_schemas.__path__[0])
    found: dict[str, type[BaseModel]] = {}
    for path in sorted(root.rglob("*.py")):
        name = ".".join(("civic_schemas", *path.relative_to(root).with_suffix("").parts))
        module = importlib.import_module(name.removesuffix(".__init__"))
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if (
                issubclass(obj, BaseModel)
                and obj.__module__ == module.__name__
                and not obj.__name__.startswith("_")
            ):
                found[f"{obj.__module__}.{obj.__qualname__}"] = obj
    return [found[key] for key in sorted(found)]


MAPPED = [
    model
    for model in _public_models()
    if (issubclass(model, Record) and model is not Record)
    or model in (Post, Vote, LegislativeSession)
]
UNMAPPED = [
    model
    for model in _public_models()
    if model not in MAPPED and model is not Record
]


def test_mapped_models_are_the_records_post_vote_and_legislative_session() -> None:
    names = {model.__name__ for model in MAPPED}
    assert {"Division", "Jurisdiction", "Organization", "Person", "Event"} <= names
    assert {"Post", "Vote", "LegislativeSession"} <= names


@pytest.mark.parametrize("model", MAPPED, ids=lambda cls: cls.__name__)
def test_from_app_is_a_placeholder_until_overridden(model) -> None:
    with pytest.raises(NotImplementedError, match=f"subclass {model.__name__}"):
        model.from_app({})


@pytest.mark.parametrize("model", MAPPED, ids=lambda cls: cls.__name__)
def test_to_app_is_a_placeholder_until_overridden(model) -> None:
    with pytest.raises(NotImplementedError, match=f"subclass {model.__name__}"):
        model.model_construct().to_app()


@pytest.mark.parametrize("model", MAPPED, ids=lambda cls: cls.__name__)
def test_hooks_carry_a_docstring(model) -> None:
    assert "Override" in (model.from_app.__doc__ or "")
    assert "Override" in (model.to_app.__doc__ or "")


@pytest.mark.parametrize("model", UNMAPPED, ids=lambda cls: cls.__qualname__)
def test_parts_built_inside_a_parent_have_no_hooks(model) -> None:
    assert not hasattr(model, "from_app")
    assert not hasattr(model, "to_app")


def test_hooks_add_no_fields() -> None:
    assert "from_app" not in Organization.model_fields
    assert "to_app" not in Post.model_fields


# --- The Popolo example in schemas/docs/how_to_use_this_package.md ---

APP = "my_popolo"


class PopoloPost(Post):
    @classmethod
    def from_app(
        cls, data: dict[str, Any], organization: Organization | None = None
    ) -> "PopoloPost":
        area_id = data.get("area_id")
        return cls(
            organization_id=(organization.ocdid or organization.id) if organization else None,
            label=data["label"],
            role=data.get("role"),
            classification="district" if area_id else "at_large",
            division_id=area_id,
            valid_from=data.get("start_date"),
            valid_to=data.get("end_date"),
            identifiers=[{"authority": APP, "id_type": "post", "value": data["id"]}],
        )

    def to_app(self, organization_id: str | None = None) -> dict[str, Any]:
        popolo = {
            "id": self.identifiers.get("post", authority=APP).value,
            "label": self.label,
            "role": self.role,
            "organization_id": organization_id,
            "area_id": self.division_id,
            "start_date": self.valid_from.date().isoformat() if self.valid_from else None,
            "end_date": self.valid_to.date().isoformat() if self.valid_to else None,
        }
        return {key: value for key, value in popolo.items() if value is not None}


class PopoloOrganization(Organization):
    @classmethod
    def from_app(
        cls, data: dict[str, Any], jurisdiction_id: str | None = None
    ) -> "PopoloOrganization":
        return cls(
            jurisdiction_id=jurisdiction_id,
            name=data["name"],
            classification=data.get("classification"),
            other_names=[other["name"] for other in data.get("other_names", [])],
            valid_from=data.get("founding_date"),
            valid_to=data.get("dissolution_date"),
            identifiers=[
                {"authority": APP, "id_type": "organization", "value": data["id"]}
            ],
            created_at=datetime.now(UTC),
        )

    def to_app(self) -> dict[str, Any]:
        popolo = {
            "id": self.identifiers.get("organization", authority=APP).value,
            "name": self.name,
            "classification": self.classification.value if self.classification else None,
            "other_names": [{"name": name} for name in self.other_names] or None,
            "founding_date": self.valid_from.date().isoformat() if self.valid_from else None,
            "dissolution_date": self.valid_to.date().isoformat() if self.valid_to else None,
        }
        return {key: value for key, value in popolo.items() if value is not None}


SEATTLE = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
POPOLO_ORGANIZATION = {
    "id": "ocd-organization/2f0c5e2b-9b0e-4c55-9a40-6a0d2f7f1c11",
    "name": "Seattle City Council",
    "classification": "legislature",
    "other_names": [{"name": "City Council"}],
}
POPOLO_POSTS = [
    {
        "id": "seattle-council-district-1",
        "label": "District 1",
        "role": "Councilmember",
        "organization_id": POPOLO_ORGANIZATION["id"],
        "area_id": "ocd-division/country:us/state:wa/place:seattle/council_district:1",
    },
    {
        "id": "seattle-council-position-8",
        "label": "Position 8",
        "role": "Councilmember",
        "organization_id": POPOLO_ORGANIZATION["id"],
    },
]


def _popolo_council() -> tuple[PopoloOrganization, list[PopoloPost]]:
    council = PopoloOrganization.from_app(POPOLO_ORGANIZATION, jurisdiction_id=SEATTLE)
    return council, [PopoloPost.from_app(post, council) for post in POPOLO_POSTS]


def test_popolo_example_maps_to_the_civic_models() -> None:
    council, (district, at_large) = _popolo_council()

    assert isinstance(council, Organization)
    assert isinstance(district, Post)
    assert council.id is not None
    assert council.other_names == ["City Council"]
    assert district.classification.value == "district"
    assert at_large.classification.value == "at_large"
    assert district.organization_id == council.ocdid
    assert council.ocdid != POPOLO_ORGANIZATION["id"]
    assert council.identifiers.get("organization", authority=APP).value == (
        POPOLO_ORGANIZATION["id"]
    )


def test_popolo_example_maps_back_unchanged() -> None:
    council, seats = _popolo_council()
    popolo_id = council.to_app()["id"]

    assert council.to_app() == POPOLO_ORGANIZATION
    assert [seat.to_app(organization_id=popolo_id) for seat in seats] == POPOLO_POSTS


def test_popolo_dates_become_validity_dates_and_back() -> None:
    dated = {**POPOLO_ORGANIZATION, "founding_date": "1990-01-01"}

    council = PopoloOrganization.from_app(dated)

    assert council.valid_from.date().isoformat() == "1990-01-01"
    assert council.to_app()["founding_date"] == "1990-01-01"


# --- The My Civic Data App example in schemas/docs/how_to_use_this_package.md ---


class Council(BaseModel):
    """How My Civic Data App stores a council in its own database."""

    council_id: int
    title: str
    website: str | None = None
    theme_color: str = "blue"


class MyOrganization(Organization):
    @classmethod
    def from_my_civic_data_app(cls, council: Council) -> "MyOrganization":
        return cls(
            name=council.title,
            url=council.website,
            identifiers=[
                {
                    "authority": "my_civic_data_app",
                    "id_type": "council",
                    "value": str(council.council_id),
                }
            ],
            metadata={"theme_color": council.theme_color},
            created_at=datetime.now(UTC),
        )

    def to_my_civic_data_app(self) -> Council:
        council_id = self.identifiers.get("council", authority="my_civic_data_app")
        return Council(
            council_id=int(council_id.value),
            title=self.name,
            website=str(self.url) if self.url else None,
            theme_color=self.metadata.model_extra["theme_color"],
        )

    @classmethod
    def from_app(cls, data: Council) -> "MyOrganization":
        return cls.from_my_civic_data_app(data)

    def to_app(self) -> Council:
        return self.to_my_civic_data_app()


COUNCIL = Council(
    council_id=42,
    title="Tacoma City Council",
    website="https://www.cityoftacoma.org/",
    theme_color="teal",
)


def test_my_civic_data_app_example_round_trips() -> None:
    organization = MyOrganization.from_my_civic_data_app(COUNCIL)

    assert isinstance(organization, Organization)
    assert organization.url == HttpUrl("https://www.cityoftacoma.org/")
    assert organization.to_my_civic_data_app() == COUNCIL


def test_my_civic_data_app_example_hooks_delegate_to_the_named_methods() -> None:
    assert MyOrganization.from_app(COUNCIL).to_app() == COUNCIL


# --- The several-mappers example in schemas/docs/how_to_use_this_package.md ---


class Place(BaseModel):
    """How My Civic Data App stores a place in its own database."""

    geoid: str
    name: str
    ocd_id: str


class MyDivision(Division):
    @classmethod
    def from_census(cls, row: dict[str, str], ocdid: str) -> "MyDivision":
        """Import a row of the Census Gazetteer places file."""
        return cls(
            ocdid=ocdid,
            country="us",
            display_name=row["NAME"],
            identifiers=[
                {"authority": "census", "id_type": "geoid", "value": row["GEOID"]}
            ],
            accurate_asof=datetime.now(UTC),
            created_at=datetime.now(UTC),
        )

    def to_my_civic_data_app(self) -> Place:
        """Export to My Civic Data App's own Place model."""
        return Place(
            geoid=self.identifiers.get("geoid", authority="census").value,
            name=self.display_name,
            ocd_id=self.ocdid,
        )


def test_one_model_can_import_from_one_source_and_export_to_another() -> None:
    row = {"GEOID": "5363000", "NAME": "Seattle city", "USPS": "WA"}
    seattle = MyDivision.from_census(
        row, ocdid="ocd-division/country:us/state:wa/place:seattle"
    )

    assert isinstance(seattle, Division)
    assert seattle.to_my_civic_data_app() == Place(
        geoid="5363000",
        name="Seattle city",
        ocd_id="ocd-division/country:us/state:wa/place:seattle",
    )
