"""Check the judge set: the Specifications and the marks that give the default queue."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from metis.testbed.wizard.annotation import read_queue
from metis.testbed.wizard.cli import app
from metis.testbed.wizard.embeddings import read_specification
from metis.testbed.wizard.test_case_judge.cli import JUDGE_SET, JUDGE_SET_MARKS
from metis.testbed.wizard.test_case_judge.pairs import (
    QUESTION_IDS,
    build_queue,
    read_bad_pair_marks,
)

if TYPE_CHECKING:
    from pathlib import Path

    from metis.core.specification import Specification

CASES = sorted(path.parent.name for path in JUDGE_SET.glob("*/specification.yaml"))
# The judge set has no runner and no Graders, like the reference Specifications.
NOT_FOR_A_RUN = ("runner reference", "needs a Grader")


def _specification(case: str) -> Specification:
    return read_specification(JUDGE_SET / case / "specification.yaml")


def test_the_judge_set_has_one_specification_for_each_case() -> None:
    assert CASES == [
        "billing-support",
        "enterprise-ai-assistant",
        "incident-triage",
        "travel-planner-langgraph",
    ]


@pytest.mark.parametrize("case", CASES)
def test_a_specification_of_the_judge_set_is_complete(case: str) -> None:
    specification = _specification(case)

    errors = [
        error
        for error in specification.execution_errors()
        if not any(text in error for text in NOT_FOR_A_RUN)
    ]
    assert errors == []
    assert specification.measured_behaviours() == specification.behaviours()


@pytest.mark.parametrize("case", CASES)
def test_each_fixture_of_the_judge_set_has_a_file_and_a_description(case: str) -> None:
    specification = _specification(case)
    named = {name for task in specification.tasks for name in task.fixtures}

    files = {path.name for path in (JUDGE_SET / case / "fixtures").iterdir()}
    assert named == files
    assert named == set(specification.fixture_content_descriptions)


def test_each_mark_of_the_judge_set_names_a_pair_of_the_queue() -> None:
    specifications = {case: _specification(case) for case in CASES}
    marks = read_bad_pair_marks(JUDGE_SET_MARKS)

    queue = build_queue(specifications, marks=marks)

    pairs = sum(
        len(task.behaviour_refs)
        for specification in specifications.values()
        for task in specification.tasks
    )
    written = Counter(
        item.metadata["bad_question"]
        for item in queue.items
        if item.metadata.get("bad_pair") == "written"
    )
    assert len(queue.items) == pairs
    assert written.total() == len(marks)
    assert set(written) == QUESTION_IDS
    assert {str(item.metadata["specification"]) for item in queue.items} == set(CASES)


def test_every_expected_behaviour_of_the_judge_set_has_a_pair_without_a_mark() -> None:
    marks = read_bad_pair_marks(JUDGE_SET_MARKS)
    marked = {
        (mark.specification, mark.test_case, mark.expected_behaviour) for mark in marks
    }

    for case in CASES:
        specification = _specification(case)
        unmarked = {
            behaviour_id
            for task in specification.tasks
            for behaviour_id in task.behaviour_refs
            if (specification.id, task.id, behaviour_id) not in marked
        }
        assert unmarked == {behaviour.id for behaviour in specification.behaviours()}


def test_the_queue_command_builds_the_queue_of_the_judge_set(tmp_path: Path) -> None:
    path = tmp_path / "judge.queue.json"

    result = CliRunner().invoke(
        app, ["check", "test-case-judge", "queue", "--queue", str(path)]
    )

    assert result.exit_code == 0, result.output
    queue = read_queue(path)
    marks = read_bad_pair_marks(JUDGE_SET_MARKS)
    assert Counter(item.metadata.get("bad_pair") for item in queue.items) == {
        None: len(queue.items) - len(marks),
        "written": len(marks),
    }
    assert {str(item.metadata["specification"]) for item in queue.items} == {
        f"test-case-judge/{case}/specification.yaml" for case in CASES
    }
