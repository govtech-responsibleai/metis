"""Select the Test Case judge that decides Groundedness, from the labels of one annotator.

The Test Case judge is one LLM judge of the benchmark with one of its prompts. The
file `annotations/test-case-judge.json` keeps it, with the system message that the
judge reads, so a new file swaps the judge of every later run.

The examples of the few-shot prompt come from all the labels of the annotator, as
the cut-off of a matcher comes from all its labels. The agreement and the kappa of
the file are those of the benchmark, so they are not measured on the labels that
chose the examples.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from metis.testbed.wizard.contracts import SelectedTestCaseJudge
from metis.testbed.wizard.embeddings import save_cache
from metis.testbed.wizard.matching_benchmark import JUDGE_CALLS
from metis.testbed.wizard.matching_benchmark import JudgeModel as GatewayModel
from metis.testbed.wizard.similarity_threshold import ANNOTATIONS
from metis.testbed.wizard.test_case_judge.benchmark import (
    METHOD,
    benchmark_items,
    judge_instructions,
    score_method,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from datetime import datetime
    from pathlib import Path

    from metis.testbed.wizard.annotation import AnnotationQueue
    from metis.testbed.wizard.test_case_judge.benchmark import (
        Answers,
        Method,
        MethodAnswers,
    )

JUDGE_PATH = ANNOTATIONS / "test-case-judge.json"


def judge_method(method_id: str, prompt: str) -> Method:
    """Return the method of one LLM judge that reads `prompt`."""
    method = METHOD.get(method_id)
    if method is None:
        raise ValueError(
            f"{method_id} is not a method of the Test Case judge benchmark."
        )
    if not isinstance(method.kind, GatewayModel):
        judges = ", ".join(
            known.id
            for known in METHOD.values()
            if isinstance(known.kind, GatewayModel)
        )
        raise ValueError(
            f"The Test Case judge is one LLM judge, and {method_id} is not one. "
            f"Select one of: {judges}."
        )
    if prompt not in method.prompts:
        raise ValueError(f"The method {method.id} does not read the prompt {prompt}.")
    return method


def select_judge(
    method_id: str,
    prompt: str,
    queue: AnnotationQueue,
    annotator: str,
    labels: Mapping[str, Answers],
    answers: MethodAnswers,
    *,
    calls: int,
    queue_name: str,
    now: datetime,
) -> SelectedTestCaseJudge:
    """Return the Test Case judge of one method and prompt, from the labels of one annotator.

    `labels` has the answers of the annotator for each pair that it labelled, and
    `answers` has the answers of the method in the benchmark. The judge makes
    `calls` calls for each pair, so the agreement is scored on the first `calls`
    saved calls of each pair.

    Raises ValueError when the method is not one LLM judge, when `calls` is not
    from 1 to the calls of the benchmark, when the annotator labelled no pair, or
    when the benchmark cannot score the method on the labels.
    """
    method = judge_method(method_id, prompt)
    if not 1 <= calls <= JUDGE_CALLS:
        raise ValueError(
            f"The Test Case judge makes from 1 to {JUDGE_CALLS} calls for each "
            f"pair, because the benchmark saved {JUDGE_CALLS}."
        )
    answers = replace(
        answers, calls={key: found[:calls] for key, found in answers.calls.items()}
    )
    assert isinstance(method.kind, GatewayModel)
    items = benchmark_items(queue, {annotator: labels})
    if not items:
        raise ValueError(f"{annotator} labelled no pair of {queue_name}.")
    result = score_method(method, prompt, items, labels, answers, {})
    if result.not_scored or result.acceptance is None:
        raise ValueError(f"The benchmark cannot score {method.id}: {result.not_scored}")
    agreement = result.acceptance.agreement
    assert agreement is not None
    return SelectedTestCaseJudge(
        method=method.id,
        prompt=prompt,
        model=method.kind.model,
        effort=method.kind.effort,
        instructions=judge_instructions(prompt, items, labels),
        calls=calls,
        queue=queue_name,
        annotator=annotator,
        labelled_pairs=len(items),
        agreement=agreement,
        kappa=result.acceptance.kappa,
        selected_at=now,
    )


def write_selected_judge(path: Path, judge: SelectedTestCaseJudge) -> None:
    """Save the Test Case judge, and replace the file in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    save_cache(path, judge)


def read_selected_judge(path: Path) -> SelectedTestCaseJudge | None:
    """Return the saved Test Case judge, or None when no judge is selected."""
    if not path.exists():
        return None
    return SelectedTestCaseJudge.model_validate_json(path.read_text(encoding="utf-8"))


__all__ = [
    "JUDGE_PATH",
    "judge_method",
    "read_selected_judge",
    "select_judge",
    "write_selected_judge",
]
