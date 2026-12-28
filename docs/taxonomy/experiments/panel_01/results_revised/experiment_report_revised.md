# Panel Classification Experiment — Corrected Report

Generated: 2026-10-09
Responses included: 68 first-pass + 17 repeats + 1 recovery (from original run); 4 first-pass responses remain missing (Gemini)

## 1. Execution Summary

| Metric | First Pass | Stability Repeats |
|--------|-----------|-------------------|
| Planned | 72 (24 × 3) | 18 (6 × 3) |
| Valid responses | 64 valid + 4 schema-invalid | 17 valid |
| Missing (never received) | 4 (all Gemini) | 1 (Gemini) |
| 3-judge complete cases | 20/24 | 5/6 |
| 2-judge only cases | 4/24 | 1/6 |

**Schema invalidity**: 4 responses have Aspect status "clean" with no attribute_id (Claude: BM-SATL-TW-001, BM-SATL-QA-001, BM-SATL-RF-001; GPT: BM-SATL-TW-002). Their Target, Context, Stage, and Mechanism dimensions are valid and included in analysis for those dimensions. Their Aspect is excluded.

**Missing responses**: 4 Gemini first-pass (BM-SATL-TW-001, BM-SATL-RF-001, BM-MOBW-002, BM-EMBN-001) failed persistently due to gateway connection errors. Recovery attempted; 1 succeeded (BM-SATL-RF-001), 3 remain missing.

## 2. Aspect (DIM-ASP)

| Metric | Value | Denominator | Notes |
|--------|-------|-------------|-------|
| 3-judge valid cases | 18 | 24 planned | 4 have schema-invalid Aspect, 2 missing Gemini |
| 3-judge all-clean cases | 16 | 18 with 3 valid | |
| Attribute agreement (3j clean) | 12 | 16 | 75% |
| Sub-dimension agreement (3j clean) | 15 | 16 | 94% |
| Unanimous clean / planned | 12 | 24 | 50% |

**Status distribution** (across 65 valid Aspect responses): clean 63, composite_metric 1, ambiguous 1.

**Recurring disagreement**: ATT-ASP-FC-01 (task success) vs ATT-ASP-FC-02 (output correctness) — 5 cases (BM-DSWE-001 through 003, BM-SATL-RF-001, BM-SATL-RF-002). Both are within Functional Correctness, so sub-dimension agreement is preserved. The boundary turns on whether the evaluation checks goal achievement (FC-01) or artifact/output correctness against a reference (FC-02).

**Other disagreements**:
- BM-GOR-004: tool selection (AC-03) vs output correctness (FC-02) — cross-sub-dimension split reflecting whether API selection is a competence or correctness judgment.
- BM-SATL-RF-002: composite_metric (Claude) vs FC-01 (Gemini) vs FC-02 (GPT).

## 3. Target (DIM-TGT)

| Metric | Value | Denominator | Notes |
|--------|-------|-------------|-------|
| 3-judge valid cases | 21 | 24 planned | |
| 3-judge all-clean cases | 11 | 21 | 52% clean coverage |
| Attribute agreement (3j clean) | 10 | 11 | 91% when all clean |
| Unanimous clean / planned | 10 | 24 | 42% |

**Status distribution** (across 69 valid Target responses): clean 48, unrepresented 11, ambiguous 7, selection_rule_conflict 2, insufficient_information 1.

Target is the most contested dimension. 11 "unrepresented" flags and 7 "ambiguous" flags out of 69 responses. The 11 unrepresented flags concentrate on cases where judges look for "environment state/task outcome" — which exists in the frozen taxonomy as ATT-TGT-OBJ-07 (environment action), though not all judges identified it. **Note**: the frozen taxonomy v4 has "environment action" under Evaluation Object but no explicit "final environment state" or "task outcome" attribute under Evaluation Object. This is a structural observation about the taxonomy, not a case information gap.

The 2 selection_rule_conflict flags appear on cases where judges found both Object and Scope defensible under the single-choice rule.

## 4. Context (DIM-CTX)

Per-sub-dimension results (3-judge cases only):

