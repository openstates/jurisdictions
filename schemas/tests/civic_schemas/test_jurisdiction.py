from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from civic_schemas.ids import generate_id
from civic_schemas.jurisdiction import (
    ClassificationEnum,
    Jurisdiction,
    JurisdictionMetadata,
)
from civic_schemas.organization import Organization, organization_id
from civic_schemas.shared.source import Source, SourceType, Sourcing

ACCURATE_ASOF = datetime(2026, 1, 1, tzinfo=UTC)
CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)

classification_strategy = st.sampled_from(list(ClassificationEnum))


@st.composite
def jurisdiction_input_strategy(draw) -> tuple[str, ClassificationEnum]:
    classification = draw(classification_strategy)
    state = draw(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=2, max_size=2))
    place = draw(
        st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=3, max_size=12)
    )
    return (
        f"ocd-jurisdiction/country:us/state:{state}/place:{place}/{classification.value}",
        classification,
    )


def _cited(path: str, source: Source) -> Sourcing:
    sourcing = Sourcing()
    sourcing.add(path, source)
    return sourcing


def _build_jurisdiction(ocdid: str, id_value=None) -> Jurisdiction:
    kwargs = {
        "accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF,
        "ocdid": ocdid,
        "name": "Sample Jurisdiction",
        "url": "https://example.gov",
        "classification": ClassificationEnum.GOVERNMENT.value,
        "metadata": {"urls": []},
    }
    if id_value is not None:
        kwargs["id"] = id_value
    return Jurisdiction(**kwargs)


@given(jurisdiction_input=jurisdiction_input_strategy())
def test_jurisdiction_id_defaults_to_uuid5_of_ocdid(
    jurisdiction_input: tuple[str, ClassificationEnum],
) -> None:
    """Identity is the UUID5 of the ocdid alone; the timestamp plays no part."""
    ocdid, classification = jurisdiction_input
    jurisdiction = Jurisdiction(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        ocdid=ocdid,
        name="Sample Jurisdiction",
        url="https://example.gov",
        classification=classification,
        metadata={"urls": []},
        updated_at=datetime(2026, 4, 8, 12, 0, tzinfo=UTC),
    )

    assert jurisdiction.id == uuid5(NAMESPACE_URL, ocdid)
    assert jurisdiction.id == generate_id(ocdid)


def test_jurisdiction_mutable_facts_do_not_change_uuid() -> None:
    """Timestamps, website, names, provenance and metadata are not identity.

    Regenerating the same Jurisdiction on another day, with a website
    resolved, a new source release, or a new retrieval date, yields the
    same id.
    """
    ocdid = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
    base = {
        "accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF,
        "ocdid": ocdid,
        "name": "Seattle City Government",
        "classification": ClassificationEnum.GOVERNMENT,
        "metadata": {"urls": []},
        "updated_at": datetime(2026, 3, 7, tzinfo=UTC),
    }
    source = Source(
        source_name="Seattle Official Site",
        source_url="https://www.seattle.gov/",
        source_type=SourceType.HUMAN,
    )
    later_release = source.model_copy(
        update={
            "release": "2026-09",
            "retrieval_date": datetime(2026, 9, 14, tzinfo=UTC),
        }
    )
    variants = [
        Jurisdiction(**base),
        Jurisdiction(**{**base, "updated_at": datetime(2026, 9, 14, tzinfo=UTC)}),
        Jurisdiction(**{**base, "accurate_asof": datetime(2026, 2, 1, tzinfo=UTC)}),
        Jurisdiction(**base, url="https://www.seattle.gov/"),
        Jurisdiction(**base, sourcing=_cited("url", source)),
        Jurisdiction(**base, sourcing=_cited("url", later_release)),
        Jurisdiction(**base, other_names=["City of Seattle"]),
        Jurisdiction(
            **{
                **base,
                "metadata": {
                    "urls": [
                        {"url_type": "people", "url": "https://www.seattle.gov/council"}
                    ]
                },
            }
        ),
        Jurisdiction(**{**base, "name": "City of Seattle"}),
    ]

    ids = {jurisdiction.id for jurisdiction in variants}

    assert ids == {generate_id(ocdid)}


def test_jurisdiction_rejects_an_id_its_ocdid_does_not_give() -> None:
    with pytest.raises(ValidationError, match="id does not match"):
        _build_jurisdiction(
            "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
            id_value=uuid4(),
        )


def test_jurisdiction_rejects_division_prefix() -> None:
    with pytest.raises(ValidationError, match="must use the 'ocd-jurisdiction' prefix"):
        _build_jurisdiction("ocd-division/country:us/state:wa/place:seattle")


