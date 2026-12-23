"""Coverage of the Test Cases, on the Specification that the Wizard tests share.

No model call. The Specification has two measured Behaviours. EB-1 has High importance and
Medium complexity, so a weight of 6, two Test Cases, and four recommended. EB-3 has Low importance
and Low complexity, so a weight of 1, one Test Case, and one recommended. EB-2 is not measured.
"""

from __future__ import annotations

import pytest

from metis.core.profile import BehaviourRatings, Rating
from metis.wizard.application.compile import compile_experiment
from metis.wizard.domain.specification import Specification
from metis.wizard.metrics.coverage import CoverageColour, coverage
from tests.fixtures.wizard.specifications import research_assistant


@pytest.fixture
def specification() -> Specification:
    return Specification.model_validate(
        compile_experiment(research_assistant(), "research-assistant")
    )


def test_each_measured_behaviour_gets_its_ratio_and_colour(
    specification: Specification,
) -> None:
    result = coverage(specification)

    assert [
        (
            b.behaviour_id,
            b.test_cases,
            b.recommended_test_cases,
            b.weight,
            b.ratio,
            b.colour,
        )
        for b in result.behaviours
    ] == [
        ("EB-1", 2, 4, 6, 0.5, CoverageColour.YELLOW),
        ("EB-3", 1, 1, 1, 1.0, CoverageColour.GREEN),
    ]
    assert result.score == pytest.approx((6 * 0.5 + 1 * 1.0) / 7)


def test_each_behaviour_counts_by_its_weight(specification: Specification) -> None:
    for behaviour_id, rating in (("EB-1", Rating.HIGH), ("EB-3", Rating.LOW)):
        behaviour = specification.behaviour(behaviour_id)
        assert behaviour is not None
        behaviour.ratings = BehaviourRatings(importance=rating, complexity=rating)
    high = specification.task("TC-001")
    low = specification.task("TC-003")
    assert high is not None
    assert low is not None

    specification.tasks = [
        high.model_copy(deep=True, update={"id": f"TC-00{n}"}) for n in range(1, 6)
    ]
    high_full = coverage(specification)
    specification.tasks = [low]
    low_full = coverage(specification)

    assert [b.weight for b in high_full.behaviours] == [9, 1]
    assert high_full.score == pytest.approx(0.9)
    assert low_full.score == pytest.approx(0.1)


def test_a_test_case_counts_for_each_behaviour_that_it_names(
    specification: Specification,
) -> None:
    task = specification.task("TC-003")
    assert task is not None
    task.behaviour_refs.append("EB-1")

    result = coverage(specification)

    assert [b.test_cases for b in result.behaviours] == [3, 1]
    assert result.score == pytest.approx((6 * 0.75 + 1 * 1.0) / 7)


def test_more_test_cases_than_the_recommended_number_do_not_raise_the_ratio_above_1(
    specification: Specification,
) -> None:
    task = specification.task("TC-003")
    assert task is not None
    specification.tasks.append(task.model_copy(deep=True, update={"id": "TC-004"}))

    result = coverage(specification)

    assert result.behaviours[1].test_cases == 2
    assert result.behaviours[1].recommended_test_cases == 1
    assert result.behaviours[1].ratio == 1.0
    assert result.behaviours[1].colour is CoverageColour.GREEN
    assert result.score == pytest.approx((6 * 0.5 + 1 * 1.0) / 7)


def test_coverage_falls_when_the_only_test_case_of_a_behaviour_is_removed(
    specification: Specification,
) -> None:
    before = coverage(specification)
    specification.tasks = [task for task in specification.tasks if task.id != "TC-003"]

    after = coverage(specification)

    assert after.score < before.score
    assert after.score == pytest.approx((6 * 0.5 + 1 * 0) / 7)
    assert after.behaviours[1].colour is CoverageColour.RED


def test_only_the_accepted_pairs_count_when_the_caller_gives_them(
    specification: Specification,
) -> None:
    task = specification.task("TC-002")
    assert task is not None
    task.behaviour_refs.append("EB-3")

    result = coverage(specification, accepted={("TC-001", "EB-1"), ("TC-002", "EB-3")})

    assert [b.test_cases for b in result.behaviours] == [1, 1]
    assert result.score == pytest.approx((6 * 0.25 + 1 * 1.0) / 7)


def test_a_measured_behaviour_without_ratings_is_an_error(
    specification: Specification,
) -> None:
    behaviour = specification.behaviour("EB-1")
    assert behaviour is not None
    behaviour.ratings = None

    with pytest.raises(ValueError, match="EB-1"):
        coverage(specification)


def test_a_specification_with_no_measured_behaviour_is_an_error(
    specification: Specification,
) -> None:
    for behaviour in specification.behaviours():
        behaviour.measured = False

    with pytest.raises(ValueError, match="measured"):
        coverage(specification)


def test_the_result_serialises_with_its_score_and_colours(
    specification: Specification,
) -> None:
    dumped = coverage(specification).model_dump(mode="json")

    assert dumped["score"] == pytest.approx(4 / 7)
    assert dumped["behaviours"][0] == {
        "behaviour_id": "EB-1",
        "test_cases": 2,
        "recommended_test_cases": 4,
        "weight": 6,
        "ratio": 0.5,
        "colour": "yellow",
    }
