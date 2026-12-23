# Changes from Original Analysis

## Comparison Logic Fixes

1. **3-judge / 2-judge separation**: Original mixed cases with 2 and 3 available judges. Corrected to report separately with attribute agreement only over 3-judge all-clean cases.

2. **Schema-invalid exclusion**: Clean-without-attribute responses now excluded from clean counts. Valid dimensions from partial responses retained in per-dimension analysis.

3. **Sub-dimension agreement**: Now computed independently of attribute agreement (includes matching-attribute cases).

4. **Shared abstention ≠ label agreement**: Shared non-clean status reported as "status agreement" separately.

5. **Shared empty Stage ≠ agreement**: Jaccard excludes shared-empty pairs.

## Factual Corrections

6. **Human involvement**: "near-unanimous none" → actually 48 insufficient_information vs 21 clean. Zero 3-judge clean.
7. **Tool availability**: "high agreement on fixed" → 65 insufficient_information vs 4 clean. Zero 3-judge clean.
8. **Interaction interface**: Zero 3-judge clean. GUI/mobile reported as unrepresented.
9. **Target taxonomy gap**: v4 Evaluation Object has "environment action" (event) but not "environment state/task outcome" (resulting state). 11 unrepresented flags.
10. **Unanimous clean**: 4 → 0 (original only checked Aspect+Target).
11. **Reference conflicts**: Now reported. 7 selection_rule_conflict flags.

## New Content

12. Response validity audit (per-response and per-dimension)
13. Review queues expanded to 8 queues across all 5 dimensions (555 items)
14. Adjudication CSV (79 prioritized issues)
15. Case information audit (588 flags, 91 recoverable)
16. Recovery attempts (9 files, 4 successful)
17. Stability reported separately for selections, status, stage sets

## Headline Corrections

| Metric | Original | Corrected |
|--------|----------|-----------|
| Aspect attribute agree | 58% (11/19 mixed) | 75% (12/16 3j-clean) |
| Target attribute agree | 47% (9/19 mixed) | 91% (10/11 3j-clean) |
| Unanimous clean (all dims) | 4 | 0 |
| Human involvement | "near-unanimous none" | 0/21 3j-clean |
| Review queue items | 27 | 555 |
