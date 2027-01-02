"""Check the benchmark of the matching methods on invented labels."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from metis.testbed.wizard import matching_benchmark
from metis.testbed.wizard.annotation import (
    SIMILARITY_PAIRS,
    AnnotationItem,
    AnnotationQueue,
    save_label,
)
from metis.testbed.wizard.cli import app
from metis.testbed.wizard.matching_benchmark import (
    JUDGE_CALLS,
    JUDGE_SCHEMA,
    METHODS,
    PROMPT,
    PROMPTS,
    REASONED_JUDGE_SCHEMA,
    AnswerCache,
    BenchmarkItem,
    CachedAnswer,
    CallUsage,
    DecisionModel,
    DecisionSource,
    JudgeModel,
    JudgeSource,
    Method,
    MethodAnswers,
    MethodResult,
    Prompt,
    Unavailable,
    annotator_agreement,
    collect_answers,
    decision_probability,
    held_out_decisions,
    match_instructions,
    render_item,
    run_benchmark,
    score_methods,
    selected_decisions,
    sent_hash,
    source_for,
    usage_summaries,
)
from metis.testbed.wizard.similarity_threshold import MatchingErrors, format_agreement

if TYPE_CHECKING:
    from metis.testbed.wizard.contracts import ReasoningEffort

RUNS = ("run-a", "run-b", "run-c")
METHOD = {method.id: method for method in METHODS}
PERSON = PROMPT["person"]


def test_agreement_is_shown_as_a_percent_with_one_decimal() -> None:
    errors = MatchingErrors(labelled=40, false_matches=3, missed_matches=4)

    assert format_agreement(errors) == "82.5%"
    assert (
        format_agreement(MatchingErrors(labelled=0, false_matches=0, missed_matches=0))
        == ""
    )


def _items(
    *specs: tuple[int, str, float, bool] | tuple[int, str, float, bool, str],
) -> tuple[list[BenchmarkItem], dict[str, bool]]:
    """Return the items and the labels of one annotator: number, run, similarity, label, level."""
    items: list[BenchmarkItem] = []
    labels: dict[str, bool] = {}
    for number, run, similarity, same_item, *level in specs:
        item = BenchmarkItem(
            id=f"item-{number}",
            run=run,
            level=level[0] if level else "features",
            similarity=similarity,
            text=f"text {number}",
        )
        items.append(item)
        labels[item.id] = same_item
    return items, labels


def test_each_run_is_decided_with_a_cutoff_fitted_without_it() -> None:
    items, labels = _items(
        (1, "run-a", 0.55, True),
        (2, "run-a", 0.45, False),
        (3, "run-b", 0.7, True),
        (4, "run-b", 0.3, False),
        (5, "run-c", 0.8, True),
        (6, "run-c", 0.2, False),
    )

    decisions, cutoffs = held_out_decisions(
        items, labels, {item.id: item.similarity for item in items}
    )

    assert cutoffs == {"run-a": 0.7, "run-b": 0.55, "run-c": 0.55}
    assert decisions == {
        "item-1": False,
        "item-2": False,
        "item-3": True,
        "item-4": False,
        "item-5": True,
        "item-6": False,
    }


def test_errors_are_counted_for_each_level_all_levels_and_each_run() -> None:
    items, labels = _items(
        (1, "run-a", 0.9, True, "features"),
        (2, "run-a", 0.9, False, "behaviours"),
        (3, "run-b", 0.1, True, "criteria"),
        (4, "run-b", 0.1, False, "criteria"),
    )
    yes, no = (True,) * JUDGE_CALLS, (False,) * JUDGE_CALLS
    calls = {"item-1": yes, "item-2": yes, "item-3": no, "item-4": no}

    (result,) = [
        result
        for result in score_methods(
            items, labels, {("judge.gpt-6-1-sol", "person"): MethodAnswers(calls=calls)}
        )
        if result.method == "judge.gpt-6-1-sol" and result.prompt == "person"
    ]

    assert result.by_level == {
        "features": MatchingErrors(labelled=1, false_matches=0, missed_matches=0),
        "behaviours": MatchingErrors(labelled=1, false_matches=1, missed_matches=0),
        "criteria": MatchingErrors(labelled=2, false_matches=0, missed_matches=1),
    }
    assert result.all_levels == MatchingErrors(
        labelled=4, false_matches=1, missed_matches=1
    )
    assert result.by_run == {
        "run-a": MatchingErrors(labelled=2, false_matches=1, missed_matches=0),
        "run-b": MatchingErrors(labelled=2, false_matches=0, missed_matches=1),
    }


def test_a_judge_decides_by_the_majority_of_its_calls_and_the_panel_by_the_judges() -> (
    None
):
    items, labels = _items((1, "run-a", 0.5, True), (2, "run-a", 0.5, False))
    calls = {
        "judge.gpt-6-1-sol": {"item-1": (True, True, False), "item-2": (False,) * 3},
        "judge.claude-opus-5-5": {"item-1": (False,) * 3, "item-2": (True,) * 3},
        "judge.gemini-4-neon": {"item-1": (True,) * 3, "item-2": (True, False, True)},
    }

    results = {
        result.method: result
        for result in score_methods(
            items,
            labels,
            {
                (method, "person"): MethodAnswers(calls=given)
                for method, given in calls.items()
            },
        )
        if result.prompt == "person"
    }

    assert results["judge.gpt-6-1-sol"].decisions == {"item-1": True, "item-2": False}
    assert results["judge.gpt-6-1-sol"].calls_differ == 1
    assert results["judge.gemini-4-neon"].decisions == {
        "item-1": True,
        "item-2": True,
    }
    assert results["judges.majority"].decisions == {"item-1": True, "item-2": True}
    assert results["judges.majority"].not_scored is None


def test_a_method_with_an_unanswered_item_is_not_scored() -> None:
    items, labels = _items((1, "run-a", 0.5, True), (2, "run-b", 0.5, False))

    results = {
        result.method: result
        for result in score_methods(
            items,
            labels,
            {
                ("decision.gpt-6-luna", "person"): MethodAnswers(
                    scores={"item-1": 0.9}
                ),
                ("decision.jev", "person"): MethodAnswers(
                    unavailable="TYPESAFE_API_KEY is not set."
                ),
            },
        )
        if result.prompt == "person"
    }

    assert results["decision.gpt-6-luna"].not_scored == "1 of 2 items answered."
    assert results["decision.gpt-6-luna"].all_levels is None
    assert results["decision.jev"].not_scored == "TYPESAFE_API_KEY is not set."
    assert results["judges.majority"].not_scored is not None


def test_a_decision_model_without_its_key_cannot_answer() -> None:
    with pytest.raises(Unavailable, match="TYPESAFE_API_KEY is not set"):
        source_for(METHOD["decision.jev"], PERSON, {})
    with pytest.raises(Unavailable, match="JUDGE_API_KEY or OPENAI_API_KEY"):
        source_for(METHOD["judge.gpt-6-1-sol"], PERSON, {})


def test_a_reply_without_a_probability_is_an_error_that_shows_the_reply() -> None:
    assert decision_probability("gemini", {"answers": {"same_item": {"noul": 0.8}}})
    with pytest.raises(ValueError, match='"verdict": "yes"'):
        decision_probability("typesafe", {"verdict": "yes"})


def test_the_models_read_the_rules_and_the_item_that_the_person_reads() -> None:
    question = SIMILARITY_PAIRS.steps[0].questions[0]

    instructions = match_instructions()
    text = render_item(
        {
            "reference": {"Feature": "Refunds", "Description": "About refunds."},
            "generated": {"Feature": "Refund status", "Description": "About status."},
        }
    )

    assert question.text in instructions
    assert question.detail is not None
    assert question.detail.text in instructions
    assert all(note in instructions for note in SIMILARITY_PAIRS.notes)
    assert SIMILARITY_PAIRS.purpose not in instructions
    assert text == (
        "Reference\nFeature: Refunds\nDescription: About refunds.\n\n"
        "Generated\nFeature: Refund status\nDescription: About status."
    )


CALL = CallUsage(seconds=2.0, prompt_tokens=100, completion_tokens=30)
"""The usage of each call of an invented judge."""


class CountingJudge:
    """Answer yes when the generated item says so, and count the calls."""

    model = "invented-judge"
    calls = JUDGE_CALLS

    def __init__(
        self,
        instructions: str = "Same item?",
        effort: ReasoningEffort | None = "medium",
    ) -> None:
        self.instructions = instructions
        self.effort = effort
        self.made = 0

    def answer(self, text: str) -> tuple[bool, CallUsage]:
        self.made += 1
        if "fails" in text:
            raise ValueError("The invented gateway failed.")
        return "same" in text.split("Generated")[1], CALL


def _judged_items() -> list[BenchmarkItem]:
    return [
        BenchmarkItem(
            id=f"item-{number}",
            run="run-a",
            level="features",
            similarity=0.5,
            text=f"Reference\nFeature: {number}\n\nGenerated\nFeature: same {number}",
        )
        for number in range(3)
    ]


def test_a_full_answer_cache_makes_no_calls(tmp_path: Path) -> None:
    method = METHOD["judge.gpt-6-1-sol"]
    items = _judged_items()
    first = CountingJudge()
    answered = collect_answers(method, PERSON, items, tmp_path, first)
    again = CountingJudge()

    reused = collect_answers(method, PERSON, items, tmp_path, again)

    assert first.made == len(items) * JUDGE_CALLS
    assert again.made == 0
    assert reused == answered
    assert reused.usage["item-0"] == (CALL,) * JUDGE_CALLS
    saved = json.loads((tmp_path / "judge.gpt-6-1-sol.person.answers.json").read_text())
    assert saved["model"] == "invented-judge"
    assert saved["answers"]["item-0"]["values"] == [True] * JUDGE_CALLS
    assert saved["answers"]["item-0"]["usage"] == [CALL.model_dump()] * JUDGE_CALLS


@pytest.mark.parametrize(
    "changed",
    [
        CountingJudge(instructions="Another prompt."),
        CountingJudge(effort="high"),
        CountingJudge(effort=None),
    ],
    ids=["prompt", "effort", "no effort"],
)
def test_a_changed_prompt_or_effort_is_sent_again(
    tmp_path: Path, changed: CountingJudge
) -> None:
    method = METHOD["judge.gpt-6-1-sol"]
    items = _judged_items()
    collect_answers(method, PERSON, items, tmp_path, CountingJudge())

    collect_answers(method, PERSON, items, tmp_path, changed)

    assert changed.made == len(items) * JUDGE_CALLS


def test_a_failed_call_is_reported_and_the_other_items_are_answered(
    tmp_path: Path,
) -> None:
    method = METHOD["judge.gpt-6-1-sol"]
    items = [
        *_judged_items(),
        BenchmarkItem("item-x", "run-a", "features", 0.5, "Generated fails"),
    ]

    answers = collect_answers(method, PERSON, items, tmp_path, CountingJudge())

    assert set(answers.calls) == {"item-0", "item-1", "item-2"}
    assert answers.failures == ("item-x: The invented gateway failed.",)
    saved = json.loads((tmp_path / "judge.gpt-6-1-sol.person.answers.json").read_text())
    assert set(saved["answers"]) == {"item-0", "item-1", "item-2"}


class InventedModel:
    """Answer from the invented generated text: it says whether it is the same item."""

    calls = 1
    effort = None
    instructions = "Same item?"

    def __init__(self, method: Method) -> None:
        self.model = method.id
        if method.group == "judge":
            self.calls = JUDGE_CALLS

    def answer(self, text: str) -> tuple[float | bool, CallUsage]:
        same = "same" in text.split("Generated")[1]
        if self.calls > 1:
            return same, CALL
        return (0.9 if same else 0.1), CallUsage(seconds=0.5)


def _invented_source(
    method: Method, prompt: Prompt, env: Mapping[str, str]
) -> InventedModel:
    if method.id == "decision.jev":
        raise Unavailable("TYPESAFE_API_KEY is not set.")
    return InventedModel(method)


def _queue_items() -> list[AnnotationItem]:
    """Return a queue over three runs, with two pairings for each run and level."""
    items: list[AnnotationItem] = []
    for run in RUNS:
        for level in ("features", "behaviours", "criteria"):
            for same_item, similarity in ((True, 0.8), (False, 0.4)):
                word = "same" if same_item else "other"
                items.append(
                    AnnotationItem(
                        id=f"{run}.{level}.{word}",
                        content={
                            "reference": {"Feature": f"{run} {level}"},
                            "generated": {"Feature": f"{word} {run} {level}"},
                        },
                        metadata={
                            "run": run,
                            "case": "invented-case",
                            "level": level,
                            "reference_id": "R",
                            "generated_id": "G",
                            "similarity": similarity,
                            "embedding_model": "invented-embedding-model",
                        },
                    )
                )
    return items


RIGHT = {item.id: item.id.endswith(".same") for item in _queue_items()}
"""The label of each item that agrees with the invented models."""


def _annotations(
    folder: Path, labels: Mapping[str, Mapping[str, bool]] | None = None
) -> Path:
    """Write the queue and the labels of each annotator.

    Without `labels`, annotator-1 labels each item as the invented models answer.
    """
    queue_path = folder / "similarity-pairs.queue.json"
    folder.mkdir(parents=True)
    queue_path.write_text(
        AnnotationQueue(
            check="similarity_pairs", items=_queue_items()
        ).model_dump_json()
    )
    for annotator, given in (labels or {"annotator-1": RIGHT}).items():
        for item_id, same_item in given.items():
            save_label(
                queue_path,
                item_id=item_id,
                annotator=annotator,
                answers={"same_item": same_item},
            )
    return folder


def _run_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    labels: Mapping[str, Mapping[str, bool]] | None = None,
) -> tuple[int, str, Path]:
    monkeypatch.setattr(matching_benchmark, "source_for", _invented_source)
    monkeypatch.setattr(matching_benchmark, "load_env", lambda: None)
    monkeypatch.setenv("COLUMNS", "250")
    annotations = _annotations(tmp_path / "annotations", labels)
    cache = tmp_path / "cache"

    result = CliRunner().invoke(
        app,
        [
            "check",
            "matcher",
            "compare",
            "--annotations",
            str(annotations),
            "--cache",
            str(cache),
        ],
    )
    return result.exit_code, result.output, cache


def test_the_command_prints_the_tables_and_exits_1_when_a_method_is_not_scored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exit_code, output, cache = _run_command(tmp_path, monkeypatch)

    assert exit_code == 1, output
    assert "18 pairings have a label of at least one annotator" in output
    assert "annotator-1 labelled 18 pairings" in output
    for title in (
        "Matching errors by level against annotator-1",
        "Matching errors by run against annotator-1",
        "Cut-offs fitted without the held-out run against annotator-1",
        "Judges whose 3 calls differ against annotator-1",
        "Methods not scored against annotator-1",
        "Time and tokens of each method, per item",
        "Agreement",
    ):
        assert title in output
    assert "Majority of the three judges" in output
    assert "TYPESAFE_API_KEY is not set." in output
    assert "A false match is a pairing that the method decides is a match" in output
    assert "Judge GPT-6.1 Sol [levels-core]" in output
    assert "Judge GPT-6.1 Sol, prompt selected per run" in output
    assert "Prompt selected without the held-out run against annotator-1" in output
    assert "100.0%" in output
    assert sorted(path.name for path in cache.iterdir()) == sorted(
        f"{method.id}.{prompt}.answers.json"
        for method in METHODS
        if method.id not in {"embedding-threshold", "decision.jev", "judges.majority"}
        for prompt in method.prompts
    )


def test_one_annotator_prints_that_the_agreement_between_annotators_needs_a_second(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, output, _ = _run_command(tmp_path, monkeypatch)

    assert "The agreement between annotators needs a second annotator." in output
    assert "Agreement between annotators" not in output


def _two_annotators() -> dict[str, dict[str, bool]]:
    """annotator-2 labels run-a and run-b only, and says no to the same Features."""
    second = {
        item_id: False if ".features." in item_id else same_item
        for item_id, same_item in RIGHT.items()
        if not item_id.startswith("run-c.")
    }
    return {"annotator-1": dict(RIGHT), "annotator-2": second}


def _judge_result(results: list[MethodResult]) -> MethodResult:
    (result,) = [
        result
        for result in results
        if result.method == "judge.gpt-6-1-sol" and result.prompt == "person"
    ]
    return result


def test_each_method_is_scored_against_each_annotator_separately() -> None:
    items, first = _items(
        (1, "run-a", 0.5, True), (2, "run-a", 0.5, False), (3, "run-b", 0.5, True)
    )
    second = {**first, "item-3": False}
    yes, no = (True,) * JUDGE_CALLS, (False,) * JUDGE_CALLS
    answers = {
        ("judge.gpt-6-1-sol", "person"): MethodAnswers(
            calls={"item-1": yes, "item-2": no, "item-3": yes}
        )
    }

    against_first = _judge_result(score_methods(items, first, answers))
    against_second = _judge_result(score_methods(items, second, answers))

    assert against_first.all_levels == MatchingErrors(
        labelled=3, false_matches=0, missed_matches=0
    )
    assert against_second.all_levels == MatchingErrors(
        labelled=3, false_matches=1, missed_matches=0
    )


def test_the_agreement_between_two_annotators_counts_only_the_items_both_labelled() -> (
    None
):
    agreements = annotator_agreement(
        {
            "annotator-2": {"item-1": True, "item-2": False, "item-3": True},
            "annotator-1": {"item-1": True, "item-2": True, "item-4": False},
        }
    )

    (agreement,) = agreements
    assert (agreement.first, agreement.second) == ("annotator-1", "annotator-2")
    assert (agreement.labelled, agreement.both_yes, agreement.both_no) == (2, 1, 0)
    assert agreement.disagreed == 1
    assert agreement.agreement == 0.5


def test_items_labelled_by_only_one_of_two_annotators_are_scored_for_that_annotator(
    tmp_path: Path,
) -> None:
    annotations = _annotations(tmp_path / "annotations", _two_annotators())

    benchmark = run_benchmark(
        annotations / "similarity-pairs.queue.json",
        tmp_path / "cache",
        env={},
        sources=_invented_source,
    )

    assert len(benchmark.items) == 18
    first = _judge_result(benchmark.results["annotator-1"])
    second = _judge_result(benchmark.results["annotator-2"])
    assert first.all_levels == MatchingErrors(
        labelled=18, false_matches=0, missed_matches=0
    )
    assert second.all_levels == MatchingErrors(
        labelled=12, false_matches=2, missed_matches=0
    )
    assert set(second.by_run) == {"run-a", "run-b"}


def test_two_annotators_print_the_tables_of_each_and_their_agreement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, output, _ = _run_command(tmp_path, monkeypatch, _two_annotators())

    assert "Matching errors by level against annotator-1" in output
    assert "Matching errors by level against annotator-2" in output
    assert "annotator-2 labelled 12 pairings" in output
    assert "Agreement between annotators" in output
    assert "needs a second annotator" not in output
    # The two annotators both labelled 12 pairings and disagree on the 2 same Features.
    cells = [
        [cell.strip() for cell in row.strip("│ ").split("│")]
        for row in output.splitlines()
    ]
    assert [
        "annotator-1",
        "annotator-2",
        "12",
        "4",
        "6",
        "2",
        "83.3%",
    ] in cells


def test_each_method_reads_the_person_prompt_first_and_only_a_judge_gives_a_reason() -> (
    None
):
    known = {prompt.id for prompt in PROMPTS}

    for method in METHODS:
        assert method.prompts[0] == "person"
        assert set(method.prompts) <= known
        assert list(method.prompts) == [
            prompt.id for prompt in PROMPTS if prompt.id in method.prompts
        ]
        if method.group != "judge":
            assert not any(PROMPT[prompt].reason for prompt in method.prompts)


class RecordingCompletions:
    """Record the request of a chat completion and give one reply."""

    def __init__(self, content: str) -> None:
        self.content = content
        self.requests: list[dict[str, object]] = []

    def create(self, **request: object) -> SimpleNamespace:
        self.requests.append(request)
        message = SimpleNamespace(content=self.content)
        usage = SimpleNamespace(
            prompt_tokens=120,
            completion_tokens=45,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=40),
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def _judge(prompt: Prompt, content: str) -> tuple[JudgeSource, RecordingCompletions]:
    source = JudgeSource("invented-judge", None, "invented-key", prompt, "medium")
    completions = RecordingCompletions(content)
    object.__setattr__(
        source,
        "_client",
        SimpleNamespace(chat=SimpleNamespace(completions=completions)),
    )
    return source, completions


def test_the_person_prompt_sends_the_request_of_the_rules_and_reuses_its_answers(
    tmp_path: Path,
) -> None:
    judge, completions = _judge(PERSON, '{"same_item": true}')
    decision = DecisionSource(DecisionModel("typesafe", "jev-latest"), "url", {})

    answer, usage = judge.answer("The pairing.")
    assert answer is True
    assert usage.model_dump(exclude={"seconds"}) == {
        "prompt_tokens": 120,
        "completion_tokens": 45,
        "reasoning_tokens": 40,
    }
    assert completions.requests == [
        {
            "model": "invented-judge",
            "messages": [
                {
                    "role": "system",
                    "content": "You read a Reference item and a Generated item.\n"
                    f"{match_instructions()}\n"
                    "Give `same_item`: true for yes, false for no.",
                },
                {"role": "user", "content": "The pairing."},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "same_item",
                    "strict": True,
                    "schema": JUDGE_SCHEMA,
                },
            },
            "reasoning_effort": "medium",
        }
    ]
    assert decision.instructions == match_instructions()

    method = METHOD["judge.gpt-6-1-sol"]
    items = _judged_items()
    counting = CountingJudge(instructions=judge.instructions)
    saved = AnswerCache(
        method=method.id,
        model=counting.model,
        answers={
            item.id: CachedAnswer(
                sent_hash=sent_hash(counting, item.text), values=[True] * JUDGE_CALLS
            )
            for item in items
        },
    )
    (tmp_path / "judge.gpt-6-1-sol.answers.json").write_text(saved.model_dump_json())

    answers = collect_answers(method, PERSON, items, tmp_path, counting)

    assert counting.made == 0
    assert set(answers.calls) == {item.id for item in items}
    assert [path.name for path in tmp_path.iterdir()] == [
        "judge.gpt-6-1-sol.person.answers.json"
    ]


def test_a_judge_with_the_reason_prompt_gives_a_reason_and_then_its_answer() -> None:
    judge, completions = _judge(
        PROMPT["reason"],
        '{"reason": "Both items ask for refunds.", "same_item": false}',
    )

    assert judge.answer("The pairing.")[0] is False
    (request,) = completions.requests
    assert request["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "same_item",
            "strict": True,
            "schema": REASONED_JUDGE_SCHEMA,
        },
    }
    assert list(REASONED_JUDGE_SCHEMA["properties"]) == ["reason", "same_item"]
    assert REASONED_JUDGE_SCHEMA["required"] == ["reason", "same_item"]
    assert REASONED_JUDGE_SCHEMA["additionalProperties"] is False
    assert "First give `reason`" in judge.instructions


TWO_PROMPTS = Method(
    "judge.invented",
    "Judge invented",
    "judge",
    JudgeModel("invented-judge"),
    prompts=("person", "levels"),
)


def _right(
    items: list[BenchmarkItem], labels: Mapping[str, bool], runs: set[str]
) -> MethodAnswers:
    """Answer each item of `runs` as the person did, and each other item wrongly."""
    return MethodAnswers(
        calls={
            item.id: (labels[item.id] == (item.run in runs),) * JUDGE_CALLS
            for item in items
        }
    )


def test_the_prompt_of_a_run_is_selected_without_the_labels_of_that_run() -> None:
    items, labels = _items(
        *(
            (number * 2 + offset, run, 0.5, offset == 0)
            for number, run in enumerate(RUNS)
            for offset in (0, 1)
        )
    )
    # person is right on run-a and run-b; levels is wrong on one item of run-a only.
    levels = _right(items, labels, set(RUNS))
    levels_calls = dict(levels.calls)
    levels_calls["item-0"] = (False,) * JUDGE_CALLS
    answers = {
        "person": _right(items, labels, {"run-a", "run-b"}),
        "levels": MethodAnswers(calls=levels_calls),
    }

    decisions, selected, cutoffs = selected_decisions(
        TWO_PROMPTS, items, labels, answers
    )

    # On run-c, levels is right and person is wrong. The other runs select person.
    assert selected == {"run-a": "levels", "run-b": "levels", "run-c": "person"}
    assert [decisions[item.id] for item in items if item.run == "run-c"] == [
        False,
        True,
    ]
    assert cutoffs == {}


def test_a_tie_between_prompts_selects_the_first_prompt_of_the_method() -> None:
    items, labels = _items(
        (1, "run-a", 0.9, True),
        (2, "run-a", 0.2, False),
        (3, "run-b", 0.8, True),
        (4, "run-b", 0.3, False),
        (5, "run-c", 0.7, False),
        (6, "run-c", 0.1, False),
    )
    method = METHOD["decision.jev"]
    scores = MethodAnswers(scores={item.id: item.similarity for item in items})
    answers = {prompt: scores for prompt in reversed(method.prompts)}

    _, selected, cutoffs = selected_decisions(method, items, labels, answers)

    assert selected == dict.fromkeys(RUNS, "person")
    assert set(cutoffs) == set(RUNS)


def test_a_judge_item_takes_the_sum_of_its_calls_and_a_panel_its_slowest_judge() -> (
    None
):
    items, _ = _items((1, "run-a", 0.5, True), (2, "run-a", 0.5, False))
    calls = (True,) * JUDGE_CALLS

    def timed(seconds: float, reasoning: int | None) -> MethodAnswers:
        call = CallUsage(
            seconds=seconds,
            prompt_tokens=100,
            completion_tokens=50,
            reasoning_tokens=reasoning,
        )
        return MethodAnswers(
            calls={item.id: calls for item in items},
            usage={item.id: (call,) * JUDGE_CALLS for item in items},
        )

    answers = {
        ("decision.gpt-6-luna", "person"): MethodAnswers(
            scores={item.id: 0.5 for item in items}
        ),
        ("judge.gpt-6-1-sol", "person"): timed(1.0, 10),
        ("judge.claude-opus-5-5", "person"): timed(4.0, None),
        ("judge.gemini-4-neon", "person"): timed(2.0, 40),
    }

    summaries = {
        (summary.method, summary.title): summary
        for summary in usage_summaries(items, answers)
    }

    sol = summaries["judge.gpt-6-1-sol", "Judge GPT-6.1 Sol [person]"]
    assert (sol.items, sol.timed, sol.median_seconds, sol.longest_seconds) == (
        2,
        2,
        3.0,
        3.0,
    )
    assert (sol.prompt_tokens, sol.completion_tokens, sol.reasoning_tokens) == (
        600,
        300,
        60,
    )
    opus = summaries["judge.claude-opus-5-5", "Judge Claude Opus 5.5 [person]"]
    assert opus.reasoning_tokens is None
    panel = summaries["judges.majority", "Majority of the three judges"]
    assert (panel.timed, panel.longest_seconds) == (2, 12.0)
    assert (panel.prompt_tokens, panel.reasoning_tokens) == (1800, 300)
    luna = summaries["decision.gpt-6-luna", "Decision model gpt-6-luna"]
    assert (luna.timed, luna.median_seconds) == (0, None)
    unanswered = summaries["judge.gpt-6-1-sol", "Judge GPT-6.1 Sol [levels]"]
    assert unanswered.timed == 0
