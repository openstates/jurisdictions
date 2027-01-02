"""Organization fixtures, read from the golden sample output.

Like the Division and Jurisdiction fixtures, these load
``tests/sample_output/organizations`` instead of restating the records in
Python. To change a fixture, edit its YAML there.
"""

from pathlib import Path

from src.models.organization import Organization

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "sample_output" / "organizations"


def load_organizations() -> list[Organization]:
    """Return every sample Organization, in file order."""
    return [
        Organization.load_organization(path) for path in sorted(SAMPLE_DIR.rglob("*.yaml"))
    ]


org_list = load_organizations()
