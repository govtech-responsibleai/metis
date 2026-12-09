"""Build the pairs of a Test Case and an Expected Behaviour as annotation items.

A claimed pair is a Test Case with an Expected Behaviour that it points to. A bad
pair is made on purpose from the content of the Specifications, with no model.
"""

from __future__ import annotations

import hashlib
import json
import random
from enum import StrEnum
from itertools import zip_longest
from typing import TYPE_CHECKING

from pydantic import JsonValue

from metis.testbed.wizard.annotation import (
    TEST_CASE_JUDGE,
    AnnotationItem,
    AnnotationQueue,
    labels_path,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

    from metis.core.experiment import Task
    from metis.core.profile import Behaviour
    from metis.core.specification import Specification

Content = dict[str, JsonValue]


class BadPairKind(StrEnum):
    """How code makes a pair that is bad on purpose."""

    OTHER_EXPECTED_BEHAVIOUR = "other_expected_behaviour"
    """The Test Case with an Expected Behaviour of its Specification that it does not point to."""
    OTHER_FIXTURES = "other_fixtures"
    """A claimed pair where the Test Case has the fixtures of another Test Case."""


BAD_PAIR_QUESTION: dict[BadPairKind, str] = {
    BadPairKind.OTHER_EXPECTED_BEHAVIOUR: "tests_expected_behaviour",
    BadPairKind.OTHER_FIXTURES: "fixtures_fit",
}
"""The question of the rubric whose answer is no for each kind of bad pair."""


def _label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def _fixtures(specification: Specification, task: Task) -> list[JsonValue]:
    fixtures: list[JsonValue] = []
    for name in task.fixtures:
        fixture: Content = {"File": name}
        if description := specification.fixture_content_descriptions.get(name):
            fixture["Content"] = description
        fixtures.append(fixture)
    return fixtures


def _test_case(
    specification: Specification, task: Task, fixtures: list[JsonValue]
) -> Content:
    persona = specification.persona(task.persona_ref)
    scenario = specification.scenario(task.scenario_ref)
    if persona is None or scenario is None:
        raise ValueError(
            f"The Test Case {task.id} needs an existing Persona and Scenario."
        )
    return {
        "Persona": {
            "Name": persona.name,
            "Description": persona.description,
            **{_label(key): value for key, value in persona.metadata.items()},
        },
        "Scenario": {
            "Name": scenario.name,
            "Description": scenario.description,
            **{_label(key): value for key, value in scenario.metadata.items()},
        },
        "Fixtures": fixtures or "None",
    }


def _expected_behaviour(specification: Specification, behaviour: Behaviour) -> Content:
    feature = specification.feature_of(behaviour.id)
    return {
        "Feature": feature.name if feature else "",
        "Name": behaviour.name,
        "Description": behaviour.description,
        "Criteria": [
            {"Name": criterion.name, "Description": criterion.description}
            for criterion in behaviour.criteria
        ],
    }


def _item(
    name: str,
    specification: Specification,
    task: Task,
    behaviour: Behaviour,
    *,
    fixtures: list[JsonValue] | None = None,
    bad_pair: BadPairKind | None = None,
) -> AnnotationItem:
    content: Content = {
        "test_case": _test_case(
            specification,
            task,
            _fixtures(specification, task) if fixtures is None else fixtures,
        ),
        "expected_behaviour": _expected_behaviour(specification, behaviour),
    }
    digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    metadata: Content = {
        "specification": name,
        "test_case": task.id,
        "expected_behaviour": behaviour.id,
    }
    if bad_pair is not None:
        metadata |= {
            "bad_pair": bad_pair.value,
            "bad_question": BAD_PAIR_QUESTION[bad_pair],
        }
    # The id comes from the content, so it does not show the page which pairs are bad.
    return AnnotationItem(id=f"pair-{digest[:12]}", content=content, metadata=metadata)


def claimed_pairs(name: str, specification: Specification) -> list[AnnotationItem]:
    """Return one item for each link from a Test Case to an Expected Behaviour.

    `name` says which Specification the pair comes from. It goes into the metadata
    with the ids of the Test Case and of the Expected Behaviour.
    """
    items: list[AnnotationItem] = []
    for task in specification.tasks:
        for behaviour_id in task.behaviour_refs:
            behaviour = specification.behaviour(behaviour_id)
            if behaviour is None:
                raise ValueError(
                    f"The Test Case {task.id} points to the Expected Behaviour "
                    f"{behaviour_id}, which the Specification does not have."
                )
            items.append(_item(name, specification, task, behaviour))
    return items


def _other_expected_behaviour(
    name: str, specification: Specification
) -> list[AnnotationItem]:
    return [
        _item(
            name,
            specification,
            task,
            behaviour,
            bad_pair=BadPairKind.OTHER_EXPECTED_BEHAVIOUR,
        )
        for task in specification.tasks
        for behaviour in specification.behaviours()
        if behaviour.id not in task.behaviour_refs
    ]


def _other_fixtures(
    specifications: Mapping[str, Specification],
) -> list[AnnotationItem]:
    donors: list[list[JsonValue]] = []
    for specification in specifications.values():
        for task in specification.tasks:
            fixtures = _fixtures(specification, task)
            if fixtures and fixtures not in donors:
                donors.append(fixtures)
    return [
        _item(
            name,
            specification,
            task,
            behaviour,
            fixtures=fixtures,
            bad_pair=BadPairKind.OTHER_FIXTURES,
        )
        for name, specification in specifications.items()
        for task in specification.tasks
        for behaviour_id in task.behaviour_refs
        if (behaviour := specification.behaviour(behaviour_id)) is not None
        for fixtures in donors
        if fixtures != _fixtures(specification, task)
    ]


def bad_pairs(
    specifications: Mapping[str, Specification],
) -> dict[BadPairKind, list[AnnotationItem]]:
    """Return every bad pair that code can make from the Specifications, by kind.

    A pair whose content equals the content of a claimed pair is left out, because
    a Test Case does point to that Expected Behaviour with those fixtures.
    """
    claimed = {
        item.id
        for name, specification in specifications.items()
        for item in claimed_pairs(name, specification)
    }
    candidates = {
        BadPairKind.OTHER_EXPECTED_BEHAVIOUR: [
            item
            for name, specification in specifications.items()
            for item in _other_expected_behaviour(name, specification)
        ],
        BadPairKind.OTHER_FIXTURES: _other_fixtures(specifications),
    }
    return {
        kind: _distinct(item for item in items if item.id not in claimed)
        for kind, items in candidates.items()
    }


def _distinct(items: Iterable[AnnotationItem]) -> list[AnnotationItem]:
    return list({item.id: item for item in items}.values())


def build_queue(
    specifications: Mapping[str, Specification],
    *,
    size: int | None = None,
    bad_share: float = 0.3,
    seed: int = 0,
) -> AnnotationQueue:
    """Build the queue of the Test Case judge from the Specifications, by name.

    `bad_share` of the items are bad pairs, in equal numbers for each kind while
    the Specifications give enough of each. Without `size`, the queue has every
    claimed pair. With `size`, it has a random sample of that many items. When
    the Specifications give too few claimed pairs for `size`, the queue has every
    claimed pair and is smaller, so that the share of bad pairs stays. The order
    of the items is random, and `seed` fixes the sample and the order.
    """
    if size is not None and size < 1:
        raise ValueError("The size of the queue must be at least 1.")
    if not 0 <= bad_share < 1:
        raise ValueError("The share of bad pairs must be at least 0 and below 1.")
    rng = random.Random(seed)
    claimed = _distinct(
        item
        for name, specification in specifications.items()
        for item in claimed_pairs(name, specification)
    )
    if not claimed:
        raise ValueError("The Specifications have no Test Case with a link.")
    if size is None or size - round(size * bad_share) > len(claimed):
        claimed_count = len(claimed)
        bad_count = round(claimed_count * bad_share / (1 - bad_share))
    else:
        bad_count = round(size * bad_share)
        claimed_count = size - bad_count
    by_kind = [
        rng.sample(items, len(items)) for items in bad_pairs(specifications).values()
    ]
    bad = _distinct(item for group in zip_longest(*by_kind) for item in group if item)
    items = [*rng.sample(claimed, claimed_count), *bad[:bad_count]]
    rng.shuffle(items)
    return AnnotationQueue(check=TEST_CASE_JUDGE.id, items=items)


def save_queue(path: Path, queue: AnnotationQueue) -> None:
    """Write the queue file. A queue that has a label file is never replaced."""
    if labels_path(path).exists():
        raise ValueError(
            f"The queue {path} has labels. Do not change a queue after its first label."
        )
    path.write_text(queue.model_dump_json(indent=2) + "\n", encoding="utf-8")
