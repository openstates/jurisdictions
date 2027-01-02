"""Open Civic Data ID types: validation and parsing.

Validates Division and Jurisdiction OCD ID strings, and parses a Division OCD
ID into its parts (state, county, place, and so on), following OCDEP 2.

Also defines the links between records. A link names its target by OCD ID:
a Division or Jurisdiction OCD ID, or a record OCD ID ``ocd-<type>/<id>``.
A target that has no OCD ID is named by its id.
"""

import unicodedata
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainValidator,
    WithJsonSchema,
    model_validator,
)

from civic_schemas.errors import OCDIdParsingError
from civic_schemas.ids import parse_record_ocdid, record_ocdid_pattern
from civic_schemas.shared.base import CivicModel


def ocdid_parser(ocdid_str: str) -> dict[str, str]:
    """Split an OCD ID into its prefix (``base``) and ``type: id`` segments.

    ``ocd-division/country:us/state:wa`` → ``{"base": "ocd-division",
    "country": "us", "state": "wa"}``.
    """
    try:
        parsed = ocdid_str.split("/")
        parsed_ocdid = {"base": parsed[0]}
        for part in parsed[1:]:
            parsed_ocdid[part.split(":")[0]] = part.split(":")[1]
    except Exception as error:
        message = f"Error parsing OCDid: {ocdid_str} Error: {error}"
        raise OCDIdParsingError(message) from error
    return parsed_ocdid


def _is_segment_type(text: str) -> bool:
    """OCD segment type: lowercase letters, ``-``, and ``_`` (OCDEP 2)."""
    return bool(text) and all(
        (char.isalpha() and not char.isupper()) or char in "-_" for char in text
    )


def _is_segment_value(text: str) -> bool:
    """OCD segment id: lowercase letters, digits, ``.``, ``-``, ``_``, ``~`` (OCDEP 2)."""
    return bool(text) and all(
        (char.isalpha() and not char.isupper()) or char in "0123456789.-_~"
        for char in text
    )


def validate_ocdid(value: str) -> str:
    """Check an OCD ID's prefix and the format of every segment.

    Segments are ``type:id``, using the characters OCDEP 2 allows. A
    Jurisdiction ID ends in a bare classification segment (``/government``).
    Reference: https://github.com/opencivicdata/docs.opencivicdata.org/blob/master/proposals/0002.rst
    """
    if not value.startswith(("ocd-division/", "ocd-jurisdiction/")):
        raise ValueError(
            "OCD ID must start with 'ocd-division/' or 'ocd-jurisdiction/'"
        )
    prefix, _, body = value.partition("/")
    segments = body.split("/")
    if not (segments[0].startswith("country:") and segments[0].removeprefix("country:")):
        raise ValueError(
            "OCD ID must start with its country segment, e.g. 'ocd-division/country:us/state:wa'"
        )
    if prefix == "ocd-jurisdiction" and len(segments) > 1 and ":" not in segments[-1]:
        classification = segments.pop()
        if not _is_segment_type(classification):
            raise ValueError(
                f"Jurisdiction classification {classification!r} must use lowercase letters, '-', or '_'"
            )
    for segment in segments:
        segment_type, separator, segment_id = segment.partition(":")
        if not separator:
            raise ValueError(f"OCD ID segment {segment!r} must be 'type:id'")
        if not _is_segment_type(segment_type):
            raise ValueError(
                f"OCD ID segment type {segment_type!r} must use lowercase letters, '-', or '_'"
            )
        if not _is_segment_value(segment_id):
            raise ValueError(
                f"OCD ID segment id {segment_id!r} must use lowercase letters, digits, '.', '-', '_', or '~'"
            )
    return value


def clean_ocdid(value: Any) -> Any:
    """An OCD ID in its canonical form: trimmed, NFC, lowercase, no trailing ``/``.

    OCD IDs are lowercase, so this changes only how an ID is written, never
    which ID it is.
    """
    if not isinstance(value, str):
        return value
    return unicodedata.normalize("NFC", value.strip()).rstrip("/").lower()


