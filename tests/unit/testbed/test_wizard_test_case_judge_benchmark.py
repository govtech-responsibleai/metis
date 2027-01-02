"""Check the benchmark of the Test Case judge with invented models and labels."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

import pytest
from rich.table import Table
from typer.testing import CliRunner

from metis.testbed.wizard.annotation import AnnotationItem, AnnotationQueue, save_label
from metis.testbed.wizard.cli import app
from metis.testbed.wizard.contracts import ReasoningEffort
from metis.testbed.wizard.matching_benchmark import JUDGE_CALLS, CallUsage, Unavailable
from metis.testbed.wizard.test_case_judge import benchmark
from metis.testbed.wizard.test_case_judge.benchmark import (
    FEW_SHOT,
    METHOD,
    RUBRIC,
    RUBRIC_QUESTIONS,
    TUNED,
    Answers,
    BenchmarkItem,
    DecisionCall,
    JudgeCall,
    Method,
    MethodAnswers,
    Request,
    decision_instructions,
    decision_probabilities,
    decision_request,
    few_shot_examples,
    held_out_decisions,
    judge_instructions,
    question_examples,
    requests_for,
    run_benchmark,
    score_method,
    sent_hash,
    source_for,
)
from metis.testbed.wizard.test_case_judge.judge import QUESTIONS
from metis.testbed.wizard.test_case_judge.selection import (
    judge_method,
    read_selected_judge,
    select_judge,
)

BR, OI, IS = (question.id for question in QUESTIONS)
CASES = ("case-a", "case-b", "case-c")
PATTERNS: tuple[tuple[Answers, str | None], ...] = (
    ({BR: True, OI: True, IS: True}, None),
    ({BR: False, OI: True, IS: True}, BR),
    ({BR: True, OI: False, IS: True}, None),
    ({BR: True, OI: True, IS: False}, IS),
)
"""The answers of the person to the items of each case, and the question of a bad pair."""


def _item(case: str, number: int) -> AnnotationItem:
    metadata: dict[str, object] = {
        "specification": f"{case}/specification.yaml",
        "test_case": f"TC-{number}",
        "expected_behaviour": "EB-1",
    }
    bad_question = PATTERNS[number][1]
    if bad_question is not None:
        metadata |= {"bad_pair": "written", "bad_question": bad_question}
    return AnnotationItem.model_validate(
        {
            "id": f"{case}.{number}",
            "content": {
                "test_case": {"Name": f"Test Case {number} of {case}"},
                "expected_behaviour": {"Name": f"Expected Behaviour of {case}"},
            },
            "metadata": metadata,
        }
    )


QUEUE_ITEMS = [_item(case, number) for case in CASES for number in range(4)]
TRUTH = {item.id: PATTERNS[int(item.id[-1])][0] for item in QUEUE_ITEMS}
"""The labels of each item that agree with the invented models."""


SECONDS_PER_CALL = {"judge.gemini-4-neon": 5.0}
"""The time of one call of an invented judge. Another judge takes 2 seconds."""


def _judge_usage(model: str) -> CallUsage:
    """The usage of one call of an invented judge."""
    return CallUsage(
        seconds=SECONDS_PER_CALL.get(model, 2.0),
        prompt_tokens=100,
        completion_tokens=40,
        reasoning_tokens=30,
    )


def _benchmark_items(labels: Mapping[str, Answers] = TRUTH) -> list[BenchmarkItem]:
    queue = AnnotationQueue(check="test_case_judge", items=QUEUE_ITEMS)
    return benchmark.benchmark_items(queue, {"annotator-1": labels})


class InventedJudge:
    """Answer as the labels in `TRUTH`, with a reason for each answer."""

    calls = JUDGE_CALLS
    effort: ReasoningEffort = "medium"

    def __init__(self, model: str, asked: list[Request]) -> None:
        self.model = model
        self._asked = asked

    def answer(self, request: Request) -> JudgeCall:
        self._asked.append(request)
        truth = TRUTH[request.item.id]
        return JudgeCall(
            answers=truth,
            reasons={
                question: "Fits." if answer else "It does not fit."
                for question, answer in truth.items()
            },
            usage=_judge_usage(self.model),
        )


class InventedDecisionModel:
    """Give a high probability of yes where `TRUTH` says yes."""

    calls = 1
    effort = None

    def __init__(self, model: str, asked: list[Request]) -> None:
        self.model = model
        self._asked = asked

    def answer(self, request: Request) -> DecisionCall:
        self._asked.append(request)
        truth = TRUTH[request.item.id]
        return DecisionCall(
            probabilities={
                question: 0.9 if answer else 0.1 for question, answer in truth.items()
            },
            usage=CallUsage(seconds=0.5),
        )


def _sources(
    asked: list[Request],
) -> Callable[[Method, Mapping[str, str]], benchmark.AnswerSource]:
    def source(
        method: Method, env: Mapping[str, str]
    ) -> InventedJudge | InventedDecisionModel:
        if method.id == "decision.jev":
            raise Unavailable("TYPESAFE_API_KEY is not set.")
        if method.judged:
            return InventedJudge(method.id, asked)
        return InventedDecisionModel(method.id, asked)

    return source


def _queue_path(folder: Path, labels: Mapping[str, Mapping[str, Answers]]) -> Path:
    path = folder / "test-case-judge.queue.json"
    path.write_text(
        AnnotationQueue(check="test_case_judge", items=QUEUE_ITEMS).model_dump_json(),
        encoding="utf-8",
    )
    for annotator, given in labels.items():
        for item_id, answers in given.items():
            save_label(path, item_id=item_id, annotator=annotator, answers=answers)
    return path


def _judge_answers(
    method: Method,
    prompt: str,
    items: list[BenchmarkItem],
    calls: Mapping[str, list[JudgeCall]],
) -> MethodAnswers:
    """Return saved answers of a judge: the given calls, or the labels three times."""
    given = {
        sent_hash(method.id, request): tuple(
            calls.get(
                request.item.id,
                [JudgeCall(answers=TRUTH[request.item.id], reasons={})] * JUDGE_CALLS,
            )
        )
        for request in requests_for(method, prompt, items, TRUTH)
    }
    return MethodAnswers(model=method.id, calls=given)


def test_a_held_out_case_is_decided_with_cut_offs_fitted_without_its_items() -> None:
    items = _benchmark_items()
    yes = {"case-a": 0.4, "case-b": 0.8, "case-c": 0.9}
    no = {"case-a": 0.3, "case-b": 0.6, "case-c": 0.5}
    probabilities = {
        item.id: {
            question: (yes if answer else no)[item.id.split(".")[0]]
            for question, answer in TRUTH[item.id].items()
        }
        for item in items
    }

    decisions, cutoffs = held_out_decisions(items, TRUTH, probabilities)

    assert cutoffs == {
        "case-a/specification.yaml": {BR: 0.8, OI: 0.8, IS: 0.8},
        "case-b/specification.yaml": {BR: 0.4, OI: 0.4, IS: 0.4},
        "case-c/specification.yaml": {BR: 0.4, OI: 0.4, IS: 0.4},
    }
    assert decisions["case-a.0"] == {BR: False, OI: False, IS: False}
    assert decisions["case-b.1"] == {BR: True, OI: True, IS: True}


def test_few_shot_examples_come_from_the_other_cases_and_the_scored_annotator() -> None:
    items = _benchmark_items()
    other_annotator = {
        **TRUTH,
        "case-b.0": {BR: False, OI: False, IS: False},
    }

    examples = few_shot_examples(items, TRUTH, held_out="case-a/specification.yaml")
    other = few_shot_examples(
        items, other_annotator, held_out="case-a/specification.yaml"
    )

    assert [example.item.id for example in examples] == [
        "case-b.0",
        "case-b.1",
        "case-b.2",
        "case-b.3",
    ]
    assert [example.answers for example in examples] == [
        TRUTH[example.item.id] for example in examples
    ]
    assert [example.item.id for example in other] == [
        "case-b.2",
        "case-b.0",
        "case-b.1",
    ]
    assert other[1].answers == {BR: False, OI: False, IS: False}
    for chosen in (examples, other):
        for question in QUESTIONS:
            assert {example.answers[question.id] for example in chosen} == {True, False}
    (request,) = [
        request
        for request in requests_for(
            METHOD["judge.gpt-6-1-sol"], "few-shot", items, TRUTH
        )
        if request.item.id == "case-a.0"
    ]
    assert isinstance(request.instructions, str)
    assert "<examples>" in request.instructions
    assert "Test Case 0 of case-b" in request.instructions
    assert "of case-a" not in request.instructions


def test_the_majority_of_the_calls_decides_and_acceptance_needs_every_yes() -> None:
    items = _benchmark_items()
    method = METHOD["judge.gpt-6-1-sol"]
    yes = JudgeCall(answers={BR: True, OI: True, IS: True}, reasons={})
    no_oi = JudgeCall(answers={BR: True, OI: False, IS: True}, reasons={})
    calls = {"case-a.0": [yes, yes, no_oi], "case-b.0": [no_oi, yes, no_oi]}

    result = score_method(
        method, RUBRIC, items, TRUTH, _judge_answers(method, RUBRIC, items, calls), {}
    )

    assert result.decisions["case-a.0"] == {BR: True, OI: True, IS: True}
    assert result.decisions["case-b.0"] == {BR: True, OI: False, IS: True}
    assert result.acceptance is not None
    assert result.acceptance.both_yes == 2
    assert result.acceptance.person_yes_judge_no == 1
    assert result.questions[OI].person_yes_judge_no == 1
    assert result.calls_differ == 2


def test_a_bad_pair_is_caught_by_a_no_to_the_question_that_it_fails() -> None:
    items = _benchmark_items()
    method = METHOD["judge.gpt-6-1-sol"]
    yes = JudgeCall(answers={BR: True, OI: True, IS: True}, reasons={})

    result = score_method(
        method,
        RUBRIC,
        items,
        TRUTH,
        _judge_answers(method, RUBRIC, items, {"case-a.1": [yes] * JUDGE_CALLS}),
        {},
    )

    assert (result.bad_pairs, result.bad_pairs_caught) == (6, 5)


def test_an_answer_at_one_effort_is_not_used_for_another_effort() -> None:
    method = METHOD["judge.gpt-6-1-sol"]
    request = requests_for(method, RUBRIC, _benchmark_items(), TRUTH)[0]

    hashes = {
        sent_hash(method.id, request, effort) for effort in (None, "low", "medium")
    }

    assert len(hashes) == 3


def test_a_second_run_reuses_the_saved_answers_and_makes_no_call(
    tmp_path: Path,
) -> None:
    queue = _queue_path(tmp_path, {"annotator-1": TRUTH, "annotator-2": TRUTH})
    asked: list[Request] = []
    first = run_benchmark(queue, tmp_path / "cache", env={}, sources=_sources(asked))
    assert asked
    asked.clear()

    second = run_benchmark(queue, tmp_path / "cache", env={}, sources=_sources(asked))

    assert asked == []
    assert second.results == first.results
    assert sorted(path.name for path in (tmp_path / "cache").iterdir()) == [
        "decision.gemini-decision-2.answers.json",
        "decision.gpt-6-luna.answers.json",
        "judge.claude-opus-5-5.answers.json",
        "judge.gemini-4-neon.answers.json",
        "judge.gpt-6-1-sol.answers.json",
    ]


def test_a_pair_adds_the_usage_of_its_calls_and_a_majority_waits_for_its_slowest_judge(
    tmp_path: Path,
) -> None:
    queue = _queue_path(tmp_path, {"annotator-1": TRUTH})

    result = run_benchmark(queue, tmp_path / "cache", env={}, sources=_sources([]))

    usage = {
        (row.method, row.prompt): list(row.usage.values())
        for row in result.results["annotator-1"]
        if not row.not_scored
    }

    def each_pair(seconds: float, judges: int = 1) -> list[CallUsage]:
        calls = JUDGE_CALLS * judges
        used = CallUsage(
            seconds=seconds,
            prompt_tokens=100 * calls,
            completion_tokens=40 * calls,
            reasoning_tokens=30 * calls,
        )
        return [used] * len(QUEUE_ITEMS)

    for prompt in (RUBRIC, TUNED, FEW_SHOT):
        assert usage[("judge.gpt-6-1-sol", prompt)] == each_pair(2.0 * JUDGE_CALLS)
        assert usage[("judge.gemini-4-neon", prompt)] == each_pair(5.0 * JUDGE_CALLS)
        assert usage[("judges.majority", prompt)] == each_pair(
            5.0 * JUDGE_CALLS, judges=3
        )
        assert usage[("decision.gpt-6-luna", prompt)] == [CallUsage(seconds=0.5)] * len(
            QUEUE_ITEMS
        )


def test_an_answer_saved_without_its_usage_is_not_timed() -> None:
    items = _benchmark_items()
    method = METHOD["judge.gpt-6-1-sol"]

    result = score_method(
        method, RUBRIC, items, TRUTH, _judge_answers(method, RUBRIC, items, {}), {}
    )

    assert result.acceptance is not None
    assert result.usage == {}


def test_a_method_without_its_key_is_not_scored(tmp_path: Path) -> None:
    queue = _queue_path(tmp_path, {"annotator-1": TRUTH})

    with pytest.raises(Unavailable, match="TYPESAFE_API_KEY"):
        source_for(METHOD["decision.jev"], {})
    result = run_benchmark(queue, tmp_path / "cache", env={}, sources=_sources([]))

    not_scored = {
        (row.method, row.prompt): row.not_scored
        for row in result.results["annotator-1"]
        if row.not_scored
    }
    assert not_scored == {
        ("decision.jev", RUBRIC): "TYPESAFE_API_KEY is not set.",
        ("decision.jev", TUNED): "TYPESAFE_API_KEY is not set.",
        ("decision.jev", FEW_SHOT): "TYPESAFE_API_KEY is not set.",
    }


def test_a_decision_request_asks_every_question_in_one_call() -> None:
    instructions = decision_instructions(RUBRIC_QUESTIONS)
    question_ids = [BR, OI, IS]

    openai_body = decision_request("openai", "gpt-6-luna", instructions, "pair")
    gemini_body = decision_request("gemini", "gemini-decision-2", instructions, "pair")
    typesafe_body = decision_request("typesafe", "jev-latest", instructions, "pair")

    assert [question["name"] for question in openai_body["questions"]] == question_ids
    assert list(gemini_body["questions"]) == question_ids
    assert typesafe_body["state"] == "pair"
    assert {question["type"] for question in typesafe_body["questions"].values()} == {
        "noul"
    }
    assert instructions[OI].startswith("You review one part of an evaluation")
    assert RUBRIC_QUESTIONS[1].text in instructions[OI]
    assert decision_probabilities(
        "openai",
        {"answers": [{"probability": 0.2}, {"probability": 0.5}, {"probability": 1}]},
        question_ids,
    ) == {BR: 0.2, OI: 0.5, IS: 1.0}
    with pytest.raises(ValueError, match="information_sufficiency"):
        decision_probabilities(
            "gemini",
            {"answers": {BR: {"noul": 0.1}, OI: {"noul": 0.2}, IS: {"noul": 1.5}}},
            question_ids,
        )
    with pytest.raises(ValueError, match="behavioural_relevance"):
        decision_probabilities(
            "openai",
            {"answers": [{"name": OI, "probability": 0.2}]},
            question_ids,
        )


def test_a_decision_model_reads_one_yes_and_one_no_example_for_each_question() -> None:
    items = _benchmark_items()

    requests = requests_for(METHOD["decision.jev"], FEW_SHOT, items, TRUTH)
    examples = question_examples(items, TRUTH, held_out="case-a/specification.yaml")

    assert {
        question: [(example.item.id, example.answers) for example in shown]
        for question, shown in examples.items()
    } == {
        BR: [("case-b.0", {BR: True}), ("case-b.1", {BR: False})],
        OI: [("case-b.0", {OI: True}), ("case-b.2", {OI: False})],
        IS: [("case-b.0", {IS: True}), ("case-b.3", {IS: False})],
    }
    (request,) = [request for request in requests if request.item.id == "case-a.0"]
    assert isinstance(request.instructions, dict)
    assert request.instructions == decision_instructions(RUBRIC_QUESTIONS, examples)
    assert request.instructions[OI].count("<example>") == 2
    assert "Test Case 2 of case-b" in request.instructions[OI]
    assert "of case-a" not in request.instructions[OI]


def test_the_rubric_differs_from_the_tuned_prompt_only_in_three_guidance_strings() -> (
    None
):
    changed = [
        (tuned.id, field)
        for tuned, rubric in zip(QUESTIONS, RUBRIC_QUESTIONS, strict=True)
        for field in ("yes", "no", "notes")
        if tuned.detail is not None
        and rubric.detail is not None
        and getattr(tuned.detail, field) != getattr(rubric.detail, field)
    ]

    assert changed == [(BR, "no"), (OI, "yes"), (OI, "no")]
    assert [question.model_dump(exclude={"detail"}) for question in QUESTIONS] == [
        question.model_dump(exclude={"detail"}) for question in RUBRIC_QUESTIONS
    ]


def test_a_table_wider_than_the_console_keeps_every_cell_in_a_file(
    capsys: pytest.CaptureFixture[str],
) -> None:
    table = Table(title="Wide table")
    cells = [f"cell number {column:02d}" for column in range(12)]
    for cell in cells:
        table.add_column(cell)
    table.add_row(*cells)

    benchmark.print_table(table)

    output = capsys.readouterr().out
    assert "…" not in output
    assert [line for line in output.splitlines() if "│" in line][-1].split("│")[
        1:-1
    ] == [f" {cell} " for cell in cells]


def test_the_command_prints_the_tables_and_exits_1_when_a_method_is_not_scored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = _queue_path(tmp_path, {"annotator-1": TRUTH})
    monkeypatch.setattr(benchmark, "source_for", _sources([]))
    monkeypatch.setattr(
        "metis.testbed.wizard.test_case_judge.cli.load_env", lambda: None
    )
    monkeypatch.setenv("COLUMNS", "250")

    result = CliRunner().invoke(
        app,
        [
            "check",
            "test-case-judge",
            "benchmark",
            "--queue",
            str(queue),
            "--cache",
            str(tmp_path / "cache"),
        ],
    )

    assert result.exit_code == 1, result.output
    for text in (
        "12 pairs have a label of at least one annotator.",
        "Accept the pair against annotator-1",
        *(f"{question.name} against annotator-1" for question in QUESTIONS),
        "Accept the pair by case against annotator-1",
        "Bad pairs caught against annotator-1",
        "Cut-offs fitted without the held-out case against annotator-1",
        "Judges whose 3 calls differ against annotator-1",
        "Time and tokens against annotator-1",
        "Methods not scored against annotator-1",
        "TYPESAFE_API_KEY is not set.",
        "Majority of the three judges",
        "The tuned prompt is optimistic",
    ):
        assert text in result.output
    rows = [
        [cell.strip() for cell in line.split("│")[1:-1]]
        for line in result.output.splitlines()
        if "│" in line
    ]
    assert ["Judge GPT-6.1 Sol", "rubric", "12", "0", "0.000"] in rows
    assert [
        "Majority of the three judges",
        "rubric",
        "12",
        "12",
        "15.0",
        "15.0",
        "10,800",
        "4,320",
        "3,240",
    ] in rows
    assert [
        "Decision model gpt-6-luna",
        "rubric",
        "12",
        "12",
        "0.5",
        "0.5",
        "none",
        "none",
        "none",
    ] in rows
    assert [
        "Decision model gemini-decision-2",
        "few-shot",
        "case-a",
        "4",
        "1.000",
        "1.000",
        "1",
        "0",
        "0",
        "3",
    ] in rows
    assert "Cohen's kappa" in result.output


def test_the_selected_judge_keeps_the_held_out_kappa_of_its_calls_and_all_examples() -> (
    None
):
    items = _benchmark_items()
    method = METHOD["judge.gemini-4-neon"]
    wrong = JudgeCall(answers={BR: True, OI: True, IS: True}, reasons={})
    right = JudgeCall(answers=TRUTH["case-a.1"], reasons={})
    answers = _judge_answers(
        method, FEW_SHOT, items, {"case-a.1": [wrong, right, right]}
    )
    first_calls = _judge_answers(method, FEW_SHOT, items, {"case-a.1": [wrong]})

    judge = select_judge(
        method.id,
        FEW_SHOT,
        AnnotationQueue(check="test_case_judge", items=QUEUE_ITEMS),
        "annotator-1",
        TRUTH,
        answers,
        calls=1,
        queue_name="test-case-judge.queue.json",
        now=datetime(2026, 12, 31, tzinfo=UTC),
    )

    held_out = score_method(method, FEW_SHOT, items, TRUTH, first_calls, {})
    assert held_out.acceptance is not None
    assert (judge.method, judge.prompt) == ("judge.gemini-4-neon", FEW_SHOT)
    assert (judge.model, judge.effort) == ("gemini-4-neon", "medium")
    assert (judge.labelled_pairs, judge.annotator, judge.calls) == (
        12,
        "annotator-1",
        1,
    )
    assert judge.agreement == held_out.acceptance.agreement == 11 / 12
    assert judge.kappa == held_out.acceptance.kappa
    assert judge.instructions == judge_instructions(FEW_SHOT, items, TRUTH)
    assert "Test Case 0 of case-a" in judge.instructions


@pytest.mark.parametrize("method_id", ["judges.majority", "decision.gpt-6-luna"])
def test_only_one_llm_judge_can_be_the_test_case_judge(method_id: str) -> None:
    with pytest.raises(ValueError, match="one LLM judge"):
        judge_method(method_id, RUBRIC)


def test_the_select_command_saves_the_judge_and_reuses_the_saved_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = _queue_path(tmp_path, {"annotator-1": TRUTH})
    asked: list[Request] = []
    monkeypatch.setattr(
        "metis.testbed.wizard.test_case_judge.cli.source_for", _sources(asked)
    )
    monkeypatch.setattr(
        "metis.testbed.wizard.test_case_judge.cli.load_env", lambda: None
    )
    output = tmp_path / "test-case-judge.json"
    command = [
        "check",
        "test-case-judge",
        "select",
        "--method",
        "judge.gemini-4-neon",
        "--prompt",
        FEW_SHOT,
        "--annotator",
        "annotator-1",
        "--queue",
        str(queue),
        "--cache",
        str(tmp_path / "cache"),
        "--output",
        str(output),
    ]

    first = CliRunner().invoke(app, command)
    calls = len(asked)
    second = CliRunner().invoke(app, command)

    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output
    assert calls == len(QUEUE_ITEMS) * JUDGE_CALLS
    assert len(asked) == calls
    judge = read_selected_judge(output)
    assert judge is not None
    assert (judge.method, judge.prompt, judge.kappa) == (
        "judge.gemini-4-neon",
        FEW_SHOT,
        1.0,
    )
    assert "Cohen's kappa: 1.000." in second.output
