"""Distinctness: do the Test Cases of a Specification differ from each other?"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from metis.wizard.metrics.vendi import (
    Embeddings,
    cosine_similarities,
    node_text,
    vendi_score,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from metis.core.specification import Specification


class DistinctnessScore(BaseModel):
    """How many distinct Personas, or Scenarios, the Test Cases are worth."""

    test_cases: int
    distinct_items: int
    """The number of Personas, or Scenarios, that the Test Cases use."""
    effective_number: float
    ratio: float
    """``effective_number`` divided by ``distinct_items``."""


class DistinctnessRepeatedPair(BaseModel):
    """One pair of Persona and Scenario that more than one Test Case uses."""

    persona_id: str
    scenario_id: str
    task_ids: list[str]


class Distinctness(BaseModel):
    """One Vendi score on the Personas, one on the Scenarios, and the pairs that repeat."""

    persona: DistinctnessScore
    scenario: DistinctnessScore
    repeated_pairs: list[DistinctnessRepeatedPair]


def _texts(specification: Specification) -> tuple[dict[str, str], dict[str, str]]:
    """Return the embedded text of each Persona and of each Scenario, by id."""
    personas = {
        item.id: node_text(item.name, item.description)
        for item in specification.personas
    }
    scenarios = {
        item.id: node_text(item.name, item.description)
        for item in specification.scenarios
    }
    return personas, scenarios


def distinctness_texts(specification: Specification) -> list[str]:
    """Return each text that ``distinctness`` needs an embedding for, once."""
    personas, scenarios = _texts(specification)
    return list(
        dict.fromkeys(
            [
                *(personas[task.persona_ref] for task in specification.tasks),
                *(scenarios[task.scenario_ref] for task in specification.tasks),
            ]
        )
    )


def _score(
    used_ids: Sequence[str], texts: dict[str, str], embeddings: Embeddings
) -> DistinctnessScore:
    """Score the items that the Test Cases use, with one item for each Test Case."""
    vendi = vendi_score(
        cosine_similarities([texts[item_id] for item_id in used_ids], embeddings)
    )
    distinct_items = len(set(used_ids))
    return DistinctnessScore(
        test_cases=vendi.count,
        distinct_items=distinct_items,
        effective_number=vendi.effective_number,
        ratio=vendi.effective_number / distinct_items,
    )


def distinctness(specification: Specification, embeddings: Embeddings) -> Distinctness:
    """Compute Distinctness from the embeddings of ``distinctness_texts``."""
    personas, scenarios = _texts(specification)
    tasks_of_pair: dict[tuple[str, str], list[str]] = {}
    for task in specification.tasks:
        tasks_of_pair.setdefault((task.persona_ref, task.scenario_ref), []).append(
            task.id
        )
    return Distinctness(
        persona=_score(
            [task.persona_ref for task in specification.tasks], personas, embeddings
        ),
        scenario=_score(
            [task.scenario_ref for task in specification.tasks], scenarios, embeddings
        ),
        repeated_pairs=[
            DistinctnessRepeatedPair(
                persona_id=persona_id, scenario_id=scenario_id, task_ids=task_ids
            )
            for (persona_id, scenario_id), task_ids in tasks_of_pair.items()
            if len(task_ids) > 1
        ],
    )