| Sub-dimension | 3j cases | 3j all-clean | Clean agree | Status agree |
|---------------|----------|-------------|-------------|--------------|
| domain (custom label) | 21 | 21 | 21* | 21 |
| interaction interface | 21 | 0 | — | 7 |
| environment type | 21 | 12 | 12 | 16 |
| agent configuration | 21 | 17 | 17 | 17 |
| human involvement | 21 | 0 | — | 0 |
| observability | 21 | 0 | — | 18 |
| task horizon | 21 | 1 | 1 | 17 |
| determinism | 21 | 0 | — | 9 |
| risk level | 21 | 5 | 5 | 5 |
| tool availability | 21 | 0 | — | 18 |

*Domain uses custom_value rather than fixed attribute IDs; "agreement" means all judges selected the (custom label) attribute, though custom values vary.

**Key findings**:
- **Human involvement**: 0 clean across any 3-judge set. Judges did NOT unanimously select "none" — they largely flagged insufficient_information or disagreed on whether automated LLM judges constitute human involvement. The prior report's claim of "near-unanimous none" was incorrect.
- **Tool availability**: 0 three-judge clean. Judges mostly flagged insufficient_information rather than selecting "fixed" or "none."
- **Interaction interface**: 0 three-judge clean. The taxonomy has browser, command-line, and API. Cases involving mobile GUI or desktop application interfaces frequently received "unrepresented" status. This is a coverage finding about the taxonomy options, not missing case information.
- **Observability, task horizon, determinism**: High status agreement (judges often agree the information is insufficient) but near-zero clean agreement. These sub-dimensions lack clear thresholds or case descriptions do not contain the needed facts.

## 5. Stage (DIM-STG)

| Metric | Value | Denominator |
|--------|-------|-------------|
| 3-judge cases | 21 | 24 |
| Exact selection-set agreement (3j) | 4 | 21 (19%) |
| Mean pairwise Jaccard (excl shared-empty) | 0.66 | 66 pairs |
| Empty selection sets | 0 | — |
| Lifecycle sub-dim agreement | varies | — |
| Execution mode sub-dim agreement | varies | — |
| Procedure sub-dim agreement | higher | — |

Stage shows the weakest inter-judge agreement. Shared empty selections are excluded from agreement counts (per audit requirements). The primary tension: most judges select "benchmark" (Evaluation Procedure) for all cases. Disagreement centers on whether to additionally select "development" (Lifecycle Stage) or "simulated environment" (Execution Mode). The prompt BOUNDARIES instruction that "benchmark use does not establish lifecycle stage" and "controlled real software does not automatically establish simulation" creates genuine classification difficulty.

## 6. Mechanism (DIM-MCH)

Per-sub-dimension results:

| Sub-dimension | 3j cases | 3j all-clean | Clean agree | Status agree |
|---------------|----------|-------------|-------------|--------------|
| Judge Type | 21 | 12 | 12 | 18 |
| Reference | 21 | 16 | 15 | 17 |
| Judgment Value Type | 21 | 6 | 6 | 14 |
| Judgment Evidence | 21 | 0 | — | 20 |
| Aggregation Method | 21 | 2 | 2 | 15 |
| Decision Rule | 21 | 7 | 7 | 18 |

**Key findings**:
- **Judge Type**: High agreement where evaluator is documented (deep-swe → rule/deterministic; swe-atlas → hybrid/ensemble). Gorilla cases correctly flagged insufficient_information.
- **Reference**: 15/16 clean agreement, but **3 deep-swe cases** have a recurring conflict between expected_output (ATT-MCH-RF-02) and environment_state (ATT-MCH-RF-05). This reflects a genuine ambiguity: the evaluator checks test results (output) against expected pass/fail (environment state after execution). 1 selection_rule_conflict flag.
- **Judgment Evidence**: 0 clean — judges consistently abstained (insufficient_information or not_applicable), correctly reflecting that evaluator output format details are rarely documented.
- **Aggregation**: Low clean agreement. Judges disagree on whether binary graders use "none/single score" or "pass-if-all" aggregation.

