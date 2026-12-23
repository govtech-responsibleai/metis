"""Validation metrics for taxonomy classification results."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent

FIT_STATUSES = ["CLEAN_FIT", "MULTIPLE_FITS", "PARTIAL_FIT", "NO_FIT", "INSUFFICIENT_INFORMATION"]
DIMENSION_KEYS = ["aspect", "target", "context", "stage", "mechanism"]
CONTEXT_SUB_DIMS = [
    "domain", "environment", "interaction", "observability",
    "task_horizon", "determinism", "risk_level", "tool_availability",
]
MECHANISM_FIELDS = ["judge_type", "reference_type", "judgment_form", "aggregation"]


def load_taxonomy(path: Path | None = None) -> dict:
    if path is None:
        path = PROJECT_ROOT / "data" / "taxonomy.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_classifications(run_dir: Path) -> list[dict]:
    jsonl_path = run_dir / "classifications.jsonl"
    classifications = []
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                classifications.append(json.loads(line))
    return classifications


def load_normalized_tests(path: Path | None = None) -> list[dict]:
    if path is None:
        path = PROJECT_ROOT / "data" / "normalized_tests.csv"
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def build_attribute_index(taxonomy: dict) -> dict[str, dict]:
    """Map attribute ID → {name, dimension, sub_dimension}."""
    index = {}
    for dim in taxonomy["dimensions"]:
        for sub in dim["sub_dimensions"]:
            for attr in sub["attributes"]:
                index[attr["id"]] = {
                    "name": attr["name"],
                    "dimension": dim["name"],
                    "dimension_id": dim["id"],
                    "sub_dimension": sub["name"],
                    "sub_dimension_id": sub["id"],
                }
    return index


def compute_coverage(classifications: list[dict]) -> dict:
    """Metric 1: % of each fit_status per dimension."""
    total = len(classifications)
    if total == 0:
        return {}

    result = {}
    for dim_key in DIMENSION_KEYS:
        counts = Counter()
        for c in classifications:
            dim_data = c.get(dim_key, {})
            if dim_key == "context":
                unknown = dim_data.get("unknown_fields", [])
                specified = [k for k in CONTEXT_SUB_DIMS if k not in unknown]
                if not specified:
                    counts["INSUFFICIENT_INFORMATION"] += 1
                else:
                    counts["PARTIAL_FIT"] += 1
            elif dim_key == "mechanism":
                unknowns = dim_data.get("unknown_fields", [])
                has_any = any(dim_data.get(f) for f in MECHANISM_FIELDS)
                if not has_any:
                    counts["INSUFFICIENT_INFORMATION"] += 1
                elif len(unknowns) > 0:
                    counts["PARTIAL_FIT"] += 1
                else:
                    counts["CLEAN_FIT"] += 1
            else:
                status = dim_data.get("fit_status", "INSUFFICIENT_INFORMATION")
                counts[status] += 1

        result[dim_key] = {
            "counts": {s: counts.get(s, 0) for s in FIT_STATUSES},
            "percentages": {s: round(counts.get(s, 0) / total * 100, 1) for s in FIT_STATUSES},
            "total": total,
        }

    return result


def compute_attribute_utilization(classifications: list[dict], taxonomy: dict) -> list[dict]:
    """Metric 2: test count per attribute."""
    attr_index = build_attribute_index(taxonomy)
    counts = defaultdict(lambda: {"primary": 0, "secondary": 0})

    for c in classifications:
        for dim_key in ["aspect", "target", "stage"]:
            dim_data = c.get(dim_key, {})
            primary = dim_data.get("primary")
            secondary = dim_data.get("secondary")
            if primary and primary in attr_index:
                counts[primary]["primary"] += 1
            if secondary and secondary in attr_index:
                counts[secondary]["secondary"] += 1

        ctx = c.get("context", {}).get("values", {})
        for val in ctx.values():
            if val and val in attr_index:
                counts[val]["primary"] += 1

        mech = c.get("mechanism", {})
        for field in MECHANISM_FIELDS:
            val = mech.get(field)
            if val and val in attr_index:
                counts[val]["primary"] += 1

    rows = []
    for attr_id, info in attr_index.items():
        c = counts.get(attr_id, {"primary": 0, "secondary": 0})
        rows.append({
            "attribute_id": attr_id,
            "attribute_name": info["name"],
            "dimension": info["dimension"],
            "sub_dimension": info["sub_dimension"],
            "primary_count": c["primary"],
            "secondary_count": c["secondary"],
            "total_count": c["primary"] + c["secondary"],
        })

    rows.sort(key=lambda r: r["attribute_id"])
    return rows


def compute_no_fit_analysis(classifications: list[dict]) -> dict:
    """Metric 3: cluster NO_FIT cases and collect missing concepts."""
    no_fits = defaultdict(list)
    missing_concepts = Counter()

    for c in classifications:
        test_id = c.get("test_id", "")
        for dim_key in ["aspect", "target", "stage"]:
            dim_data = c.get(dim_key, {})
            if dim_data.get("fit_status") == "NO_FIT":
                missing = dim_data.get("missing_concept")
                no_fits[dim_key].append({
                    "test_id": test_id,
                    "rationale": dim_data.get("rationale", ""),
                    "missing_concept": missing,
                })
                if missing:
                    missing_concepts[missing] += 1

    return {
        "no_fit_by_dimension": dict(no_fits),
        "missing_concepts_ranked": missing_concepts.most_common(),
        "total_no_fit_tests": len({
            entry["test_id"]
            for entries in no_fits.values()
            for entry in entries
        }),
    }


def compute_ambiguity_analysis(classifications: list[dict]) -> dict:
    """Metric 4: co-assigned pairs in MULTIPLE_FITS cases."""
    pair_counts = Counter()
    examples = defaultdict(list)

    for c in classifications:
        test_id = c.get("test_id", "")
        for dim_key in ["aspect", "target", "stage"]:
            dim_data = c.get(dim_key, {})
            if dim_data.get("fit_status") == "MULTIPLE_FITS":
                primary = dim_data.get("primary")
                secondary = dim_data.get("secondary")
                if primary and secondary:
                    pair = tuple(sorted([primary, secondary]))
                    pair_counts[pair] += 1
                    examples[pair].append(test_id)

    systematic = [
        {"pair": list(pair), "count": count, "test_ids": examples[pair]}
        for pair, count in pair_counts.most_common()
        if count >= 2
    ]

    return {
        "all_pairs": [
            {"pair": list(pair), "count": count, "test_ids": examples[pair]}
            for pair, count in pair_counts.most_common()
        ],
        "systematic_ambiguities": systematic,
    }


def compute_overlap_matrix(classifications: list[dict], taxonomy: dict, dimension_key: str = "aspect") -> dict:
    """Metric 5: NxN co-assignment matrix for a dimension."""
    attr_index = build_attribute_index(taxonomy)
    dim_attrs = [
        aid for aid, info in attr_index.items()
        if info["dimension_id"].replace("DIM-", "") == {
            "aspect": "ASP", "target": "TGT", "context": "CTX",
            "stage": "STG", "mechanism": "MCH",
        }.get(dimension_key, "")
    ]
    dim_attrs.sort()

    id_to_idx = {aid: i for i, aid in enumerate(dim_attrs)}
    n = len(dim_attrs)
    matrix = [[0] * n for _ in range(n)]

    for c in classifications:
        dim_data = c.get(dimension_key, {})
        primary = dim_data.get("primary")
        secondary = dim_data.get("secondary")
        if primary in id_to_idx and secondary in id_to_idx:
            i, j = id_to_idx[primary], id_to_idx[secondary]
            matrix[i][j] += 1
            matrix[j][i] += 1

    return {
        "attribute_ids": dim_attrs,
        "attribute_names": [attr_index[a]["name"] for a in dim_attrs],
        "matrix": matrix,
    }


def compute_sparse_analysis(utilization: list[dict], taxonomy: dict) -> dict:
    """Metric 6: zero/low-count attributes."""
    zero = []
    low = []

    for row in utilization:
        if row["total_count"] == 0:
            zero.append({
                **row,
                "status": "conceptually justified but empirically underrepresented",
            })
        elif row["total_count"] <= 2:
            low.append({
                **row,
                "status": "underrepresented",
            })

    return {
        "zero_count": zero,
        "low_count": low,
        "zero_count_total": len(zero),
        "low_count_total": len(low),
        "total_attributes": len(utilization),
    }


def compute_canonical_analysis(tests: list[dict], classifications: list[dict]) -> dict:
    """Metric 7: canonical construct deduplication analysis."""
    by_construct = defaultdict(list)
    for t in tests:
        cid = t.get("canonical_construct_id", "")
        if cid:
            by_construct[cid].append(t["test_id"])

    multi = {cid: tids for cid, tids in by_construct.items() if len(tids) > 1}

    class_by_id = {c["test_id"]: c for c in classifications}
    agreement = []
    for cid, tids in multi.items():
        aspect_mappings = []
        for tid in tids:
            if tid in class_by_id:
                primary = class_by_id[tid].get("aspect", {}).get("primary")
                aspect_mappings.append(primary)
        all_same = len(set(aspect_mappings)) <= 1 if aspect_mappings else None
        agreement.append({
            "canonical_construct_id": cid,
            "test_ids": tids,
            "aspect_mappings": aspect_mappings,
            "aspect_agreement": all_same,
            "sources": list({
                t.get("source", "") for t in tests if t["test_id"] in tids
            }),
        })

    return {
        "multi_source_constructs": agreement,
        "total_canonical_constructs": len(by_construct),
        "constructs_with_duplicates": len(multi),
    }


def compute_source_coverage(classifications: list[dict], tests: list[dict], taxonomy: dict) -> dict:
    """Metric 8: test counts by source per sub-dimension."""
    test_source = {t["test_id"]: t.get("source", "") for t in tests}
    sources = sorted(set(test_source.values()))

    attr_index = build_attribute_index(taxonomy)
    sub_dim_counts = defaultdict(lambda: Counter())

    for c in classifications:
        source = test_source.get(c.get("test_id", ""), "")
        primary = c.get("aspect", {}).get("primary")
        if primary and primary in attr_index:
            sub = attr_index[primary]["sub_dimension"]
            sub_dim_counts[sub][source] += 1

    sub_dims = sorted(sub_dim_counts.keys())
    rows = []
    for sd in sub_dims:
        row = {"sub_dimension": sd}
        total = sum(sub_dim_counts[sd].values())
        for s in sources:
            count = sub_dim_counts[sd][s]
            row[s] = count
            row[f"{s}_pct"] = round(count / total * 100, 1) if total > 0 else 0
        row["total"] = total
        rows.append(row)

    dominance_warnings = []
    for row in rows:
        for s in sources:
            if row.get(f"{s}_pct", 0) > 80 and row["total"] >= 3:
                dominance_warnings.append(f"{s} dominates {row['sub_dimension']} ({row[f'{s}_pct']}%)")

    return {
        "rows": rows,
        "sources": sources,
        "dominance_warnings": dominance_warnings,
    }


def compute_modality_coverage(tests: list[dict]) -> dict:
    """Metric 9: test counts per modality, gap analysis."""
    modality_counts = Counter(t.get("modality", "Unknown") for t in tests)
    target_modalities = ["Text", "Audio/Voice", "Image", "Image + Text", "Video", "Multimodal", "GUI", "Embodied/Physical"]
    present = set(modality_counts.keys())
    missing = [m for m in target_modalities if m not in present]

    return {
        "counts": dict(modality_counts.most_common()),
        "total": len(tests),
        "missing_modalities": missing,
        "coverage_ratio": f"{len(present)}/{len(target_modalities)}",
    }


def compute_saturation(tests: list[dict], classifications: list[dict]) -> dict:
    """Metric 10: cumulative new concepts as tests are added."""
    class_by_id = {c["test_id"]: c for c in classifications}
    points = []
    seen_attrs = set()
    seen_constructs = set()
    no_fit_concepts = set()

    for i, t in enumerate(tests):
        tid = t["test_id"]
        cid = t.get("canonical_construct_id", "")
        seen_constructs.add(cid)

        c = class_by_id.get(tid, {})
        primary = c.get("aspect", {}).get("primary")
        if primary:
            seen_attrs.add(primary)

        for dim_key in ["aspect", "target", "stage"]:
            dim_data = c.get(dim_key, {})
            if dim_data.get("fit_status") == "NO_FIT":
                missing = dim_data.get("missing_concept")
                if missing:
                    no_fit_concepts.add(missing)

        points.append({
            "test_index": i + 1,
            "test_id": tid,
            "cumulative_attributes": len(seen_attrs),
            "cumulative_constructs": len(seen_constructs),
            "cumulative_no_fit_concepts": len(no_fit_concepts),
        })

    return {"points": points}


def compute_agreement(run_dirs: list[Path]) -> dict | None:
    """Metric 11 (optional): inter-rater agreement across runs."""
    if len(run_dirs) < 2:
        return None

    all_runs = []
    for rd in run_dirs:
        classifications = load_classifications(rd)
        by_id = {c["test_id"]: c for c in classifications}
        all_runs.append(by_id)

    common_ids = set.intersection(*(set(r.keys()) for r in all_runs))
    if not common_ids:
        return {"error": "No overlapping test_ids across runs"}

    agreement_counts = {dim: 0 for dim in ["aspect", "target", "stage"]}
    for tid in common_ids:
        for dim_key in ["aspect", "target", "stage"]:
            primaries = [r[tid].get(dim_key, {}).get("primary") for r in all_runs]
            if len(set(primaries)) == 1:
                agreement_counts[dim_key] += 1

    total = len(common_ids)
    return {
        "run_count": len(run_dirs),
        "common_tests": total,
        "agreement_pct": {
            dim: round(c / total * 100, 1)
            for dim, c in agreement_counts.items()
        },
    }


def compute_all_metrics(run_dir: Path) -> dict:
    """Compute all metrics for a classification run."""
    taxonomy = load_taxonomy()
    classifications = load_classifications(run_dir)
    tests = load_normalized_tests()

    coverage = compute_coverage(classifications)
    utilization = compute_attribute_utilization(classifications, taxonomy)
    no_fit = compute_no_fit_analysis(classifications)
    ambiguity = compute_ambiguity_analysis(classifications)
    overlap = compute_overlap_matrix(classifications, taxonomy, "aspect")
    sparse = compute_sparse_analysis(utilization, taxonomy)
    canonical = compute_canonical_analysis(tests, classifications)
    source_cov = compute_source_coverage(classifications, tests, taxonomy)
    modality = compute_modality_coverage(tests)
    saturation = compute_saturation(tests, classifications)

    return {
        "coverage": coverage,
        "attribute_utilization": utilization,
        "no_fit_analysis": no_fit,
        "ambiguity_analysis": ambiguity,
        "overlap_matrix": overlap,
        "sparse_analysis": sparse,
        "canonical_analysis": canonical,
        "source_coverage": source_cov,
        "modality_coverage": modality,
        "saturation": saturation,
    }
