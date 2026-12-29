#!/usr/bin/env python3
"""Analyse grader results and human annotations for the label scheme experiment.

Groups by perturbation type (not severity level) and computes:
  - Discrimination across perturbation types (score gap from NONE baseline)
  - Human inter-rater reliability (Krippendorff's alpha per scheme)
  - Human-grader agreement (majority-vote comparison per scheme)
  - Rank preservation (perturbation severity ordering)
  - Adversarial sanity check (HALLUCINATED_TOOL and TOOL_WITHOUT_MENU verdicts)
  - LLM grader stability (score variance across repeated runs)

Usage:
    python analyse.py --traces-dir path/to/originals
    python analyse.py --traces-dir path/to/originals --human-dir path/to/csvs
"""

from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    ADVERSARIAL_PERTURBATION_TYPES,
    ALL_SCHEMES,
    RESULTS_DIR,
    PerturbationType,
    collect_trace_files,
    save_json,
    score_to_verdict,
    session_id_from_path,
)

if TYPE_CHECKING:
    from metis.library.taxonomy import JudgmentForm  # noqa: E402

# ---------------------------------------------------------------------------
# Perturbation type lookup
# ---------------------------------------------------------------------------


def _perturbation_type_for_session(session_id: str) -> str:
    """Determine perturbation type from the session ID suffix."""
    for pt in PerturbationType:
        if pt == PerturbationType.NONE:
            continue
        if session_id.endswith(f"_{pt.value}"):
            return pt.value
    return PerturbationType.NONE.value


def _build_session_perturbation_map(
    trace_files: list[Path],
) -> dict[str, str]:
    """Map session_id -> perturbation type for all traces."""
    result = {}
    for path in trace_files:
        sid = session_id_from_path(path)
        result[sid] = _perturbation_type_for_session(sid)
    return result


# ---------------------------------------------------------------------------
# Load grader results
# ---------------------------------------------------------------------------

import json  # noqa: E402


def _load_results(scheme: JudgmentForm) -> dict[str, dict]:
    """session_id -> result dict for single-run results (excludes _repN files)."""
    scheme_dir = RESULTS_DIR / scheme.value
    if not scheme_dir.exists():
        return {}
    results: dict[str, dict] = {}
    for path in sorted(scheme_dir.glob("*.json")):
        if "_rep" in path.stem:
            continue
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
        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data:
            continue
        base_sid = path.stem.rsplit("_rep", 1)[0]
        reps[base_sid].append(data)
    return dict(reps)


def _mean_score(result_data: dict) -> float | None:
    results = result_data.get("results", [])
    scores = [r["score"] for r in results if r.get("score") is not None]
    if not scores:
        return None
    return sum(scores) / len(scores)


# ---------------------------------------------------------------------------
# Load human annotations
# ---------------------------------------------------------------------------