#: JSON Schema pattern for an OCD ID; the validator checks each segment's characters.
OCDID_PATTERN = r"^ocd-(division|jurisdiction)/country:[^/:]+(/[^/:]+(:[^/:]+)?)*$"

OCDIdStr = Annotated[
    str,
    BeforeValidator(clean_ocdid),
    AfterValidator(validate_ocdid),
    WithJsonSchema({"type": "string", "pattern": OCDID_PATTERN}),
]
OCDIdType = Literal["ocd-division", "ocd-jurisdiction"]

_REF_SCHEMA = {
    "anyOf": [
        {"type": "string", "pattern": OCDID_PATTERN},
        {"type": "string", "format": "uuid"},
    ]
}


def _reference(prefix: str):
    def validate(value: Any) -> str | UUID:
        if isinstance(value, UUID):
            return value
        if isinstance(value, str):
            text = value.strip()
            if text.lower().startswith("ocd-"):
                ocdid = validate_ocdid(clean_ocdid(text))
                if get_ocdid_type(ocdid) != prefix:
                    raise ValueError(f"must use the {prefix!r} prefix, not {ocdid!r}")
                return ocdid
            try:
                return UUID(text)
            except ValueError:
                pass
        raise ValueError(
            f"must be an OCD ID ('{prefix}/country:...') or a UUID, not {value!r}"
        )

    return validate


#: A link to a Division: its OCD ID, or its id (a UUID) when it has none.
DivisionRef = Annotated[
    str | UUID, PlainValidator(_reference("ocd-division")), WithJsonSchema(_REF_SCHEMA)
]
#: A link to a Jurisdiction: its OCD ID, or its id (a UUID) when it has none.
JurisdictionRef = Annotated[
    str | UUID,
    PlainValidator(_reference("ocd-jurisdiction")),
    WithJsonSchema(_REF_SCHEMA),
]


def record_ocdid_field(ocdid_type: str) -> Any:
    """The ``ocdid`` field of a model whose derived id gives it an OCD ID."""
    return Field(
        default=None,
        pattern=record_ocdid_pattern(ocdid_type),
        description=(
            f"Open Civic Data id: 'ocd-{ocdid_type}/' followed by id. Set when id "
            "is the one derived from the record's fields, so any application can "
            "derive it again; None when id is random. One that does not match id "
            "is rejected."
        ),
    )


def _record_reference(*ocdid_types: str):
    prefixes = " or ".join(f"'ocd-{ocdid_type}/<id>'" for ocdid_type in ocdid_types)

    def validate(value: Any) -> str | UUID:
        if isinstance(value, UUID):
            return value
        if isinstance(value, str):
            text = value.strip().lower()
            if text.startswith("ocd-"):
                parsed = parse_record_ocdid(text)
                if parsed is None or parsed[0] not in ocdid_types:
                    raise ValueError(f"must be an OCD ID {prefixes}, not {value!r}")
                return text
            try:
                return UUID(text)
            except ValueError:
                pass
        raise ValueError(f"must be an OCD ID {prefixes}, or a UUID, not {value!r}")

    return validate


def _record_ref_schema(*ocdid_types: str) -> WithJsonSchema:
    patterns = [{"type": "string", "pattern": record_ocdid_pattern(t)} for t in ocdid_types]
    return WithJsonSchema({"anyOf": [*patterns, {"type": "string", "format": "uuid"}]})


