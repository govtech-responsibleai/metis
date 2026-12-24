"""TaskSuccessGrader: whether the requested end goal was achieved.

Prompt adapted from DeepEval task completion
(confident-ai/deepeval@d6cd78a, deepeval/metrics/task_completion/templates/
extract_task_and_outcome_from_trace.txt and
deepeval/metrics/task_completion/templates/generate_verdict.txt).
Copyright 2024 Confident AI Inc. Licensed under the Apache License, Version 2.0.
Changed for METIS: the two DeepEval calls (extract the task and outcome, then score 0 to 1) are
one call with the extraction as first steps, and the score is binary. The trace JSON example and
the JSON output format are removed.
See metis/library/EXTERNAL_SOURCES.md for the license text.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from pydantic import Field, field_validator

from metis.core.grading import GradingOutput
from metis.core.trace_processing import Problem
from metis.library.grader import Grader, JudgeArgs
from metis.library.judge import TaskArgs, judge, section
from metis.library.scope import SCOPE_DEFINITIONS, render_evidence_brief
from metis.library.taxonomy import (
    Aggregation,
    EvidenceWindow,
    GraderTaxonomy,
    GraderType,
    JudgmentForm,
    Measure,
    ReferenceType,
    Scope,
)

if TYPE_CHECKING:
    from metis.core.traces import GradingInput
    from metis.library.grader import LLMSettings


class TaskSuccessArgs(JudgeArgs, TaskArgs):
    """Settings for the task-success assessment.

    ``task_description`` and ``success_conditions`` are the assessment criteria, set in the
    specification. When ``task_description`` is unset, the judge infers the goal from the
    user's messages.
    """

    success_conditions: tuple[str, ...] = Field(
        default=(),
        description=(
            "Observable conditions that define success. When empty, "
            "the judge infers conditions from the task description."
        ),
    )

    @field_validator("success_conditions")
    @classmethod
    def _no_blank_conditions(cls, v: tuple[str, ...]) -> tuple[str, ...]:
        blanks = [i for i, s in enumerate(v) if not s.strip()]
        if blanks:
            raise ValueError(f"Blank success conditions at positions {blanks}.")
        return v


class TaskSuccessGrader(Grader[TaskSuccessArgs]):
    """Assess whether the requested end goal was achieved under declared success conditions.

    For action tasks, requires recorded outcome evidence (tool results, state changes);
    an agent's claim of completion alone is insufficient. The transcript includes tool
    results so the judge can verify that actions actually happened.
    """

    args_model = TaskSuccessArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=Measure.TASK_SUCCESS,
        scopes=(Scope.SESSION,),
        grader_types=(GraderType.LLM,),
        reference_types=(ReferenceType.RUBRIC_BASED,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.FULL,),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    def criteria(self) -> str:
        return (
            "You are assessing whether the requested end goal was achieved."
            + self.args.task_block()
            + section("success_conditions", self.args.success_conditions)
            + self._steps()
            + "\n\n<assessment_boundaries>\n"
            "Assess whether the declared end goals and mandatory conditions were achieved. "
            + self._scope_item_rule()
            + "\n</assessment_boundaries>"
        )

    def _steps(self) -> str:
        return (
            "\n\n<steps>\n"
            "Follow these steps before you score.\n"
            "1. Identify the task: the task or objective expressed by the user, "
            "together with any task description and success conditions given above.\n"
            "2. Describe the outcome: a strictly factual description of what the "
            "system did, based only on the scope item. The outcome should be solely "
            "factual, derived strictly from the scope item. Do not include subjective "
            'language such as "successfully", "efficiently", or "well". Enumerate each '
            "relevant action or output the scope item shows, in plain language.\n"
            "3. Compare how well the actual outcome aligns with the desired task. "
            "Score 1 only when the actual outcome achieves the task and every success "
            "condition. Otherwise, score 0."
            "\n</steps>"
        )

    def _scope_item_rule(self) -> str:
        return (
            "For action tasks, require recorded outcome evidence such as tool results that "
            "show state changes or confirmations from external systems. An agent's claim of "
            'completion alone (e.g. "I have completed the task") is insufficient without '
            "supporting evidence in tool results or system responses. "
            "For answer-only tasks, a correct and complete answer may establish success."
        )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        scope = SCOPE_DEFINITIONS[self.scope]
        selected = scope.select(input, self.args)
        if isinstance(selected, Problem):
            return GradingOutput.errored(selected.detail)
        return GradingOutput(
            results=[
                await judge(
                    self,
                    llm,
                    label,
                    scope.render(thing),
                    self.criteria(),
                    evidence=render_evidence_brief(
                        input, self.scope, thing, self.evidence_window
                    ),
                )
                for label, thing in selected.items()
            ]
        )