def test_jurisdiction_rejects_mismatched_classification_suffix() -> None:
    with pytest.raises(
        ValidationError, match="must match the classification"
    ):
        Jurisdiction(
            accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
            ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/legislature",
            name="Sample Jurisdiction",
            url="https://example.gov",
            classification=ClassificationEnum.GOVERNMENT,
            metadata={"urls": []},
        )


def test_jurisdiction_url_round_trips_exact_string() -> None:
    """A well-formed url survives serialization byte-for-byte.

    HttpUrl normalizes some inputs (a bare host gains a trailing slash), so
    the six sample_output values must be in already-normal form or
    regeneration silently rewrites them.
    """
    for url in [
        "https://www.seattle.gov/",
        "https://tacoma.gov/",
        "https://www.austintexas.gov/",
        "https://www.sausalito.gov/",
        "https://www.marincitycsd.com/",
        "https://oanc.dc.gov/anc-profile/anc-1a",
    ]:
        jurisdiction = Jurisdiction(
            accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
            ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
            name="Sample Jurisdiction",
            url=url,
            classification=ClassificationEnum.GOVERNMENT,
            metadata={"urls": []},
        )
        assert jurisdiction.model_dump(mode="json")["url"] == url, (
            f"{url!r} was rewritten on dump"
        )

        restored = Jurisdiction.model_validate_json(jurisdiction.model_dump_json())
        assert str(restored.url) == url


def test_jurisdiction_url_rejects_non_http_values() -> None:
    """HttpUrl validation replaces the previous unvalidated str."""
    for bad_url in [
        "not a url",
        "ftp://files.seattle.gov/",
    ]:
        with pytest.raises(ValidationError):
            Jurisdiction(
                accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
                ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
                name="Sample Jurisdiction",
                url=bad_url,
                classification=ClassificationEnum.GOVERNMENT,
                metadata={"urls": []},
            )


def test_jurisdiction_valid_without_url() -> None:
    """A Jurisdiction with no website is valid and serializes as null.

    Missing official websites must not invalidate an otherwise valid
    Jurisdiction. Website resolution is a separate enrichment concern.
    """
    jurisdiction = Jurisdiction(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        name="Seattle City Government",
        classification=ClassificationEnum.GOVERNMENT,
        metadata={"urls": []},
    )

    assert jurisdiction.url is None
    assert jurisdiction.model_dump(mode="json")["url"] is None


def test_jurisdiction_without_url_round_trips() -> None:
    """A url-less Jurisdiction survives a JSON round-trip with url still None."""
    jurisdiction = Jurisdiction(
        accurate_asof=ACCURATE_ASOF, created_at=ACCURATE_ASOF,
        ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        name="Seattle City Government",
        classification=ClassificationEnum.GOVERNMENT,
        metadata={"urls": []},
    )

    restored = Jurisdiction.model_validate_json(jurisdiction.model_dump_json())

    assert restored.url is None
    assert restored == jurisdiction


def test_jurisdiction_url_absence_does_not_change_uuid() -> None:
    """Identity must not move when a mutable fact like the website changes.

    ``ensure_uuid5_id`` derives identity from the ocdid only. Adding or
    removing a website must not produce a different UUID.
    """
    common = {
        "accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF,
        "ocdid": "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        "name": "Seattle City Government",
        "classification": ClassificationEnum.GOVERNMENT,
        "metadata": {"urls": []},
        "updated_at": datetime(2026, 4, 8, 12, 0, tzinfo=UTC),
    }

    without_url = Jurisdiction(**common)
    with_url = Jurisdiction(**common, url="https://www.seattle.gov/")

    assert without_url.url is None
    assert with_url.url is not None
    assert without_url.id == with_url.id


def test_jurisdiction_empty_url_is_read_as_none() -> None:
    """A blank cell, as spreadsheets and CSV files write it, means no website."""
    jurisdiction = Jurisdiction(
        ocdid="ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        name="Seattle City Government",
        url="",
    )
    assert jurisdiction.url is None


def test_jurisdiction_metadata_fields_are_optional():
    assert JurisdictionMetadata().urls == []


def test_jurisdiction_metadata_keeps_third_party_keys():
    metadata = JurisdictionMetadata.model_validate(
        {"partner_note": "verified by phone", "lookup": {"fec": "C001"}}
    )
    dumped = metadata.model_dump(mode="json")
    assert dumped["partner_note"] == "verified by phone"
    assert dumped["lookup"] == {"fec": "C001"}


# --- Graph-readiness contracts ---

_SEATTLE_JUR = "ocd-jurisdiction/country:us/state:wa/place:seattle/government"
_SOURCE = Source(
    source_name="Government Units Survey",
    source_type=SourceType.SCRAPED,
    source_url="https://www.census.gov/",
)


def _jurisdiction_data(**overrides) -> dict:
    return {
        "accurate_asof": ACCURATE_ASOF, "created_at": ACCURATE_ASOF,
        "ocdid": _SEATTLE_JUR,
        "name": "Seattle City Government",
        "classification": "government",
        **overrides,
    }


