"""The type that a Specification records for a Persona and for a Scenario."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from metis.core.experiment import PersonaScenarioType
from metis.core.specification import Specification


def _document(persona: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "id": "exp",
        "target": {"name": "T", "users": "U", "description": "D"},
        "personas": [{"id": "P-1", "name": "P", "description": "D", **persona}],
        "scenarios": [{"id": "S-1", "name": "S", "description": "D", **scenario}],
    }


def test_types_round_trip() -> None:
    spec = Specification.model_validate(
        _document({"type": "edge"}, {"type": "adversarial"})
    )

    assert spec.personas[0].type is PersonaScenarioType.EDGE
    assert spec.scenarios[0].type is PersonaScenarioType.ADVERSARIAL
    dumped = spec.model_dump(mode="json")
    assert dumped["personas"][0]["type"] == "edge"
    assert dumped["scenarios"][0]["type"] == "adversarial"
    assert Specification.model_validate(dumped) == spec


def test_a_persona_and_a_scenario_without_a_type_load_and_write_no_type_key() -> None:
    spec = Specification.model_validate(_document({}, {}))

    assert spec.personas[0].type is None
    assert spec.scenarios[0].type is None
    dumped = spec.model_dump(mode="json")
    assert "type" not in dumped["personas"][0]
    assert "type" not in dumped["scenarios"][0]


def test_the_type_is_apart_from_a_metadata_detail_with_the_same_name() -> None:
    spec = Specification.model_validate(
        _document({"type": "edge", "metadata": {"type": "Regular customer"}}, {})
    )

    assert spec.personas[0].type is PersonaScenarioType.EDGE
    assert spec.personas[0].metadata == {"type": "Regular customer"}


@pytest.mark.parametrize("collection", ["personas", "scenarios"])
def test_a_type_outside_the_list_is_rejected(collection: str) -> None:
    document = _document({}, {})
    document[collection][0]["type"] = "unusual"

    with pytest.raises(ValidationError, match="typical"):
        Specification.model_validate(document)
