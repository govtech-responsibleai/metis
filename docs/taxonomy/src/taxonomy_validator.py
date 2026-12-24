"""Validate taxonomy.yaml against the JSON Schema and run semantic checks."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, ValidationError

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TAXONOMY_PATH = PROJECT_ROOT / "data" / "taxonomy.yaml"
SCHEMA_PATH = PROJECT_ROOT / "schemas" / "taxonomy_schema.json"
PROPOSALS_PATH = PROJECT_ROOT / "data" / "taxonomy_proposals.yaml"

EXPECTED_ATTRIBUTE_COUNT = 140

# Known typos: misspelled -> correct
KNOWN_TYPOS: dict[str, str] = {
    "irrevsersible": "irreversible",
    "priviliage": "privilege",
    "environemnt": "environment",
}

URL_PATTERN = re.compile(r"^https?://")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _load_json(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _is_title_case(text: str) -> bool:
    """Return True if every word starts with an uppercase letter (Title Case)."""
    words = text.split()
    if not words:
        return False
    return all(w[0].isupper() for w in words if w)


def _is_lower_case(text: str) -> bool:
    return text == text.lower()


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------

def validate_schema(taxonomy: dict, schema: dict) -> list[str]:
    """Validate taxonomy against JSON Schema and return list of error messages."""
    validator = Draft202012Validator(schema)
    errors: list[str] = []
    for error in sorted(validator.iter_errors(taxonomy), key=lambda e: list(e.absolute_path)):
        path = " -> ".join(str(p) for p in error.absolute_path) or "(root)"
        errors.append(f"[SCHEMA] {path}: {error.message}")
    return errors


# ---------------------------------------------------------------------------
# Semantic checks
# ---------------------------------------------------------------------------

def check_duplicate_ids(taxonomy: dict) -> list[str]:
    """Check for duplicate IDs across all levels."""
    all_ids: list[str] = []
    for dim in taxonomy["dimensions"]:
        all_ids.append(dim["id"])
        for sub in dim["sub_dimensions"]:
            all_ids.append(sub["id"])
            for attr in sub["attributes"]:
                all_ids.append(attr["id"])

    counts = Counter(all_ids)
    duplicates = [id_ for id_, count in counts.items() if count > 1]
    return [f"[DUPLICATE_ID] ID '{d}' appears {counts[d]} times" for d in duplicates]


def check_duplicate_names_within_subdimension(taxonomy: dict) -> list[str]:
    """Check for duplicate attribute names within the same sub-dimension."""
    issues: list[str] = []
    for dim in taxonomy["dimensions"]:
        for sub in dim["sub_dimensions"]:
            names = [attr["name"] for attr in sub["attributes"]]
            counts = Counter(names)
            for name, count in counts.items():
                if count > 1:
                    issues.append(
                        f"[DUPLICATE_NAME] '{name}' appears {count} times "
                        f"in {sub['id']} ({sub['name']})"
                    )
    return issues


def check_cross_dimension_name_overlaps(taxonomy: dict) -> list[str]:
    """Flag attribute names that appear in more than one dimension (warning, not error)."""
    name_to_dims: dict[str, set[str]] = defaultdict(set)
    for dim in taxonomy["dimensions"]:
        for sub in dim["sub_dimensions"]:
            for attr in sub["attributes"]:
                name_to_dims[attr["name"].lower()].add(dim["name"])

    warnings: list[str] = []
    for name, dims in sorted(name_to_dims.items()):
        if len(dims) > 1:
            dims_str = ", ".join(sorted(dims))
            warnings.append(
                f"[CROSS_DIM_OVERLAP] Attribute name '{name}' appears in: {dims_str}"
            )
    return warnings


def check_missing_definitions(taxonomy: dict) -> list[str]:
    """Check for missing or empty definitions at any level."""
    issues: list[str] = []
    for dim in taxonomy["dimensions"]:
        if not dim.get("definition", "").strip():
            issues.append(f"[MISSING_DEF] Dimension {dim['id']} has empty definition")
        for sub in dim["sub_dimensions"]:
            if not sub.get("definition", "").strip():
                issues.append(f"[MISSING_DEF] Sub-dimension {sub['id']} has empty definition")
            for attr in sub["attributes"]:
                if not attr.get("definition", "").strip():
                    issues.append(f"[MISSING_DEF] Attribute {attr['id']} has empty definition")
    return issues


def check_malformed_references(taxonomy: dict) -> list[str]:
    """Check for reference URLs that don't match https?://."""
    issues: list[str] = []
    for dim in taxonomy["dimensions"]:
        for sub in dim["sub_dimensions"]:
            for attr in sub["attributes"]:
                for ref in attr.get("references", []):
                    if not URL_PATTERN.match(ref):
                        issues.append(
                            f"[BAD_REF] Attribute {attr['id']}: "
                            f"malformed reference '{ref}'"
                        )
    return issues


