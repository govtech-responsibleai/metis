"""The efficiency curve of Coverage, on the Specification that the Wizard tests share.

No model call. The Specification has two measured Behaviours. EB-1 has TC-001 and TC-002, four
recommended Test Cases, and a weight of 6. EB-3 has TC-003, one recommended Test Case, and a
weight of 1. EB-2 is not measured.
"""

from __future__ import annotations

import pytest

from metis.core.profile import BehaviourRatings, Rating
from metis.wizard.application.compile import compile_experiment
from metis.wizard.domain.specification import Specification
from metis.wizard.metrics import coverage_curve as module
from metis.wizard.metrics.coverage import coverage
from metis.wizard.metrics.coverage_curve import coverage_curve
from tests.fixtures.wizard.specifications import research_assistant


@pytest.fixture
def specification() -> Specification:
    return Specification.model_validate(
        compile_experiment(research_assistant(), "research-assistant")
    )


def _rate(specification: Specification, behaviour_id: str, rating: Rating) -> None:
    behaviour = specification.behaviour(behaviour_id)
    assert behaviour is not None
    behaviour.measured = True
    behaviour.ratings = BehaviourRatings(importance=rating, complexity=rating)


def _name(specification: Specification, task_id: str, behaviour_ids: list[str]) -> None:
    task = specification.task(task_id)
    assert task is not None
    task.behaviour_refs = behaviour_ids


@pytest.fixture
def overlapping(specification: Specification) -> Specification:
    """Each Test Case names more than one of four measured Behaviours.

    EB-1, EB-2, and EB-4 are Low and Low: a weight of 1 and one recommended Test Case. EB-3 is
    Medium and Medium: a weight of 4 and three recommended Test Cases. TC-003 is the best
    single Test Case, and TC-001 with TC-002 is the best set of two.
    """
    third = specification.behaviour("EB-3")
    feature = specification.feature_of("EB-3")
    assert third is not None
    assert feature is not None
    feature.behaviours.append(third.model_copy(deep=True, update={"id": "EB-4"}))
    _rate(specification, "EB-1", Rating.LOW)
    _rate(specification, "EB-2", Rating.LOW)
    _rate(specification, "EB-3", Rating.MEDIUM)
    _rate(specification, "EB-4", Rating.LOW)
    _name(specification, "TC-001", ["EB-1", "EB-3"])
    _name(specification, "TC-002", ["EB-2", "EB-3"])
    _name(specification, "TC-003", ["EB-1", "EB-2", "EB-4"])
    return specification


def test_the_test_case_that_adds_the_most_comes_first(
    specification: Specification,
) -> None:
    result = coverage_curve(specification)

    assert [
        (point.test_cases, point.coverage, point.test_case_ids)
        for point in result.points
    ] == [
        (1, pytest.approx(3 / 14), ("TC-001",)),
        (2, pytest.approx(6 / 14), ("TC-001", "TC-002")),
        (3, pytest.approx(8 / 14), ("TC-001", "TC-002", "TC-003")),
    ]


def test_the_last_point_is_the_coverage_of_all_test_cases(
    specification: Specification,
) -> None:
    assert coverage_curve(specification).points[-1].coverage == pytest.approx(
        coverage(specification).score
    )


def test_the_last_point_is_the_coverage_when_test_cases_name_several_behaviours(
    overlapping: Specification,
) -> None:
    assert coverage_curve(overlapping).points[-1].coverage == pytest.approx(
        coverage(overlapping).score
    )


def test_the_best_set_of_two_can_leave_out_the_best_single_test_case(
    overlapping: Specification,
) -> None:
    result = coverage_curve(overlapping)

    assert [
        (point.test_cases, point.coverage, point.test_case_ids)
        for point in result.points
    ] == [
        (1, pytest.approx(3 / 7), ("TC-003",)),
        (2, pytest.approx(2 / 3), ("TC-001", "TC-002")),
        (3, pytest.approx(17 / 21), ("TC-001", "TC-002", "TC-003")),
    ]


def test_a_point_lists_no_test_case_that_adds_nothing(
    specification: Specification,
) -> None:
    task = specification.task("TC-003")
    assert task is not None
    specification.tasks.append(task.model_copy(deep=True, update={"id": "TC-004"}))

    result = coverage_curve(specification)

    assert result.points[-1].test_cases == 4
    assert result.points[-1].test_case_ids == ("TC-001", "TC-002", "TC-003")
    assert result.points[-1].coverage == pytest.approx(4 / 7)


def test_tests_at_90_is_the_smallest_number_that_reaches_90_percent_of_the_last_point(
    specification: Specification,
) -> None:
    assert coverage_curve(specification).tests_at_90 == 3


def test_tests_at_90_uses_the_best_set_of_each_number(
    overlapping: Specification,
) -> None:
    assert coverage_curve(overlapping).tests_at_90 == 3


def test_coverage_at_a_number_reads_the_curve(specification: Specification) -> None:
    result = coverage_curve(specification)

    assert result.coverage_at(0) == 0.0
    assert result.coverage_at(2) == pytest.approx(6 / 14)
    assert result.coverage_at(10) == pytest.approx(4 / 7)


def test_only_the_accepted_pairs_count_when_the_caller_gives_them(
    specification: Specification,
) -> None:
    result = coverage_curve(specification, accepted={("TC-002", "EB-1")})

    assert result.points[0].test_case_ids == ("TC-002",)
    assert result.points[-1].coverage == pytest.approx(6 * (1 / 4) / 7)
    assert result.tests_at_90 == 1


def test_a_specification_with_no_test_case_has_an_empty_curve(
    specification: Specification,
) -> None:
    specification.tasks = []

    result = coverage_curve(specification)

    assert result.points == ()
    assert result.tests_at_90 == 0
    assert result.coverage_at(1) == 0.0


def test_a_measured_behaviour_without_ratings_is_an_error(
    specification: Specification,
) -> None:
    behaviour = specification.behaviour("EB-1")
    assert behaviour is not None
    behaviour.ratings = None

    with pytest.raises(ValueError, match="EB-1"):
        coverage_curve(specification)


def test_a_search_that_needs_too_many_fill_states_is_an_error(
    overlapping: Specification, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "MAX_FILL_STATES", 2)

    with pytest.raises(ValueError, match="fill states"):
        coverage_curve(overlapping)


def test_the_result_serialises_with_its_points(specification: Specification) -> None:
    dumped = coverage_curve(specification).model_dump(mode="json")

    assert dumped["tests_at_90"] == 3
    assert dumped["points"][0] == {
        "test_cases": 1,
        "coverage": pytest.approx(3 / 14),
        "test_case_ids": ["TC-001"],
    }
