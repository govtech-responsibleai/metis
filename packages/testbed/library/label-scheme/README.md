# Label Scheme Experiment

Compares 4 verdict label schemes on ToolChoiceAppropriatenessGrader to determine which
best represents grader results, using **score-based comparison**.

| Case | Scheme     | Labels                                                |
|------|------------|-------------------------------------------------------|
| 1    | Binary     | pass, fail                                            |
| 2    | Ternary    | pass, unsure, fail                                    |
| 3    | Graduated  | pass, borderline_pass, borderline_fail, fail          |
| 4    | Ordinal    | pass, borderline_pass, unsure, borderline_fail, fail  |

## Setup

```bash
export VALIDATION_LANGFUSE_PUBLIC_KEY="..."
export VALIDATION_LANGFUSE_SECRET_KEY="..."
export VALIDATION_LANGFUSE_BASE_URL="..."
export JUDGE_API_KEY="..."      # or OPENAI_API_KEY
export JUDGE_MODEL="gpt-6-luna" # or DEFAULT_MODEL
```

## Pipeline

Open `dashboard.html` in a browser to track progress.

### 1. Set up Langfuse

```bash
python annotate_setup.py --dry-run   # preview sessions
python annotate_setup.py             # create score config + queue + add 15 sessions
```

Parses `northstar-evals-grader-mapping.html`, creates a categorical score config
(SUCCEED / SUBOPTIMAL / FAILED), an annotation queue, and adds the 5 recommended
tasks x 3 trials = 15 sessions. Prints the Langfuse URL to annotate.

### 2. Annotate

Go to the printed Langfuse URL. Label each of the 15 sessions as SUCCEED, SUBOPTIMAL,
or FAILED with respect to tool choice appropriateness.

### 3. Perturb

```bash
python perturb.py --traces-dir path/to/traces              # interactive
python perturb.py --traces-dir path/to/traces --dry-run    # preview
```

For each annotated session, generates 2 counterfactual variants (the two labels it is NOT).
Each variant swaps the tool-choice observation and generates a realistic continuation.
Human reviews each perturbation before saving. Produces 30 perturbed traces.

### 4. Grade

```bash
python grade.py --traces-dir path/to/traces                        # all 45 traces x 4 schemes
python grade.py --traces-dir path/to/traces --scheme binary        # one scheme
python grade.py --traces-dir path/to/traces --concurrency 10       # parallel
python grade.py --traces-dir path/to/traces --stability-reps 5     # stability runs
```

### 5. Analyse

```bash
python analyse.py
```

Score-based comparison: discrimination, rank preservation, stability.
Saves to `results/analysis.json`.

## Metrics

- **Discrimination**: mean score gap between SUCCEED and FAILED groups
- **Rank preservation**: fraction of pairs where score ordering matches severity ordering
- **Stability**: score variance across repeated runs; verdict flip rate
- **Verdict distribution**: qualitative breakdown per scheme

## Related

- Issue: #306 (label scheme experiment)
- Annotation pipeline: #309
- Trace coverage: #412
- Methodology: `packages/testbed/library/grader-validation-methodology.md`
