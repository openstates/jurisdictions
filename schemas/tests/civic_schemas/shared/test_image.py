from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from civic_schemas.person import Person
from civic_schemas.shared.image import Image

CREATED_AT = datetime(2026, 1, 1, tzinfo=UTC)
PHOTO = "https://upload.wikimedia.org/wikipedia/commons/a/ab/Jane_Doe.jpg"


def _image(**overrides) -> Image:
    values = {
        "url": PHOTO,
        "license": "CC-BY-SA-4.0",
        "copyright_holder": "John Smith",
    }
    values.update(overrides)
    return Image.model_validate(values)


def test_image_with_all_fields() -> None:
    image = _image(
        hosted_url="https://cdn.example.org/people/jane_doe.jpg",
        license_url="https://creativecommons.org/licenses/by-sa/4.0/",
        credit="Photo: John Smith / Wikimedia Commons, CC BY-SA 4.0",
        source_url="https://commons.wikimedia.org/wiki/File:Jane_Doe.jpg",
        caption="Jane Doe in 2024",
    )

    assert image.license == "CC-BY-SA-4.0"
    assert image.copyright_holder == "John Smith"
    assert str(image.hosted_url) == "https://cdn.example.org/people/jane_doe.jpg"
    assert Image.model_validate(image.model_dump(mode="json")) == image


def test_license_is_required() -> None:
    with pytest.raises(ValidationError, match="license"):
        Image.model_validate({"url": PHOTO})


def test_unknown_license_is_recorded_not_omitted() -> None:
    assert _image(license="unknown", copyright_holder=None).license == "unknown"


def test_blank_license_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _image(license="")


def test_copyright_holder_is_optional() -> None:
    assert _image(copyright_holder=None).copyright_holder is None


def test_url_must_be_http() -> None:
    with pytest.raises(ValidationError):
        _image(url="jane_doe.jpg")


def test_unknown_fields_are_kept() -> None:
    image = _image(photographer="John Smith")

    assert image.model_dump()["photographer"] == "John Smith"


def test_person_image_is_an_image() -> None:
    person = Person(
        created_at=CREATED_AT,
        legal_name="Jane Marie Doe",
        id_state="wa",
        name="Jane Doe",
        image=_image(),
    )

    assert person.image.license == "CC-BY-SA-4.0"
    assert Person.model_validate(person.model_dump(mode="json")) == person


def test_person_image_rejects_a_bare_url() -> None:
    with pytest.raises(ValidationError):
        Person(
            created_at=CREATED_AT,
            legal_name="Jane Marie Doe",
            id_state="wa",
            name="Jane Doe",
            image=PHOTO,
        )
