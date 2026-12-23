"""The efficiency curve of Coverage: how much Coverage can k Test Cases reach?

Point k of the curve is the highest Coverage that any set of k Test Cases reaches. It is exact.
See ``packages/testbed/wizard/README.md``.
"""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING

from pydantic import BaseModel

from metis.wizard.domain.recommended_test_cases import (
    behaviour_weight,
    recommended_test_cases,
)
from metis.wizard.metrics.coverage import counted_pairs

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence

    from metis.core.specification import Specification

MAX_FILL_STATES = 200_000
"""The most fill states that the search keeps before it stops with an error."""


class CurvePoint(BaseModel, frozen=True):
    test_cases: int
    coverage: float
    test_case_ids: tuple[str, ...]
    """A set that reaches `coverage`, without a Test Case that adds nothing to it."""


class CoverageCurve(BaseModel, frozen=True):
    points: tuple[CurvePoint, ...]
    tests_at_90: int
    """The smallest number of Test Cases that reaches 90% of the Coverage of all Test Cases."""

    def coverage_at(self, test_cases: int) -> float:
        """Return the highest Coverage that `test_cases` Test Cases reach."""
        if test_cases <= 0 or not self.points:
            return 0.0
        return self.points[min(test_cases, len(self.points)) - 1].coverage


def coverage_curve(
    specification: Specification,
    accepted: Collection[tuple[str, str]] | None = None,
) -> CoverageCurve:
    """Compute the efficiency curve of Coverage for a finished Specification.

    The curve has one point for each number of Test Cases, from 1 to all of them. It counts the
    same pairs as `coverage`, and `accepted` has the same meaning. The best set of one point
    does not always contain the best set of the point before it.

    Raises ValueError for the same Specifications as `coverage`. Also raises ValueError when
    Test Cases name more than one measured Behaviour and the search needs more than
    `MAX_FILL_STATES` fill states.
    """
    ratings, pairs = counted_pairs(specification, accepted)
    caps = tuple(recommended_test_cases(rated) for rated in ratings.values())
    weights = tuple(behaviour_weight(rated) for rated in ratings.values())
    task_ids = [task.id for task in specification.tasks]
    # TODO: Take the real cost of a Test Case from a new input, for example the measured turns
    # or tokens of its Sessions in an Experiment. Each Test Case costs one unit until then, so
    # the x axis of the curve is the number of Test Cases.
    fills = {
        task_id: tuple(
            index
            for index, behaviour_id in enumerate(ratings)
            if (task_id, behaviour_id) in pairs
        )
        for task_id in task_ids
    }
    if all(len(behaviours) <= 1 for behaviours in fills.values()):
        sets = _sets_when_each_test_case_fills_one_behaviour(
            task_ids, fills, caps, weights
        )
    else:
        sets = _sets_by_fill_state(task_ids, fills, caps, weights)

    best = [sets[min(size, len(sets) - 1)] for size in range(1, len(task_ids) + 1)]
    if not best or best[-1][0] == 0:
        tests_at_90 = 0
    else:
        target = Fraction(9, 10) * best[-1][0]
        tests_at_90 = next(
            size for size, (value, _) in enumerate(best, start=1) if value >= target
        )
    return CoverageCurve(
        points=tuple(
            CurvePoint(test_cases=size, coverage=float(value), test_case_ids=chosen)
            for size, (value, chosen) in enumerate(best, start=1)
        ),
        tests_at_90=tests_at_90,
    )


_BestSets = list[tuple[Fraction, tuple[str, ...]]]
"""Entry k has the highest Coverage of k Test Cases and a smallest set that reaches it.

Entry 0 is the empty set. The list stops at the size where Coverage stops rising.
"""


def _sets_when_each_test_case_fills_one_behaviour(
    task_ids: Sequence[str],
    fills: Mapping[str, tuple[int, ...]],
    caps: tuple[int, ...],
    weights: tuple[int, ...],
) -> _BestSets:
    """Take first the Test Cases that add the most: highest weight / recommended number first.

    One Test Case adds weight / (recommended number * total weight) to Coverage until its
    Behaviour is full, and no Test Case changes what another one adds. So the best set of k is
    the k highest gains. The sort is stable, so equal gains keep the order of the Specification.
    """
    total = sum(weights)
    filled = [0] * len(caps)
    useful: list[str] = []
    counted = [task_id for task_id in task_ids if fills[task_id]]
    gain = {
        task_id: Fraction(weights[fills[task_id][0]], caps[fills[task_id][0]])
        for task_id in counted
    }
    for task_id in sorted(counted, key=gain.__getitem__, reverse=True):
        behaviour = fills[task_id][0]
        if filled[behaviour] < caps[behaviour]:
            filled[behaviour] += 1
            useful.append(task_id)
    position = {task_id: index for index, task_id in enumerate(task_ids)}
    sets: _BestSets = [(Fraction(0), ())]
    value = Fraction(0)
    for size, task_id in enumerate(useful, start=1):
        value += gain[task_id] / total
        sets.append((value, tuple(sorted(useful[:size], key=position.__getitem__))))
    return sets


def _sets_by_fill_state(
    task_ids: Sequence[str],
    fills: Mapping[str, tuple[int, ...]],
    caps: tuple[int, ...],
    weights: tuple[int, ...],
) -> _BestSets:
    """Find the fewest Test Cases that reach each fill state, then the best state of each size.

    A fill state has, for each measured Behaviour, the number of its Test Cases in the set, up
    to its recommended number. Coverage depends only on the fill state, and many sets have the
    same one. So the search compares fill states, which are far fewer than the sets. The value
    of a state is the sum of weight * count / recommended number, divided by the total weight.
    """
    total = sum(weights)
    # The chosen Test Cases of a state are the bits of an integer, by position in `task_ids`.
    fewest: dict[tuple[int, ...], int] = {(0,) * len(caps): 0}
    for position, task_id in enumerate(task_ids):
        if not fills[task_id]:
            continue
        for state, chosen in list(fewest.items()):
            raised = list(state)
            for behaviour in fills[task_id]:
                raised[behaviour] = min(raised[behaviour] + 1, caps[behaviour])
            reached = tuple(raised)
            if reached == state:
                continue
            current = fewest.get(reached)
            if current is None or chosen.bit_count() + 1 < current.bit_count():
                fewest[reached] = chosen | 1 << position
        if len(fewest) > MAX_FILL_STATES:
            raise ValueError(
                "The Coverage curve needs more than "
                f"{MAX_FILL_STATES} fill states for this Specification. "
                "It has too many measured Expected Behaviours with Test Cases "
                "that name more than one of them."
            )

    sets: _BestSets = [(Fraction(0), ())]
    for state, chosen in sorted(fewest.items(), key=lambda item: item[1].bit_count()):
        value = (
            sum(
                (
                    Fraction(weight * count, cap)
                    for count, cap, weight in zip(state, caps, weights, strict=True)
                ),
                Fraction(0),
            )
            / total
        )
        size = chosen.bit_count()
        while len(sets) <= size:
            sets.append(sets[-1])
        if value > sets[size][0]:
            sets[size] = (
                value,
                tuple(
                    task_id
                    for position, task_id in enumerate(task_ids)
                    if chosen >> position & 1
                ),
            )
    while len(sets) > 1 and sets[-1][0] == sets[-2][0]:
        sets.pop()
    return sets
