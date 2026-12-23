# Panel Classification Experiment — Corrected Report

Generated: 2026-10-09
Analysis based on validated response data with explicit denominators and eligibility criteria.

## Experiment Configuration

- **Taxonomy**: taxonomy_v4.csv (SHA-256: 474d1890...688040a5), 137 attributes, 28 sub-dimensions, 5 dimensions
- **Cases**: 24 development split from 34 benchmark-derived evaluation cases
- **Models**: gpt-6-astra (OpenAI), bedrock.claude-opus-5-5 (Anthropic), gemini-3.1-pro-preview (Google)
- **Settings**: temperature=0.0, max_tokens=8192, identical prompt v1

## Response Validity

| Category | Count | Notes |
|----------|-------|-------|
| Valid classifications | 81 | All 5 dimensions valid |
| Schema-invalid (Aspect only) | 4 | Clean-without-attribute; Target/Context/Stage/Mechanism valid in these |
| Request failed | 0 | All files represent attempted responses |
| Missing first-pass | 4 | Gemini: SATL-TW-001, SATL-RF-001, MOBW-002, EMBN-001 |
| Missing repeats | 1 | Gemini: SATL-TW-001 |

**Recovery attempts**: 9 total. 4 schema-invalid retries produced 3 valid + 1 persistent invalid (SATL-QA-001 Claude). 5 missing Gemini attempts produced 1 valid (SATL-RF-001) + 4 persistent connection failures.

**Dimension-level validity**: Only Aspect has invalid fields (4 responses with clean-without-attribute). Target, Context, Stage, and Mechanism are valid in all parsed responses. Valid dimensions from partially invalid responses are retained in per-dimension analysis.

## Aspect (DIM-ASP)

| Metric | Value | Denominator | Criteria |
|--------|-------|-------------|----------|
| 3-judge valid cases | 18 | 24 planned | All 3 models have valid Aspect |
| 2-judge only cases | 5 | 24 planned | Exactly 2 models have valid Aspect |
| 3-judge all-clean | 16 | 18 with 3 judges | All 3 selected clean with valid attribute |
| Attribute agreement (3j clean) | 12 | 16 with 3 clean | All 3 attributes match |
| Sub-dimension agreement (3j clean) | 15 | 16 with 3 clean | All 3 sub-dimensions match |
| Unanimous clean / planned | 12 | 24 planned | 3j agreement on same attribute |

**Status distribution** (across 64 valid Aspect responses): clean 62, composite_metric 1, ambiguous 1.

**Recurring conflict**: ATT-ASP-FC-01 (task success) vs ATT-ASP-FC-02 (output correctness) in 5 cases (BM-DSWE-001/002/003, BM-SATL-RF-001/002). Judges split on whether a test-differential or rubric-based evaluator measures "whether the goal was achieved" or "whether the output artifact is correct." Both are Functional Correctness, so sub-dimension agreement (15/16) is higher than attribute agreement (12/16).

**Cross-sub-dimension split**: BM-GOR-004 — Gemini selected AC-03 (tool selection) while GPT and Claude selected FC-02 (output correctness). Reflects whether API selection is an agentic competence or a correctness judgment.

## Target (DIM-TGT)

| Metric | Value | Denominator | Criteria |
|--------|-------|-------------|----------|
| 3-judge valid cases | 21 | 24 planned | All 3 have valid Target |
| 3-judge all-clean | 11 | 21 with 3 judges | All 3 clean |
| Attribute agreement (3j clean) | 10 | 11 with 3 clean | All 3 attributes match |
| Unanimous clean / planned | 10 | 24 planned | |

**Status distribution** (69 valid responses): clean 48, unrepresented 11, ambiguous 7, selection_rule_conflict 2, insufficient_information 1.

**Critical finding**: 11 "unrepresented" flags across responses. Multiple judges report that the frozen Target taxonomy lacks a clean fit for "final environment state or task outcome evaluated after agent completion." The v4 taxonomy's Evaluation Object sub-dimension includes "artifact", "model decision/generation", "tool execution", "environment action", and "turn" — but not a distinct "environment state/task outcome" attribute. (Note: the earlier taxonomy.yaml used in the initial classification run did include "ATT-TGT-OC-03 environment state/task outcome" under a different sub-dimension structure — v4 reorganized Target into Evaluation Object and Evaluation Scope, and this attribute appears to have been restructured or removed.)

