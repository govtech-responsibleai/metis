"""The testbed for the Wizard: runs, scoring against a reference Specification, and reports."""

from metis.testbed.wizard.contracts import (
    EvaluationProgress,
    EvaluationRecord,
    EvaluationRequest,
    InteractionMode,
    VersionComparison,
)
from metis.testbed.wizard.evaluation import compare_versions, run_evaluation

__all__ = [
    "EvaluationProgress",
    "EvaluationRecord",
    "EvaluationRequest",
    "InteractionMode",
    "VersionComparison",
    "compare_versions",
    "run_evaluation",
]
