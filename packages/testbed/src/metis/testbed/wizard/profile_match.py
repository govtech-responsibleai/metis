"""Profile recall and Profile precision of a run, as the matcher decides.

A pairing of the scorer is a match when the matcher decides that its two items
are the same item. A run without a matcher reports no Profile recall and no
Profile precision, and says why.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rich.table import Table

from metis.core.console import console
from metis.testbed.wizard.contracts import ProfileMatch

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from metis.testbed.wizard.contracts import (
        CaseResult,
        EvaluationRecord,
        ItemMatch,
        LevelScore,
        Matcher,
    )

PROFILE_LEVELS = {
    "features": "Feature",
    "behaviours": "Expected Behaviour",
    "criteria": "Criterion",
}

NO_MATCHER = (
    "The run has no matcher file. Save one with: metis-testbed check matcher select."
)
NOT_REPORTED = "Profile recall and Profile precision are not reported."


def pairing_key(case_id: str, level: str, match: ItemMatch) -> str:
    """Return the key of one pairing of a run."""
    return ".".join([case_id, level, match.reference_id, match.generated_id])


def at_cutoff(cutoff: float) -> Callable[[ItemMatch], bool]:
    """Return the decision of the embedding threshold: the similarity at the cut-off."""
    return lambda match: match.similarity >= cutoff


def profile_match(
    level: LevelScore, is_match: Callable[[ItemMatch], bool]
) -> ProfileMatch:
    """Count the pairings of one level that are a match."""
    matched = sum(is_match(match) for match in level.matches)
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


def apply_decisions(
    results: list[CaseResult], decisions: Mapping[str, bool]
) -> dict[str, ProfileMatch]:
    """Give each scored Test Case its Profile match, and return the pooled one.

    `decisions` has the decision of the matcher for each pairing, by its key.
    """
    scored = [result for result in results if result.scores is not None]
    if not scored:
        return {}
    for result in scored:
        result.profile_match = {
            level: profile_match(
                getattr(result.scores, level),
                lambda match, case=result.case_id, level=level: decisions[
                    pairing_key(case, level, match)
                ],
            )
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


def _no_profile_match(record: EvaluationRecord) -> str:
    return f"{record.no_profile_match or NO_MATCHER} {NOT_REPORTED}"


def _decides(matcher: Matcher) -> str:
    """Return how the matcher decides, in one sentence."""
    named = f"the method `{matcher.method}` with the prompt `{matcher.prompt}`"
    if matcher.cutoff is None:
        return f"A pairing of the scorer is a match when {named} decides that it is."
    return (
        f"A pairing of the scorer is a match when the score of {named} is at or "
        f"above the cut-off {matcher.cutoff:.3f}."
    )


def _selected(matcher: Matcher) -> str:
    return (
        f"The matcher was selected on {matcher.labelled_pairings} labelled pairings "
        f"of `{matcher.queue}`. Its held-out agreement with the person is "
        f"{matcher.agreement:.1%}."
    )


def render_profile_match(
    record: EvaluationRecord, value: Callable[[float | None], str]
) -> list[str]:
    """Return the section of the run report, as Markdown lines."""
    lines = ["## Profile recall and Profile precision", ""]
    matcher = record.matcher
    if matcher is None:
        return [*lines, _no_profile_match(record), ""]
    headings = [
        f"{title} {measure}"
        for title in PROFILE_LEVELS.values()
        for measure in ("recall", "precision")
    ]
    return [
        *lines,
        _decides(matcher),
        "",
        _selected(matcher),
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
    matcher = record.matcher
    if matcher is None:
        console.print(_no_profile_match(record), markup=False)
        return
    table = Table(title="Profile recall and Profile precision")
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
    console.print(_decides(matcher), markup=False)
    console.print(_selected(matcher), markup=False)


__all__ = [
    "NO_MATCHER",
    "NOT_REPORTED",
    "PROFILE_LEVELS",
    "apply_decisions",
    "at_cutoff",
    "pairing_key",
    "pooled_profile_match",
    "print_profile_match",
    "profile_match",
    "profile_match_rows",
    "render_profile_match",
]
