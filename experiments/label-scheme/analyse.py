#!/usr/bin/env python3
"""Analyse grader results across the 4 label schemes.

Loads annotations (L-levels) and grader results, computes comparison metrics,
and outputs a summary table.

Usage:
    python analyse.py
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402  # type: ignore[import-not-found]
    ALL_SCHEMES,
    ANNOTATIONS_DIR,
    L_LEVEL_TO_EXPECTED_VERDICT,
    ORIGINALS_DIR,
    PERTURBED_DIR,
    RESULTS_DIR,
    save_json,
)
from metis.library.taxonomy import JudgmentForm  # noqa: E402


def _load_all_annotations() -> dict[str, str]:
    """session_id → L-level for all test cases (originals + perturbed)."""
    from _shared import fetch_annotations_from_langfuse  # type: ignore[import-not-found]

    levels: dict[str, str] = {}

    langfuse_annotations = fetch_annotations_from_langfuse()
    for session_id, ann in langfuse_annotations.items():
        levels[session_id] = ann["l_level"]

    if not levels:
        for ann_path in ANNOTATIONS_DIR.glob("*.json"):
            ann = json.loads(ann_path.read_text(encoding="utf-8"))
            levels[ann["session_id"]] = ann["l_level"]

    for perturbed_path in sorted(PERTURBED_DIR.glob("*.json")):
        stem = perturbed_path.stem
        parts = stem.rsplit("_", 1)
        if len(parts) == 2 and parts[1] in ("L0", "L1", "L2", "L3"):
            levels[stem] = parts[1]

    return levels


def _load_results(scheme: JudgmentForm) -> dict[str, dict]:
    """session_id → result dict for single-run results (excludes _repN files)."""
    scheme_dir = RESULTS_DIR / scheme.value
    results: dict[str, dict] = {}
    for path in sorted(scheme_dir.glob("*.json")):
        if "_rep" in path.stem:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data:
            continue
        sid = path.stem
        results[sid] = data
    return results


def _load_stability_results(scheme: JudgmentForm) -> dict[str, list[dict]]:
    """session_id → list of rep results."""
    scheme_dir = RESULTS_DIR / scheme.value
    reps: dict[str, list[dict]] = defaultdict(list)
    for path in sorted(scheme_dir.glob("*_rep*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data:
            continue
        base_sid = path.stem.rsplit("_rep", 1)[0]
        reps[base_sid].append(data)
    return dict(reps)


def _primary_outcome(result_data: dict) -> str | None:
    """Extract the primary outcome from a grader result."""
    results = result_data.get("results", [])
    if not results:
        return None
    return results[0].get("outcome")


def _entropy(counts: Counter[str]) -> float:
    total = sum(counts.values())
    if total == 0:
        return 0.0
    probs = [c / total for c in counts.values()]
    return -sum(p * math.log2(p) for p in probs if p > 0)


def _compute_metrics(
    scheme: JudgmentForm,
    annotations: dict[str, str],
    results: dict[str, dict],
    stability_results: dict[str, list[dict]],
) -> dict:
    correct = 0
    total = 0
    per_level_correct: dict[str, int] = defaultdict(int)
    per_level_total: dict[str, int] = defaultdict(int)
    verdict_counts: Counter[str] = Counter()
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for sid, result_data in results.items():
        l_level = annotations.get(sid)
        if not l_level or l_level == "NA":
            continue
        if l_level not in L_LEVEL_TO_EXPECTED_VERDICT:
            continue

        expected = L_LEVEL_TO_EXPECTED_VERDICT[l_level][scheme]
        actual = _primary_outcome(result_data)
        if actual is None:
            continue

        total += 1
        per_level_total[l_level] += 1
        verdict_counts[actual] += 1
        confusion[expected][actual] += 1

        if actual == expected:
            correct += 1
            per_level_correct[l_level] += 1

    accuracy = correct / total if total > 0 else 0.0

    per_level_accuracy = {}
    for level in ["L0", "L1", "L2", "L3"]:
        t = per_level_total.get(level, 0)
        c = per_level_correct.get(level, 0)
        per_level_accuracy[level] = c / t if t > 0 else None

    informativeness = _entropy(verdict_counts)

    flip_cases = 0
    stable_cases = 0
    for sid, reps in stability_results.items():
        outcomes = [_primary_outcome(r) for r in reps if _primary_outcome(r)]
        if len(outcomes) < 2:
            continue
        stable_cases += 1
        if len(set(outcomes)) > 1:
            flip_cases += 1

    flip_rate = flip_cases / stable_cases if stable_cases > 0 else None

    return {
        "scheme": scheme.value,
        "accuracy": round(accuracy, 4),
        "total_cases": total,
        "correct_cases": correct,
        "per_level_accuracy": {
            k: round(v, 4) if v is not None else None
            for k, v in per_level_accuracy.items()
        },
        "verdict_distribution": dict(verdict_counts),
        "informativeness_entropy": round(informativeness, 4),
        "stability": {
            "cases_tested": stable_cases,
            "flip_cases": flip_cases,
            "flip_rate": round(flip_rate, 4) if flip_rate is not None else None,
        },
        "confusion_matrix": {
            expected: dict(actuals)
            for expected, actuals in confusion.items()
        },
    }


def _print_summary(all_metrics: list[dict]) -> None:
    print(f"\n{'=' * 80}")
    print("LABEL SCHEME COMPARISON — SUMMARY")
    print(f"{'=' * 80}\n")

    header = f"{'Scheme':<12} {'Accuracy':>8} {'L0':>6} {'L1':>6} {'L2':>6} {'L3':>6} {'Entropy':>8} {'Flip%':>7} {'N':>4}"
    print(header)
    print("─" * len(header))

    for m in all_metrics:
        pla = m["per_level_accuracy"]
        flip = m["stability"]["flip_rate"]
        print(
            f"{m['scheme']:<12} "
            f"{m['accuracy']:>7.1%} "
            f"{_fmt_pct(pla.get('L0')):>6} "
            f"{_fmt_pct(pla.get('L1')):>6} "
            f"{_fmt_pct(pla.get('L2')):>6} "
            f"{_fmt_pct(pla.get('L3')):>6} "
            f"{m['informativeness_entropy']:>7.3f} "
            f"{_fmt_pct(flip):>7} "
            f"{m['total_cases']:>4}"
        )

    print(f"\n{'─' * 40}")
    print("Verdict distributions:\n")
    for m in all_metrics:
        dist = m["verdict_distribution"]
        dist_str = ", ".join(f"{k}: {v}" for k, v in sorted(dist.items()))
        print(f"  {m['scheme']:<12} {dist_str}")

    best = max(all_metrics, key=lambda m: m["accuracy"])
    most_stable = min(
        (m for m in all_metrics if m["stability"]["flip_rate"] is not None),
        key=lambda m: m["stability"]["flip_rate"],
        default=None,
    )

    print(f"\n{'─' * 40}")
    print(f"Highest accuracy:  {best['scheme']} ({best['accuracy']:.1%})")
    if most_stable:
        print(f"Most stable:       {most_stable['scheme']} (flip rate: {most_stable['stability']['flip_rate']:.1%})")


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:.0%}"


def main() -> None:
    annotations = _load_all_annotations()
    if not annotations:
        print("No annotations found. Run annotate.py first.")
        sys.exit(1)

    print(f"Loaded {len(annotations)} annotations (L-levels)")

    all_metrics = []
    for scheme in ALL_SCHEMES:
        results = _load_results(scheme)
        stability = _load_stability_results(scheme)

        if not results:
            print(f"  {scheme.value}: no results found")
            continue

        metrics = _compute_metrics(scheme, annotations, results, stability)
        all_metrics.append(metrics)
        print(f"  {scheme.value}: {metrics['total_cases']} cases, {metrics['accuracy']:.1%} accuracy")

    if not all_metrics:
        print("No results to analyse. Run grade.py first.")
        sys.exit(1)

    _print_summary(all_metrics)

    out_path = RESULTS_DIR / "analysis.json"
    save_json(out_path, all_metrics)
    print(f"\n✓ Full metrics saved to {out_path}")


if __name__ == "__main__":
    main()
