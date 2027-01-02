"""The kinds of location the pipeline handles differently from its general rule.

``config/special_cases.yaml`` lists each kind: what recognizes it (Census
codes, a state, an Open Civic Data roster file, a config list, or a
condition), the code or list that handles it, the ``OCDIDException`` names the
rule engine records for it, and what a newly found location of the kind
needs. ``docs/special_cases.md`` describes the same kinds for readers.
"""

from enum import Enum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

SPECIAL_CASES_PATH = Path(__file__).resolve().parents[1] / "config" / "special_cases.yaml"


class Handling(str, Enum):
    """How the pipeline handles a kind of special case."""

    CENSUS_CODE = "census_code"
    UPSTREAM = "upstream"
    CONFIG_LIST = "config_list"
    RULE = "rule"
    REPORT = "report"


class Recognition(BaseModel):
    """What marks a location as one kind of special case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tiger_county_class: tuple[str, ...] = ()
    tiger_place_class: tuple[str, ...] = ()
    lsad: tuple[str, ...] = ()
    political_code: tuple[str, ...] = ()
    state: tuple[str, ...] = ()
    ocd_roster: str | None = None
    config: str | None = None
    condition: str | None = None

    def census_codes(self) -> frozenset[str]:
        """Every Census code that recognizes the kind."""
        return frozenset(
            self.tiger_county_class
            + self.tiger_place_class
            + self.lsad
            + self.political_code
        )


class SpecialCaseKind(BaseModel):
    """One kind of special case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    name: str
    handling: Handling
    recognized_by: Recognition
    handled_by: tuple[str, ...] = Field(min_length=1)
    rule_exceptions: tuple[str, ...] = ()
    section: str | None = None
    examples: tuple[str, ...] = ()
    new_instance: str


class SpecialCaseTaxonomy(BaseModel):
    """Every kind of special case, in ``docs/special_cases.md`` order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kinds: tuple[SpecialCaseKind, ...]

    def by_id(self, kind_id: str) -> SpecialCaseKind:
        for kind in self.kinds:
            if kind.id == kind_id:
                return kind
        raise KeyError(kind_id)

    def for_rule_exception(self, name: str) -> SpecialCaseKind | None:
        """The kind whose rule records the ``OCDIDException`` named ``name``."""
        for kind in self.kinds:
            if name in kind.rule_exceptions:
                return kind
        return None


def _duplicates(values: list[str]) -> list[str]:
    return sorted({value for value in values if values.count(value) > 1})


def load_special_cases(path: Path = SPECIAL_CASES_PATH) -> SpecialCaseTaxonomy:
    """Read and validate the special-case taxonomy."""
    with path.open(encoding="utf-8") as handle:
        taxonomy = SpecialCaseTaxonomy.model_validate(yaml.safe_load(handle))
    for field, values in (
        ("id", [kind.id for kind in taxonomy.kinds]),
        ("name", [kind.name for kind in taxonomy.kinds]),
        ("rule exception", [n for kind in taxonomy.kinds for n in kind.rule_exceptions]),
    ):
        duplicates = _duplicates(values)
        if duplicates:
            raise ValueError(f"duplicate special case {field}s in {path}: {duplicates}")
    return taxonomy
