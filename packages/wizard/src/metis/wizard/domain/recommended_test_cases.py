"""The recommended number of Test Cases of an Expected Behaviour.

This grid is the one place in the code that holds the numbers. The Interview and the metrics
both read it. The numbers are placeholders that no study has validated. The same grid is in
`docs/guide/wizard.md` and in `packages/testbed/wizard/README.md`.
"""

from __future__ import annotations

from metis.wizard.domain.specification import BehaviourRatings, Rating

# The outer key is the importance. The inner key is the complexity.
RECOMMENDED_TEST_CASES: dict[Rating, dict[Rating, int]] = {
    Rating.LOW: {Rating.LOW: 1, Rating.MEDIUM: 2, Rating.HIGH: 3},
    Rating.MEDIUM: {Rating.LOW: 2, Rating.MEDIUM: 3, Rating.HIGH: 4},
    Rating.HIGH: {Rating.LOW: 3, Rating.MEDIUM: 4, Rating.HIGH: 5},
}


def recommended_test_cases(ratings: BehaviourRatings) -> int:
    return RECOMMENDED_TEST_CASES[ratings.importance][ratings.complexity]