**Object vs Scope under single-choice**: 2 selection_rule_conflict flags where judges reported that both an Object attribute and a Scope attribute independently apply but the single-choice rule prevents selecting both.

## Context (DIM-CTX)

Per sub-dimension (21 cases with 3 valid judges):

| Sub-dimension | 3j all-clean | Clean agree | Status agree | Key finding |
|---------------|-------------|-------------|--------------|-------------|
| domain | 21/21 | 21/21 | 21/21 | All judges select custom-label; domain values vary by case |
| agent configuration | 17/21 | 17/17 | 17/21 | Near-unanimous single-agent when clean |
| environment type | 12/21 | 12/12 | 16/21 | Agreement on physical/filesystem; 9 cases lack 3 clean |
| interaction interface | 0/21 | — | 7/21 | **Zero three-judge clean selections.** Judges report GUI/mobile/browser interfaces as unrepresented — the taxonomy lists browser, command-line, API but not GUI/touchscreen/mobile |
| human involvement | 0/21 | — | 0/21 | **Zero clean, zero status agreement.** Judges disagree on whether "no human during evaluation" maps to "none" or is insufficient_information because the benchmark description doesn't explicitly state human absence |
| observability | 0/21 | — | 18/21 | All non-clean but high status agreement (mostly insufficient_information) |
| task horizon | 1/21 | 1/1 | 17/21 | Near-zero clean; judges cannot confidently assign short/long without thresholds |
| determinism | 0/21 | — | 9/21 | Judges disagree on whether controlled software environments produce deterministic transitions |
| risk level | 5/21 | 5/5 | 5/21 | Low agreement; benchmark tasks are low-consequence but judges split on whether this is stated or inferred |
| tool availability | 0/21 | — | 18/21 | Judges mostly agree on insufficient_information status |

**Corrected from original report**: The original report claimed "near-unanimous none" for human involvement and "high agreement on fixed" for tool availability. Both are incorrect — these sub-dimensions are predominantly insufficient_information, not clean selections.

## Stage (DIM-STG)

| Metric | Value | Denominator | Criteria |
|--------|-------|-------------|----------|
| 3-judge exact set agreement | 4 | 21 with 3 judges | Identical attribute sets |
| Mean pairwise Jaccard | 0.66 | 66 valid pairs | Excluding shared-empty (shared empty ≠ agreement) |
| All-empty selection sets | 0 | 21 | |

Stage is the weakest dimension for agreement. The 4 exact-agreement cases all selected {ATT-STG-EP-01 (benchmark)} as the sole stage attribute. The remaining 17 cases show disagreement on whether to additionally select lifecycle stage (development) or execution mode (simulated environment).

**Per sub-dimension disagreement pattern**: Judges consistently select "benchmark" under Evaluation Procedure. Disagreement centers on Lifecycle Stage (whether being a benchmark implies development stage) and Execution Mode (whether Docker/VM environments qualify as simulated). The BOUNDARIES instruction creates genuine ambiguity here.

## Mechanism (DIM-MCH)

Per sub-dimension (21 cases with 3 valid judges):

| Sub-dimension | 3j all-clean | Clean agree | Status agree | Conflicts |
|---------------|-------------|-------------|--------------|-----------|
| Judge Type | 12/21 | 12/12 | 18/21 | 0 |
| Reference | 16/21 | 15/16 | 17/21 | 1 conflicting |
| Judgment Value Type | 6/21 | 6/6 | 14/21 | 0 |
| Judgment Evidence | 0/21 | — | 20/21 | 0 |
| Aggregation Method | 2/21 | 2/2 | 15/21 | 0 |
| Decision Rule | 7/21 | 7/7 | 18/21 | 0 |

**Judge Type** shows strong agreement — rule/deterministic for test-based evaluators, LLM judge for swe-atlas, hybrid/ensemble for mixed evaluators.

**Reference** has 1 conflicting-clean case and ongoing tension between "expected output" (ATT-MCH-RF-02) and "environment state" (ATT-MCH-RF-05) for cases where tests check code correctness via environment state.

**Judgment Evidence** is universally non-clean — judges cannot determine evidence format from case descriptions.

## Within-Model Stability