def check_hierarchy_count(taxonomy: dict) -> list[str]:
    """Verify total attribute count matches the expected 140."""
    total = sum(
        len(sub["attributes"])
        for dim in taxonomy["dimensions"]
        for sub in dim["sub_dimensions"]
    )
    if total != EXPECTED_ATTRIBUTE_COUNT:
        return [
            f"[COUNT] Expected {EXPECTED_ATTRIBUTE_COUNT} total attributes, "
            f"found {total}"
        ]
    return []


def check_casing_inconsistency(taxonomy: dict) -> list[str]:
    """Detect sub-dimension name casing inconsistencies."""
    issues: list[str] = []
    for dim in taxonomy["dimensions"]:
        sub_names = [sub["name"] for sub in dim["sub_dimensions"]]
        title_count = sum(1 for n in sub_names if _is_title_case(n))
        lower_count = sum(1 for n in sub_names if _is_lower_case(n))

        if title_count > 0 and lower_count > 0:
            issues.append(
                f"[CASING] Dimension '{dim['name']}' ({dim['id']}) has mixed casing: "
                f"{title_count} Title Case, {lower_count} lowercase sub-dimension names"
            )
        elif lower_count == len(sub_names) and len(sub_names) > 0:
            # Check if this dimension stands out from others that use Title Case
            other_dims_title = any(
                all(_is_title_case(s["name"]) for s in d["sub_dimensions"])
                for d in taxonomy["dimensions"]
                if d["id"] != dim["id"] and d["sub_dimensions"]
            )
            if other_dims_title:
                for sub in dim["sub_dimensions"]:
                    if _is_lower_case(sub["name"]):
                        issues.append(
                            f"[CASING] Sub-dimension '{sub['name']}' ({sub['id']}) "
                            f"in '{dim['name']}' is lowercase while other dimensions "
                            f"use Title Case"
                        )
    return issues


def check_known_typos(taxonomy: dict) -> list[dict]:
    """Scan all name fields for known typos. Returns list of finding dicts."""
    findings: list[dict] = []
    for dim in taxonomy["dimensions"]:
        for sub in dim["sub_dimensions"]:
            for attr in sub["attributes"]:
                name_lower = attr["name"].lower()
                for typo, correction in KNOWN_TYPOS.items():
                    if typo in name_lower:
                        findings.append({
                            "dimension": dim["name"],
                            "dimension_id": dim["id"],
                            "sub_dimension": sub["name"],
                            "sub_dimension_id": sub["id"],
                            "attribute": attr["name"],
                            "attribute_id": attr["id"],
                            "typo": typo,
                            "correction": correction,
                            "field": "name",
                        })
    return findings


def check_spelling_consistency(taxonomy: dict) -> list[str]:
    """Detect mixed British/American spelling (judgement vs judgment)."""
    british_locs: list[str] = []
    american_locs: list[str] = []

    def _scan(text: str, location: str) -> None:
        lower = text.lower()
        if "judgement" in lower:
            british_locs.append(location)
        if "judgment" in lower and "judgement" not in lower:
            american_locs.append(location)

    for dim in taxonomy["dimensions"]:
        loc_dim = f"{dim['id']} ({dim['name']})"
        _scan(dim["name"], loc_dim)
        _scan(dim["definition"], f"{loc_dim} definition")
        for sub in dim["sub_dimensions"]:
            loc_sub = f"{sub['id']} ({sub['name']})"
            _scan(sub["name"], loc_sub)
            _scan(sub["definition"], f"{loc_sub} definition")
            for attr in sub["attributes"]:
                loc_attr = f"{attr['id']} ({attr['name']})"
                _scan(attr["name"], loc_attr)
                _scan(attr["definition"], f"{loc_attr} definition")

    issues: list[str] = []
    if british_locs and american_locs:
        issues.append(
            f"[SPELLING] Mixed British/American spelling detected: "
            f"'judgement' in {len(british_locs)} locations, "
            f"'judgment' in {len(american_locs)} locations"
        )
        for loc in american_locs[:5]:
            issues.append(f"  American 'judgment': {loc}")
        for loc in british_locs[:5]:
            issues.append(f"  British 'judgement': {loc}")
    return issues


# ---------------------------------------------------------------------------
# Proposal generation
# ---------------------------------------------------------------------------

