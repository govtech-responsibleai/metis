"""Check the Test Case judge with a fixed reply in place of the model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from tests.fixtures.testbed import library_desk

from metis.testbed.wizard.annotation import TEST_CASE_JUDGE, AnnotationQueue
from metis.testbed.wizard.matching_benchmark import CallUsage
from metis.testbed.wizard.test_case_judge.judge import (
    QUESTIONS,
    judge_item,
    judge_path,
    judge_queue,
    judge_specification,
    read_judge_answers,
    save_judge_answers,
)
from metis.testbed.wizard.test_case_judge.pairs import build_queue
from metis.wizard.metrics.groundedness import groundedness

if TYPE_CHECKING:
    from collections.abc import Callable

QUESTION_IDS = [
    "behavioural_relevance",
    "outcome_independence",
    "information_sufficiency",
]


def _reply(**answers: bool) -> dict[str, Any]:
    """Answer yes to each question, except the questions that `answers` names."""
    return {
        question: {
            "reason": f"Reason for {question}.",
            "answer": answers.get(question, True),
        }
        for question in QUESTION_IDS
    }


class FixedModel:
    """Give a fixed reply for each prompt, and keep the prompts."""

    model = "fixed-model"

    def __init__(self, reply: Callable[[str], dict[str, Any]]) -> None:
        self._reply = reply
        self.prompts: list[tuple[str, str]] = []

    def reply(
        self, system: str, user: str, schema: dict[str, Any]
    ) -> tuple[str, CallUsage]:
        self.prompts.append((system, user))
        return json.dumps(self._reply(user)), CallUsage(seconds=0.0)


def _queue() -> AnnotationQueue:
    return build_queue({"library": library_desk()}, bad_share=0.5)


def test_the_judge_answers_each_question_of_the_rubric_with_a_reason() -> None:
    item = _queue().items[0]

    answer = judge_item(
        item, FixedModel(lambda _: _reply(information_sufficiency=False))
    )

    assert answer.item_id == item.id
    assert answer.model == "fixed-model"
    assert answer.answers == {
        "behavioural_relevance": True,
        "outcome_independence": True,
        "information_sufficiency": False,
    }
    assert (
        answer.reasons["information_sufficiency"]
        == "Reason for information_sufficiency."
    )


@pytest.mark.parametrize(
    ("answers", "accepted"),
    [
        ({}, True),
        *(({question: False}, False) for question in QUESTION_IDS),
    ],
)
def test_the_judge_accepts_a_pair_when_every_answer_is_yes(
    answers: dict[str, bool], accepted: bool
) -> None:
    answer = judge_item(_queue().items[0], FixedModel(lambda _: _reply(**answers)))

    assert answer.accepted is accepted


def test_the_judge_reads_the_questions_and_the_content_that_the_person_sees() -> None:
    item = next(
        item
        for item in _queue().items
        if item.metadata.get("bad_pair") == "other_fixtures"
    )
    model = FixedModel(lambda _: _reply())

    judge_item(item, model)

    ((system, user),) = model.prompts
    for step in TEST_CASE_JUDGE.steps:
        for question in step.questions:
            assert question.id in system
            assert question.text in system
    assert "overdue-notice.txt" in user
    assert "Other Expected Behaviours" in user
    assert "Start prompt" in user
    assert "Criteria" in user
    assert "other_fixtures" not in system + user
    assert str(item.metadata["test_case"]) not in system + user


def test_the_readme_gives_the_person_the_rubric_of_the_judge() -> None:
    readme = Path(__file__).parents[3] / "packages/testbed/wizard/README.md"
    rows = readme.read_text(encoding="utf-8").splitlines()

    for question in QUESTIONS:
        assert question.detail is not None
        row = (
            f"| `{question.id}` | {question.name} | {question.text} | "
            f"{question.detail.yes} | {question.detail.no} | "
            f"{' '.join(question.detail.notes)} |"
        )
        assert row in rows


def test_a_reply_without_an_answer_to_a_question_is_an_error() -> None:
    item = _queue().items[0]
    reply = _reply()
    del reply["information_sufficiency"]

    with pytest.raises(ValueError, match=item.id):
        judge_item(item, FixedModel(lambda _: reply))


def test_the_judge_answers_every_item_of_a_queue_in_queue_order() -> None:
    queue = _queue()

    answers = judge_queue(queue, FixedModel(lambda _: _reply()))

    assert [answer.item_id for answer in answers] == [item.id for item in queue.items]


def test_the_judge_does_not_read_a_queue_of_another_human_check() -> None:
    queue = AnnotationQueue.model_validate(
        {
            "check": "similarity_pairs",
            "items": [{"id": "pair-1", "content": {"reference": "", "generated": ""}}],
        }
    )

    with pytest.raises(ValueError, match="similarity_pairs"):
        judge_queue(queue, FixedModel(lambda _: _reply()))


def test_the_judge_file_of_a_queue_keeps_the_answers(tmp_path: Path) -> None:
    answers = judge_queue(_queue(), FixedModel(lambda _: _reply()))
    path = judge_path(tmp_path / "judge.queue.json")

    save_judge_answers(path, answers)

    assert path == tmp_path / "judge.judge.jsonl"
    assert read_judge_answers(path) == answers


def test_the_verdicts_for_a_specification_give_its_groundedness() -> None:
    specification = library_desk()
    model = FixedModel(
        lambda user: _reply(
            behavioural_relevance='"Name": "Renew a loan"'
            not in user.split("<expected_behaviour>")[1]
        )
    )

    verdicts = judge_specification(specification, model)

    assert verdicts == {
        ("TC-001", "EB-1"): False,
        ("TC-002", "EB-1"): False,
        ("TC-002", "EB-2"): True,
        ("TC-003", "EB-3"): True,
    }
    assert groundedness(specification, verdicts).accepted == ["TC-003"]
