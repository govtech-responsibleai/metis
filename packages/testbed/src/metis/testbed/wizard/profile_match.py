"""Profile recall and Profile precision of a run at the similarity threshold.

A pairing of the scorer is a match when the similarity of its two item texts is
at or above the threshold that a person confirmed. A run without a confirmed
threshold reports no Profile recall and no Profile precision.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.table import Table

from metis.core.console import console
from metis.testbed.wizard.contracts import ProfileMatch

if TYPE_CHECKING:
    from collections.abc import Callable

    from metis.testbed.wizard.contracts import (
        CaseResult,
        EvaluationRecord,
        LevelScore,
        SimilarityThreshold,
    )

PROFILE_LEVELS = {
    "features": "Feature",
    "behaviours": "Expected Behaviour",
    "criteria": "Criterion",
}

NO_THRESHOLD = (
    "No confirmed similarity threshold applies to this run, so Profile recall and "
    "Profile precision are not reported. Confirm a threshold for the embedding "
    "model of the run with `metis-testbed check matcher threshold`."
)


def profile_match(level: LevelScore, threshold: float) -> ProfileMatch:
    """Count the pairings of one level that are a match at the threshold."""
    matched = sum(match.similarity >= threshold for match in level.matches)
    return pooled_profile_match(
        [
            ProfileMatch(
                matched=matched,
                reference_count=level.reference_count,
                generated_count=level.generated_count,
            )
        ]
    )


def pooled_profile_match(parts: list[ProfileMatch]) -> ProfileMatch:
    """Add the counts of several Specifications and divide one time."""
    matched = sum(part.matched for part in parts)
    reference_count = sum(part.reference_count for part in parts)
    generated_count = sum(part.generated_count for part in parts)
    return ProfileMatch(
        matched=matched,
        reference_count=reference_count,
        generated_count=generated_count,
        recall=matched / reference_count if reference_count else None,
        precision=matched / generated_count if generated_count else None,
    )


def applicable_threshold(
    threshold: SimilarityThreshold | None, embedding_models: set[str]
) -> SimilarityThreshold | None:
    """Return the threshold when it is valid for the embedding models of a run.

    A threshold is valid only for the embedding model of its labelled pairings.
    """
    if threshold is None or not embedding_models <= {threshold.embedding_model}:
        return None
    return threshold


def apply_threshold(
    results: list[CaseResult], threshold: SimilarityThreshold | None
) -> dict[str, ProfileMatch]:
    """Give each scored Test Case its Profile match, and return the pooled one."""
    scored = [result for result in results if result.scores is not None]
    if threshold is None or not scored:
        return {}
    for result in scored:
        result.profile_match = {
            level: profile_match(getattr(result.scores, level), threshold.value)
            for level in PROFILE_LEVELS
        }
    return {
        level: pooled_profile_match([result.profile_match[level] for result in scored])
        for level in PROFILE_LEVELS
    }


def profile_match_rows(
    record: EvaluationRecord,
) -> list[tuple[str, dict[str, ProfileMatch]]]:
    """Return the Profile match of each Test Case, and then the pooled one."""
    rows = [
        (result.case_id, result.profile_match)
        for result in record.cases
        if result.profile_match
    ]
    if record.profile_match:
        rows.append(("All cases, items pooled", record.profile_match))
    return rows


def render_profile_match(
    record: EvaluationRecord, value: Callable[[float | None], str]
) -> list[str]:
    """Return the section of the run report, as Markdown lines."""
    lines = ["## Profile recall and Profile precision", ""]
    threshold = record.similarity_threshold
    if threshold is None:
        return [*lines, NO_THRESHOLD, ""]
    headings = [
        f"{title} {measure}"
        for title in PROFILE_LEVELS.values()
        for measure in ("recall", "precision")
    ]
    return [
        *lines,
        "A generated item matches a reference item when the scorer pairs them and "
        "the similarity of their texts is at or above the similarity threshold "
        f"{threshold.value:.3f}.",
        "",
        f"A person confirmed the threshold for the embedding model "
        f"`{threshold.embedding_model}` from {threshold.labelled_pairings} labelled "
        f"pairings of `{threshold.queue}`. At the threshold, the count of false "
        f"matches is {threshold.false_matches} and the count of missed matches is "
        f"{threshold.missed_matches}. The error rate of the matching is "
        f"{threshold.error_rate:.3f}.",
        "",
        f"| Test Case | {' | '.join(headings)} |",
        f"|---|{'---:|' * len(headings)}",
        *[
            f"| {title} | "
            + " | ".join(
                value(score)
                for level in PROFILE_LEVELS
                for score in (matches[level].recall, matches[level].precision)
            )
            + " |"
            for title, matches in profile_match_rows(record)
        ],
        "",
    ]


def print_profile_match(
    record: EvaluationRecord, value: Callable[[float | None], str]
) -> None:
    """Print the Profile match of a run, or why the run has none."""
    threshold = record.similarity_threshold
    if threshold is None:
        console.print(NO_THRESHOLD, markup=False)
        return
    table = Table(
        title="Profile recall and Profile precision at the similarity threshold "
        f"{threshold.value:.3f}"
    )
    table.add_column("Test Case", no_wrap=True)
    table.add_column("Level", no_wrap=True)
    for heading in ("Matched", "Reference", "Generated", "Recall", "Precision"):
        table.add_column(heading, justify="right")
    for title, matches in profile_match_rows(record):
        table.add_section()
        for level, level_title in PROFILE_LEVELS.items():
            match = matches[level]
            table.add_row(
                title,
                level_title,
                str(match.matched),
                str(match.reference_count),
                str(match.generated_count),
                value(match.recall),
                value(match.precision),
            )
    console.print(table)
    console.print(
        f"The threshold has an error rate of {threshold.error_rate:.3f} on "
        f"{threshold.labelled_pairings} labelled pairings."
    )


__all__ = [
    "NO_THRESHOLD",
    "PROFILE_LEVELS",
    "applicable_threshold",
    "apply_threshold",
    "pooled_profile_match",
    "print_profile_match",
    "profile_match",
    "profile_match_rows",
    "render_profile_match",
]
