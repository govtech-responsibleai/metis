"""The grid that gives the recommended number of Test Cases of an Expected Behaviour."""

from __future__ import annotations

import pytest

from metis.wizard.domain.recommended_test_cases import recommended_test_cases
from metis.wizard.domain.specification import BehaviourRatings, Rating


@pytest.mark.parametrize(
    ("importance", "counts"),
    [
        (Rating.LOW, [1, 2, 3]),
        (Rating.MEDIUM, [2, 3, 4]),
        (Rating.HIGH, [3, 4, 5]),
    ],
)
def test_each_pair_of_ratings_gives_its_count(
    importance: Rating, counts: list[int]
) -> None:
    assert [
        recommended_test_cases(
            BehaviourRatings(importance=importance, complexity=complexity)
        )
        for complexity in (Rating.LOW, Rating.MEDIUM, Rating.HIGH)
    ] == counts
