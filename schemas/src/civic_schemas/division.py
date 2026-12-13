"""A geo-political area identified by an Open Civic Data Division ID.

A Division holds the area's boundary geometry (with its centroid and extent)
and population. Shapes follow the Open Civic Data division.
"""

from enum import Enum
from typing import Any, ClassVar
from uuid import UUID

from pydantic import (
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from civic_schemas.ids import generate_id
from civic_schemas.shared.administrative_level import DivisionClassificationEnum
from civic_schemas.shared.base import CivicModel
from civic_schemas.shared.dates import CivicDateTime
from civic_schemas.shared.identifiers import Identifiers
from civic_schemas.shared.metadata import Metadata
from civic_schemas.shared.ocdid import JurisdictionRef, OCDIdParsed, OCDIdStr
from civic_schemas.shared.record import Record
from civic_schemas.shared.relationship import (
    SPATIAL_ROLES,
    Relationship,
    RelationshipHolder,
)
from civic_schemas.shared.url import LongWebUrl


class Centroid(CivicModel):
    """The center of a geometry, as a GeoJSON position."""

    geo_type: str = Field(default="Point")
    coordinates: list[float] = Field(
        ...,
        min_length=2,
        max_length=3,
        description="[longitude, latitude] of the centroid (center) of the geometry, with an optional elevation third, as in GeoJSON. Longitude is between -180 and 180, latitude between -90 and 90. Example: [-176.59989528409687, 51.88215100813731]",
    )

    @field_validator("coordinates")
    @classmethod
    def check_range(cls, coordinates: list[float]) -> list[float]:
        longitude, latitude = coordinates[0], coordinates[1]
        if not -180 <= longitude <= 180:
            raise ValueError(f"longitude {longitude} is not between -180 and 180")
        if not -90 <= latitude <= 90:
            raise ValueError(f"latitude {latitude} is not between -90 and 90")
        return coordinates


class Extent(CivicModel):
    extent: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="Bounding box: [west, south, east, north] (left-most, lower-most, right-most, upper-most).",
    )


class Boundary(CivicModel):
    centroid: Centroid | None = None
    extent: Extent | None = None


class Population(CivicModel):
    """A population count and the date it describes.

    Its provenance is cited in the record's sourcing under ``metadata.population``.
    """

    value: int | None = Field(default=None, description="Number of residents.")
    as_of: CivicDateTime | None = Field(
        default=None,
        description="Date the count describes, e.g. the estimate or census year.",
    )


class DivisionMetadata(Metadata):
    """Optional, typed facts about a Division, plus any extra keys."""

    population: Population | None = Field(
        default=None, description="Population of the division."
    )


class Geometry(CivicModel):
    """A provider-neutral reference to a boundary geometry.

    Several geometries on one Division are parts of its boundary.
    Provenance is cited in the Division's sourcing under ``geometries``.
    """

    valid_from: CivicDateTime | None = Field(
        default=None,
        description="Best approximation of the date this boundary became effective. None for an open-ended start.",
    )
    valid_to: CivicDateTime | None = Field(
        default=None,
        description="Best approximation of the date this boundary was replaced or made obsolete. None for a current boundary.",
    )
    boundary: Boundary = Field(
        ..., description="The centroid and extent of the geometry."
    )
    url: LongWebUrl | None = Field(
        default=None,
        description="Provider-neutral retrieval URL for this geometry (e.g. a GeoJSON query endpoint), of any length. Ideally granular to the layer defined by the division id.",
    )

    @model_validator(mode="after")
    def check_validity_window(self) -> "Geometry":
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        return self


