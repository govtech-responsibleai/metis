"""Groundedness of the Test Cases, from fixed verdicts of the Test Case judge."""

from __future__ import annotations

import pytest

from metis.core.experiment import Task
from metis.core.profile import Target
from metis.core.specification import Specification
from metis.wizard.metrics.groundedness import groundedness


def _specification(test_cases: dict[str, list[str]]) -> Specification:
    """Build one Test Case for each id, with the Expected Behaviours that it points to."""
    return Specification(
        target=Target(name="Helpdesk", users="Staff", description="Answers questions."),
        tasks=[
            Task(id=task_id, persona_ref="P-1", scenario_ref="S-1", behaviour_refs=refs)
            for task_id, refs in test_cases.items()
        ],
    )


def test_groundedness_is_the_share_of_test_cases_that_the_judge_accepts() -> None:
    specification = _specification(
        {"TC-001": ["EB-1"], "TC-002": ["EB-1"], "TC-003": ["EB-2"], "TC-004": ["EB-2"]}
    )

    result = groundedness(
        specification,
        {
            ("TC-001", "EB-1"): True,
            ("TC-002", "EB-1"): False,
            ("TC-003", "EB-2"): True,
            ("TC-004", "EB-2"): True,
        },
    )

    assert result.value == 0.75
    assert result.accepted == ["TC-001", "TC-003", "TC-004"]
    assert result.rejected == ["TC-002"]


def test_one_rejected_pair_rejects_a_test_case_with_several_expected_behaviours() -> (
    None
):
    specification = _specification({"TC-001": ["EB-1", "EB-2"], "TC-002": ["EB-1"]})

    result = groundedness(
        specification,
        {
            ("TC-001", "EB-1"): True,
            ("TC-001", "EB-2"): False,
            ("TC-002", "EB-1"): True,
        },
    )

    assert result.value == 0.5
    assert result.rejected == ["TC-001"]


def test_a_test_case_that_points_to_no_expected_behaviour_is_rejected() -> None:
    result = groundedness(_specification({"TC-001": []}), {})

    assert result.value == 0.0


def test_a_specification_without_test_cases_has_no_groundedness() -> None:
    assert groundedness(_specification({}), {}).value is None


def test_a_link_without_a_verdict_is_an_error() -> None:
    specification = _specification({"TC-001": ["EB-1", "EB-2"]})

    with pytest.raises(ValueError, match="EB-2"):
        groundedness(specification, {("TC-001", "EB-1"): True})
