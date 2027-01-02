"""The verdicts of the selected Test Case judge on the pairs of Specifications.

A pair is one Test Case with one Expected Behaviour that it names. The judge
answers each pair as many times as its file says, the majority of the calls
decides each question, and the judge accepts a pair when it answers yes to
every question.

The answers are saved by the hash of exactly what a call sends, so a pair that
was judged before, with the same judge, makes no call again.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from metis.testbed.wizard.matching_benchmark import JudgeModel as GatewayModel
from metis.testbed.wizard.matching_benchmark import Unavailable
from metis.testbed.wizard.specification_quality import judged_quality
from metis.testbed.wizard.test_case_judge.benchmark import (
    BenchmarkItem,
    DecisionCall,
    JudgeCall,
    Request,
    collect_answers,
    judge_decisions,
    sent_hash,
    source_for,
)
from metis.testbed.wizard.test_case_judge.judge import user_prompt
from metis.testbed.wizard.test_case_judge.pairs import claimed_pairs
from metis.testbed.wizard.test_case_judge.selection import judge_method

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from metis.core.specification import Specification
    from metis.testbed.wizard.contracts import (
        ReasoningEffort,
        SelectedTestCaseJudge,
        SpecificationQuality,
    )
    from metis.testbed.wizard.test_case_judge.benchmark import AnswerSource, Method
    from metis.wizard.metrics.groundedness import TestCasePair

JUDGE_ANSWERS = "test-case-judge-answers"
"""The folder of the saved answers of the Test Case judge, under the results."""

Verdicts = dict["TestCasePair", bool]
"""Whether the judge accepts each pair of one Specification."""


@dataclass(frozen=True)
class _WithCalls:
    """A source that makes the number of calls of the selected judge."""

    source: AnswerSource
    calls: int

    @property
    def model(self) -> str:
        return self.source.model

    @property
    def effort(self) -> ReasoningEffort | None:
        return self.source.effort

    def answer(self, request: Request) -> JudgeCall | DecisionCall:
        return self.source.answer(request)


def judge_specifications(
    judge: SelectedTestCaseJudge,
    specifications: Mapping[str, Specification],
    cache_dir: Path,
    env: Mapping[str, str],
    sources: Callable[[Method, Mapping[str, str]], AnswerSource] | None = None,
) -> dict[str, Verdicts | str]:
    """Return the verdicts of the judge for each Specification, by its name.

    A Specification gets a reason in place of its verdicts when the judge cannot
    decide every one of its pairs. `sources` gives the model of the judge; the
    default calls the model gateway.
    """
    method = judge_method(judge.method, judge.prompt)
    assert isinstance(method.kind, GatewayModel)
    method = replace(
        method, kind=replace(method.kind, model=judge.model, effort=judge.effort)
    )
    try:
        source = _WithCalls((sources or source_for)(method, env), judge.calls)
    except Unavailable as exc:
        reason = f"The Test Case judge cannot call its model: {exc}"
        return dict.fromkeys(specifications, reason)
    pairs: dict[str, list[tuple[TestCasePair, str]]] = {}
    requests: list[Request] = []
    for name, specification in specifications.items():
        pairs[name] = []
        for item in claimed_pairs(name, specification):
            request = Request(
                BenchmarkItem(item, name, None, user_prompt(item)), judge.instructions
            )
            requests.append(request)
            pair = (
                str(item.metadata["test_case"]),
                str(item.metadata["expected_behaviour"]),
            )
            pairs[name].append((pair, sent_hash(source.model, request, source.effort)))
    answers = collect_answers(method, requests, cache_dir, source)
    verdicts: dict[str, Verdicts | str] = {}
    for name, keyed in pairs.items():
        missing = [pair for pair, key in keyed if key not in answers.calls]
        if missing:
            first = answers.failures[0][:240] if answers.failures else "unknown"
            verdicts[name] = (
                f"The Test Case judge has no answer for {len(missing)} of "
                f"{len(keyed)} pairs. The first failure: {first}"
            )
            continue
        verdicts[name] = {
            pair: all(
                judge_decisions(
                    [call for call in answers.calls[key] if isinstance(call, JudgeCall)]
                ).values()
            )
            for pair, key in keyed
        }
    return verdicts


def judge_qualities(
    qualities: Mapping[str, tuple[Specification, SpecificationQuality]],
    judge: SelectedTestCaseJudge,
    cache_dir: Path,
    env: Mapping[str, str],
    sources: Callable[[Method, Mapping[str, str]], AnswerSource] | None = None,
) -> dict[str, SpecificationQuality]:
    """Add the scores of the judge to the quality of each Specification, by its name.

    The judge decides the pairs of all the Specifications in one batch.
    """
    verdicts = judge_specifications(
        judge,
        {name: specification for name, (specification, _) in qualities.items()},
        cache_dir,
        env,
        sources,
    )
    return {
        name: judged_quality(quality, specification, verdicts[name])
        for name, (specification, quality) in qualities.items()
    }


__all__ = ["JUDGE_ANSWERS", "Verdicts", "judge_qualities", "judge_specifications"]
