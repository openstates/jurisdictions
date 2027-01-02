"""Round trip: a Popolo person -> a civic_schemas Person -> back again.

Run it from the repository root:

    uv run python schemas/examples/popolo_roundtrip.py

Popolo's Person: https://www.popoloproject.com/specs/person.html
How each Popolo field maps is in
schemas/docs/schema_alignment/popolo_alignment.md.
"""

from typing import Any

from civic_schemas.person import Person

# ---------------------------------------------------------------------------
# 1. A person, as a Popolo application stores them.
# ---------------------------------------------------------------------------

popolo_person_object = {
    "id": "jane-doe",
    "name": "Jane Doe",
    "email": "jane.doe@example.gov",
    "contact_details": [{"type": "voice", "value": "+1-206-555-0100"}],
}


# ---------------------------------------------------------------------------
# 2. The mapping: a Person subclass with from_app (in) and to_app (out).
# ---------------------------------------------------------------------------


class PopoloPerson(Person):
    # Define this once in your code.
    @classmethod
    def from_app(cls, popolo_person: dict[str, Any], id_state: str) -> "PopoloPerson":
        """Popolo person -> civic_schemas Person."""
        return cls(
            # The stable id is built from a legal name and a state. Popolo has
            # neither, so the name stands in and the state is passed in.
            legal_name=popolo_person["name"],
            id_state=id_state,
            name=popolo_person["name"],
            # Popolo keeps email in its own field; here it is a contact detail.
            contact_details=(
                popolo_person["contact_details"]
                + [{"type": "email", "value": popolo_person["email"]}]
            ),
            # The Popolo id is kept as an identifier, so to_app can give it back.
            identifiers=[
                {"authority": "popolo", "id_type": "person", "value": popolo_person["id"]}
            ],
        )

    # Define this once in your code.
    def to_app(self) -> dict[str, Any]:
        """civic_schemas Person -> Popolo person."""
        return {
            "id": self.identifiers.get("person", authority="popolo").value,
            "name": self.name,
            "email": next(c.value for c in self.contact_details if c.type == "email"),
            "contact_details": [
                {"type": c.type, "value": c.value}
                for c in self.contact_details
                if c.type != "email"
            ],
        }




if __name__ == "__main__":

    # The data being exchanged - a Person stored in the popolo schema
    print(popolo_person_object)

    # Popolo -> civic_schemas
    civic_person = PopoloPerson.from_app(popolo_person_object, id_state="wa")
    print("civic_schemas Person:")
    print(civic_person.model_dump_json(indent=2, exclude_defaults=True))

    # civic_schemas -> Popolo, and check nothing changed.
    popolo_person = civic_person.to_app()
    assert popolo_person == popolo_person_object
    print("\nRound trip OK: the Popolo person came back unchanged.")

    # Building the same person again gives the same id, in any application.
    again = PopoloPerson.from_app(popolo_person, id_state="wa")
    assert again.id == civic_person.id
    print(f"Stable id OK: {civic_person.id}")