def generate_proposals(taxonomy: dict, typo_findings: list[dict]) -> list[dict]:
    """Generate taxonomy_proposals.yaml content."""
    proposals: list[dict] = []

    # PROP-001: irrevsersible -> irreversible
    irrev = [f for f in typo_findings if f["typo"] == "irrevsersible"]
    if irrev:
        f = irrev[0]
        proposals.append({
            "id": "PROP-001",
            "type": "typo_fix",
            "location": {
                "dimension": f["dimension"],
                "sub_dimension": f["sub_dimension"],
                "attribute": f["attribute"],
                "attribute_id": f["attribute_id"],
            },
            "current_value": f["attribute"],
            "proposed_value": f["attribute"].replace("irrevsersible", "irreversible"),
            "rationale": "Typo: 'irrevsersible' should be 'irreversible'.",
            "status": "pending",
        })

    # PROP-002: priviliage -> privilege
    priv = [f for f in typo_findings if f["typo"] == "priviliage"]
    if priv:
        f = priv[0]
        proposals.append({
            "id": "PROP-002",
            "type": "typo_fix",
            "location": {
                "dimension": f["dimension"],
                "sub_dimension": f["sub_dimension"],
                "attribute": f["attribute"],
                "attribute_id": f["attribute_id"],
            },
            "current_value": f["attribute"],
            "proposed_value": f["attribute"].replace("priviliage", "privilege"),
            "rationale": "Typo: 'priviliage' should be 'privilege'.",
            "status": "pending",
        })

    # PROP-003: environemnt -> environment (Mechanism > Reference)
    env = [f for f in typo_findings if f["typo"] == "environemnt"]
    if env:
        f = env[0]
        proposals.append({
            "id": "PROP-003",
            "type": "typo_fix",
            "location": {
                "dimension": f["dimension"],
                "sub_dimension": f["sub_dimension"],
                "attribute": f["attribute"],
                "attribute_id": f["attribute_id"],
            },
            "current_value": f["attribute"],
            "proposed_value": f["attribute"].replace("environemnt", "environment"),
            "rationale": "Typo: 'environemnt' should be 'environment'.",
            "status": "pending",
        })

    # PROP-004: Casing normalization for Context sub-dimensions
    ctx_dim = None
    for dim in taxonomy["dimensions"]:
        if dim["id"] == "DIM-CTX":
            ctx_dim = dim
            break
    if ctx_dim:
        lowercase_subs = [
            sub for sub in ctx_dim["sub_dimensions"]
            if _is_lower_case(sub["name"])
        ]
        if lowercase_subs:
            current_names = [sub["name"] for sub in lowercase_subs]
            proposed_names = [sub["name"].title() for sub in lowercase_subs]
            proposals.append({
                "id": "PROP-004",
                "type": "casing_normalization",
                "location": {
                    "dimension": ctx_dim["name"],
                    "sub_dimension": ", ".join(
                        f"{sub['name']} ({sub['id']})" for sub in lowercase_subs
                    ),
                },
                "current_value": current_names,
                "proposed_value": proposed_names,
                "rationale": (
                    "Context sub-dimension names use lowercase while "
                    "all other dimensions use Title Case. Normalizing to Title Case "
                    "for consistency."
                ),
                "status": "pending",
            })

    # PROP-005: Spelling consistency (judgement vs judgment)
    british_locs: list[str] = []
    american_locs: list[str] = []

    def _scan(text: str, location: str) -> None:
        lower = text.lower()
        if "judgement" in lower:
            british_locs.append(location)
        if "judgment" in lower and "judgement" not in lower:
            american_locs.append(location)

    for dim in taxonomy["dimensions"]:
        loc_dim = f"{dim['id']} ({dim['name']})"
        _scan(dim["name"], loc_dim)
        _scan(dim["definition"], f"{loc_dim} definition")
        for sub in dim["sub_dimensions"]:
            loc_sub = f"{sub['id']} ({sub['name']})"
            _scan(sub["name"], loc_sub)
            _scan(sub["definition"], f"{loc_sub} definition")
            for attr in sub["attributes"]:
                loc_attr = f"{attr['id']} ({attr['name']})"
                _scan(attr["name"], loc_attr)
                _scan(attr["definition"], f"{loc_attr} definition")

    if british_locs and american_locs:
        proposals.append({
            "id": "PROP-005",
            "type": "spelling_consistency",
            "location": {
                "dimension": "Multiple (DIM-TGT, DIM-STG, DIM-MCH)",
                "sub_dimension": "Multiple",
            },
            "current_value": (
                f"'judgement' (British) in {len(british_locs)} locations; "
                f"'judgment' (American) in {len(american_locs)} locations"
            ),
            "proposed_value": "Standardize to 'judgement' (British) across all fields",
            "rationale": (
                "Mixed British/American spelling of 'judgement'/'judgment' across "
                "dimension definitions, sub-dimension names, and attribute fields. "
                "British spelling is dominant; standardizing to 'judgement' for consistency."
            ),
            "status": "pending",
        })

    return proposals


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    print("=" * 70)
    print("METIS Taxonomy Validator")
    print("=" * 70)

    # Load files
    print("\nLoading taxonomy and schema...")
    taxonomy = _load_yaml(TAXONOMY_PATH)
    schema = _load_json(SCHEMA_PATH)
    print(f"  Taxonomy: {TAXONOMY_PATH}")
    print(f"  Schema:   {SCHEMA_PATH}")

    all_errors: list[str] = []
    all_warnings: list[str] = []

    # 1. Schema validation
    print("\n--- Schema Validation ---")
    schema_errors = validate_schema(taxonomy, schema)
    if schema_errors:
        all_errors.extend(schema_errors)
        for e in schema_errors:
            print(f"  ERROR: {e}")
    else:
        print("  PASS: taxonomy.yaml conforms to JSON Schema")

    # 2. Semantic checks
    print("\n--- Semantic Checks ---")

    # Duplicate IDs
    dup_ids = check_duplicate_ids(taxonomy)
    all_errors.extend(dup_ids)
    for e in dup_ids:
        print(f"  ERROR: {e}")
    if not dup_ids:
        print("  PASS: No duplicate IDs found")

    # Duplicate names within sub-dimension
    dup_names = check_duplicate_names_within_subdimension(taxonomy)
    all_errors.extend(dup_names)
    for e in dup_names:
        print(f"  ERROR: {e}")
    if not dup_names:
        print("  PASS: No duplicate names within sub-dimensions")

    # Cross-dimension name overlaps (warnings)
    cross_overlaps = check_cross_dimension_name_overlaps(taxonomy)
    all_warnings.extend(cross_overlaps)
    for w in cross_overlaps:
        print(f"  WARN:  {w}")
    if not cross_overlaps:
        print("  PASS: No cross-dimension name overlaps")

    # Missing definitions
    missing_defs = check_missing_definitions(taxonomy)
    all_errors.extend(missing_defs)
    for e in missing_defs:
        print(f"  ERROR: {e}")
    if not missing_defs:
        print("  PASS: All definitions present")

    # Malformed references
    bad_refs = check_malformed_references(taxonomy)
    all_errors.extend(bad_refs)
    for e in bad_refs:
        print(f"  ERROR: {e}")
    if not bad_refs:
        print("  PASS: All reference URLs well-formed")

    # Hierarchy count
    count_issues = check_hierarchy_count(taxonomy)
    all_errors.extend(count_issues)
    for e in count_issues:
        print(f"  ERROR: {e}")
    if not count_issues:
        total = sum(
            len(sub["attributes"])
            for dim in taxonomy["dimensions"]
            for sub in dim["sub_dimensions"]
        )
        print(f"  PASS: Attribute count verified ({total} total)")

    # Casing inconsistency
    casing_issues = check_casing_inconsistency(taxonomy)
    all_warnings.extend(casing_issues)
    for w in casing_issues:
        print(f"  WARN:  {w}")
    if not casing_issues:
        print("  PASS: Casing is consistent")

    # Known typo detection
    typo_findings = check_known_typos(taxonomy)
    for f in typo_findings:
        msg = (
            f"[TYPO] '{f['typo']}' -> '{f['correction']}' in "
            f"{f['attribute_id']} ({f['attribute']})"
        )
        all_warnings.append(msg)
        print(f"  WARN:  {msg}")
    if not typo_findings:
        print("  PASS: No known typos found")

    # Spelling consistency
    spelling_issues = check_spelling_consistency(taxonomy)
    all_warnings.extend(spelling_issues)
    for w in spelling_issues:
        print(f"  WARN:  {w}")
    if not spelling_issues:
        print("  PASS: Spelling is consistent")

    # 3. Generate proposals
    print("\n--- Generating Proposals ---")
    proposals = generate_proposals(taxonomy, typo_findings)

    proposals_doc = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": str(TAXONOMY_PATH.name),
        "proposals": proposals,
    }
    PROPOSALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(PROPOSALS_PATH, "w", encoding="utf-8") as f:
        yaml.dump(
            proposals_doc,
            f,
            default_flow_style=False,
            allow_unicode=True,
            sort_keys=False,
            width=120,
        )

    for p in proposals:
        print(f"  {p['id']}: [{p['type']}] {p.get('rationale', '')[:80]}")
    print(f"\n  Wrote {len(proposals)} proposals to {PROPOSALS_PATH}")

    # 4. Summary
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"  Schema errors:    {len([e for e in all_errors if e.startswith('[SCHEMA]')])}")
    print(f"  Semantic errors:  {len([e for e in all_errors if not e.startswith('[SCHEMA]')])}")
    print(f"  Warnings:         {len(all_warnings)}")
    print(f"  Proposals:        {len(proposals)}")

    if all_errors:
        print("\n  RESULT: FAIL -- errors found")
        return 1
    else:
        print("\n  RESULT: PASS -- no errors (warnings and proposals above)")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