class Division(Record, RelationshipHolder):
    """A geo-political division: an area, identified by an OCD Division id.

    The OCD ID is recommended but optional; without one, give the ``id``.
    Its OCD ID places it under one parent. ``relationships`` records how its
    area compares with other divisions' where the OCD ID cannot, e.g. a place
    that lies in two counties.
    """

    relationship_roles: ClassVar[frozenset[Enum]] = SPATIAL_ROLES

    id: UUID | None = Field(
        default=None,
        description="UUID5 derived from the ocdid alone. Stable across regenerations. Required when there is no ocdid.",
    )
    ocdid: OCDIdStr | None = Field(
        default=None,
        description="The canonical OpenCivicData id for the political geo division. Recommended. Should be sourced from the Open Civic Data repo (https://github.com/opencivicdata/ocd-division-ids). Example: ocd-division/country:us/state:wa/place:seattle. Stored trimmed, in lowercase, without a trailing slash.",
    )
    country: str | None = Field(
        default=None,
        validate_default=True,
        description="Two-letter ISO-3166 alpha-2 country code, in lowercase (e.g. 'us', 'ca'). Derived from the ocdid when omitted; must match it when given.",
    )
    display_name: str = Field(
        ...,
        description="Human-readable name for division. Should be sourced from the Open Civic Data repo.",
    )
    other_names: list[str] = Field(
        default_factory=list,
        description="A list of alternate display names that refer to the same geo political division.",
    )
    classification: DivisionClassificationEnum | None = Field(
        default=None,
        description="The OCD segment type of this division: the type in the last segment of its ocdid (place, county, ward, anc, ...). Derived from the ocdid when omitted. Census subtypes (incorporated place vs CDP, town vs township) belong in identifiers (census.lsad).",
    )
    geometries: list[Geometry] = Field(
        default_factory=list,
        description="The parts of this division's boundary. Empty array if not set.",
    )
    valid_from: CivicDateTime | None = Field(
        default=None,
        description="Date the division became, or will become, active. None for an open-ended start.",
    )
    valid_to: CivicDateTime | None = Field(
        default=None,
        description="Date the division was, or will be, retired. None while active.",
    )
    accurate_asof: CivicDateTime | None = Field(
        default=None,
        description="When the researcher knew the record's data to be accurate, as an ISO 8601 date or datetime (e.g. '2025-05-01'). May differ from 'updated_at'. None when not recorded.",
    )
    identifiers: Identifiers = Field(
        default_factory=Identifiers,
        description="Provider-neutral list of external identifiers (Census FIPS/GEOIDs, LEA IDs, DCGIS ANC IDs, etc.). A Census GEOID is unique only within its layer; join on census.geoidfq.",
    )
    metadata: DivisionMetadata | None = Field(
        None,
        description="Any other useful information that a researcher feels should be included.",
    )
    jurisdiction_id: JurisdictionRef | None = Field(
        default=None,
        description="The Jurisdiction that governs this division: its OCD ID, or its id when it has no OCD ID. The only record of the Division→Jurisdiction relationship.",
    )
    relationships: list[Relationship] = Field(
        default_factory=list,
        description="How this division's area compares with other divisions' (equals, within, contains, overlaps, touches), for connections its OCD ID does not express, e.g. a place in two counties. Recorded on one of the two divisions only.",
    )

    @field_validator("country")
    @classmethod
    def match_the_ocdid_country(cls, value: Any, info: ValidationInfo) -> str | None:
        """Lowercase the country; derive it from the ocdid, or check it against the ocdid."""
        country = value.strip().lower() if isinstance(value, str) else value
        ocdid = info.data.get("ocdid")
        if ocdid is None:
            return country
        ocdid_country = OCDIdParsed.parse_ocdid(ocdid).country
        if country is None:
            return ocdid_country
        if country != ocdid_country:
            raise ValueError(
                f"country {country!r} does not match the ocdid country {ocdid_country!r}"
            )
        return country

    @model_validator(mode="after")
    def check_references(self) -> "Division":
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to cannot be before valid_from")
        if self.ocdid is not None:
            self._check_ocdid(self.ocdid)
        return self

    def _check_ocdid(self, ocdid: str) -> None:
        """Check the ocdid's prefix and classification; derive classification."""
        parsed = OCDIdParsed.parse_ocdid(ocdid)
        if parsed.type != "ocd-division":
            raise ValueError("Division ocdid must use the 'ocd-division' prefix")
        leaf_type = parsed.get_segments()[-1][0]
        known = {member.value for member in DivisionClassificationEnum}
        if self.classification is None:
            if leaf_type in known:
                self._set("classification", DivisionClassificationEnum(leaf_type))
        elif self.classification.value != leaf_type:
            raise ValueError(
                f"classification {self.classification.value!r} does not match the "
                f"ocdid segment type {leaf_type!r}"
            )

    @model_validator(mode="after")
    def ensure_uuid5_id(self) -> "Division":
        if self.ocdid is not None:
            self._settle_id(generate_id(self.ocdid))
        elif self.id is None:
            raise ValueError("A Division needs an id or an ocdid")
        return self

    @model_validator(mode="after")
    def check_relationships(self) -> "Division":
        """Fill relationship ids from this division's id and check the list."""
        self.link_own_relationships()
        return self

    @property
    def parent_ocdid(self) -> str | None:
        """OCD ID of the containing Division, derived from this one's ocdid.

        The parent→child edge is not stored; it is derived from each child.
        None for a country, or when there is no ocdid.
        """
        if self.ocdid is None:
            return None
        parts = OCDIdParsed.parse_ocdid(self.ocdid).get_ocdid_parts()
        return "/".join(parts[:-1]) if len(parts) > 2 else None
