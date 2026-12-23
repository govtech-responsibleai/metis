"""Check the benchmark of the matching methods on invented labels."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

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
    METHODS,
    BenchmarkItem,
    Method,
    MethodAnswers,
    Unavailable,
    collect_answers,
    decision_probability,
    held_out_decisions,
    match_instructions,
    render_item,
    score_methods,
    source_for,
)
from metis.testbed.wizard.similarity_threshold import MatchingErrors, format_agreement

RUNS = ("run-a", "run-b", "run-c")
METHOD = {method.id: method for method in METHODS}


def test_agreement_is_shown_as_a_percent_with_one_decimal() -> None:
    errors = MatchingErrors(labelled=40, false_matches=3, missed_matches=4)

    assert format_agreement(errors) == "82.5%"
    assert (
        format_agreement(MatchingErrors(labelled=0, false_matches=0, missed_matches=0))
        == ""
    )


def _item(
    number: int, run: str, similarity: float, same_item: bool, level: str = "features"
) -> BenchmarkItem:
    return BenchmarkItem(
        id=f"item-{number}",
        run=run,
        level=level,
        similarity=similarity,
        same_item=same_item,
        text=f"text {number}",
    )


def test_each_run_is_decided_with_a_cutoff_fitted_without_it() -> None:
    items = [
        _item(1, "run-a", 0.55, True),
        _item(2, "run-a", 0.45, False),
        _item(3, "run-b", 0.7, True),
        _item(4, "run-b", 0.3, False),
        _item(5, "run-c", 0.8, True),
        _item(6, "run-c", 0.2, False),
    ]

    decisions, cutoffs = held_out_decisions(
        items, {item.id: item.similarity for item in items}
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
    items = [
        _item(1, "run-a", 0.9, True, "features"),
        _item(2, "run-a", 0.9, False, "behaviours"),
        _item(3, "run-b", 0.1, True, "criteria"),
        _item(4, "run-b", 0.1, False, "criteria"),
    ]
    yes, no = (True,) * JUDGE_CALLS, (False,) * JUDGE_CALLS
    calls = {"item-1": yes, "item-2": yes, "item-3": no, "item-4": no}

    (result,) = [
        result
        for result in score_methods(
            items, {"judge.gpt-6-sol": MethodAnswers(calls=calls)}
        )
        if result.method == "judge.gpt-6-sol"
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
    items = [_item(1, "run-a", 0.5, True), _item(2, "run-a", 0.5, False)]
    calls = {
        "judge.gpt-6-sol": {"item-1": (True, True, False), "item-2": (False,) * 3},
        "judge.claude-sonnet-5-5": {"item-1": (False,) * 3, "item-2": (True,) * 3},
        "judge.gemini-4-neon": {"item-1": (True,) * 3, "item-2": (True, False, True)},
    }

    results = {
        result.method: result
        for result in score_methods(
            items,
            {method: MethodAnswers(calls=given) for method, given in calls.items()},
        )
    }

    assert results["judge.gpt-6-sol"].decisions == {"item-1": True, "item-2": False}
    assert results["judge.gpt-6-sol"].calls_differ == 1
    assert results["judge.gemini-4-neon"].decisions == {
        "item-1": True,
        "item-2": True,
    }
    assert results["judges.majority"].decisions == {"item-1": True, "item-2": True}
    assert results["judges.majority"].not_scored is None


def test_a_method_with_an_unanswered_item_is_not_scored() -> None:
    items = [_item(1, "run-a", 0.5, True), _item(2, "run-b", 0.5, False)]

    results = {
        result.method: result
        for result in score_methods(
            items,
            {
                "decision.gpt-6-luna": MethodAnswers(scores={"item-1": 0.9}),
                "decision.jev": MethodAnswers(
                    unavailable="TYPESAFE_API_KEY is not set."
                ),
            },
        )
    }

    assert results["decision.gpt-6-luna"].not_scored == "1 of 2 items answered."
    assert results["decision.gpt-6-luna"].all_levels is None
    assert results["decision.jev"].not_scored == "TYPESAFE_API_KEY is not set."
    assert results["judges.majority"].not_scored is not None


def test_a_decision_model_without_its_key_cannot_answer() -> None:
    with pytest.raises(Unavailable, match="TYPESAFE_API_KEY is not set"):
        source_for(METHOD["decision.jev"], {})
    with pytest.raises(Unavailable, match="JUDGE_API_KEY or OPENAI_API_KEY"):
        source_for(METHOD["judge.gpt-6-sol"], {})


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
    assert question.detail in instructions
    assert all(note in instructions for note in SIMILARITY_PAIRS.notes)
    assert SIMILARITY_PAIRS.purpose not in instructions
    assert text == (
        "Reference\nFeature: Refunds\nDescription: About refunds.\n\n"
        "Generated\nFeature: Refund status\nDescription: About status."
    )


class CountingJudge:
    """Answer yes when the generated item says so, and count the calls."""

    model = "invented-judge"
    calls = JUDGE_CALLS

    def __init__(self, instructions: str = "Same item?") -> None:
        self.instructions = instructions
        self.made = 0

    def answer(self, text: str) -> bool:
        self.made += 1
        if "fails" in text:
            raise ValueError("The invented gateway failed.")
        return "same" in text.split("Generated")[1]


def _judged_items() -> list[BenchmarkItem]:
    return [
        BenchmarkItem(
            id=f"item-{number}",
            run="run-a",
            level="features",
            similarity=0.5,
            same_item=True,
            text=f"Reference\nFeature: {number}\n\nGenerated\nFeature: same {number}",
        )
        for number in range(3)
    ]


def test_a_full_answer_cache_makes_no_calls(tmp_path: Path) -> None:
    method = METHOD["judge.gpt-6-sol"]
    items = _judged_items()
    first = CountingJudge()
    answered = collect_answers(method, items, tmp_path, first)
    again = CountingJudge()

    reused = collect_answers(method, items, tmp_path, again)

    assert first.made == len(items) * JUDGE_CALLS
    assert again.made == 0
    assert reused == answered
    saved = json.loads((tmp_path / "judge.gpt-6-sol.answers.json").read_text())
    assert saved["model"] == "invented-judge"
    assert saved["answers"]["item-0"]["values"] == [True] * JUDGE_CALLS


def test_a_changed_prompt_is_sent_again(tmp_path: Path) -> None:
    method = METHOD["judge.gpt-6-sol"]
    items = _judged_items()
    collect_answers(method, items, tmp_path, CountingJudge())
    changed = CountingJudge(instructions="Another prompt.")

    collect_answers(method, items, tmp_path, changed)

    assert changed.made == len(items) * JUDGE_CALLS


def test_a_failed_call_is_reported_and_the_other_items_are_answered(
    tmp_path: Path,
) -> None:
    method = METHOD["judge.gpt-6-sol"]
    items = [
        *_judged_items(),
        BenchmarkItem("item-x", "run-a", "features", 0.5, False, "Generated fails"),
    ]

    answers = collect_answers(method, items, tmp_path, CountingJudge())

    assert set(answers.calls) == {"item-0", "item-1", "item-2"}
    assert answers.failures == ("item-x: The invented gateway failed.",)
    saved = json.loads((tmp_path / "judge.gpt-6-sol.answers.json").read_text())
    assert set(saved["answers"]) == {"item-0", "item-1", "item-2"}


class InventedModel:
    """Answer from the invented generated text: it says whether it is the same item."""

    calls = 1
    instructions = "Same item?"

    def __init__(self, method: Method) -> None:
        self.model = method.id
        if method.group == "judge":
            self.calls = JUDGE_CALLS

    def answer(self, text: str) -> float | bool:
        same = "same" in text.split("Generated")[1]
        if self.calls > 1:
            return same
        return 0.9 if same else 0.1


def _invented_source(method: Method, env: Mapping[str, str]) -> InventedModel:
    if method.id == "decision.jev":
        raise Unavailable("TYPESAFE_API_KEY is not set.")
    return InventedModel(method)


def _annotations(folder: Path) -> Path:
    """Write a queue with labels over three runs, two pairings per run and level."""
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
    queue_path = folder / "similarity-pairs.queue.json"
    folder.mkdir(parents=True)
    queue_path.write_text(
        AnnotationQueue(check="similarity_pairs", items=items).model_dump_json()
    )
    for item in items:
        save_label(
            queue_path,
            item_id=item.id,
            annotator="annotator-1",
            answers={"same_item": item.id.endswith(".same")},
        )
    return folder


def test_the_command_prints_the_tables_and_exits_1_when_a_method_is_not_scored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(matching_benchmark, "source_for", _invented_source)
    monkeypatch.setattr(matching_benchmark, "load_env", lambda: None)
    monkeypatch.setenv("COLUMNS", "250")
    annotations = _annotations(tmp_path / "annotations")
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

    assert result.exit_code == 1, result.output
    output = result.output
    assert "18 pairings have a label that every annotator agrees on" in output
    for title in (
        "Matching errors by level",
        "Matching errors by run",
        "Cut-offs fitted without the held-out run",
        "Judges whose 3 calls differ",
        "Methods not scored",
        "Agreement",
    ):
        assert title in output
    assert "Majority of the three judges" in output
    assert "TYPESAFE_API_KEY is not set." in output
    assert "A false match is a pairing that the method decides is a match" in output
    assert sorted(path.name for path in cache.iterdir()) == [
        f"{method.id}.answers.json"
        for method in sorted(METHODS, key=lambda method: method.id)
        if method.id not in {"embedding-threshold", "decision.jev", "judges.majority"}
    ]