# A link to a record: its OCD ID (``ocd-<type>/<id>``), or its id (a UUID)
# when its id is not derived and it has no OCD ID.
OrganizationRef = Annotated[
    str | UUID,
    PlainValidator(_record_reference("organization")),
    _record_ref_schema("organization"),
]
PostRef = Annotated[
    str | UUID, PlainValidator(_record_reference("post")), _record_ref_schema("post")
]
PersonRef = Annotated[
    str | UUID, PlainValidator(_record_reference("person")), _record_ref_schema("person")
]
MembershipRef = Annotated[
    str | UUID,
    PlainValidator(_record_reference("membership")),
    _record_ref_schema("membership"),
]
LegislativeSessionRef = Annotated[
    str | UUID,
    PlainValidator(_record_reference("legislative_session")),
    _record_ref_schema("legislative_session"),
]
ElectionRef = Annotated[
    str | UUID,
    PlainValidator(_record_reference("election")),
    _record_ref_schema("election"),
]
ContestRef = Annotated[
    str | UUID, PlainValidator(_record_reference("contest")), _record_ref_schema("contest")
]
CandidacyRef = Annotated[
    str | UUID,
    PlainValidator(_record_reference("candidacy")),
    _record_ref_schema("candidacy"),
]
EventRef = Annotated[
    str | UUID, PlainValidator(_record_reference("event")), _record_ref_schema("event")
]
MotionRef = Annotated[
    str | UUID, PlainValidator(_record_reference("motion")), _record_ref_schema("motion")
]
VoteEventRef = Annotated[
    str | UUID,
    PlainValidator(_record_reference("vote_event")),
    _record_ref_schema("vote_event"),
]
# A link to a voter: a Person, or an Organization that votes as a body.
VoterRef = Annotated[
    str | UUID,
    PlainValidator(_record_reference("person", "organization")),
    _record_ref_schema("person", "organization"),
]


def get_ocdid_type(raw_ocdid: OCDIdStr) -> OCDIdType:
    """Derive OCD ID type from the validated OCD ID string."""
    return raw_ocdid.split("/", 1)[0]  # type: ignore[return-value]


