from datetime import UTC, datetime

from civic_schemas.jurisdiction import Jurisdiction

OCDID = (
    "ocd-jurisdiction/country:us/state:ca/county:marin/cdp:marin_city/"
    "special_district:marin_city_community_services_district/special_purpose_district"
)


def _jurisdiction(**kwargs) -> Jurisdiction:
    return Jurisdiction(
        accurate_asof=datetime(2026, 1, 1, tzinfo=UTC),
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        ocdid=OCDID,
        name="Marin City Community Services District",
        classification="special_purpose_district",
        **kwargs,
    )


def test_other_names_defaults_to_empty_list() -> None:
    assert _jurisdiction().other_names == []


def test_other_names_round_trip() -> None:
    names = ["Marin City CSD", "MCCSD"]
    jurisdiction = _jurisdiction(other_names=names)

    reloaded = Jurisdiction.model_validate(jurisdiction.model_dump(mode="json"))

    assert reloaded.other_names == names


def test_other_names_follows_display_name() -> None:
    fields = list(Jurisdiction.model_fields)

    assert fields.index("other_names") == fields.index("display_name") + 1


def test_other_names_can_be_cited_in_sourcing() -> None:
    jurisdiction = _jurisdiction(
        other_names=["MCCSD"],
        sourcing={
            "sources": {
                "marin_lafco": {
                    "source_name": "Marin LAFCo",
                    "source_type": "human_researched",
                    "source_url": "https://www.marinlafco.org/",
                }
            },
            "fields": {"other_names": ["marin_lafco"]},
        },
    )

    assert jurisdiction.sourcing.fields["other_names"] == ["marin_lafco"]
