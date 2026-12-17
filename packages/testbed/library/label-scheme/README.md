# Label Scheme Experiment

Compares 4 verdict label schemes on ToolChoiceAppropriatenessGrader to determine which
produces the best discrimination, stability, and rank preservation using **score-based
comparison**.

| Case | Scheme     | Labels                                                |
|------|------------|-------------------------------------------------------|
| 1    | Binary     | pass, fail                                            |
| 2    | Ternary    | pass, unsure, fail                                    |
| 3    | Graduated  | pass, borderline_pass, borderline_fail, fail          |
| 4    | Ordinal    | pass, borderline_pass, unsure, borderline_fail, fail  |

Ground truth comes from human annotations on Langfuse (SUCCEED / SUBOPTIMAL / FAIL).
Comparison is on numeric scores, not verdict labels — avoiding the vocabulary mismatch
between 3 ground-truth levels and 2–5 verdict labels.

## Setup

```bash
# Set environment variables
export JUDGE_API_KEY="..."      # or OPENAI_API_KEY
export JUDGE_MODEL="gpt-6-luna" # or DEFAULT_MODEL
export LANGFUSE_PUBLIC_KEY="..."
export LANGFUSE_SECRET_KEY="..."
export LANGFUSE_BASE_URL="..."
```

## Pipeline

### 1. Set up annotation queue

```bash
python annotate_setup.py --dry-run   # preview which traces will be queued
python annotate_setup.py             # create queue in Langfuse
```

Parses `grader-validation/northstar-evals-grader-mapping.html` to find traces
for ToolChoiceAppropriatenessGrader and adds them to a Langfuse annotation queue.
Annotators label each trace as SUCCEED, SUBOPTIMAL, or FAIL.

### 2. Generate perturbations

```bash
python perturb.py --traces-dir path/to/traces              # LLM-assisted, with human review
python perturb.py --traces-dir path/to/traces --dry-run    # preview drafts without saving
```

For each annotated trace, the LLM drafts replacement tool calls for the missing
severity levels. You review each draft (approve/edit/reject).

### 3. Grade

```bash
python grade.py --traces-dir path/to/traces                        # all traces x all schemes
python grade.py --traces-dir path/to/traces --stability-reps 5     # add stability runs
python grade.py --traces-dir path/to/traces --scheme binary        # one scheme only
python grade.py --traces-dir path/to/traces --concurrency 10       # parallel API calls
```

### 4. Analyse

```bash
python analyse.py
```

Outputs per-scheme score-based metrics: discrimination (score gap between severity
groups), rank preservation (Kendall's tau), and stability (score variance). Saves
full metrics to `results/analysis.json`.

## Metrics

- **Discrimination**: mean score gap between SUCCEED and FAIL groups
- **Rank preservation**: fraction of trace pairs where score ordering matches severity ordering
- **Stability**: score variance across repeated runs; verdict flip rate
- **Verdict distribution**: qualitative breakdown of which verdicts each scheme assigns

## Directory structure

```
traces/perturbed/     Synthetic traces (SUBOPTIMAL/FAIL perturbations)
perturbations.json    Manifest of all perturbations applied
results/binary/       Grader results for binary scheme
results/ternary/      Grader results for ternary scheme
results/graduated/    Grader results for graduated scheme
results/ordinal/      Grader results for ordinal scheme
results/analysis.json Final comparison metrics
```

## Related

- Issue: #306
- Annotation pipeline: #309
- Trace coverage: #412
- Methodology: `packages/testbed/library/grader-validation-methodology.md`
