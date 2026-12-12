# civic-schemas

Pydantic models for US civic data, drawing on Open Civic Data, Popolo, Google Civic Information, Open States, NIST election results, and schema.org.

| Module | Models |
|---|---|
| `civic_schemas.division` | `Division`: a geo-political area, identified by an OCD Division id where it has one, with its geometry |
| `civic_schemas.jurisdiction` | `Jurisdiction`: the government that governs a Division |
| `civic_schemas.organization` | `Organization`, `LegislativeSession`: bodies within a government, and parties |
| `civic_schemas.post` | `Post`, `Term`: seats in an Organization |
| `civic_schemas.person` | `Person` |
| `civic_schemas.membership` | `Membership`: a person's term in a seat or body |
| `civic_schemas.election` | `Election`, contests, `Candidacy`, `ContestResult` |
| `civic_schemas.proceedings` | `Event`, `Motion`, `VoteEvent`, `Vote`, `Speech` |
| `civic_schemas.shared.*` | Shared parts: `Record`, `Identifiers`, `Sourcing`, `Review`, `ContactDetail`, `Image`, `Relationship`, OCD ID parsing, administrative levels |

## Install

The package depends only on pydantic. Install it from a checkout of this repository:

```bash
pip install ./schemas
```

## Usage

```python
from civic_schemas.jurisdiction import Jurisdiction

jurisdiction = Jurisdiction.model_validate(
    {
        "ocdid": "ocd-jurisdiction/country:us/state:wa/place:seattle/government",
        "name": "City of Seattle",
        "classification": "government",
        "created_at": "2026-01-01T00:00:00Z",
        "accurate_asof": "2026-01-01T00:00:00Z",
        "identifiers": [
            {"authority": "census", "id_type": "geoid", "value": "5363000"}
        ],
    }
)
jurisdiction.id  # UUID5 derived from the ocdid
jurisdiction.model_dump(mode="json")
```

- **Ids** are deterministic UUID5 values derived from each record's stable fields (an OCD ID, a name within its parent, and so on), so the same record gets the same id in every system that uses these models. Ids from other systems go in `identifiers`.
- **OCD IDs** (Open Civic Data IDs) are optional and recommended: they give a record the same id in every application and place it in the area hierarchy. A Division or Jurisdiction without one needs an `id`. See [Open Civic Data IDs](docs/ocd_ids.md).
- **Identifiers**: every record, and every `Post`, `Vote`, and `LegislativeSession`, has an optional `identifiers` list of `{authority, id_type, value}` entries.
- **Unknown keys** are kept: they validate and are written back out, at every level. Data you mean to share belongs in a record's `metadata`, which accepts any keys. To reject unknown keys, subclass the models; see [Making the models stricter](docs/how_to_use_this_package.md#making-the-models-stricter).
- **Provenance**: `sourcing` maps dotted field paths to the sources that support them.

- **Mapping hooks**: every record, and every `Post`, `Vote`, and `LegislativeSession`, has `from_app` / `to_app` placeholders. Subclass a model and override them with the mapping between your data and the model.
- **Guide**: [How to use this package](docs/how_to_use_this_package.md) covers the interoperability fields, mapping your own data (with Popolo and app-specific examples), relationships between governments, schema.org alignment, and making the models stricter.

Field-by-field documentation is in [SCHEMAS.md](../SCHEMAS.md). Mappings to Open Civic Data, Popolo, Open States, CivicPatch, NIST, Google Civic Information, and schema.org are in [docs/schema_alignment/](docs/schema_alignment/).

## Versioning

The package follows semantic versioning. A breaking change is one that makes previously valid data invalid, or changes the meaning or serialized shape of a field: removing or renaming a field or enum value, making an optional field required, or changing how an id is derived. Adding an optional field or an enum value is a minor change. While the version is 0.x, a minor release may contain breaking changes.
