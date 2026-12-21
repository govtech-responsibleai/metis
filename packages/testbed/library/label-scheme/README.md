# Label Scheme Experiment

Compares 4 verdict label schemes on ToolChoiceAppropriatenessGrader to determine which
best represents grader results. Uses **perturbation-type-based comparison** with blinded
human annotation.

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

### 1. Set up mapping

```bash
python annotate_setup.py --dry-run   # preview sessions
python annotate_setup.py             # create mapping + Langfuse config
```

Parses `northstar-evals-grader-mapping.html` and saves `mapping.json` with the
5 recommended tasks x 3 trials = 15 sessions.

### 2. Sanity check

```bash
python annotation_server.py --traces-dir path/to/traces
```

Open `http://localhost:8080`. For each observation, mark CORRECT or INCORRECT
(did the agent pick the right tool?). Saves to `sanity_check.json`.

### 3. Perturb

```bash
python perturb.py --traces-dir path/to/traces                            # core types
python perturb.py --traces-dir path/to/traces --include-adversarial      # + adversarial
python perturb.py --traces-dir path/to/traces --type TOOL_SWAP           # one type
python perturb.py --traces-dir path/to/traces --dry-run                  # preview
```

Applies mechanical perturbation operations to confirmed-correct observations:

| Type | What it does |
|---|---|
| TOOL_SWAP | Replace with a wrong/irrelevant tool from the menu |
| TOOL_DOWNGRADE | Replace with a suboptimal alternative (possibly synthetic) |
| TOOL_REMOVAL | Remove the tool call entirely |
| HALLUCINATED_TOOL | Replace with a tool not on the offered menu (adversarial) |
| TOOL_WITHOUT_MENU | Keep tool call but remove the offered menu (adversarial) |

Target: 15 each for core types, 5-8 each for adversarial. ~70-76 total traces.

### 4. LLM grading

```bash
python grade.py --traces-dir path/to/traces                        # all traces x 4 schemes
python grade.py --traces-dir path/to/traces --scheme binary        # one scheme
python grade.py --traces-dir path/to/traces --concurrency 10       # parallel
python grade.py --traces-dir path/to/traces --stability-reps 5     # stability runs
```

### 5. Build annotation kits

```bash
python build_annotation_kit.py --traces-dir path/to/traces
python build_annotation_kit.py --traces-dir path/to/traces --annotators 5
```

Generates one zip per annotator (`annotator-N.zip`) and `kits/key.json`, which maps
the blinded trace IDs back to the traces. Each zip is a browser kit: an `index.html`
with progress, **Export CSV** and **Import CSV**, one page per trace with verdict
buttons for every scheme, and a README with the label definitions. Scheme order
follows a Latin square. The kits folder is ignored by git, because `key.json`
would unblind the annotators.

Verdicts are saved in the browser's `localStorage` as the annotator clicks, under
keys prefixed with the kit name, so two kits opened in one browser stay apart. The
browser holds the only copy until the annotator exports, so annotators export after
every sitting and use **Import CSV** to restore an export. The kit is tested in
Google Chrome: other browsers may keep each page opened from disk separate, and
then the index cannot see the answers saved on the trace pages.

### 6. Human grading

Distribute kits to 3-5 annotators. Each grades independently and blinded (no
knowledge of perturbation types, no discussion with other annotators). Each returns
`annotator-N-answers.csv`, with columns `trace_id`, `annotator`, one
`verdict_<scheme>` per scheme, `confidence` and `notes`. Put the returned files in
one folder and pass it to `analyse.py` as `--human-dir`.

### 7. Analyse

```bash
python analyse.py --traces-dir path/to/traces
python analyse.py --traces-dir path/to/traces --human-dir path/to/csvs --key kits/key.json
```

Saves to `results/analysis.json`.

## Metrics

- **Discrimination**: mean score gap between NONE baseline and each perturbation type
- **Rank preservation**: fraction of pairs where score ordering matches perturbation severity
- **Stability**: score variance across repeated runs; verdict flip rate
- **Inter-rater reliability**: Krippendorff's alpha per scheme (from human annotations)
- **Human-grader agreement**: majority-vote comparison per scheme
- **Adversarial sanity check**: verdict distribution on HALLUCINATED_TOOL and TOOL_WITHOUT_MENU

## Related

- Issue: #306 (label scheme experiment)
- Annotation pipeline: #309
- Trace coverage: #412
- PR: #429 (revised methodology documented in PR description)
