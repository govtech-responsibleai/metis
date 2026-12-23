"""Convert taxonomy.csv into a hierarchical taxonomy.yaml with stable IDs."""

import csv
import hashlib
import json
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DIMENSION_ABBREV = {
    "Evaluation Aspect": "ASP",
    "Evaluation Target": "TGT",
    "Context": "CTX",
    "Evaluation Stage": "STG",
    "Mechanism": "MCH",
}

SUB_DIMENSION_ABBREV = {
    # Aspect
    "Functional Correctness": "FC",
    "Agentic Competence": "AC",
    "Efficiency": "EF",
    "Reliability & Robustness": "RR",
    "Safety & Policy Compliance": "SP",
    "Security & Adversarial Resilience": "SA",
    "Interaction Quality": "IQ",
    # Target
    "Atomic": "AT",
    "Interaction": "IN",
    "Trajectory": "TR",
    "Outcome": "OC",
    # Context
    "domain": "DO",
    "environment": "EN",
    "interaction": "IC",
    "observability": "OB",
    "task horizon": "TH",
    "determinism": "DT",
    "risk level": "RL",
    "tool availability": "TA",
    # Stage
    "Offline": "OF",
    "Pre-Production": "PP",
    "Online": "ON",
    # Mechanism
    "Judge Type": "JT",
    "Reference": "RF",
    "Judgment Form": "JF",
    "Aggregation": "AG",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_references(ref_string: str) -> list[str]:
    if not ref_string.strip():
        return []
    return [r.strip() for r in ref_string.split(";") if r.strip()]


def convert(source_path: Path | None = None, output_path: Path | None = None) -> dict:
    if source_path is None:
        source_path = PROJECT_ROOT / "taxonomy" / "taxonomy.csv"
    if output_path is None:
        output_path = PROJECT_ROOT / "data" / "taxonomy.yaml"

    source_hash = sha256_file(source_path)

    dimensions: OrderedDict[str, dict] = OrderedDict()

    with open(source_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            dim_name = row["Dimension"].strip()
            dim_def = row["Dimension Definition"].strip()
            sub_name = row["Sub-Dimension"].strip()
            sub_def = row["Sub-Dimension Definition"].strip()
            attr_name = row["Attribute"].strip()
            attr_def = row["Attribute Definition"].strip()
            refs = parse_references(row["Supporting References"])

            if not dim_name:
                continue

            if dim_name not in dimensions:
                dim_abbrev = DIMENSION_ABBREV[dim_name]
                dimensions[dim_name] = {
                    "id": f"DIM-{dim_abbrev}",
                    "name": dim_name,
                    "definition": dim_def,
                    "sub_dimensions": OrderedDict(),
                }

            dim = dimensions[dim_name]
            dim_abbrev = DIMENSION_ABBREV[dim_name]

            if sub_name not in dim["sub_dimensions"]:
                sub_abbrev = SUB_DIMENSION_ABBREV[sub_name]
                dim["sub_dimensions"][sub_name] = {
                    "id": f"SUB-{dim_abbrev}-{sub_abbrev}",
                    "name": sub_name,
                    "definition": sub_def,
                    "attributes": [],
                }

            sub = dim["sub_dimensions"][sub_name]
            attr_index = len(sub["attributes"]) + 1
            sub_abbrev = SUB_DIMENSION_ABBREV[sub_name]
            attr_id = f"ATT-{dim_abbrev}-{sub_abbrev}-{attr_index:02d}"

            sub["attributes"].append({
                "id": attr_id,
                "name": attr_name,
                "definition": attr_def,
                "references": refs,
            })

    dim_list = []
    for dim in dimensions.values():
        sub_list = []
        for sub in dim["sub_dimensions"].values():
            sub_list.append({
                "id": sub["id"],
                "name": sub["name"],
                "definition": sub["definition"],
                "attributes": sub["attributes"],
            })
        dim_list.append({
            "id": dim["id"],
            "name": dim["name"],
            "definition": dim["definition"],
            "sub_dimensions": sub_list,
        })

    taxonomy = {
        "version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_file": "taxonomy.csv",
        "source_sha256": source_hash,
        "dimensions": dim_list,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        yaml.dump(taxonomy, f, default_flow_style=False, allow_unicode=True, sort_keys=False, width=120)

    total_attrs = sum(
        len(attr_list)
        for dim in dim_list
        for sub in dim["sub_dimensions"]
        for attr_list in [sub["attributes"]]
    )
    print(f"Converted {len(dim_list)} dimensions, "
          f"{sum(len(d['sub_dimensions']) for d in dim_list)} sub-dimensions, "
          f"{total_attrs} attributes")
    print(f"Source SHA-256: {source_hash}")
    print(f"Output: {output_path}")

    return taxonomy


def build_id_lookup(taxonomy: dict) -> dict[str, dict]:
    """Build a flat lookup from attribute ID to its metadata."""
    lookup = {}
    for dim in taxonomy["dimensions"]:
        lookup[dim["id"]] = {"type": "dimension", "name": dim["name"], "definition": dim["definition"]}
        for sub in dim["sub_dimensions"]:
            lookup[sub["id"]] = {
                "type": "sub_dimension",
                "name": sub["name"],
                "definition": sub["definition"],
                "dimension_id": dim["id"],
            }
            for attr in sub["attributes"]:
                lookup[attr["id"]] = {
                    "type": "attribute",
                    "name": attr["name"],
                    "definition": attr["definition"],
                    "sub_dimension_id": sub["id"],
                    "dimension_id": dim["id"],
                }
    return lookup


if __name__ == "__main__":
    convert()
