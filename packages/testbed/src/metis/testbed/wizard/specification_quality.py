"""The Specification quality scores that code computes, for one Specification.

The scores are Coverage, the Coverage efficiency curve, the Distinctness of the
Test Cases, and the Distinctness of the Expected Behaviours. Their functions are in
`metis.wizard.metrics`. A run computes them for the generated Specification and for
the reference, so the two can be compared.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from rich.table import Table

from metis.core.console import console
from metis.testbed.wizard.contracts import SpecificationQuality
from metis.wizard.metrics.behaviour_vendi import behaviour_vendi
from metis.wizard.metrics.coverage import coverage
from metis.wizard.metrics.coverage_curve import coverage_curve
from metis.wizard.metrics.distinctness import distinctness

if TYPE_CHECKING:
    from collections.abc import Callable

    from metis.core.specification import Specification
    from metis.testbed.wizard.contracts import EvaluationRecord
    from metis.testbed.wizard.embeddings import EmbeddingCache
    from metis.wizard.metrics.vendi import Embeddings

NO_EMBEDDINGS = "The run has no embeddings."

QUALITY_HEADINGS = (
    "Coverage",
    "Test Cases for 90%",
    "Persona distinctness",
    "Scenario distinctness",
    "Repeated pairs",
    "Expected Behaviour distinctness",
    "Most alike Expected Behaviours",
)


def cache_vectors(cache: EmbeddingCache) -> dict[str, list[float]]:
    """Return the vector of each text of an embedding cache, by text."""
    return {entry.text: entry.vector for entry in cache.entries.values()}


def specification_quality(
    specification: Specification, embeddings: Embeddings | None
) -> SpecificationQuality:
    """Compute each Specification quality score that code computes.

    A score that cannot be computed is None, and `not_computed` says why. The
    Distinctness scores need the embeddings of their texts.
    """
    scores: dict[str, Any] = {}
    not_computed: dict[str, str] = {}
    try:
        scores["coverage"] = coverage(specification)
        scores["coverage_curve"] = coverage_curve(specification)
    except ValueError as exc:
        not_computed["coverage_curve" if "coverage" in scores else "coverage"] = str(
            exc
        )
    if embeddings is None:
        not_computed["test_case_distinctness"] = NO_EMBEDDINGS
        not_computed["behaviour_distinctness"] = NO_EMBEDDINGS
        return SpecificationQuality(**scores, not_computed=not_computed)
    if specification.tasks:
        scores["test_case_distinctness"] = distinctness(specification, embeddings)
    else:
        not_computed["test_case_distinctness"] = "The Specification has no Test Case."
    if specification.behaviours():
        scores["behaviour_distinctness"] = behaviour_vendi(specification, embeddings)
    else:
        not_computed["behaviour_distinctness"] = (
            "The Specification has no Expected Behaviour."
        )
    return SpecificationQuality(**scores, not_computed=not_computed)


def quality_cells(
    quality: SpecificationQuality, value: Callable[[float | None], str]
) -> list[str]:
    """Return the cells of one Specification, in the order of `QUALITY_HEADINGS`."""
    cells = ["not computed"] * len(QUALITY_HEADINGS)
    if quality.coverage is not None:
        cells[0] = value(quality.coverage.score)
    if quality.coverage_curve is not None:
        cells[1] = (
            f"{quality.coverage_curve.tests_at_90} of "
            f"{len(quality.coverage_curve.points)}"
        )
    tests = quality.test_case_distinctness
    if tests is not None:
        cells[2] = value(tests.persona.ratio)
        cells[3] = value(tests.scenario.ratio)
        cells[4] = str(len(tests.repeated_pairs))
    behaviours = quality.behaviour_distinctness
    if behaviours is not None:
        cells[5] = value(behaviours.score.ratio)
        pairs = behaviours.most_similar_pairs
        cells[6] = (
            f"{pairs[0].first_id} and {pairs[0].second_id}: {value(pairs[0].similarity)}"
            if pairs
            else "none"
        )
    return cells


def quality_rows(
    record: EvaluationRecord,
) -> list[tuple[str, str, SpecificationQuality]]:
    """Return the case, the Specification, and the scores of each scored case."""
    rows: list[tuple[str, str, SpecificationQuality]] = []
    for result in record.cases:
        for name, quality in (
            ("Generated", result.quality),
            ("Reference", result.reference_quality),
        ):
            if quality is not None:
                rows.append((result.case_id, name, quality))
    return rows


def _reasons(record: EvaluationRecord) -> list[str]:
    return [
        f"{case_id}, {specification.lower()}: {name} is not computed. {reason}"
        for case_id, specification, quality in quality_rows(record)
        for name, reason in quality.not_computed.items()
    ]


QUALITY_NOTE = (
    "Coverage counts every Test Case that names an Expected Behaviour, because the "
    "Test Case judge is not applied yet. A distinctness is the number of different "
    "items that the items are worth, from a Vendi score, divided by the number of "
    "items. It is 1.0 when all the items differ, and 1 divided by the number of items "
    "when they are all the same. The recommended numbers of Test Cases are "
    "placeholders."
)


def print_specification_quality(
    record: EvaluationRecord, value: Callable[[float | None], str]
) -> None:
    """Print the Specification quality of each scored case of a run."""
    rows = quality_rows(record)
    if not rows:
        return
    table = Table(title="Specification quality")
    table.add_column("Test Case", no_wrap=True)
    table.add_column("Specification", no_wrap=True)
    for heading in QUALITY_HEADINGS:
        table.add_column(heading, justify="right")
    previous = None
    for case_id, specification, quality in rows:
        if previous is not None and case_id != previous:
            table.add_section()
        previous = case_id
        table.add_row(case_id, specification, *quality_cells(quality, value))
    console.print(table)
    console.print(QUALITY_NOTE, markup=False)
    for reason in _reasons(record):
        console.print(reason, markup=False)


def render_specification_quality(
    record: EvaluationRecord, value: Callable[[float | None], str]
) -> list[str]:
    """Return the Markdown lines of the Specification quality of a run."""
    rows = quality_rows(record)
    if not rows:
        return []
    lines = [
        "## Specification quality",
        "",
        QUALITY_NOTE,
        "",
        f"| Test Case | Specification | {' | '.join(QUALITY_HEADINGS)} |",
        f"|---|---|{'---:|' * len(QUALITY_HEADINGS)}",
    ]
    for case_id, specification, quality in rows:
        lines.append(
            f"| {case_id} | {specification} | "
            f"{' | '.join(quality_cells(quality, value))} |"
        )
    lines.append("")
    reasons = _reasons(record)
    if reasons:
        lines += [*(f"- {reason}" for reason in reasons), ""]
    return lines


__all__ = [
    "NO_EMBEDDINGS",
    "QUALITY_HEADINGS",
    "QUALITY_NOTE",
    "cache_vectors",
    "print_specification_quality",
    "quality_cells",
    "quality_rows",
    "render_specification_quality",
    "specification_quality",
]
