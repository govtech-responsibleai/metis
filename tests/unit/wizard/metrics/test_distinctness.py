"""Distinctness of the Test Cases, from fixed embeddings."""

from __future__ import annotations

import math

import pytest

from metis.core.experiment import Persona, Scenario, Task
from metis.core.profile import Target
from metis.core.specification import Specification
from metis.wizard.metrics.distinctness import (
    DistinctnessRepeatedPair,
    distinctness,
    distinctness_texts,
)

THREE_OF_ONE_AND_ONE_OTHER = 4 / 3**0.75


def _specification(test_cases: list[tuple[str, str]]) -> Specification:
    """Build one Test Case for each pair of a Persona id and a Scenario id."""
    return Specification(
        target=Target(name="Helpdesk", users="Staff", description="Answers questions."),
        personas=[
            Persona(id=item, name=f"Persona {item}", description=f"User {item}.")
            for item in dict.fromkeys(persona for persona, _ in test_cases)
        ],
        scenarios=[
            Scenario(id=item, name=f"Scenario {item}", description=f"Situation {item}.")
            for item in dict.fromkeys(scenario for _, scenario in test_cases)
        ],
        tasks=[
            Task(id=f"TC-{number:03d}", persona_ref=persona, scenario_ref=scenario)
            for number, (persona, scenario) in enumerate(test_cases, start=1)
        ],
    )


def _unrelated_embeddings(specification: Specification) -> dict[str, list[float]]:
    """Give each text its own axis, so two different texts have a similarity of 0."""
    texts = distinctness_texts(specification)
    return {
        text: [float(axis == index) for axis in range(len(texts))]
        for index, text in enumerate(texts)
    }


@pytest.mark.parametrize(
    ("test_cases", "persona", "personas_used", "scenario", "scenarios_used"),
    [
        ([("A", "X"), ("A", "X"), ("A", "X"), ("A", "X")], 1.0, 1, 1.0, 1),
        ([("A", "X"), ("A", "X"), ("B", "Y"), ("B", "Y")], 2.0, 2, 2.0, 2),
        ([("A", "X"), ("B", "X"), ("A", "Y"), ("B", "Y")], 2.0, 2, 2.0, 2),
        (
            [("A", "W"), ("A", "X"), ("A", "Y"), ("B", "Z")],
            THREE_OF_ONE_AND_ONE_OTHER,
            2,
            4.0,
            4,
        ),
    ],
)
def test_each_score_is_the_effective_number_of_distinct_items(
    test_cases: list[tuple[str, str]],
    persona: float,
    personas_used: int,
    scenario: float,
    scenarios_used: int,
) -> None:
    specification = _specification(test_cases)

    result = distinctness(specification, _unrelated_embeddings(specification))

    assert result.persona.effective_number == pytest.approx(persona)
    assert result.scenario.effective_number == pytest.approx(scenario)
    assert result.persona.test_cases == 4
    assert result.persona.distinct_items == personas_used
    assert result.scenario.distinct_items == scenarios_used


def test_the_ratio_is_1_when_the_items_differ_and_have_equal_use() -> None:
    specification = _specification([("A", "X"), ("A", "X"), ("B", "Y"), ("B", "Y")])

    result = distinctness(specification, _unrelated_embeddings(specification))

    assert result.persona.ratio == pytest.approx(1.0)
    assert result.scenario.ratio == pytest.approx(1.0)


def test_the_ratio_falls_when_one_item_has_more_test_cases_than_another() -> None:
    specification = _specification([("A", "W"), ("A", "X"), ("A", "Y"), ("B", "Z")])

    result = distinctness(specification, _unrelated_embeddings(specification))

    assert result.persona.ratio == pytest.approx(THREE_OF_ONE_AND_ONE_OTHER / 2)
    assert result.scenario.ratio == pytest.approx(1.0)


def test_similar_personas_count_as_less_than_two() -> None:
    specification = _specification([("A", "X"), ("B", "Y")])
    embeddings = _unrelated_embeddings(specification)
    embeddings["Persona A\nUser A."] = [1.0, 0.0]
    embeddings["Persona B\nUser B."] = [0.6, 0.8]

    result = distinctness(specification, embeddings)

    two_items_with_similarity_0_6 = math.exp(
        -(0.8 * math.log(0.8) + 0.2 * math.log(0.2))
    )
    assert result.persona.effective_number == pytest.approx(
        two_items_with_similarity_0_6
    )
    assert result.scenario.effective_number == pytest.approx(2.0)


def test_repeated_pair_of_persona_and_scenario_is_reported() -> None:
    specification = _specification([("A", "X"), ("B", "Y"), ("A", "X"), ("A", "Y")])

    result = distinctness(specification, _unrelated_embeddings(specification))

    assert result.repeated_pairs == [
        DistinctnessRepeatedPair(
            persona_id="A", scenario_id="X", task_ids=["TC-001", "TC-003"]
        )
    ]


def test_test_cases_with_different_pairs_report_no_repeated_pair() -> None:
    specification = _specification([("A", "X"), ("B", "X"), ("A", "Y")])

    result = distinctness(specification, _unrelated_embeddings(specification))

    assert result.repeated_pairs == []


def test_embedded_text_is_the_name_and_the_description_without_metadata() -> None:
    specification = _specification([("A", "X")])
    specification.personas[0].metadata = {"type": "edge", "input_style": "terse"}
    specification.scenarios[0].metadata = {"type": "typical"}

    assert set(distinctness_texts(specification)) == {
        "Persona A\nUser A.",
        "Scenario X\nSituation X.",
    }
