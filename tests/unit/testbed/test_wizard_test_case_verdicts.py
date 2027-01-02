"""The selected Test Case judge decides Groundedness and Validated Coverage."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import yaml

from metis.core.specification import Specification
from metis.testbed.wizard.contracts import SelectedTestCaseJudge
from metis.testbed.wizard.matching_benchmark import JUDGE_CALLS, CallUsage, Unavailable
from metis.testbed.wizard.specification_quality import (
    NO_JUDGE,
    judged_quality,
    specification_quality,
)
from metis.testbed.wizard.test_case_judge.benchmark import QUESTIONS, JudgeCall
from metis.testbed.wizard.test_case_judge.verdicts import judge_specifications
from metis.wizard.metrics.coverage import coverage

if TYPE_CHECKING:
    from metis.testbed.wizard.contracts import ReasoningEffort
    from metis.testbed.wizard.test_case_judge.benchmark import (
        AnswerSource,
        Method,
        Request,
    )

REFERENCE = (
    Path(__file__).resolve().parents[3]
    / "packages/testbed/wizard/cases/billing-support/outputs/reference/specification.yaml"
)


def _reference() -> Specification:
    return Specification.model_validate(yaml.safe_load(REFERENCE.read_text()))


class SameVector(Mapping[str, list[float]]):
    """Give every text the same vector, so every distinctness is the lowest."""

    def __getitem__(self, text: str) -> list[float]:
        return [1.0, 0.0]

    def __contains__(self, text: object) -> bool:
        return True

    def __iter__(self) -> Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0


def _judge(calls: int = JUDGE_CALLS) -> SelectedTestCaseJudge:
    return SelectedTestCaseJudge(
        method="judge.gemini-4-neon",
        prompt="few-shot",
        model="gemini-4-neon",
        effort="medium",
        instructions="Judge the pair.",
        calls=calls,
        queue="test-case-judge",
        annotator="annotator",
        labelled_pairs=10,
        agreement=0.9,
        kappa=0.8,
        selected_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


class ScriptedJudge:
    """Say no to the first question in `no_calls` of the calls about a Test Case."""

    calls = JUDGE_CALLS
    effort: ReasoningEffort = "medium"

    def __init__(
        self,
        model: str,
        no_calls: Mapping[str, int],
        failing: frozenset[str] = frozenset(),
    ) -> None:
        self.model = model
        self.asked: list[Request] = []
        self._no_calls = no_calls
        self._failing = failing
        self._seen: dict[str, int] = defaultdict(int)

    def answer(self, request: Request) -> JudgeCall:
        self.asked.append(request)
        test_case = str(request.item.item.metadata["test_case"])
        if test_case in self._failing:
            raise ValueError("The gateway timed out.")
        call = self._seen[request.item.id]
        self._seen[request.item.id] += 1
        answers = {question.id: True for question in QUESTIONS}
        answers[QUESTIONS[0].id] = call >= self._no_calls.get(test_case, 0)
        return JudgeCall(
            answers=answers,
            reasons=dict.fromkeys(answers, "Given."),
            usage=CallUsage(seconds=1.0),
        )


def _sources(judge: ScriptedJudge):
    def source(method: Method, env: Mapping[str, str]) -> AnswerSource:
        assert getattr(method.kind, "model", None) == judge.model
        return judge

    return source


def test_the_judge_accepts_a_pair_when_most_calls_say_yes_to_every_question(
    tmp_path: Path,
) -> None:
    reference = _reference()
    rejected, doubted = reference.tasks[0].id, reference.tasks[1].id
    judge = ScriptedJudge("gemini-4-neon", {rejected: 2, doubted: 1})

    verdicts = judge_specifications(
        _judge(), {"billing": reference}, tmp_path, {}, _sources(judge)
    )

    decided = verdicts["billing"]
    assert isinstance(decided, dict)
    assert decided == {
        (task.id, behaviour_id): task.id != rejected
        for task in reference.tasks
        for behaviour_id in task.behaviour_refs
    }


def test_a_one_call_judge_decides_each_pair_with_its_one_call(
    tmp_path: Path,
) -> None:
    reference = _reference()
    rejected = reference.tasks[0].id
    judge = ScriptedJudge("gemini-4-neon", {rejected: 1})

    verdicts = judge_specifications(
        _judge(calls=1), {"billing": reference}, tmp_path, {}, _sources(judge)
    )

    pairs = [
        (task.id, behaviour_id)
        for task in reference.tasks
        for behaviour_id in task.behaviour_refs
    ]
    assert len(judge.asked) == len(pairs)
    assert verdicts["billing"] == {pair: pair[0] != rejected for pair in pairs}


def test_a_pair_judged_before_makes_no_call(tmp_path: Path) -> None:
    reference = _reference()
    first = ScriptedJudge("gemini-4-neon", {})
    judge_specifications(
        _judge(), {"billing": reference}, tmp_path, {}, _sources(first)
    )
    again = ScriptedJudge("gemini-4-neon", {})

    verdicts = judge_specifications(
        _judge(),
        {"generated": reference, "reference": reference},
        tmp_path,
        {},
        _sources(again),
    )

    assert first.asked
    assert again.asked == []
    assert verdicts["generated"] == verdicts["reference"]


def test_a_specification_says_why_when_the_judge_cannot_answer_a_pair(
    tmp_path: Path,
) -> None:
    reference = _reference()
    other = reference.model_copy(update={"tasks": reference.tasks[1:]})
    judge = ScriptedJudge(
        "gemini-4-neon", {}, failing=frozenset({reference.tasks[0].id})
    )

    verdicts = judge_specifications(
        _judge(), {"full": reference, "other": other}, tmp_path, {}, _sources(judge)
    )

    assert isinstance(verdicts["full"], str)
    assert "The gateway timed out." in verdicts["full"]
    assert isinstance(verdicts["other"], dict)


def test_every_specification_says_why_when_the_judge_has_no_model(
    tmp_path: Path,
) -> None:
    def unavailable(method: Method, env: Mapping[str, str]) -> AnswerSource:
        raise Unavailable("JUDGE_API_KEY or OPENAI_API_KEY is not set.")

    verdicts = judge_specifications(
        _judge(), {"billing": _reference()}, tmp_path, {}, unavailable
    )

    assert verdicts == {
        "billing": "The Test Case judge cannot call its model: "
        "JUDGE_API_KEY or OPENAI_API_KEY is not set."
    }


def test_the_specification_quality_is_the_mean_of_its_three_scores() -> None:
    reference = _reference()
    rejected = reference.tasks[0].id
    verdicts = {
        (task.id, behaviour_id): task.id != rejected
        for task in reference.tasks
        for behaviour_id in task.behaviour_refs
    }
    unjudged = specification_quality(reference, SameVector())

    quality = judged_quality(unjudged, reference, verdicts)

    assert unjudged.value is None
    assert unjudged.not_computed == {
        "validated_coverage": NO_JUDGE,
        "groundedness": NO_JUDGE,
    }
    assert quality.not_computed == {}
    assert quality.groundedness is not None
    assert quality.groundedness.rejected == [rejected]
    assert quality.validated_coverage == coverage(
        reference, [pair for pair, verdict in verdicts.items() if verdict]
    )
    assert quality.validated_coverage is not None
    assert quality.distinctness is not None
    assert quality.value == pytest.approx(
        (
            quality.validated_coverage.score
            + (len(reference.tasks) - 1) / len(reference.tasks)
            + quality.distinctness
        )
        / 3
    )


def test_a_judge_that_cannot_decide_leaves_the_value_not_computed() -> None:
    reference = _reference()
    reason = "The Test Case judge has no answer for 1 of 3 pairs."

    quality = judged_quality(
        specification_quality(reference, SameVector()),
        reference,
        reason,
    )

    assert quality.value is None
    assert quality.not_computed == {
        "validated_coverage": reason,
        "groundedness": reason,
    }
