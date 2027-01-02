#!/usr/bin/env python3
"""Analyse grader results and human annotations for the label scheme experiment.

Each sample is one choice in one trace file: a broken copy's changed choice, or
the same choice in the original. The samples are the ones the annotation kit
holds, read from the approved drafts, and the grader's answer for a sample is its
result for that choice alone.

Groups the samples by perturbation type (not severity level) and computes:
  - Discrimination across perturbation types (score gap from NONE baseline)
  - Human inter-rater reliability (Krippendorff's alpha per scheme)
  - Human-grader agreement (majority-vote comparison per scheme)
  - Rank preservation (perturbation severity ordering)
  - LLM grader stability (score variance across repeated runs)

Usage:
    python analyse.py
    python analyse.py --human-dir path/to/csvs --key kits/<version>/key.json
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
    ALL_SCHEMES,
    DRAFTS_DIR,
    RESULTS_DIR,
    PerturbationType,
    save_json,
    score_to_verdict,
)

if TYPE_CHECKING:
    from collections.abc import Sequence
    from typing import Any

    from metis.library.taxonomy import JudgmentForm  # noqa: E402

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


def _choice_score(result_data: dict, observation_id: str) -> float | None:
    """The grader's score for one choice in a graded trace file.

    Grading judges every choice in a file and labels each result
    ``turn:N/observation:<id>``. A sample is one choice, so it takes that
    choice's result and never an average over the file, which would mix in
    choices the annotators were not asked about.
    """
    suffix = f"/observation:{observation_id}"
    for r in result_data.get("results", []):
        if (r.get("scope") or "").endswith(suffix) and r.get("score") is not None:
            return r["score"]
    return None


# ---------------------------------------------------------------------------
# Load human annotations
# ---------------------------------------------------------------------------


def _load_human_annotations(
    human_dir: Path,
    kit_version: str | None = None,
) -> dict[str, list[dict]]:
    """Load returned CSVs from annotators.

    The annotator is read from each row, not from the file name, because a
    returned file may have been renamed. Two sheets from one annotator stop
    the analysis. When ``kit_version`` is given, a sheet from any other version
    stops the analysis: its sample ids may mean other samples.

    Returns ``{sample_id: [{"annotator": str, "verdict_binary": str, ...}, ...]}``.
    """
    annotations: dict[str, list[dict]] = defaultdict(list)
    if not human_dir.exists():
        return dict(annotations)
    # Every annotator has one kit and gives a name, so one name in two sheets
    # is either an older backup or two people with the same name. Either way
    # their answers would be merged into one annotator's.
    sheet_of: dict[str, str] = {}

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
                first_sheet = sheet_of.setdefault(entry["annotator"], csv_path.name)
                if first_sheet != csv_path.name:
                    sys.exit(
                        f"{first_sheet} and {csv_path.name} are both from "
                        f"{entry['annotator']}. Keep one sheet per person: remove an "
                        "older backup, or ask two people who share a name to use "
                        "different names."
                    )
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
    annotations: Sequence[Sequence[str | None]],
) -> float | None:
    """Compute Krippendorff's alpha for nominal data.

    ``annotations`` is a list of items, each a list of coder values (or None).
    Items with fewer than two values are left out, as the method requires.
    Within an item of m values, each ordered pair of values from different
    coders adds 1/(m-1) to the coincidence matrix, so every value counts once.
    """
    coincidences: defaultdict[tuple[str, str], float] = defaultdict(float)
    for item_values in annotations:
        present = [v for v in item_values if v is not None and v != ""]
        m = len(present)
        if m < 2:
            continue
        for i, v1 in enumerate(present):
            for j, v2 in enumerate(present):
                if i != j:
                    coincidences[(v1, v2)] += 1 / (m - 1)

    value_totals: defaultdict[str, float] = defaultdict(float)
    for (v1, _v2), weight in coincidences.items():
        value_totals[v1] += weight
    n = sum(value_totals.values())
    if n < 2:
        return None

    observed = sum(w for (v1, v2), w in coincidences.items() if v1 != v2) / n
    expected = sum(
        value_totals[v1] * value_totals[v2]
        for v1 in value_totals
        for v2 in value_totals
        if v1 != v2
    ) / (n * (n - 1))
    if expected == 0:
        return 1.0
    return 1.0 - observed / expected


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
}


def _sample_key(sample: dict[str, Any]) -> str:
    return f"{sample['session_id']}/{sample['observation_id']}"


def _compute_metrics(
    scheme: JudgmentForm,
    samples: list[dict[str, Any]],
    results: dict[str, dict],
    stability_results: dict[str, list[dict]],
    human_annotations: dict[str, list[dict]] | None,
    key_map: dict[str, dict] | None,
    incorrect_choices: set[str] | None = None,
) -> dict:
    """The measures for one scale.

    ``samples`` names each sample by the trace file it is in (``session_id``),
    its choice (``observation_id``) and its ``perturbation_type``.
    ``incorrect_choices`` holds the original choices the sanity check marked
    INCORRECT, as ``<session_id>/<observation_id>``.
    """
    # -- The grader's score for each sample --
    scored: list[tuple[dict[str, Any], float]] = []
    samples_without_result: list[str] = []
    for sample in samples:
        result_data = results.get(sample["session_id"])
        score = (
            _choice_score(result_data, sample["observation_id"])
            if result_data
            else None
        )
        if score is None:
            samples_without_result.append(_sample_key(sample))
        else:
            scored.append((sample, score))
    sample_files = {sample["session_id"] for sample in samples}
    results_not_in_samples = sorted(set(results) - sample_files)

    scores_by_pt: dict[str, list[float]] = defaultdict(list)
    none_correct_scores: list[float] = []
    none_incorrect_scores: list[float] = []
    verdict_counts: Counter[str] = Counter()
    for sample, score in scored:
        pt = sample["perturbation_type"]
        scores_by_pt[pt].append(score)
        verdict_counts[score_to_verdict(score, scheme)] += 1
        if pt == PerturbationType.NONE.value and incorrect_choices is not None:
            if _sample_key(sample) in incorrect_choices:
                none_incorrect_scores.append(score)
            else:
                none_correct_scores.append(score)
    total = len(scored)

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
    for i, (sample_a, score_a) in enumerate(scored):
        for sample_b, score_b in scored[i + 1 :]:
            rank_a = _PERTURBATION_RANK.get(sample_a["perturbation_type"], -1)
            rank_b = _PERTURBATION_RANK.get(sample_b["perturbation_type"], -1)
            if rank_a == rank_b:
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
    for sample in samples:
        reps = stability_results.get(sample["session_id"], [])
        rep_scores = [_choice_score(r, sample["observation_id"]) for r in reps]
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
            grader_score = _choice_score(grader_result, key_entry["observation_id"])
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
        "samples_without_result": samples_without_result,
        "results_not_in_samples": results_not_in_samples,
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


def _samples(key_map: dict[str, dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The samples to analyse: the key's when one is given, so the grader is
    measured on exactly what the annotators saw, and otherwise the ones the kit
    builds from the approved drafts."""
    if key_map is not None:
        return list(key_map.values())
    from build_annotation_kit import _plan_pages

    return _plan_pages(DRAFTS_DIR / "drafts.json")