## 7. Within-Model Stability

| Model | Selection stability | Stage set stability | Comparable pairs |
|-------|-------------------|--------------------|--------------------|
| GPT-6-astra | 11/12 (92%) | 6/6 (100%) | 6 |
| Claude Opus 5.5 | 10/10 (100%) | 4/5 (80%) | 5 |
| Gemini 3.1 Pro | 10/10 (100%) | 4/5 (80%) | 5 |

Stability measured on Aspect+Target confirmed selections (not justifications) and Stage selection sets. Claude and Gemini each had 1 Stage instability; GPT had 1 Aspect instability (GOR-001: FC-02 ↔ AC-03 — the same boundary that splits cross-provider results).

Denominators differ because some repeats were missing or had schema-invalid dimensions. These denominators are stated explicitly; no model is ranked from this small sample.

## 8. Review Queue Summary

| Queue | Items | Unique Cases |
|-------|-------|-------------|
| Conflicting confirmed labels | 53 | 24 |
| Label vs abstention | 104 | 24 |
| Ambiguous interpretations | 20 | 14 |
| Unrepresented concepts | 28 | 14 |
| Selection-rule conflicts | 7 | 5 |
| Composite metrics | 1 | 1 |
| Insufficient information | 345 | 24 |
| Schema failures | 4 | 4 |
| Unanimous clean (all dims) | 0 | 0 |
| Aspect+Target agreement sample | 4 | 4 |

**Zero cases achieved unanimous clean across all dimensions.** Even the 4 Aspect+Target agreement cases (BM-GOR-001, BM-OSW-002, BM-OSW-004, BM-SATL-QA-002) had Stage or Context disagreements.

**Conflicting labels appear in all 24 cases** — most from Context sub-dimension custom domain values (expected, since judges provide different free-text labels) and Stage selection sets. The 5 substantive Aspect conflicts are the task-success vs output-correctness boundary.

## 9. Corrections from Original Analysis

| Original claim | Correction |
|----------------|------------|
| "58% Aspect agreement" | 75% among 3-judge all-clean (12/16); 50% as proportion of planned (12/24). Original conflated 2-judge and 3-judge counts. |
| "47% Target agreement" | 91% among 3-judge all-clean (10/11); 42% of planned. Most cases lack 3 clean targets. |
| "Near-unanimous none for human involvement" | 0 three-judge clean cases. Judges largely flagged insufficient_information. |
| "High agreement on fixed for tool availability" | 0 three-judge clean. Largely insufficient_information. |
| "Simulated_environment for deep-swe/swe-atlas Stage" | Controlled real-software containers are not simulation. Report now distinguishes controlled execution from simulated task worlds. |
| "p2p tests check for regression robustness" | Software regression checking is not agent robustness measurement. |
| Sub-dimension agreement counted only when attrs differ | Now computed independently: 15/16 for Aspect, covers all 3j clean cases. |
| 2-judge agreement counted as 3/3 | Now separated: 20 three-judge cases, 4 two-judge cases, with explicit denominators. |
| Schema-invalid Aspect counted in clean rate | Now excluded: 4 responses removed from Aspect analysis. |

## 10. Recovery Status

| Target | Status |
|--------|--------|
| 4 missing Gemini first-pass | 1 recovered (BM-SATL-RF-001), 3 remain missing |
| 1 missing Gemini repeat | Not recovered (connection error) |
| 4 schema-invalid retries | Pending (background) |

Recovery attempts are saved in `recovery_attempts/` with timestamps and attempt IDs. The earliest fully valid attempt is used for analysis. Where no valid attempt exists, valid dimensions from the original partial response are included separately.

## 11. Limitations

- Evidence from one panel on 24 cases; not proof of universal taxonomy properties.
- 4 Gemini responses remain missing, reducing 3-judge coverage to 20/24.
- 0 cases achieve unanimous clean across all dimensions — every case has at least one contested or insufficient-information dimension.
- Stability sample is small (5-6 pairs per model); no model ranking is warranted.
- Holdout cases (10) were not queried.
