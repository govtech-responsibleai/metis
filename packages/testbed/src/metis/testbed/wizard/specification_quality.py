"""The Specification quality scores of one Specification.

Code computes Coverage, the Coverage efficiency curve, the Distinctness of the Test
Cases, and the Distinctness of the Expected Behaviours. Groundedness and Validated
Coverage also need the verdicts of the Test Case judge. The functions of the scores
are in `metis.wizard.metrics`. A run computes them for the generated Specification
and for the reference, so the two can be compared.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol

from rich.table import Table

from metis.core.console import console
from metis.testbed.wizard.contracts import SpecificationQuality
from metis.wizard.metrics.behaviour_vendi import behaviour_vendi
from metis.wizard.metrics.coverage import coverage
from metis.wizard.metrics.coverage_curve import coverage_curve
from metis.wizard.metrics.distinctness import distinctness
from metis.wizard.metrics.groundedness import groundedness

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from metis.core.specification import Specification
    from metis.testbed.wizard.embeddings import EmbeddingCache
    from metis.testbed.wizard.test_case_judge.verdicts import Verdicts
    from metis.wizard.metrics.vendi import Embeddings

NO_EMBEDDINGS = "The run has no embeddings."
NO_JUDGE = "No Test Case judge is selected."
JUDGED = ("validated_coverage", "groundedness")
"""The scores that need the verdicts of the Test Case judge."""

QUALITY_HEADINGS = (
    "Specification quality",
    "Validated Coverage",
    "Groundedness",
    "Distinctness",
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
    Distinctness scores need the embeddings of their texts. The scores of the Test
    Case judge are not computed until `judged_quality` adds them.
    """
    scores: dict[str, Any] = {}
    not_computed: dict[str, str] = dict.fromkeys(JUDGED, NO_JUDGE)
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


def judged_quality(
    quality: SpecificationQuality,
    specification: Specification,
    verdicts: Verdicts | str,
) -> SpecificationQuality:
    """Add Groundedness and Validated Coverage from the verdicts of the Test Case judge.

    `verdicts` is a reason when the judge could not decide the pairs.
    """
    not_computed = {
        name: reason
        for name, reason in quality.not_computed.items()
        if name not in JUDGED
    }
    if isinstance(verdicts, str):
        not_computed |= dict.fromkeys(JUDGED, verdicts)
        return quality.model_copy(update={"not_computed": not_computed})
    scores: dict[str, Any] = {"groundedness": groundedness(specification, verdicts)}
    accepted = [pair for pair, verdict in verdicts.items() if verdict]
    try:
        scores["validated_coverage"] = coverage(specification, accepted)
    except ValueError as exc:
        not_computed["validated_coverage"] = str(exc)
    return quality.model_copy(update={**scores, "not_computed": not_computed})


def quality_cells(
    quality: SpecificationQuality, value: Callable[[float | None], str]
) -> list[str]:
    """Return the cells of one Specification, in the order of `QUALITY_HEADINGS`."""
    cells = dict.fromkeys(QUALITY_HEADINGS, "not computed")
    if quality.value is not None:
        cells["Specification quality"] = value(quality.value)
    if quality.validated_coverage is not None:
        cells["Validated Coverage"] = value(quality.validated_coverage.score)
    if quality.groundedness is not None:
        cells["Groundedness"] = value(quality.groundedness.value)
    if quality.distinctness is not None:
        cells["Distinctness"] = value(quality.distinctness)
    if quality.coverage is not None:
        cells["Coverage"] = value(quality.coverage.score)
    if quality.coverage_curve is not None:
        cells["Test Cases for 90%"] = (
            f"{quality.coverage_curve.tests_at_90} of "
            f"{len(quality.coverage_curve.points)}"
        )
    tests = quality.test_case_distinctness
    if tests is not None:
        cells["Persona distinctness"] = value(tests.persona.ratio)
        cells["Scenario distinctness"] = value(tests.scenario.ratio)
        cells["Repeated pairs"] = str(len(tests.repeated_pairs))
    behaviours = quality.behaviour_distinctness
    if behaviours is not None:
        cells["Expected Behaviour distinctness"] = value(behaviours.score.ratio)
        pairs = behaviours.most_similar_pairs
        cells["Most alike Expected Behaviours"] = (
            f"{pairs[0].first_id} and {pairs[0].second_id}: {value(pairs[0].similarity)}"
            if pairs
            else "none"
        )
    return list(cells.values())


class CaseQualities(Protocol):
    """The Specification quality of one case: of its generated Specification and of
    its reference."""

    @property
    def case_id(self) -> str: ...

    @property
    def quality(self) -> SpecificationQuality | None: ...

    @property
    def reference_quality(self) -> SpecificationQuality | None: ...


def quality_rows(
    cases: Sequence[CaseQualities],
) -> list[tuple[str, str, SpecificationQuality]]:
    """Return the case, the Specification, and the scores of each scored case."""
    rows: list[tuple[str, str, SpecificationQuality]] = []
    for result in cases:
        for name, quality in (
            ("Generated", result.quality),
            ("Reference", result.reference_quality),
        ):
            if quality is not None:
                rows.append((result.case_id, name, quality))
    return rows


def _reasons(cases: Sequence[CaseQualities]) -> list[str]:
    return [
        f"{case_id}, {specification.lower()}: {name} is not computed. {reason}"
        for case_id, specification, quality in quality_rows(cases)
        for name, reason in quality.not_computed.items()
    ]


QUALITY_NOTE = (
    "Specification quality is the mean of Validated Coverage, Groundedness, and "
    "Distinctness. Validated Coverage counts only the pairs of a Test Case and an "
    "Expected Behaviour that the Test Case judge accepts, and Coverage counts every "
    "pair that a Test Case claims. Groundedness is the share of the Test Cases whose "
    "pairs the judge accepts. Distinctness is the mean of the Test Case "
    "distinctness, which is the mean of the Persona and the Scenario distinctness, "
    "and the Expected Behaviour distinctness. A distinctness is the number of "
    "different items that the items are worth, from a Vendi score, divided by the "
    "number of items. It is 1.0 when all the items differ, and 1 divided by the "
    "number of items when they are all the same. The recommended numbers of Test "
    "Cases are placeholders."
)


def print_specification_quality(
    cases: Sequence[CaseQualities], value: Callable[[float | None], str]
) -> None:
    """Print the Specification quality of each scored case."""
    rows = quality_rows(cases)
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
    for reason in _reasons(cases):
        console.print(reason, markup=False)


def render_specification_quality(
    cases: Sequence[CaseQualities], value: Callable[[float | None], str]
) -> list[str]:
    """Return the Markdown lines of the Specification quality of each scored case."""
    rows = quality_rows(cases)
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
    reasons = _reasons(cases)
    if reasons:
        lines += [*(f"- {reason}" for reason in reasons), ""]
    return lines


__all__ = [
    "CaseQualities",
    "JUDGED",
    "NO_EMBEDDINGS",
    "NO_JUDGE",
    "QUALITY_HEADINGS",
    "QUALITY_NOTE",
    "cache_vectors",
    "judged_quality",
    "print_specification_quality",
    "quality_cells",
    "quality_rows",
    "render_specification_quality",
    "specification_quality",
]
