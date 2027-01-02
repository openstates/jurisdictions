# civic-schemas

Pydantic models for US civic data, drawing on Open Civic Data, Popolo, Google Civic Information, Open States, NIST election results, and schema.org.

## Why use these models

`civic_schemas` is not meant to replace the models in your application. Keep your own models, and map them to `civic_schemas` when you exchange data with other applications. Two applications that both map to these models can share records without building an integration between them.

- **One shape, drawn from the existing standards.** Where the standards above define the same thing differently, the models take the definition that serves the most uses. The [alignment docs](docs/schema_alignment/) map each model's fields to each standard.
- **Stable ids.** A record's `id` is built from the fields that identify the real-world thing, such as a government's OCD ID, so every application that builds the same record gets the same `id`. Without a table mapping your ids to theirs, you can tell whether you already have a record you receive, merge records from different sources, and track a record over time. See [Stable ids](docs/how_to_use_this_package.md#stable-ids-the-same-record-gets-the-same-id).
- **Identifiers.** `identifiers` keeps the ids other systems give the same thing (a Census GEOID, your database key, another repository's id), so a record can be matched to its counterpart in each of those systems.
- **Nothing is lost in mapping.** Fields the models do not declare are kept, `metadata` holds any other facts you want to share, and `sourcing` records where each value came from, so a record keeps its context as it moves between applications.

For more, see [How to use this package](docs/how_to_use_this_package.md): the fields that make exchange work, how stable ids are built, mapping your own data, and relationships between governments.

## Models

| Module | Models |
|---|---|
| `civic_schemas.division` | `Division`: a geopolitical area, identified by an OCD Division ID where it has one, with its geometry |
| `civic_schemas.jurisdiction` | `Jurisdiction`: the government that governs a Division |
| `civic_schemas.organization` | `Organization`, `LegislativeSession`: bodies within a government, and parties |
| `civic_schemas.post` | `Post`, `Term`: seats in an Organization |
| `civic_schemas.person` | `Person` |
| `civic_schemas.membership` | `Membership`: a person's term in a seat or body |
| `civic_schemas.election` | `Election`, contests, `Candidacy`, `ContestResult` |
| `civic_schemas.proceedings` | `Event`, `Motion`, `VoteEvent`, `Vote`, `Speech` |
| `civic_schemas.shared.*` | Shared parts: `Record`, `Identifiers`, `Sourcing`, `Review`, `ContactDetail`, `Image`, `Relationship`, OCD ID parsing, administrative levels |

## Install

The package depends only on Pydantic. Install it from a checkout of this repository:

```bash
pip install ./schemas
```

`civic_schemas.__version__` gives the installed version.

## Usage

```python
from civic_schemas.jurisdiction import Jurisdiction

jurisdiction = Jurisdiction.model_validate(
    {
        "ocdid": "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        "name": "City of Seattle",
        "accurate_asof": "2026-01-01",
        "identifiers": [
            {"authority": "census", "id_type": "geoid", "value": "5363000"}
        ],
    }
)
jurisdiction.id  # stable UUID5 derived from the ocdid
jurisdiction.classification  # ClassificationEnum.GOVERNMENT, from the ocdid's last segment
jurisdiction.model_dump(mode="json")
```

Only the fields a record cannot do without are required: here, the `name` and an `ocdid` (or an `id`). Everything else may be left out.

- **Ids** are deterministic UUID5 values derived from each record's stable fields (an OCD ID, a name within its parent, and so on), so the same record gets the same id in every application that uses these models. Names are compared regardless of case, spacing, and Unicode form, and times in UTC, so `"City Council"` and `"city  council"` give the same id. A record given an `id` that its fields do not give raises `IdMismatchError`; see [Stable ids](docs/how_to_use_this_package.md#stable-ids-the-same-record-gets-the-same-id). Ids from other systems go in `identifiers`.
- **OCD IDs** (Open Civic Data IDs) are optional and recommended: they give a record the same id in every application and place it in the area hierarchy. A Division or Jurisdiction without one needs an `id`. See [Open Civic Data IDs](docs/ocd_ids.md).
- **Identifiers** hold the ids other systems give the same real-world thing. Every record, and every `Post`, `Vote`, and `LegislativeSession`, has an `identifiers` list of `{authority, id_type, value}` entries, empty by default and kept in the order given. For example, for the City of Seattle:

  ```python
  "identifiers": [
      {"authority": "census", "id_type": "geoid", "value": "5363000"},  # state FIPS 53 + place FIPS 63000
      {"authority": "wikidata", "id_type": "qid", "value": "Q5083"},
      {"authority": "my_app", "id_type": "agency", "value": "A-1042"},  # your own key
  ]
  ```

  With these, you can join a record to Census tables and boundary files by GEOID rather than by name, and find the record that matches one of yours by your own key. When you exchange records, your keys go with them, so whoever receives them can send updates back keyed on your ids. Look one up with `record.identifiers.get("geoid", authority="census")`. Values are strings, so leading zeros survive, as in California's state FIPS code `"06"`.
- **Extra fields**, fields a model does not declare, are accepted and written back out, at every level of a record. `record.unknown_fields()` lists them, each with the declared field it most resembles, to catch a misspelling such as `administrative_level`. Data you mean to share belongs in a record's `metadata`, which accepts any keys. To reject extra fields, subclass the models; see [Making the models stricter](docs/how_to_use_this_package.md#making-the-models-stricter).
- **Input as people write it** validates: dates as `2021`, `2021-03`, or `2021-03-04` (a time without a UTC offset is read as UTC); blank strings in optional fields as None; OCD IDs with uppercase letters or a trailing `/`; web addresses without `https://`; and enum values in any case, with `-` or `_`. Descriptive lists, such as an Organization's classification or a source's type, also accept values the package does not list. See [What the models accept](docs/how_to_use_this_package.md#what-the-models-accept).
- **Provenance** goes in `sourcing`. When you receive data from another application, it is often unclear where a value originally came from and how current it is: which Census or TIGER/Line release a boundary or GEOID came from, or which city web page a website address was copied from. `sourcing` records the original source of each field, so the source travels with the record. Each source is stored once, with its `dataset`, `release`, `publication_date`, `retrieval_date`, and the `license` its data is offered under, and `fields` maps dotted field paths to the sources that support them:

  ```python
  "sourcing": {
      "sources": {
          "tiger_place": {
              "source_name": "Census Bureau",
              "source_type": "programmatically_generated",
              "source_url": "https://www2.census.gov/geo/tiger/TIGER2024/PLACE/",
              "dataset": "TIGER/Line Shapefiles",
              "release": "2024",
              "retrieval_date": "2026-01-01T00:00:00Z",
              "license": "public-domain",
          }
      },
      "fields": {"identifiers.census.geoid": ["tiger_place"]},
  }
  ```

  Wherever possible, cite the original publisher, not the application you got
  the data from, so whoever receives the record next can check the value against
  the source and tell whether a newer release has replaced it. Sourcing is
  optional, but recommended.
- **Mapping hooks**, `from_app` and `to_app`, are placeholders on every record and on every `Post`, `Vote`, and `LegislativeSession`. Subclass a model and override them with the mapping between your data and the model.
- **The guide**, [How to use this package](docs/how_to_use_this_package.md), covers the interoperability fields, mapping your own data (with Popolo and app-specific examples), relationships between governments, schema.org alignment, and making the models stricter.

[How the models relate](docs/model_relationships.md) maps the models and the fields that link them, [Administrative levels](docs/administrative_levels.md) lists the levels a Jurisdiction can be at, and each field is described in its model's field descriptions. Mappings to Open Civic Data, Popolo, Open States, CivicPatch, NIST, Google Civic Information, schema.org, Wikidata, the Voting Information Project, Legistar, Civic Band, CityGML, the W3C Organization Ontology, DCAT, and Open Referral HSDS, and the identifier entries for GNIS, FEC, and ISO 3166-2 ids, are in [docs/schema_alignment/](docs/schema_alignment/).

## Run the tests

The tests and their settings live in this directory. From `schemas/`:

```bash
uv run --group dev pytest
```

With pip, install `pytest`, `hypothesis`, `jsonschema`, and `pyyaml` (the `dev` group in `pyproject.toml`), then run `pytest` from `schemas/`.

## License

AGPL-3.0-only. See [LICENSE](LICENSE).

## Versioning

The package follows semantic versioning. A breaking change is one that makes previously valid data invalid, or changes the meaning or serialized shape of a field: removing or renaming a field or enum value, making an optional field required, or changing how an id is derived. Adding an optional field or an enum value is a minor change. While the version is 0.x, a minor release may contain breaking changes.