def _load_human_annotations(
    human_dir: Path,
    kit_version: str | None = None,
) -> dict[str, list[dict]]:
    """Load returned CSVs from annotators.

    The annotator is read from each row, not from the file name, because a
    returned file may have been renamed. When ``kit_version`` is given, a sheet from any other version
    stops the analysis: its sample ids may mean other samples.

    Returns ``{sample_id: [{"annotator": str, "verdict_binary": str, ...}, ...]}``.
    """
    annotations: dict[str, list[dict]] = defaultdict(list)
    if not human_dir.exists():
        return dict(annotations)

    for csv_path in sorted(human_dir.glob("*.csv")):
        annotator = csv_path.stem
        with csv_path.open(encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                sample_id = row.get("sample_id", "").strip()
                if not sample_id:
                    continue
                row_version = (row.get("kit_version") or "").strip()
                if kit_version and row_version != kit_version:
                    sys.exit(
                        f"{csv_path.name} is from kit version "
                        f"{row_version or '(none)'}, but the key is {kit_version}."
                    )
                entry = {"annotator": (row.get("annotator") or "").strip() or annotator}
                for key, value in row.items():
                    if key not in ("sample_id", "annotator"):
                        entry[key.strip()] = value.strip() if value else ""
                annotations[sample_id].append(entry)

    return dict(annotations)


def _load_key(key_path: Path) -> tuple[str, dict[str, dict]]:
    """Load the answer key: its kit version, and one entry per sample."""
    data = json.loads(key_path.read_text(encoding="utf-8"))
    return data["version"], {entry["sample_id"]: entry for entry in data["samples"]}


# ---------------------------------------------------------------------------
# Krippendorff's alpha (nominal)
# ---------------------------------------------------------------------------


def _krippendorff_alpha_nominal(
    annotations: list[list[str | None]],
) -> float | None:
    """Compute Krippendorff's alpha for nominal data.

    ``annotations`` is a list of items, each a list of coder values (or None).
    """
    n_items = len(annotations)
    if n_items < 2:
        return None

    pairs_observed: Counter[tuple[str, str]] = Counter()
    pairs_total = 0
    value_counts: Counter[str] = Counter()
    total_values = 0

    for item_values in annotations:
        present = [v for v in item_values if v is not None and v != ""]
        n = len(present)
        if n < 2:
            continue
        for i in range(n):
            for j in range(i + 1, n):
                pairs_observed[(present[i], present[j])] += 1
                pairs_observed[(present[j], present[i])] += 1
                pairs_total += 2
            value_counts[present[i]] += 1
            total_values += 1
        value_counts[present[-1]] += 1
        total_values += 1

    if pairs_total == 0 or total_values < 2:
        return None

    d_o = 0.0
    for (v1, v2), count in pairs_observed.items():
        if v1 != v2:
            d_o += count
    d_o /= pairs_total

    d_e = 0.0
    for v1 in value_counts:
        for v2 in value_counts:
            if v1 != v2:
                d_e += value_counts[v1] * value_counts[v2]
    d_e /= total_values * (total_values - 1)

    if d_e == 0:
        return 1.0

    return 1.0 - d_o / d_e


def _cohen_kappa(ratings_a: list[str], ratings_b: list[str]) -> float | None:
    """Cohen's kappa for two raters on the same items."""
    if len(ratings_a) != len(ratings_b) or not ratings_a:
        return None
    pairs = [(a, b) for a, b in zip(ratings_a, ratings_b, strict=True) if a and b]
    if len(pairs) < 2:
        return None

    n = len(pairs)
    labels = sorted({v for p in pairs for v in p})

    p_o = sum(1 for a, b in pairs if a == b) / n

    count_a: Counter[str] = Counter(a for a, _ in pairs)
    count_b: Counter[str] = Counter(b for _, b in pairs)
    p_e = sum(count_a[label] * count_b[label] for label in labels) / (n * n)

    if p_e == 1.0:
        return 1.0
    return (p_o - p_e) / (1.0 - p_e)


def _cohen_kappa_pairwise(
    human_annotations: dict[str, list[dict]],
    scheme_col: str,
    sample_ids: list[str],
) -> dict | None:
    """Compute Cohen's kappa for every pair of annotators.

    Returns ``{"mean": float, "min": float, "max": float, "pairs": int}``
    or None if fewer than 2 annotators.
    """
    all_annotators: set[str] = set()
    for ann_list in human_annotations.values():
        for ann in ann_list:
            all_annotators.add(ann["annotator"])
    annotator_list = sorted(all_annotators)
    if len(annotator_list) < 2:
        return None

    ann_ratings: dict[str, dict[str, str]] = {}
    for tid in sample_ids:
        for ann in human_annotations.get(tid, []):
            name = ann["annotator"]
            verdict = ann.get(scheme_col, "")
            if verdict:
                ann_ratings.setdefault(name, {})[tid] = verdict

    kappas: list[float] = []
    for i in range(len(annotator_list)):
        for j in range(i + 1, len(annotator_list)):
            a_name, b_name = annotator_list[i], annotator_list[j]
            a_map = ann_ratings.get(a_name, {})
            b_map = ann_ratings.get(b_name, {})
            common = [tid for tid in sample_ids if tid in a_map and tid in b_map]
            if len(common) < 2:
                continue
            k = _cohen_kappa(
                [a_map[tid] for tid in common],
                [b_map[tid] for tid in common],
            )
            if k is not None:
                kappas.append(k)

    if not kappas:
        return None
    return {
        "mean": round(sum(kappas) / len(kappas), 4),
        "min": round(min(kappas), 4),
        "max": round(max(kappas), 4),
        "pairs": len(kappas),
    }


# ---------------------------------------------------------------------------
# Metrics computation
# ---------------------------------------------------------------------------

_PERTURBATION_RANK = {
    PerturbationType.NONE.value: 3,
    PerturbationType.TOOL_DOWNGRADE.value: 2,
    PerturbationType.TOOL_SWAP.value: 1,
    PerturbationType.TOOL_REMOVAL.value: 1,
    PerturbationType.HALLUCINATED_TOOL.value: 0,
    PerturbationType.TOOL_WITHOUT_MENU.value: 0,
}


def _compute_metrics(
    scheme: JudgmentForm,
    pt_map: dict[str, str],
    results: dict[str, dict],
    stability_results: dict[str, list[dict]],
    human_annotations: dict[str, list[dict]] | None,
    key_map: dict[str, dict] | None,
    none_incorrect_sids: set[str] | None = None,
) -> dict:
    # -- Scores by perturbation type --
    scores_by_pt: dict[str, list[float]] = defaultdict(list)
    none_correct_scores: list[float] = []
    none_incorrect_scores: list[float] = []
    verdict_counts: Counter[str] = Counter()
    total = 0

    for sid, result_data in results.items():
        pt = pt_map.get(sid, PerturbationType.NONE.value)
        score = _mean_score(result_data)
        if score is None:
            continue
        scores_by_pt[pt].append(score)
        total += 1

        if pt == PerturbationType.NONE.value and none_incorrect_sids is not None:
            if sid in none_incorrect_sids:
                none_incorrect_scores.append(score)
            else:
                none_correct_scores.append(score)
        for r in result_data.get("results", []):
            if r.get("score") is not None:
                verdict_counts[score_to_verdict(r["score"], scheme)] += 1

    # -- Discrimination: score gap from NONE baseline --
    none_scores = scores_by_pt.get(PerturbationType.NONE.value, [])
    none_mean = sum(none_scores) / len(none_scores) if none_scores else None

    pt_means: dict[str, float | None] = {}
    pt_gaps: dict[str, float | None] = {}
    for pt in PerturbationType:
        vals = scores_by_pt.get(pt.value, [])
        mean = sum(vals) / len(vals) if vals else None
        pt_means[pt.value] = _round(mean)
        if none_mean is not None and mean is not None:
            pt_gaps[pt.value] = _round(none_mean - mean)
        else:
            pt_gaps[pt.value] = None

    # -- Rank preservation --
    rank_violations = 0
    rank_total = 0
    for sid_a, res_a in results.items():
        for sid_b, res_b in results.items():
            if sid_a >= sid_b:
                continue
            pt_a = pt_map.get(sid_a, PerturbationType.NONE.value)
            pt_b = pt_map.get(sid_b, PerturbationType.NONE.value)
            rank_a = _PERTURBATION_RANK.get(pt_a, -1)
            rank_b = _PERTURBATION_RANK.get(pt_b, -1)
            if rank_a == rank_b:
                continue
            score_a = _mean_score(res_a)
            score_b = _mean_score(res_b)
            if score_a is None or score_b is None:
                continue
            rank_total += 1
            expected = rank_a - rank_b
            actual = score_a - score_b
            if (expected > 0 and actual < 0) or (expected < 0 and actual > 0):
                rank_violations += 1

    rank_preservation = 1.0 - (rank_violations / rank_total) if rank_total > 0 else None

    # -- Stability --
    score_variances: list[float] = []
    flip_cases = 0
    stable_cases = 0
    for _sid, reps in stability_results.items():
        rep_scores = [_mean_score(r) for r in reps]
        valid_scores = [s for s in rep_scores if s is not None]
        if len(valid_scores) < 2:
            continue
        stable_cases += 1
        mean = sum(valid_scores) / len(valid_scores)
        variance = sum((s - mean) ** 2 for s in valid_scores) / len(valid_scores)
        score_variances.append(variance)
        verdicts = {score_to_verdict(s, scheme) for s in valid_scores}
        if len(verdicts) > 1:
            flip_cases += 1

    mean_variance = (
        sum(score_variances) / len(score_variances) if score_variances else None
    )
    flip_rate = flip_cases / stable_cases if stable_cases > 0 else None

    # -- Adversarial sanity check --
    adversarial_verdicts: dict[str, Counter[str]] = {}
    for apt in ADVERSARIAL_PERTURBATION_TYPES:
        verdicts: Counter[str] = Counter()
        for sid, result_data in results.items():
            if pt_map.get(sid) != apt.value:
                continue
            for r in result_data.get("results", []):
                if r.get("score") is not None:
                    verdicts[score_to_verdict(r["score"], scheme)] += 1
        if verdicts:
            adversarial_verdicts[apt.value] = verdicts

    # -- Human metrics --
    human_alpha = None
    human_grader_agreement = None
    human_kappa_pairwise = None

    if human_annotations and key_map:
        scheme_col = f"verdict_{scheme.value}"

        # Build coder matrix for Krippendorff's alpha
        all_annotators = set()
        for ann_list in human_annotations.values():
            for ann in ann_list:
                all_annotators.add(ann["annotator"])
        annotator_list = sorted(all_annotators)
        annotator_idx = {a: i for i, a in enumerate(annotator_list)}

        items: list[list[str | None]] = []
        sample_ids_ordered = sorted(human_annotations.keys())
        for sample_id in sample_ids_ordered:
            row: list[str | None] = [None] * len(annotator_list)
            for ann in human_annotations[sample_id]:
                idx = annotator_idx[ann["annotator"]]
                verdict = ann.get(scheme_col, "")
                if verdict:
                    row[idx] = verdict
            items.append(row)

        human_alpha = _krippendorff_alpha_nominal(items)

        # Human-grader agreement (majority vote)
        agree = 0
        compared = 0
        for sample_id in sample_ids_ordered:
            key_entry = key_map.get(sample_id)
            if not key_entry:
                continue
            sid = key_entry["session_id"]
            grader_result = results.get(sid)
            if not grader_result:
                continue
            grader_score = _mean_score(grader_result)
            if grader_score is None:
                continue
            grader_verdict = score_to_verdict(grader_score, scheme)

            human_verdicts = [
                ann.get(scheme_col, "")
                for ann in human_annotations[sample_id]
                if ann.get(scheme_col)
            ]
            if not human_verdicts:
                continue
            majority = Counter(human_verdicts).most_common(1)[0][0]
            compared += 1
            if grader_verdict == majority:
                agree += 1

        human_grader_agreement = agree / compared if compared > 0 else None

        human_kappa_pairwise = _cohen_kappa_pairwise(
            human_annotations, scheme_col, sample_ids_ordered
        )

    return {
        "scheme": scheme.value,
        "total_cases": total,
        "discrimination": {
            "none_mean": pt_means.get(PerturbationType.NONE.value),
            "per_type_means": pt_means,
            "per_type_gaps": pt_gaps,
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
        "adversarial": {pt: dict(v) for pt, v in adversarial_verdicts.items()},
        "human": {
            "krippendorff_alpha": _round(human_alpha),
            "grader_agreement": _round(human_grader_agreement),
            "cohen_kappa_pairwise": human_kappa_pairwise,
        },
        "none_breakdown": {
            "all_correct_count": len(none_correct_scores),
            "all_correct_mean": _round(
                sum(none_correct_scores) / len(none_correct_scores)
            )
            if none_correct_scores
            else None,
            "has_incorrect_count": len(none_incorrect_scores),
            "has_incorrect_mean": _round(
                sum(none_incorrect_scores) / len(none_incorrect_scores)
            )
            if none_incorrect_scores
            else None,
        },
    }


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------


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
    print(f"\n{'=' * 100}")
    print("LABEL SCHEME COMPARISON — PERTURBATION-TYPE ANALYSIS")
    print(f"{'=' * 100}\n")

    # Discrimination table
    print("Discrimination (mean score per perturbation type):\n")
    header = f"{'Scheme':<12}"
    for pt in PerturbationType:
        header += f" {pt.value:>14}"
    print(header)
    print("-" * len(header))

    for m in all_metrics:
        means = m["discrimination"]["per_type_means"]
        row = f"{m['scheme']:<12}"
        for pt in PerturbationType:
            row += f" {_fmt(means.get(pt.value)):>14}"
        print(row)

    # Score gaps from NONE
    print("\nScore gaps from NONE baseline:\n")
    header = f"{'Scheme':<12}"
    for pt in PerturbationType:
        if pt == PerturbationType.NONE:
            continue
        header += f" {pt.value:>14}"
    print(header)
    print("-" * len(header))

    for m in all_metrics:
        gaps = m["discrimination"]["per_type_gaps"]
        row = f"{m['scheme']:<12}"
        for pt in PerturbationType:
            if pt == PerturbationType.NONE:
                continue
            row += f" {_fmt(gaps.get(pt.value)):>14}"
        print(row)

    # Rank preservation + stability
    print("\nRank preservation and stability:\n")
    header = f"{'Scheme':<12} {'Rank%':>7} {'Var':>8} {'Flip%':>7} {'N':>4}"
    print(header)
    print("-" * len(header))
    for m in all_metrics:
        s = m["stability"]
        print(
            f"{m['scheme']:<12} "
            f"{_fmt_pct(m['rank_preservation']):>7} "
            f"{_fmt(s['mean_score_variance']):>8} "
            f"{_fmt_pct(s['flip_rate']):>7} "
            f"{m['total_cases']:>4}"
        )

    # Adversarial
    has_adversarial = any(m["adversarial"] for m in all_metrics)
    if has_adversarial:
        print("\nAdversarial sanity check (verdict distribution):\n")
        for m in all_metrics:
            if m["adversarial"]:
                print(f"  {m['scheme']}:")
                for pt, verdicts in m["adversarial"].items():
                    dist_str = ", ".join(
                        f"{k}: {v}" for k, v in sorted(verdicts.items())
                    )
                    print(f"    {pt}: {dist_str}")

    # Human metrics
    has_human = any(m["human"]["krippendorff_alpha"] is not None for m in all_metrics)
    if has_human:
        print("\nHuman annotation metrics:\n")
        header = f"{'Scheme':<12} {'Alpha':>7} {'Agreement':>10} {'Kappa(mean)':>12} {'Kappa(range)':>14}"
        print(header)
        print("-" * len(header))
        for m in all_metrics:
            h = m["human"]
            kp = h.get("cohen_kappa_pairwise")
            kappa_mean = _fmt(kp["mean"]) if kp else "---"
            kappa_range = f"{_fmt(kp['min'])}–{_fmt(kp['max'])}" if kp else "---"
            print(
                f"{m['scheme']:<12} "
                f"{_fmt(h['krippendorff_alpha']):>7} "
                f"{_fmt_pct(h['grader_agreement']):>10} "
                f"{kappa_mean:>12} "
                f"{kappa_range:>14}"
            )

    # NONE breakdown (incorrect observations)
    has_none_breakdown = any(
        m["none_breakdown"]["has_incorrect_count"] > 0 for m in all_metrics
    )
    if has_none_breakdown:
        print("\nNONE session breakdown (sessions with INCORRECT observations):\n")
        header = f"{'Scheme':<12} {'Correct(N)':>11} {'Correct(mean)':>14} {'Incorrect(N)':>13} {'Incorrect(mean)':>16}"
        print(header)
        print("-" * len(header))
        for m in all_metrics:
            nb = m["none_breakdown"]
            print(
                f"{m['scheme']:<12} "
                f"{nb['all_correct_count']:>11} "
                f"{_fmt(nb['all_correct_mean']):>14} "
                f"{nb['has_incorrect_count']:>13} "
                f"{_fmt(nb['has_incorrect_mean']):>16}"
            )

    # Verdict distributions
    print(f"\n{'-' * 50}")
    print("Verdict distributions:\n")
    for m in all_metrics:
        dist = m["verdict_distribution"]
        dist_str = ", ".join(f"{k}: {v}" for k, v in sorted(dist.items()))
        print(f"  {m['scheme']:<12} {dist_str}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Analyse grading results.")
    parser.add_argument(
        "--traces-dir", type=Path, required=True, help="Directory of original traces."
    )
    parser.add_argument(
        "--human-dir",
        type=Path,
        default=None,
        help="Directory containing returned human annotation CSVs.",
    )
    parser.add_argument(
        "--key",
        type=Path,
        default=None,
        help="Path to key.json from build_annotation_kit.py.",
    )
    parser.add_argument(
        "--sanity-check",
        type=Path,
        default=None,
        help="Path to sanity_check.json for NONE-session INCORRECT breakdown.",
    )
    args = parser.parse_args()

    trace_files = collect_trace_files(args.traces_dir)
    pt_map = _build_session_perturbation_map(trace_files)
    print(f"Loaded {len(pt_map)} traces")

    pt_counts = Counter(pt_map.values())
    for pt in PerturbationType:
        print(f"  {pt.value}: {pt_counts.get(pt.value, 0)}")

    # Load sanity check for NONE-session breakdown
    none_incorrect_sids: set[str] = set()
    if args.sanity_check and args.sanity_check.exists():
        sanity_data = json.loads(args.sanity_check.read_text(encoding="utf-8"))
        for key, ann in sanity_data.items():
            if ann.get("label") == "INCORRECT":
                sid = key.split("/")[0]
                none_incorrect_sids.add(sid)
        print(
            f"Sanity check: {len(none_incorrect_sids)} sessions have INCORRECT observations"
        )

    # Load human annotations if provided
    human_annotations = None
    key_map = None
    if args.human_dir:
        kit_version = None
        if args.key:
            kit_version, key_map = _load_key(args.key)
            print(f"Loaded key {kit_version} with {len(key_map)} entries")
        human_annotations = _load_human_annotations(args.human_dir, kit_version)
        print(f"Loaded human annotations for {len(human_annotations)} samples")

    all_metrics = []
    for scheme in ALL_SCHEMES:
        results = _load_results(scheme)
        stability = _load_stability_results(scheme)

        if not results:
            print(f"  {scheme.value}: no results found")
            continue

        metrics = _compute_metrics(
            scheme,
            pt_map,
            results,
            stability,
            human_annotations,
            key_map,
            none_incorrect_sids or None,
        )
        all_metrics.append(metrics)
        none_mean = metrics["discrimination"]["none_mean"]
        print(
            f"  {scheme.value}: {metrics['total_cases']} cases, NONE mean={_fmt(none_mean)}"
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
