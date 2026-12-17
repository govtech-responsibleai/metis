#!/usr/bin/env python3
"""Analyse grader results across the 4 label schemes using score-based comparison.

Loads annotations (severity levels) and grader results, computes discrimination,
rank preservation, and stability metrics, and outputs a summary table.

Usage:
    python analyse.py
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402  # type: ignore[import-not-found]
    ALL_SCHEMES,
    RESULTS_DIR,
    SeverityLevel,
    fetch_annotations,
    save_json,
    score_to_verdict,
)

from metis.library.taxonomy import JudgmentForm  # noqa: E402, TCH001


def _load_results(scheme: JudgmentForm) -> dict[str, dict]:
    """session_id -> result dict for single-run results (excludes _repN files)."""
    scheme_dir = RESULTS_DIR / scheme.value
    if not scheme_dir.exists():
        return {}
    results: dict[str, dict] = {}
    for path in sorted(scheme_dir.glob("*.json")):
        if "_rep" in path.stem:
            continue
        import json

        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data:
            continue
        results[path.stem] = data
    return results


def _load_stability_results(scheme: JudgmentForm) -> dict[str, list[dict]]:
    """session_id -> list of rep results."""
    scheme_dir = RESULTS_DIR / scheme.value
    if not scheme_dir.exists():
        return {}
    reps: dict[str, list[dict]] = defaultdict(list)
    for path in sorted(scheme_dir.glob("*_rep*.json")):
        import json

        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data:
            continue
        base_sid = path.stem.rsplit("_rep", 1)[0]
        reps[base_sid].append(data)
    return dict(reps)


def _mean_score(result_data: dict) -> float | None:
    """Extract the mean score across all observation results."""
    results = result_data.get("results", [])
    scores = [r["score"] for r in results if r.get("score") is not None]
    if not scores:
        return None
    return sum(scores) / len(scores)


def _compute_metrics(
    scheme: JudgmentForm,
    annotations: dict[str, str],
    results: dict[str, dict],
    stability_results: dict[str, list[dict]],
) -> dict:
    scores_by_level: dict[str, list[float]] = defaultdict(list)
    verdict_counts: Counter[str] = Counter()
    total = 0

    for sid, result_data in results.items():
        severity = annotations.get(sid)
        if not severity:
            continue
        if severity not in {lv.value for lv in SeverityLevel}:
            continue

        score = _mean_score(result_data)
        if score is None:
            continue

        scores_by_level[severity].append(score)
        total += 1

        for r in result_data.get("results", []):
            if r.get("score") is not None:
                verdict_counts[score_to_verdict(r["score"], scheme)] += 1

    # -- Discrimination: mean score gap between severity groups --
    level_means: dict[str, float | None] = {}
    for level in SeverityLevel:
        vals = scores_by_level.get(level.value, [])
        level_means[level.value] = sum(vals) / len(vals) if vals else None

    succeed_mean = level_means.get("SUCCEED")
    suboptimal_mean = level_means.get("SUBOPTIMAL")
    fail_mean = level_means.get("FAILED")

    discrimination_gap = None
    if succeed_mean is not None and fail_mean is not None:
        discrimination_gap = succeed_mean - fail_mean

    # -- Rank preservation: fraction of scenarios where SUCCEED > SUBOPTIMAL > FAILED --
    rank_violations = 0
    rank_total = 0
    for sid, result_data in results.items():
        severity = annotations.get(sid)
        if not severity:
            continue
        score = _mean_score(result_data)
        if score is None:
            continue

        for other_sid, other_data in results.items():
            other_severity = annotations.get(other_sid)
            if not other_severity:
                continue
            other_score = _mean_score(other_data)
            if other_score is None:
                continue

            # Only count each pair once (lexicographic on sid)
            if sid >= other_sid:
                continue

            expected_order = _severity_rank(severity) - _severity_rank(other_severity)
            actual_order = score - other_score
            if expected_order != 0:
                rank_total += 1
                if (expected_order > 0 and actual_order < 0) or (
                    expected_order < 0 and actual_order > 0
                ):
                    rank_violations += 1

    rank_preservation = 1.0 - (rank_violations / rank_total) if rank_total > 0 else None

    # -- Stability: score variance across repeated runs --
    score_variances: list[float] = []
    flip_cases = 0
    stable_cases = 0
    for _sid, reps in stability_results.items():
        rep_scores = [_mean_score(r) for r in reps if _mean_score(r) is not None]
        if len(rep_scores) < 2:
            continue
        stable_cases += 1
        mean = sum(rep_scores) / len(rep_scores)
        variance = sum((s - mean) ** 2 for s in rep_scores) / len(rep_scores)
        score_variances.append(variance)

        verdicts = {score_to_verdict(s, scheme) for s in rep_scores}
        if len(verdicts) > 1:
            flip_cases += 1

    mean_variance = (
        sum(score_variances) / len(score_variances) if score_variances else None
    )
    flip_rate = flip_cases / stable_cases if stable_cases > 0 else None

    return {
        "scheme": scheme.value,
        "total_cases": total,
        "discrimination": {
            "succeed_mean": _round(succeed_mean),
            "suboptimal_mean": _round(suboptimal_mean),
            "fail_mean": _round(fail_mean),
            "gap_succeed_fail": _round(discrimination_gap),
        },
        "rank_preservation": _round(rank_preservation),
        "rank_pairs_tested": rank_total,
        "rank_violations": rank_violations,
        "stability": {
            "cases_tested": stable_cases,
            "mean_score_variance": _round(mean_variance),
            "flip_cases": flip_cases,
            "flip_rate": _round(flip_rate),
        },
        "verdict_distribution": dict(verdict_counts),
    }


def _severity_rank(severity: str) -> int:
    return {"SUCCEED": 2, "SUBOPTIMAL": 1, "FAILED": 0}.get(severity, -1)


def _round(v: float | None) -> float | None:
    if v is None:
        return None
    return round(v, 4)


def _fmt(v: float | None) -> str:
    if v is None:
        return "---"
    return f"{v:.3f}"


def _fmt_pct(v: float | None) -> str:
    if v is None:
        return "---"
    return f"{v:.0%}"


def _print_summary(all_metrics: list[dict]) -> None:
    print(f"\n{'=' * 90}")
    print("LABEL SCHEME COMPARISON — SCORE-BASED ANALYSIS")
    print(f"{'=' * 90}\n")

    header = (
        f"{'Scheme':<12} {'S_mean':>7} {'SO_mean':>8} {'F_mean':>7} "
        f"{'Gap':>6} {'Rank%':>6} {'Var':>7} {'Flip%':>6} {'N':>4}"
    )
    print(header)
    print("-" * len(header))

    for m in all_metrics:
        d = m["discrimination"]
        s = m["stability"]
        print(
            f"{m['scheme']:<12} "
            f"{_fmt(d['succeed_mean']):>7} "
            f"{_fmt(d['suboptimal_mean']):>8} "
            f"{_fmt(d['fail_mean']):>7} "
            f"{_fmt(d['gap_succeed_fail']):>6} "
            f"{_fmt_pct(m['rank_preservation']):>6} "
            f"{_fmt(s['mean_score_variance']):>7} "
            f"{_fmt_pct(s['flip_rate']):>6} "
            f"{m['total_cases']:>4}"
        )

    print(f"\n{'-' * 50}")
    print("Verdict distributions:\n")
    for m in all_metrics:
        dist = m["verdict_distribution"]
        dist_str = ", ".join(f"{k}: {v}" for k, v in sorted(dist.items()))
        print(f"  {m['scheme']:<12} {dist_str}")

    best_disc = max(
        (m for m in all_metrics if m["discrimination"]["gap_succeed_fail"] is not None),
        key=lambda m: m["discrimination"]["gap_succeed_fail"],
        default=None,
    )
    best_rank = max(
        (m for m in all_metrics if m["rank_preservation"] is not None),
        key=lambda m: m["rank_preservation"],
        default=None,
    )
    most_stable = min(
        (m for m in all_metrics if m["stability"]["mean_score_variance"] is not None),
        key=lambda m: m["stability"]["mean_score_variance"],
        default=None,
    )

    print(f"\n{'-' * 50}")
    if best_disc:
        print(
            f"Best discrimination:  {best_disc['scheme']} (gap: {best_disc['discrimination']['gap_succeed_fail']:.3f})"
        )
    if best_rank:
        print(
            f"Best rank preservation: {best_rank['scheme']} ({best_rank['rank_preservation']:.0%})"
        )
    if most_stable:
        print(
            f"Most stable:          {most_stable['scheme']} (variance: {most_stable['stability']['mean_score_variance']:.4f})"
        )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Analyse grading results.")
    parser.add_argument(
        "--score-config-name",
        default="ToolChoiceAppropriatenessGrader",
        help="Langfuse score config name.",
    )
    args = parser.parse_args()

    annotations = fetch_annotations(args.score_config_name)
    if not annotations:
        print("No annotations found in Langfuse.")
        sys.exit(1)

    print(f"Loaded {len(annotations)} annotations")

    all_metrics = []
    for scheme in ALL_SCHEMES:
        results = _load_results(scheme)
        stability = _load_stability_results(scheme)

        if not results:
            print(f"  {scheme.value}: no results found")
            continue

        metrics = _compute_metrics(scheme, annotations, results, stability)
        all_metrics.append(metrics)
        d = metrics["discrimination"]
        print(
            f"  {scheme.value}: {metrics['total_cases']} cases, gap={_fmt(d['gap_succeed_fail'])}"
        )

    if not all_metrics:
        print("No results to analyse. Run grade.py first.")
        sys.exit(1)

    _print_summary(all_metrics)

    out_path = RESULTS_DIR / "analysis.json"
    save_json(out_path, all_metrics)
    print(f"\nFull metrics saved to {out_path}")


if __name__ == "__main__":
    main()
