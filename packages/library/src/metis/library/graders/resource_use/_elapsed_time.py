"""ElapsedTimeGrader: the session completed within a time budget."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from pydantic import Field

from metis.core.grading import GraderResult, GradingOutput
from metis.core.trace_processing import Problem, recorded_turn_elapsed_seconds
from metis.library.grader import Grader, GraderArgs
from metis.library.scope import SCOPE_DEFINITIONS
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


class ElapsedTimeArgs(GraderArgs):
    max_seconds: float = Field(
        gt=0,
        strict=True,
        description="Maximum wall-clock seconds covered by recorded target turns.",
    )
    """The most seconds recorded target turns may take and still pass."""


class ElapsedTimeGrader(Grader[ElapsedTimeArgs]):
    """Recorded target turns completed within the allowed wall-clock time.

    Measures the time covered by recorded target turns, without double-counting
    overlaps. Time between those turns, including simulated-user wait, is excluded.
    """

    args_model = ElapsedTimeArgs
    taxonomy: ClassVar[GraderTaxonomy] = GraderTaxonomy(
        measure=Measure.ELAPSED_TIME,
        scopes=(Scope.SESSION,),
        grader_types=(GraderType.DETERMINISTIC,),
        reference_types=(ReferenceType.POLICY_RULE,),
        judgment_forms=(JudgmentForm.BINARY,),
        evidence_windows=(EvidenceWindow.FULL,),
        aggregations=(Aggregation.NONE_SINGLE_SCORE,),
    )

    async def grade(self, input: GradingInput, llm: LLMSettings) -> GradingOutput:
        selected = SCOPE_DEFINITIONS[self.scope].select(input, self.args)
        if isinstance(selected, Problem):
            return GradingOutput.errored("The session has no traces to measure.")
        elapsed = recorded_turn_elapsed_seconds(input.traces)
        if isinstance(elapsed, Problem):
            return GradingOutput.errored(elapsed.detail)
        budget = self.args.max_seconds
        return GradingOutput(
            results=[
                GraderResult(
                    status="scored",
                    score=1.0 if elapsed <= budget else 0.0,
                    reason=f"Recorded target turns took {elapsed:.1f} second(s) against a budget "
                    f"of {budget:.1f}.",
                    scope="session",
                    measurements={"elapsed_seconds": elapsed},
                )
            ]
        )