class OCDIdParsed(CivicModel):
    """
    A Division or Jurisdiction OCD ID split into its parts.

    Only ``ocd-division`` and ``ocd-jurisdiction`` ids are supported, because
    only they are built from ``type:id`` segments. A Jurisdiction id's trailing
    classification (``/government``) is dropped from ``base_ocdid`` and the
    segment fields. Other Open Civic Data ids (``ocd-person/<uuid>``,
    ``ocd-organization/<uuid>``, and so on) are a prefix and a UUID with nothing
    to parse, and ``parse_ocdid`` rejects them.

    Examples:
        - ocd-division/country:us/state:ca
        - ocd-division/country:us/state:ca/county:marin
        - ocd-division/country:us/state:ca/county:marin/place:sausalito
        - ocd-division/country:us/state:wa/place:seattle/council_district:1
        - ocd-division/country:us/msa:multistate-area
        - ocd-division/country:us/state:wa
    """

    model_config = ConfigDict(extra="allow")

    type: OCDIdType | None = Field(
        default=None,
        description="The Open Civic Data identifier namespace: 'ocd-division' or 'ocd-jurisdiction'.",
    )
    country: str = "us"
    state: str | None = None
    county: str | None = None
    place: str | None = None
    subdivision: str | None = None
    base_ocdid: OCDIdStr = Field(
        description="The OCD ID without a Jurisdiction's classification suffix, e.g. 'ocd-jurisdiction/country:us/state:wa/place:seattle/government' -> 'ocd-jurisdiction/country:us/state:wa/place:seattle'. The OCD ID itself for a Division."
    )
    raw_ocdid: OCDIdStr = Field(
        description="Validated OCD ID string. Must start with 'ocd-division/' or 'ocd-jurisdiction/' and have at least two segments."
    )

    @model_validator(mode="after")
    def populate_ocdid_type(self) -> "OCDIdParsed":
        derived_type = get_ocdid_type(self.raw_ocdid)
        if self.type is None:
            self.type = derived_type
            return self

        if self.type != derived_type:
            raise ValueError("OCD ID type must match the raw_ocdid prefix")

        return self

    def get_ocdid_parts(self) -> list[str]:
        """
        Extract the parts of an OCD ID as a dictionary, excluding the type
        prefix.
        """
        if self.type == "ocd-jurisdiction":
            # For jurisdiction OCD IDs, the last segment is the jurisdiction
            # classification. Use base_ocdid instead
            parts = self.base_ocdid.rstrip("/").split("/")
        else:
            parts = self.raw_ocdid.rstrip("/").split("/")
        return parts

    def get_segments(self) -> list[tuple[str, str]]:
        """Return the ordered ``(key, value)`` segments below the type prefix.

        Every keyed segment is included, not only the named fields (e.g.
        ``anc``, ``regional``, ``council_district``). A Jurisdiction ID's
        trailing classification (``/government``) is not a segment.
        """
        segments: list[tuple[str, str]] = []
        for part in self.get_ocdid_parts()[1:]:
            key, separator, value = part.partition(":")
            if separator:
                segments.append((key, value))
        return segments

    @classmethod
    def parse_ocdid(cls, raw_ocdid: str) -> "OCDIdParsed":
        try:
            valid_ocdid = validate_ocdid(clean_ocdid(raw_ocdid))
            if valid_ocdid.startswith("ocd-jurisdiction/"):
                # Ensure the raw OCD ID is valid

                # Drop the jurisdiction classification segment
                # Remove the last segment (e.g., 'government')
                # Store as "base_ocdid" for future ease of parsing.
                base_ocdid = valid_ocdid.rsplit("/", 1)[0]
                ocdid_dict = ocdid_parser(base_ocdid)
            else:
                ocdid_dict = ocdid_parser(valid_ocdid)
                # For division OCD IDs, the base is the same as the raw OCD ID
                base_ocdid = valid_ocdid
            # Segment names that are also this model's own fields stay
            # reachable through get_segments().
            reserved = {"type", "base_ocdid", "raw_ocdid"}
            parts = {key: value for key, value in ocdid_dict.items() if key not in reserved}
            return cls(**parts, base_ocdid=base_ocdid, raw_ocdid=valid_ocdid)
        except Exception as error:
            raise OCDIdParsingError(error) from error

    @classmethod
    def get_last_segment(cls, ocdid: "OCDIdParsed | OCDIdStr") -> str:
        """
        Extract the last segment from an OCD ID. This
        handler accepts both parsed OCDIdParsed objects and valid OCD ID
        strings.
        """

        if not isinstance(ocdid, cls):
            ocdid = cls.parse_ocdid(ocdid)

        parts = ocdid.get_ocdid_parts()
        return parts[-1]

    @classmethod
    def get_jurisdiction_classification(
        cls, ocdid: "OCDIdParsed | OCDIdStr"
    ) -> str | None:
        """
        Extract the jurisdiction classification from an OCD ID. This
        handler accepts both parsed OCDIdParsed objects and valid OCD ID
        strings.
        """
        if not isinstance(ocdid, cls):
            ocdid = cls.parse_ocdid(ocdid)

        if not ocdid.type == "ocd-jurisdiction":
            raise ValueError(
                "OCD ID must be of type 'ocd-jurisdiction' to extract classification."
            )
        parts = ocdid.raw_ocdid.rstrip("/").split("/")
        return parts[-1]

    @classmethod
    def build_ancestor_ocdids(cls, parsed_ocdid: "OCDIdParsed") -> list["OCDIdParsed"]:
        """Return ancestor OCD IDs as parsed models, excluding country root and leaf."""
        try:
            parts = parsed_ocdid.get_ocdid_parts()
            base = parts[0] if len(parts) > 0 else parsed_ocdid.type
            country_segment = (
                parts[1] if len(parts) > 1 else f"country:{parsed_ocdid.country}"
            )
            hierarchy_segments = parts[2:]

            ancestors: list[OCDIdParsed] = []
            for end in range(1, len(hierarchy_segments)):
                ancestor_segments = "/".join(hierarchy_segments[:end])
                ancestor_ocdid = f"{base}/{country_segment}/{ancestor_segments}"
                ancestors.append(cls.parse_ocdid(ancestor_ocdid))
            return ancestors
        except Exception as error:
            raise OCDIdParsingError(error) from error
