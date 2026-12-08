# Label Scheme Experiment

Compares 4 verdict label schemes on ToolChoiceAppropriatenessGrader to determine which
produces the best discrimination, stability, and accuracy.

| Case | Scheme     | Labels                                                |
|------|------------|-------------------------------------------------------|
| 1    | Binary     | pass, fail                                            |
| 2    | Ternary    | pass, unsure, fail                                    |
| 3    | Graduated  | pass, borderline_pass, borderline_fail, fail          |
| 4    | Ordinal    | pass, borderline_pass, unsure, borderline_fail, fail  |

## Setup

```bash
# Ensure you're on the experiment branch
git checkout feat/label-scheme-experiment

# Set environment variables
export JUDGE_API_KEY="..."      # or OPENAI_API_KEY
export JUDGE_MODEL="gpt-6-luna" # or DEFAULT_MODEL
```

## Pipeline

### 1. Create scenarios and run trials

Use the wizard to create 10 scenarios targeting the toyapp, then simulate 3 times
to produce 30 traces. Copy the SessionTraces JSON files from your experiment's
`outputs/traces/` into `traces/originals/`.

### 2. Annotate (freeze-before-access)

```bash
python annotate.py
```

Presents each trace and prompts for L-level (L0–L3) and rationale.
**Run this BEFORE grading** to prevent bias.

### 3. Generate perturbations

```bash
python perturb.py              # LLM-assisted, with human review
python perturb.py --dry-run    # preview drafts without saving
```

For each annotated trace, the LLM drafts replacement tool calls for the
missing severity levels. You review each draft (approve/edit/reject).

### 4. Grade

```bash
python grade.py                             # all traces × all schemes
python grade.py --stability-reps 5          # add stability runs
python grade.py --scheme binary             # one scheme only
python grade.py --concurrency 10            # parallel API calls
```

### 5. Analyse

```bash
python analyse.py
```

Outputs per-scheme accuracy, per-L-level breakdown, flip rates, entropy,
and a recommendation. Saves full metrics to `results/analysis.json`.

## Directory structure

```
traces/originals/     30 real traces from toyapp
traces/perturbed/     90 synthetic traces (L1–L3 perturbations)
annotations/          Human L-level annotations (1 JSON per trace)
perturbations.json    Manifest of all perturbations applied
results/binary/       Grader results for binary scheme
results/ternary/      Grader results for ternary scheme
results/graduated/    Grader results for graduated scheme
results/ordinal/      Grader results for ordinal scheme
results/analysis.json Final comparison metrics
```

## Related

- Issue: #306
- Methodology: `dec-planning/grader-validation-methodology.md` (§5, §10 Phase 5, §15, §19)
