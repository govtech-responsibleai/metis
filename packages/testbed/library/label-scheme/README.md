# Label Scheme Experiment

Compares 4 verdict label schemes on ToolChoiceAppropriatenessGrader to determine which
best represents grader results. Uses **perturbation-type-based comparison** with human
annotation.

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
python pipeline_server.py
```

Open `http://localhost:8080/pipeline` and go to step 3. For each observation, mark
CORRECT or INCORRECT (did the agent pick the right tool?). Saves to
`sanity_check.json`.

### 3. Perturb

```bash
python perturb.py --traces-dir path/to/traces                            # all types
python perturb.py --traces-dir path/to/traces --type TOOL_SWAP           # one type
python perturb.py --traces-dir path/to/traces --dry-run                  # preview
```

This saves drafts to `drafts/drafts.json`. Step 4 of the pipeline server is where a
person reviews and approves them, and approving writes the broken copy.

Applies mechanical perturbation operations to confirmed-correct observations:

| Type | What it does |
|---|---|
| TOOL_SWAP | Replace with a wrong/irrelevant tool from the menu |
| TOOL_DOWNGRADE | Replace with a suboptimal alternative (possibly synthetic) |
| TOOL_REMOVAL | Remove the tool call entirely |

Target: 15 of each type, one for each recorded Trial. The documentation page at
`/docs/tool-choice-appropriateness` explains the types that were left out.

### 4. LLM grading

```bash
python grade.py --traces-dir path/to/traces                        # all traces x 4 schemes
python grade.py --traces-dir path/to/traces --scheme binary        # one scheme
python grade.py --traces-dir path/to/traces --concurrency 10       # parallel
python grade.py --traces-dir path/to/traces --stability-reps 5     # stability runs
```

### 5. Build annotation kits

```bash
python build_annotation_kit.py
```

Generates one zip that every annotator gets, such as
`kits/tool_choice_appropriateness_v7/tool_choice_appropriateness_v7.zip`, and the
version's `key.json`, which maps the sample ids back to the traces. The zip is a
browser kit: an `index.html` with progress, **Export CSV** and **Import CSV**, and one
page per sample with verdict buttons for every scale, in one fixed order. The kit asks
for the annotator's name the first time it is opened and puts it on every row of the
answer sheet. Running the build again with the same samples, for example after a fix to
the pages, replaces that version's zip, and `key.json` records the commit of every build. The kits folder is ignored by git.

The kit is not blinded. Each sample page has a conversation grid that names the kind of
change in each copy and outlines the sample being judged, so an annotator who opens it
can see whether their sample was changed, and how. This is intended while the
pipeline's bugs are being ironed out.

Verdicts are saved in the browser's `localStorage` as the annotator clicks, under
keys prefixed with the version, so two versions opened in one browser stay apart, and
every build of a version shares them. The
browser holds the only copy until the annotator exports, so annotators export after
every sitting and use **Import CSV** to restore an export. The kit is tested in
Google Chrome: other browsers may keep each page opened from disk separate, and
then the index cannot see the answers saved on the trace pages.

### 6. Human grading

Send the same kit to 3-5 annotators. Each grades independently, without discussing
the samples with other annotators. Each returns
the CSV the kit exports, such as `tool_choice_appropriateness_v7-alex-tan-answers.csv`,
with columns `sample_id`, `annotator`, `kit_version`, one `verdict_<scheme>` per scale,
`skipped` and `comment`. Put the returned files in
one folder and pass it to `analyse.py` as `--human-dir`.

### 7. Analyse

```bash
python analyse.py
python analyse.py --human-dir path/to/csvs --key kits/<version>/key.json
```

The samples are the kit's: one choice each, scored on that choice alone.

Saves to `results/analysis.json`.

## Metrics

- **Discrimination**: mean score gap between NONE baseline and each perturbation type
- **Rank preservation**: fraction of pairs where score ordering matches perturbation severity
- **Stability**: score variance across repeated runs; verdict flip rate
- **Inter-rater reliability**: Krippendorff's alpha per scheme (from human annotations)
- **Human-grader agreement**: majority-vote comparison per scheme

## Related

- Issue: #306 (label scheme experiment)
- Annotation pipeline: #309
- Trace coverage: #412
- PR: #429 (revised methodology documented in PR description)
