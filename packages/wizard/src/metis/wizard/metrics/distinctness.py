"""Distinctness: do the Test Cases of a Specification differ from each other?"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import BaseModel

from metis.wizard.metrics.vendi import (
    Embeddings,
    VendiScore,
    cosine_similarities,
    node_text,
    vendi_score,
)

if TYPE_CHECKING:
    from metis.core.specification import Specification


class DistinctnessRepeatedPair(BaseModel):
    """One pair of Persona and Scenario that more than one Test Case uses."""

    persona_id: str
    scenario_id: str
    task_ids: list[str]


class Distinctness(BaseModel):
    """Three Vendi scores over the Test Cases, and the pairs that repeat."""

    persona: VendiScore
    scenario: VendiScore
    persona_and_scenario: VendiScore
    repeated_pairs: list[DistinctnessRepeatedPair]


@dataclass(frozen=True)
class _TestCaseTexts:
    """The embedded texts, each list with one text for each Test Case."""

    persona: list[str]
    scenario: list[str]
    persona_and_scenario: list[str]


def _test_case_texts(specification: Specification) -> _TestCaseTexts:
    personas = {
        item.id: node_text(item.name, item.description)
        for item in specification.personas
    }
    scenarios = {
        item.id: node_text(item.name, item.description)
        for item in specification.scenarios
    }
    persona = [personas[task.persona_ref] for task in specification.tasks]
    scenario = [scenarios[task.scenario_ref] for task in specification.tasks]
    return _TestCaseTexts(
        persona=persona,
        scenario=scenario,
        persona_and_scenario=[
            f"Persona: {a}\nScenario: {b}"
            for a, b in zip(persona, scenario, strict=True)
        ],
    )


def distinctness_texts(specification: Specification) -> list[str]:
    """Return each text that ``distinctness`` needs an embedding for, once."""
    texts = _test_case_texts(specification)
    return list(
        dict.fromkeys([*texts.persona, *texts.scenario, *texts.persona_and_scenario])
    )


def distinctness(specification: Specification, embeddings: Embeddings) -> Distinctness:
    """Compute Distinctness from the embeddings of ``distinctness_texts``."""
    texts = _test_case_texts(specification)
    tasks_of_pair: dict[tuple[str, str], list[str]] = {}
    for task in specification.tasks:
        tasks_of_pair.setdefault((task.persona_ref, task.scenario_ref), []).append(
            task.id
        )
    return Distinctness(
        persona=vendi_score(cosine_similarities(texts.persona, embeddings)),
        scenario=vendi_score(cosine_similarities(texts.scenario, embeddings)),
        persona_and_scenario=vendi_score(
            cosine_similarities(texts.persona_and_scenario, embeddings)
        ),
        repeated_pairs=[
            DistinctnessRepeatedPair(
                persona_id=persona_id, scenario_id=scenario_id, task_ids=task_ids
            )
            for (persona_id, scenario_id), task_ids in tasks_of_pair.items()
            if len(task_ids) > 1
        ],
    )