| Model | Selection stability | Status stability | Stage stability | Comparable pairs |
|-------|--------------------|-----------------|-----------------| |
| gpt-6-astra | 11/12 (92%) | — | 6/6 (100%) | 6 |
| claude-opus-5-5 | 10/10 (100%) | 1 status change | 4/5 (80%) | 5 |
| gemini-3.1-pro | 10/10 (100%) | — | 4/5 (80%) | 5 |

Instabilities: GPT flipped BM-GOR-001 Aspect between FC-02 and AC-03 (the same cross-provider boundary). Claude changed a Target abstention type and a Stage selection. Gemini added a Stage attribute. Sample too small to rank models.

## Review Queues Summary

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
| **Unanimous clean (all dims)** | **0** | **0** |
| Aspect+Target agreement sample | 4 | 4 |

**Zero cases achieved unanimous clean classification across all dimensions.** This does not mean the taxonomy is defective — it reflects the difficulty of simultaneously resolving all five dimensions with three independent judges on cases that include known unknowns. The 4 Aspect+Target agreement cases can serve as an initial review starting point.

## Adjudication Priorities

79 adjudication items created, prioritized by recurring issue type:

| Issue | Count | Dimension |
|-------|-------|-----------|
| Context unrepresented (GUI/mobile interface) | 32 | Context |
| Stage disagreement | 18 | Stage |
| Target unrepresented/ambiguous | 13 | Target |
| Task success vs output correctness | 6 | Aspect |
| Mechanism Reference conflict | 8 | Mechanism |
| Cross-sub-dimension split (FC vs AC) | 1 | Aspect |
| Composite metric | 1 | Aspect |

## Case Information Gaps

588 insufficient_information flags across all responses. 91 are recoverable from source materials (e.g., human_involvement=none for benchmark tasks, interaction_interface=command-line for Docker tasks). The remaining 497 reflect genuinely missing information in the case descriptions or fundamental ambiguity (e.g., determinism of software environments, exact task horizon thresholds).

Proposed case additions would require a new case version and rerun — they are documented in case_information_audit.csv but not applied to this run.

## Changes from Original Analysis

1. **Agreement denominators corrected**: 3-judge and 2-judge results are now separated. The original reported "58% attribute agreement" mixing 2-judge and 3-judge cases; the corrected figure is 12/16 (75%) among 3-judge all-clean cases.
2. **Human involvement corrected**: Originally claimed "near-unanimous none." Actually 0/21 three-judge clean selections — predominantly insufficient_information.
3. **Tool availability corrected**: Originally claimed "high agreement on fixed." Actually 0/21 three-judge clean — predominantly insufficient_information.
4. **Target "environment state/task outcome" noted**: This attribute from the earlier taxonomy structure does not appear in the frozen v4 Target taxonomy under Evaluation Object. Multiple judges flagged this as unrepresented.
5. **Interaction interface gap confirmed**: Zero three-judge clean selections. GUI/mobile/touchscreen interfaces are not represented in the frozen taxonomy's interaction interface sub-dimension (which lists browser, command-line, API).
6. **Unanimous clean count corrected**: Zero cases across all dimensions, not the 4 previously reported (which only checked Aspect+Target).
7. **Shared abstention excluded from agreement**: Shared insufficient_information status is now reported as status agreement, not label agreement.
8. **Reference selection-rule conflicts included**: 1 conflicting clean + ongoing expected-output vs environment-state tension.
9. **Schema-invalid responses handled per-dimension**: Valid dimensions from the 4 clean-without-attribute responses are included in Target/Context/Stage/Mechanism analysis.
10. **Recovery attempts documented**: 3/4 schema retries succeeded, 1/4 Gemini recoveries succeeded. Original attempts preserved alongside recovery.

## Deliverables

| File | Description |
|------|-------------|
| `results_revised/response_validity_audit.json` | Per-response and per-dimension validity |
| `results_revised/corrected_analysis.json` | Full analysis data with explicit denominators |
| `results_revised/review_queues.json` | All 8 queues + recurring conflict groups |
| `results_revised/adjudication.csv` | 79 prioritized human review items |
| `results_revised/case_information_audit.csv` | 588 insufficient_information flags with recoverability |
| `results_revised/experiment_report_corrected.md` | This report |
| `recovery_attempts/*.json` | 9 recovery attempt files with timestamps |
