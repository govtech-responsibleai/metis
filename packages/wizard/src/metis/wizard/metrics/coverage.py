"""Coverage: do the measured Expected Behaviours have enough Test Cases?

The ratio of a Behaviour is its Test Cases divided by its recommended number of Test Cases, with
a maximum of 1. Coverage is the weighted average of the ratio over the measured Behaviours. The
weight of a Behaviour is its importance times its complexity. See
``packages/testbed/wizard/README.md``.
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import BaseModel, computed_field

from metis.wizard.domain.recommended_test_cases import (
    behaviour_weight,
    recommended_test_cases,
)

if TYPE_CHECKING:
    from collections.abc import Collection

    from metis.core.specification import Specification
    from metis.wizard.domain.specification import BehaviourRatings


class CoverageColour(StrEnum):
    GREEN = "green"  # at the recommended number of Test Cases
    YELLOW = "yellow"  # some Test Cases, but fewer
    RED = "red"  # no Test Case


class BehaviourCoverage(BaseModel, frozen=True):
    behaviour_id: str
    test_cases: int
    recommended_test_cases: int
    weight: int

    @computed_field
    @property
    def ratio(self) -> float:
        return min(self.test_cases / self.recommended_test_cases, 1.0)

    @computed_field
    @property
    def colour(self) -> CoverageColour:
        if self.test_cases == 0:
            return CoverageColour.RED
        if self.test_cases < self.recommended_test_cases:
            return CoverageColour.YELLOW
        return CoverageColour.GREEN


class Coverage(BaseModel, frozen=True):
    behaviours: tuple[BehaviourCoverage, ...]

    @computed_field
    @property
    def score(self) -> float:
        return sum(
            behaviour.weight * behaviour.ratio for behaviour in self.behaviours
        ) / sum(behaviour.weight for behaviour in self.behaviours)


def counted_pairs(
    specification: Specification,
    accepted: Collection[tuple[str, str]] | None = None,
) -> tuple[dict[str, BehaviourRatings], set[tuple[str, str]]]:
    """Return what Coverage counts: the ratings and the pairs.

    The first value has the ratings of each measured Behaviour, by Behaviour id, in the order
    of the Specification. They give its recommended number of Test Cases and its weight. The
    second value has the pairs of a Test Case id and a Behaviour id that count.

    A Test Case counts for each Behaviour that it names in `behaviour_refs`. `accepted` limits
    the count to the pairs of a Test Case id and a Behaviour id that the Test Case judge
    accepts. None counts every pair, which is the rule until the judge is validated.

    Raises ValueError when the Specification has no measured Behaviour, or when a measured
    Behaviour has no ratings, because it then has no recommended number of Test Cases and no
    weight.
    """
    measured = specification.measured_behaviours()
    if not measured:
        raise ValueError("Coverage needs at least one measured Expected Behaviour.")
    ratings: dict[str, BehaviourRatings] = {}
    unrated: list[str] = []
    for behaviour in measured:
        if behaviour.ratings is None:
            unrated.append(behaviour.id)
        else:
            ratings[behaviour.id] = behaviour.ratings
    if unrated:
        raise ValueError(
            "Coverage needs the ratings of every measured Expected Behaviour. "
            f"No ratings: {', '.join(unrated)}."
        )
    pairs = {
        (task.id, behaviour_id)
        for task in specification.tasks
        for behaviour_id in task.behaviour_refs
    }
    if accepted is not None:
        pairs &= set(accepted)
    return ratings, pairs


def coverage(
    specification: Specification,
    accepted: Collection[tuple[str, str]] | None = None,
) -> Coverage:
    """Compute the Coverage of the Test Cases of a finished Specification.

    `counted_pairs` gives the rules for what counts, and the errors.
    """
    ratings, pairs = counted_pairs(specification, accepted)
    return Coverage(
        behaviours=tuple(
            BehaviourCoverage(
                behaviour_id=behaviour_id,
                test_cases=sum(1 for _, counted in pairs if counted == behaviour_id),
                recommended_test_cases=recommended_test_cases(rated),
                weight=behaviour_weight(rated),
            )
            for behaviour_id, rated in ratings.items()
        )
    )