def test_jurisdiction_has_a_validity_window() -> None:
    jurisdiction = Jurisdiction.model_validate(
        _jurisdiction_data(valid_to="2030-01-01T00:00:00Z")
    )
    assert jurisdiction.valid_from is None
    assert jurisdiction.valid_to == datetime(2030, 1, 1, tzinfo=UTC)


def test_boundary_authority_shares_the_county_division() -> None:
    lafco = Jurisdiction.model_validate(
        _jurisdiction_data(
            ocdid="ocd-jurisdiction/country:us/state:ca/county:marin/boundary_authority",
            name="Marin Local Agency Formation Commission",
            classification="boundary_authority",
        )
    )
    assert lafco.classification.value == "boundary_authority"


_LAFCO = organization_id(
    "ocd-jurisdiction/country:us/state:wa/government", "Example Boundary Commission"
)


def test_jurisdiction_relationship_ids_derive_from_the_jurisdiction() -> None:
    from civic_schemas.shared.relationship import relationship_id

    link = relationship_id(generate_id(_SEATTLE_JUR), "boundary_authority", _LAFCO)
    jurisdiction = Jurisdiction.model_validate(
        _jurisdiction_data(
            relationships=[
                {
                    "relationship_type": "boundary_authority",
                    "target_model": "Organization",
                    "target_id": str(_LAFCO),
                }
            ],
            sourcing=_cited(f"relationships.{link}", _SOURCE).model_dump(),
        )
    )
    assert jurisdiction.relationships[0].id == link
    restored = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))
    assert restored == jurisdiction


def test_jurisdiction_leaves_citation_checks_to_the_caller() -> None:
    """Citations of missing items load; check them with ``missing_item_citations``."""
    for path in ("relationships.not-a-link", "identifiers.census.gus_pid"):
        jurisdiction = Jurisdiction.model_validate(
            _jurisdiction_data(sourcing=_cited(path, _SOURCE).model_dump())
        )
        assert path in jurisdiction.sourcing.fields


def test_jurisdiction_has_no_organizations_field() -> None:
    """Organizations are records of their own; an ``organizations`` key is kept as given, unvalidated."""
    given = [{"name": "Seattle City Council"}]
    jurisdiction = Jurisdiction.model_validate(_jurisdiction_data(organizations=given))
    assert "organizations" not in Jurisdiction.model_fields
    assert jurisdiction.model_extra == {"organizations": given}


def test_jurisdiction_cannot_relate_to_itself() -> None:
    with pytest.raises(ValidationError, match="itself"):
        Jurisdiction.model_validate(
            _jurisdiction_data(
                relationships=[
                    {
                        "relationship_type": "funder",
                        "target_model": "Jurisdiction",
                        "target_id": generate_id(_SEATTLE_JUR),
                    }
                ]
            )
        )


def test_organizations_derive_ids_from_their_jurisdiction() -> None:
    council = organization_id(_SEATTLE_JUR, "Seattle City Council")
    council_org = Organization.model_validate(
        {
            "created_at": CREATED_AT,
            "name": "Seattle City Council",
            "classification": "legislature",
            "jurisdiction_id": _SEATTLE_JUR,
        }
    )
    committee = Organization.model_validate(
        {
            "created_at": CREATED_AT,
            "name": "Finance Committee",
            "classification": "committee",
            "jurisdiction_id": _SEATTLE_JUR,
            "parent_id": str(council),
        }
    )
    assert council_org.id == council
    assert committee.parent_id == council
    assert committee.id == organization_id(_SEATTLE_JUR, "Finance Committee", council)


def test_organization_parent_is_not_checked_on_its_own() -> None:
    Organization.model_validate(
        {
            "created_at": CREATED_AT,
            "name": "Finance Committee",
            "jurisdiction_id": _SEATTLE_JUR,
            "parent_id": str(uuid4()),
        }
    )


def test_jurisdiction_cites_identifiers_by_authority_and_type() -> None:
    jurisdiction = Jurisdiction.model_validate(
        _jurisdiction_data(
            identifiers=[{"authority": "census", "id_type": "gus_pid", "value": "481234"}],
            sourcing=_cited("identifiers.census.gus_pid", _SOURCE),
        )
    )

    assert jurisdiction.identifiers.get("gus_pid", "census").value == "481234"
    dumped = jurisdiction.model_dump(mode="json")
    assert Jurisdiction.model_validate(dumped) == jurisdiction


def test_organization_keeps_its_own_sourcing() -> None:
    council = Organization.model_validate(
        {
            "created_at": CREATED_AT,
            "name": "Seattle City Council",
            "jurisdiction_id": _SEATTLE_JUR,
            "sourcing": _cited("name", _SOURCE).model_dump(mode="json"),
        }
    )
    [source] = council.sourcing.sources_for("name")
    assert source.source_name == "Government Units Survey"