def _warn_about_mismatches(metrics: dict[str, Any]) -> None:
    """Name the samples with no result and the results that are not samples, so
    neither changes a measure without anyone noticing."""
    missing = metrics["samples_without_result"]
    if missing:
        print(
            f"    WARNING: {len(missing)} samples have no scored result, "
            f"for example {missing[0]}. Run grade.py again."
        )
    extra = metrics["results_not_in_samples"]
    if extra:
        print(
            f"    Ignored {len(extra)} result files that are not samples, "
            f"for example {extra[0]}."
        )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Analyse grading results.")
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
        help="Path to key.json from build_annotation_kit.py. Its samples are the "
        "ones analysed; without it, the samples come from the approved drafts.",
    )
    parser.add_argument(
        "--sanity-check",
        type=Path,
        default=None,
        help="Path to sanity_check.json, to report original choices marked "
        "INCORRECT apart from the rest.",
    )
    args = parser.parse_args()

    # Load human annotations if provided
    human_annotations = None
    key_map = None
    kit_version = None
    if args.key:
        kit_version, key_map = _load_key(args.key)
        print(f"Loaded key {kit_version} with {len(key_map)} entries")
    if args.human_dir:
        human_annotations = _load_human_annotations(args.human_dir, kit_version)
        print(f"Loaded human annotations for {len(human_annotations)} samples")

    samples = _samples(key_map)
    print(f"Analysing {len(samples)} samples")
    sample_counts = Counter(sample["perturbation_type"] for sample in samples)
    for pt in PerturbationType:
        print(f"  {pt.value}: {sample_counts.get(pt.value, 0)}")

    incorrect_choices: set[str] = set()
    if args.sanity_check and args.sanity_check.exists():
        sanity_data = json.loads(args.sanity_check.read_text(encoding="utf-8"))
        incorrect_choices = {
            key for key, ann in sanity_data.items() if ann.get("label") == "INCORRECT"
        }
        print(f"Sanity check: {len(incorrect_choices)} choices are marked INCORRECT")

    all_metrics = []
    for scheme in ALL_SCHEMES:
        results = _load_results(scheme)
        stability = _load_stability_results(scheme)

        if not results:
            print(f"  {scheme.value}: no results found")
            continue

        metrics = _compute_metrics(
            scheme,
            samples,
            results,
            stability,
            human_annotations,
            key_map,
            incorrect_choices or None,
        )
        all_metrics.append(metrics)
        none_mean = metrics["discrimination"]["none_mean"]
        print(
            f"  {scheme.value}: {metrics['total_cases']} cases, NONE mean={_fmt(none_mean)}"
        )
        _warn_about_mismatches(metrics)

    if not all_metrics:
        print("No results to analyse. Run grade.py first.")
        sys.exit(1)

    _print_summary(all_metrics)

    out_path = RESULTS_DIR / "analysis.json"
    save_json(out_path, all_metrics)
    print(f"\nFull metrics saved to {out_path}")


if __name__ == "__main__":
    main()
