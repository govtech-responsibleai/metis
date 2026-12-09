"""The recommended number of Test Cases and the weight of an Expected Behaviour.

This module is the one place in the code that holds the numbers. The Interview and the metrics
both read it. The numbers are placeholders that no study has validated. The grid of the
recommended numbers is also in `docs/guide/wizard.md`, and both grids are in
`packages/testbed/wizard/README.md`.
"""

from __future__ import annotations

from metis.wizard.domain.specification import BehaviourRatings, Rating

# The outer key is the importance. The inner key is the complexity.
RECOMMENDED_TEST_CASES: dict[Rating, dict[Rating, int]] = {
    Rating.LOW: {Rating.LOW: 1, Rating.MEDIUM: 2, Rating.HIGH: 3},
    Rating.MEDIUM: {Rating.LOW: 2, Rating.MEDIUM: 3, Rating.HIGH: 4},
    Rating.HIGH: {Rating.LOW: 3, Rating.MEDIUM: 4, Rating.HIGH: 5},
}

RATING_VALUES: dict[Rating, int] = {Rating.LOW: 1, Rating.MEDIUM: 2, Rating.HIGH: 3}


def recommended_test_cases(ratings: BehaviourRatings) -> int:
    return RECOMMENDED_TEST_CASES[ratings.importance][ratings.complexity]


def behaviour_weight(ratings: BehaviourRatings) -> int:
    """Return the weight of a Behaviour in Coverage, from 1 to 9.

    The weight is the risk of the Behaviour: how much a failure matters, which is the
    importance, times how likely a failure is, which is the complexity.
    """
    return RATING_VALUES[ratings.importance] * RATING_VALUES[ratings.complexity]