# --- Organization identity ---


def _organization(name: str, parent_id=None) -> Organization:
    return Organization(
        created_at=CREATED_AT,
        name=name,
        jurisdiction_id=_SEATTLE_JUR,
        parent_id=parent_id,
    )


def test_same_name_under_different_parents_are_different_organizations() -> None:
    council = _organization("Seattle City Council")
    board = _organization("Seattle Library Board")
    under_council = _organization("Finance Committee", council.id)
    under_board = _organization("Finance Committee", board.id)
    ids = [org.id for org in (council, board, under_council, under_board)]
    assert len(set(ids)) == 4
    assert under_council.id == organization_id(_SEATTLE_JUR, "Finance Committee", council.id)


def test_same_name_under_the_same_parent_has_the_same_id() -> None:
    assert _organization("Finance Committee").id == _organization("finance  committee").id


def test_top_level_organization_ids_use_the_jurisdiction_id_and_normalized_name() -> None:
    assert organization_id(_SEATTLE_JUR, "Seattle City Council") == generate_id(
        f"{generate_id(_SEATTLE_JUR)}/organization:seattle city council"
    )


# --- Without an OCD ID ---


def _without_ocdid(**overrides) -> dict:
    data = _jurisdiction_data(**overrides)
    del data["ocdid"]
    return data


def test_jurisdiction_ocdid_is_optional_when_an_id_is_given() -> None:
    own_id = uuid4()
    jurisdiction = Jurisdiction.model_validate(_without_ocdid(id=str(own_id)))
    assert jurisdiction.ocdid is None
    assert jurisdiction.id == own_id


def test_jurisdiction_without_an_ocdid_needs_an_id() -> None:
    with pytest.raises(ValidationError, match="needs an id or an ocdid"):
        Jurisdiction.model_validate(_without_ocdid())


def test_jurisdiction_without_an_ocdid_round_trips() -> None:
    jurisdiction = Jurisdiction.model_validate(_without_ocdid(id=str(uuid4())))
    restored = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))
    assert restored == jurisdiction


def test_organization_of_a_jurisdiction_without_an_ocdid_keys_on_its_id() -> None:
    own_id = uuid4()
    council = Organization.model_validate(
        {
            "created_at": CREATED_AT,
            "name": "Seattle City Council",
            "jurisdiction_id": str(own_id),
            "posts": [{"label": "Position 8", "classification": "at_large"}],
        }
    )
    assert council.jurisdiction_id == own_id
    assert council.id == organization_id(str(own_id), "Seattle City Council")
    assert council.posts[0].organization_id == council.id


def test_organization_may_name_its_jurisdiction_by_its_ocdid_or_its_id() -> None:
    jurisdiction = Jurisdiction.model_validate(_jurisdiction_data())
    by_ocdid = Organization(
        created_at=CREATED_AT, name="Seattle City Council", jurisdiction_id=jurisdiction.ocdid
    )
    by_id = Organization(
        created_at=CREATED_AT, name="Seattle City Council", jurisdiction_id=jurisdiction.id
    )
    assert by_ocdid.id == by_id.id


# --- Administrative levels ---

_SF = "ocd-jurisdiction/country:us/state:ca/place:san_francisco/government"
_DC = "ocd-jurisdiction/country:us/district:dc/government"


def test_administrative_levels_default_to_empty() -> None:
    assert Jurisdiction(ocdid=_SEATTLE_JUR, name="Seattle").administrative_levels == []


@pytest.mark.parametrize(
    ("ocdid", "levels"),
    [
        (_SEATTLE_JUR, ["locality"]),
        (_SF, ["locality", "administrativeArea2"]),
        (_DC, ["locality", "administrativeArea2", "administrativeArea1"]),
    ],
    ids=["single-level city", "san francisco", "district of columbia"],
)
def test_administrative_levels_round_trip_as_civic_names(ocdid, levels) -> None:
    jurisdiction = Jurisdiction(ocdid=ocdid, name="X", administrative_levels=levels)
    assert jurisdiction.model_dump(mode="json")["administrative_levels"] == levels
    again = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))
    assert again.administrative_levels == jurisdiction.administrative_levels


def test_administrative_levels_reject_a_repeated_level() -> None:
    with pytest.raises(ValidationError, match="more than once"):
        Jurisdiction(
            ocdid=_SF, name="San Francisco", administrative_levels=["locality", "locality"]
        )


def test_administrative_level_is_not_a_field() -> None:
    jurisdiction = Jurisdiction(ocdid=_SEATTLE_JUR, name="Seattle", administrative_level="locality")
    assert jurisdiction.administrative_levels == []
    assert jurisdiction.unknown_fields() == {"administrative_level": "administrative_levels"}
