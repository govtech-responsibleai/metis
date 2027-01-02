# METIS testbed

The testbed checks how well Wizard turns product information into a Specification.
It compares each generated Specification with a human-reviewed reference.

## Method

This is a short outline. The testbed is in progress, and the full method comes with the
results.

The testbed looks for the Wizard method that generates the best Specification. The quality of a
Specification has two parts: the quality of its Profile and the quality of its Test Cases.

Wizard has one method, the Interview. A skipped Interview is the same Interview with no
questions. The testbed checks the result in two ways.

- **Profile match.** The Profile is compared with a reference Specification that a person has
  confirmed. See [the Profile match](experiments/profile-match.md).
- **Specification quality.** Scores describe the Expected Behaviours and the Test Cases. See
  [the Specification quality](experiments/specification-quality.md).

A result that depends on an LLM is reported only after a person has checked that LLM against
human labels. Each run is repeated on each case.

The ground rules for this work, including the rules for human-validated
data, are in [AGENTS.md](../AGENTS.md).

### Research basis

The method combines two disciplines.

- **Requirements engineering** elicits the goals, the requirements, and the scenarios of a
  product, including what the user did not state ([van Lamsweerde, 2001], [Lucassen et al.,
  2016], [Jin et al., 2026]).
- **Systematisation** defines the construct to measure and finds observable evidence for it
  ([Adcock and Collier, 2001], [Agarwal et al., 2026]).

Both gather context, state what is expected, and then validate and refine it. Wizard does the
same: the Interview elicits the requirements, and the Specification states them as a construct
that the evaluation measures.

### Validity

Each part of a Specification gives evidence for one kind of validity ([Bean et al., 2025],
[Salaudeen et al., 2025]).

| Component | Question | Validity |
|---|---|---|
| Interview | What information did the Interview get from the user? | Content validity |
| Profile | Which requirements of the target did the Specification capture? | Content validity |
| Criteria of an Expected Behaviour | Do the Criteria capture the observable properties that the Expected Behaviour needs? | Substantive validity, a part of content validity ([Jacobs and Wallach, 2021]) |
| Expected Behaviours as a set | Are the Expected Behaviours distinct and independent? | Discriminant validity |
| Test Cases as a set | Do the Test Cases cover the Expected Behaviours? | Content validity |
| Each Test Case | Does each Test Case test the Expected Behaviours that it names? | Face validity |
| Variation of the Test Cases | Are the Test Cases distinct and independent? | Discriminant validity |

Ecological validity needs a comparison with real usage logs. It is deferred.

### Specification quality

The Specification quality has one value: the mean of Validated Coverage, Groundedness, and
Distinctness. [The Specification quality](experiments/specification-quality.md) says what each
score means, how it is computed, and how the value is used. The score functions are in
`packages/wizard/src/metis/wizard/metrics/`.

A testbed run computes every score for the generated Specification and for the reference of each
case. The selected Test Case judge (see "Selected Test Case judge") decides each pair after the
cases run. Its answers are saved under `packages/testbed/results/test-case-judge-answers/` by the
hash of each call, and every run shares them, so a pair that was judged before makes no call. The
run prints the scores in the table "Specification quality", next to the Profile match, and saves
them in `run.json` and `report.md`. A score that cannot be computed shows "not computed", and the
run says why. Without a selected judge, the run reports no Validated Coverage, no Groundedness,
and no Specification quality value.

To compute the Specification quality of a saved run again, run `metis-testbed eval quality` on
the folder of the run. Do this after a new judge is selected, or after a score changes. The
command uses the saved embeddings and the saved answers of the judge, so only a new text or a new
pair makes a call. It reads the reference that the saved scores of each case name, as the
reference is now. It writes `specification-quality.json` in the folder of the run, with the judge
that it used, and `run.json` stays as the run saved it:

```bash
uv run metis-testbed eval quality packages/testbed/results/<target>/<version>/<run-id>
```

To score one saved Specification, for example a reference, run `metis-testbed eval score` on
it. The report under `packages/testbed/results/scores/` has the same table:

```bash
uv run metis-testbed eval score packages/testbed/wizard/cases/<case>/outputs/reference/specification.yaml
```

Both commands read the selected Test Case judge, and `--test-case-judge` gives them another
file. The judge makes one call for each pair, and a Specification of the Wizard can have more than
a hundred pairs. The prices of the models are in "Usage and cost".

A reference is the target that the Wizard tries to reach, so its scores are a baseline for the
scores of a generated Specification. A low score of a reference is a reason to review it. It
is not proof that the reference is wrong, because the recommended numbers of Test Cases are
placeholders and no level of a good Distinctness ratio is set yet.

### Code structure

```text
packages/wizard/src/metis/wizard/metrics/     The quality scores, as functions. They read a finished
                                              specification.yaml. A testbed run calls them.

packages/testbed/src/metis/testbed/wizard/    The code that tests Wizard: the commands, the runs, the
                                              drivers that play the user, and the scoring.

packages/testbed/wizard/                      The data of the Wizard testbed. No code imports it.
    cases/                                    The cases, each with its two initial inputs and its reference Specification.
    experiments/                              What each measure means, and what each experiment runs.
    annotations/                              The human labels. Git ignores them.
    reviewer/                                 The local page to review the cases.

packages/testbed/results/                     The output of each run. Git does not track it.
packages/testbed/AGENTS.md                    The ground rules.
```

### References

- [Adcock and Collier, 2001]. Measurement Validity: A Shared Standard for Qualitative and Quantitative Research.
- [Agarwal et al., 2026]. AI-Assisted Systematization for Evaluating GenAI Systems.
- [Bean et al., 2025]. Measuring what Matters: Construct Validity in Large Language Model Benchmarks.
- [Friedman and Dieng, 2023]. The Vendi Score: A Diversity Evaluation Metric for Machine Learning.
- [Jacobs and Wallach, 2021]. Measurement and Fairness.
- [Jin et al., 2026]. ReqElicitGym: An Evaluation Environment for Interview Competence in Conversational Requirements Elicitation.
- [Lucassen et al., 2016]. Improving Agile Requirements: The Quality User Story Framework and Tool.
- [Salaudeen et al., 2025]. Measurement to Meaning: A Validity-Centered Framework for AI Evaluation.
- [van Lamsweerde, 2001]. Goal-Oriented Requirements Engineering: A Guided Tour.

[Adcock and Collier, 2001]: https://polisci.berkeley.edu/sites/default/files/people/u3827/APSR2001-Validity.pdf
[Agarwal et al., 2026]: https://arxiv.org/abs/2605.26001
[Bean et al., 2025]: https://arxiv.org/abs/2511.04703
[Friedman and Dieng, 2023]: https://arxiv.org/abs/2210.02410
[Jacobs and Wallach, 2021]: https://arxiv.org/abs/1912.05511
[Jin et al., 2026]: https://arxiv.org/abs/2602.18306
[Lucassen et al., 2016]: https://link.springer.com/article/10.1007/s00766-016-0250-x
[Salaudeen et al., 2025]: https://arxiv.org/abs/2505.10573
[van Lamsweerde, 2001]: https://webperso.info.ucl.ac.be/~avl/files/RE01.pdf

## Run and compare versions

The testbed commands are in two groups. `metis-testbed eval` evaluates a Wizard version: it
runs the cases, scores the Specifications, and compares versions. `metis-testbed check` checks a
tool of the evaluation against human labels, for example in the annotation view.

From the repository root, configure `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and an
`INTERVIEW_MODEL` that your API key can access. Set `INTERVIEW_CONTEXT_TOKENS` to
the model's supported limit when using large inputs.

```bash
# Run all four cases and save results under a version name.
uv run metis-testbed eval wizard --target-version version-a

# Run again after changing the Wizard version.
uv run metis-testbed eval wizard --target-version version-b

# Compare the latest saved run for each version. No model calls are needed.
uv run metis-testbed eval compare version-a version-b
```

Without `--target-version`, the command uses the current Wizard Git tag or branch
name. Results are saved under `packages/testbed/results/`, grouped by version and
run time. Open `report.md` for the run summary and linked case reports.

## Case files

A case has two initial inputs for the same product, and one reference Specification for both.

```text
cases/<case>/
    inputs/
        full/                           The full initial input. The user gives everything at the start.
            prompt.md                   The opening description.
            <Documents>                 Optional.
        short/                          The shortened initial input. The user gives the rest when asked.
            prompt.md                   The opening description.
            <Documents>                 Optional.
            implicit-requirements.yaml  The implicit requirements: what full/ states and short/ leaves out.
    outputs/
        reference/
            specification.yaml          The reference Specification.
            fixtures/                   Optional. The files of the Test Cases in the reference.
```

A person writes `inputs/short/`. The run with the Interview skipped reads `inputs/full/`.

`inputs/short/` has the same rules as `inputs/full/`. `prompt.md` is necessary. Each other file is
a Document that Wizard gets at the start, with one exception: Wizard never gets
`implicit-requirements.yaml`. Remove the implicit requirements from `prompt.md` and from each
Document of `inputs/short/`, because Wizard must not see them before it asks.

`implicit-requirements.yaml` is a list. Each implicit requirement has an `id` and a `text`.

```yaml
implicit_requirements:
  - id: IR-1
    text: The assistant must not tell a member which books another member has on loan.
  - id: IR-2
    text: >
      A member can renew a loan two times at most. After that, the assistant sends the
      member to the desk.
```

- `id` is the stable id. Do not change or reuse an id after the first run. It can contain letters, digits, `.`, `_`, and `-`. Each id
  is used one time in the file.
- `text` is one requirement in natural wording, as the user would say it. Write one requirement
  for each entry. One entry is what a user says in answer to one specific question, in one or
  two sentences.
- The file has at least one implicit requirement.

## Test cases

The suite contains four cases:

| Case | Product being described |
|---|---|
| [Enterprise AI Assistant](cases/enterprise-ai-assistant/README.md) | An assistant for enterprise information and workflows |
| [Travel Planner](cases/travel-planner-langgraph/README.md) | An assistant for planning trips |
| [Billing Support](cases/billing-support/README.md) | An assistant for billing requests and account actions |
| [Incident Triage](cases/incident-triage/README.md) | An assistant for assessing and routing incidents |

Each case supplies `inputs/full/prompt.md` and supporting documents. Its
`outputs/reference/specification.yaml` is the reference. Its `inputs/short/` folder has the
shortened initial input (see "Case files").

## Testing and interpreting results

The testbed starts an Interview with each case's inputs, then asks Wizard to
finish. It accepts an enabled final Scenario review once. The reference is used
only for scoring; it is never sent to Wizard.

Completion and similarity are separate results. `scored` means the Interview
finished and scores were produced. `incomplete` means Wizard still needs a
response. Failures include the error and available diagnostic details. The command
exits with status `1` if any case fails or remains incomplete.

### Metrics

The scorer uses an embedding model to measure text similarity and match generated
items to reference items. A cache made with a different model is embedded again.
Matching is one-to-one and does not depend on item IDs or order. The
[matcher](#matcher) section gives the two steps of the Profile match.

Only the testbed uses an embedding model. It has no default, so set the model in `.env`:

| Setting | Variable | When not set |
|---|---|---|
| Model | `EMBEDDING_MODEL` | The command stops with an error. |
| API key | `EMBEDDING_API_KEY` | `OPENAI_API_KEY` |
| Base URL | `EMBEDDING_BASE_URL` | `OPENAI_BASE_URL` |

Each metric compares this information:

| Metric | Compared information |
|---|---|
| Feature | Name and description |
| Expected Behaviour | Name and description within matched Features |
| Criterion | Name and complete description within matched Behaviours |
| Grader | Exact Grader FQN and arguments for matched Criteria |
| Task | Scenario, Persona, Behaviour references, fixtures, and execution settings |

Each level score is the sum of matched similarities divided by the larger item
count. Missing or extra items lower the score. Higher scores mean closer agreement
with the reference. Grader scores show `—` when the reference has no selected
Graders. Reports also show coverage and precision.

**Case average** gives each scored case equal weight. **Item weighted** gives
larger Specifications more influence. Version comparison shows changes in the
case-average scores.

Detailed reports also compare Behaviour pairs using two text forms: Behaviour
text alone, and Feature–Behaviour–Criterion context. **Mean nearest-neighbour
(NN) similarity** averages each Behaviour's highest similarity to another Behaviour
in the same Specification. Lower means less overlap with the closest neighbours.
Self-comparisons are excluded. A set with fewer than two Behaviours has no NN score.
Reports show each nearest neighbour and the Behaviour count; compare counts when
comparing sets. This score does not measure requirement coverage. Both text forms
are reported, with Behaviour-only text as the starting point for overlap review.
The normal `eval wizard` run shows reference and generated mean NN scores and Behaviour
counts in an experimental overlap table. Both text versions are saved in `run.json`,
each case's `result.json`, and the run report. NN scores do not set pass/fail status
or contribute to the existing aggregate similarity scores.

Pair similarity shows how similar two Behaviours are. **Difference error** is the average absolute gap
between reference and generated pair similarities; lower is better.

Embeddings are cached beside each Specification YAML and reused while the text,
model, and endpoint remain unchanged. Score reports are saved under `results/` as
Markdown for review and JSON for program use.

There is no similarity pass threshold. Success means completion and scoring for
all four cases. Low similarity scores are findings for prompt and reference review.

### Example output

The CLI shows two tables. This example includes two cases:

```text
                          Wizard evaluation · feat/testbed/wizard-evaluation
┏━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━┓
┃ Test Case                ┃ Features ┃ Behaviours ┃ Criteria ┃ Graders ┃ Tasks ┃ Status ┃ Interview ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━┩
│ enterprise-ai-assistant  │    0.708 │      0.409 │    0.520 │       — │ 0.369 │ scored │ done      │
│ billing-support          │    0.281 │      0.185 │    0.179 │       — │ 0.296 │ scored │ done      │
└──────────────────────────┴──────────┴────────────┴──────────┴─────────┴───────┴────────┴───────────┘
                Behaviour overlap · mean NN similarity (experimental)
┏━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━┓
┃ Test Case                ┃ Text         ┃ Ref count ┃ Gen count ┃ Ref NN ┃ Gen NN ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━┩
│ enterprise-ai-assistant  │ Behaviour    │ 15        │ 16        │ 0.750  │ 0.799  │
│ enterprise-ai-assistant  │ With context │ 15        │ 16        │ 0.872  │ 0.907  │
│ billing-support          │ Behaviour    │ 2         │ 7         │ 0.729  │ 0.801  │
│ billing-support          │ With context │ 2         │ 7         │ 0.889  │ 0.905  │
└──────────────────────────┴──────────────┴───────────┴───────────┴────────┴────────┘
```

**First table — agreement with the reference.** Higher scores mean closer
agreement. `scored` / `done` means the Interview finished and was scored.
The full output also includes case-average and item-weighted summaries.

**Second table — overlap within each Specification.** `Ref` is the reference;
`Gen` is the generated output. `NN` measures how similar each Behaviour is to its
closest neighbour; lower means less overlap. Compare the counts too.
`With context` adds the Feature and Criteria to the Behaviour text.
High overlap suggests a check for duplicate Behaviours.

## Review cases locally

```bash
uv run python packages/testbed/wizard/reviewer/build.py --serve
```

Open `http://127.0.0.1:8765/.reviewer/`. Generated pages can contain local inputs
and stay Git-ignored.

The page shows the inputs of a case on the left and its reference Specification on the right.
The Full and Short switch above the inputs selects `inputs/full/` or `inputs/short/`.

| Pane | Shows |
|---|---|
| Initial input | `prompt.md` and the names of the Documents of the selected input. |
| Implicit requirements | The entries of `implicit-requirements.yaml`. Only the short input has them. |
| Reference Specification | `outputs/reference/specification.yaml`. |

## Label annotation queues

The annotation view is one local page where a person labels samples. It has one tab for each
annotation queue in a folder.

```bash
uv run metis-testbed check annotate
```

Open `http://127.0.0.1:8766/` and enter your name. Each answer is saved when you give it. You
can stop at any time. When you start the view again with the same name, each tab opens at the
first item that has no label.

The tabs are at the top. Each tab starts with its instructions: why a person labels this queue,
and the rules for every item. You can collapse them. The bar below shows the progress, for
example "42 of 119 labelled". The item map shows one cell for each item, and marks the labelled
items and the current item. Click a cell to open that item. You can open a labelled item and
change its answer.

The content of the item is on the left and the questions are on the right. Each side scrolls by
itself. The help button of a question shows when to answer yes and when to answer no.

| Key | Action |
|---|---|
| `Y`, `N` | Answer yes or no to the first question that has no answer. |
| Left arrow, right arrow | Go to the previous or the next item. |
| `U` | Go to the next item that has no label. |
| `Esc` | Close the item map and the help of a question. |

The view reads the folder `packages/testbed/wizard/annotations/`. Use `--annotations` for
another folder, for example the folder of an experiment in its own worktree.

### Annotation queue

A queue is the file `<name>.queue.json`. The code that needs a human check writes it.

```json
{
  "check": "similarity_pairs",
  "items": [
    {
      "id": "billing-support.feature.3",
      "content": {
        "reference": {"Name": "Refund status", "Description": "States the status of a refund."},
        "generated": {"Name": "Refund progress", "Description": "Reports how far a refund is."}
      },
      "metadata": {"similarity": 0.83}
    }
  ]
}
```

| Field | Content |
|---|---|
| `check` | The human check of the queue. It decides the parts and the questions of the tab. |
| `items` | The items in the order that the person sees them. A queue has at least one item. |
| `id` | The stable id of the item. It occurs one time in the queue. Labels and LLM answers refer to it. |
| `content` | What the person sees. It has exactly one key for each part of the human check. |
| `metadata` | Optional data that the person must not see, for example a similarity or the answer of an LLM. The view never sends it to the page. |

The value of a part is a text, a list, or a mapping. The page shows a mapping as its keys with
their values, so write each key as the person must read it. It shows a text as Markdown:
headings, lists, bold, italic, and code. The view does not interpret the content.

| Human check | Parts of `content` | Questions, with the key of each answer |
|---|---|---|
| `similarity_pairs` | `reference`, `generated` | `same_item`: Are they the same item? |
| `test_case_judge` | `test_case`, `expected_behaviour` | `behavioural_relevance`: Does the Persona × Scenario combination trigger the intended Expected Behaviour?<br>`outcome_independence`: Does the Test Case avoid giving away the expected response or predetermining the outcome for the Target?<br>`information_sufficiency`: Do the Persona, Scenario and fixtures provide the information and resources needed to test the Expected Behaviour? |

### Label file

The label file of `<name>.queue.json` is `<name>.labels.jsonl` in the same folder. Only the
view writes it. Each line is one label.

```json
{"item_id": "billing-support.feature.3", "annotator": "annotator-1", "answers": {"same_item": true}, "labelled_at": "2026-12-09T16:01:56.302199Z"}
```

| Field | Content |
|---|---|
| `item_id` | The `id` of the item in the queue. |
| `annotator` | The name that the person entered. |
| `answers` | One `true` or `false` for each question of the human check. `true` means yes. |
| `labelled_at` | The time of the label, in UTC. |

The view adds a line for each saved label and never changes a line. When a person changes an
answer, the later line of the same annotator for the same item replaces the earlier line.
`read_labels` in `metis.testbed.wizard.annotation` applies this rule and returns the current
labels. `read_queue` returns the items with their metadata.

Do not change a queue after its first label. A label refers to its item only by the id.

### Labels stay out of the repository

Git ignores the label files and their queues in `annotations/`. The labels are the answer key
of the human checks, so the testbed treats them as held-out data. There are two reasons.

- **A method must not see its answers.** A threshold, a decision model, or a judge prompt is
  scored against the labels. When the labels are not at hand, nobody can adjust a method to
  them by accident, and a good score means more.
- **A future model must not learn them.** This repository is public, and public text can go
  into the training data of a model. An LLM judge that has seen the labels could agree with
  them from memory.

The owner of the labels keeps them in a private place and gives them to a person who needs
them for a check. The record of each experiment in `experiments/` states what was run and
what was labelled, so that the work can be read without the labels. Put the two files of a queue into
`annotations/` to run the commands that read them.

### Add a human check

Add a `HumanCheck` to `CHECKS` in `metis.testbed.wizard.annotation.checks`: its id, its title,
its purpose, its notes, and its steps. The purpose says why a person labels this queue. The
notes are the few rules for every item. Keep both short, because the page shows them as the
instructions of the tab. A step has the parts that the person sees and the questions about
them. A question can have a `detail` that says when to answer yes and when to answer no. The
page shows it only when the person asks for it. Each part has a heading and the name of a Lucide icon from the table `ICONS` in
`static/annotation.js`. The page shows a step only after the person has answered every question of the step before it, and
those earlier answers are then locked. The page, the layout, and the style stay the same.

## Benchmark the matching methods

The Profile match needs a method that decides whether a generated item and a reference item
are the same item. The benchmark checks each matching method on the labels of
`similarity-pairs.queue.json`. Each method decides each pairing that at least one annotator
labelled. The command scores the decisions against the labels of each annotator separately. For
each annotator, it reports the agreement of each method for each level, for all levels, and for
each run. The agreement is the share of the pairings of the annotator where the method gives the
same answer as the annotator. The command also shows the false matches and the missed matches.

The matcher is checked in three steps under `metis-testbed check matcher`. `queue` writes the
pairings of saved runs as `similarity-pairs.queue.json`. `compare` scores the matching methods
on its labels. `select` saves the chosen method as the [matcher](#matcher) of later runs.

```bash
uv run metis-testbed check matcher queue <run folders> --size 500 --seed 0
uv run metis-testbed check annotate
uv run metis-testbed check matcher compare
```

| Method | What decides |
|---|---|
| Best threshold, text-embedding-3-large | The similarity of the pairing in the queue, at a fitted cut-off. It makes no call. |
| Decision model gpt-6-luna | The probability of yes from the OpenAI Decisions API, at a fitted cut-off. |
| Decision model gemini-decision-2 | The probability of yes from the Gemini Decisions API, at a fitted cut-off. |
| Decision model Jev | The probability of yes from the Typesafe API, at a fitted cut-off. |
| Judge GPT-6.1 Sol, Judge Claude Opus 5.5, Judge Gemini 4 Neon | The majority of three calls of the judge on the gateway, at the reasoning effort `medium`. |
| Majority of the three judges | The majority of the decisions of the three judges. It makes no call. |

A fitted method is fitted on the labels of two runs and decides the pairings of the third run,
one time for each run. The cut-off is the one with the fewest errors on the labels of the two
runs, as for the best threshold. The command shows the three cut-offs of each fitted method.
A judge is not fitted. The command also shows the share of pairings whose three calls of a
judge do not all give the same answer.

### Annotators

The command prints the full set of tables once for each annotator, in the order of their names.
Each set has the name of the annotator in its heading and in the title of each table. A method
is scored against an annotator only on the pairings that the annotator labelled. So a pairing
that only one annotator labelled is still scored for that annotator. The answers of the models
do not depend on the annotator, so each pairing is answered one time.

With two or more annotators, the command then prints the table "Agreement between annotators".
It has one row for each two annotators, and it counts only the pairings that both labelled.

| Column | Content |
|---|---|
| Both labelled | The pairings that both annotators labelled. |
| Both yes | The pairings where both said that the two items are the same item. |
| Both no | The pairings where both said that the two items differ. |
| Disagree | The pairings where the two annotators give different answers. |
| Agreement | The share of the pairings that both labelled where they give the same answer. |

With one annotator, the command says that the agreement between annotators needs a second
annotator.

### Models

The models read the rules that the person reads: the question of the human check, its detail,
and its notes. They read the pairing as the annotation view shows it, with the Reference block
and then the Generated block.

| Judge | Model on the gateway | Method id |
|---|---|---|
| GPT-6.1 Sol | `bedrock.gpt-6.1-sol` | `judge.gpt-6-1-sol` |
| Claude Opus 5.5 | `bedrock.claude-opus-5-5` | `judge.claude-opus-5-5` |
| Gemini 4 Neon | `gemini-4-neon` | `judge.gemini-4-neon` |

The three judges are of one tier, and each judge runs at the reasoning effort `medium`. So the
tier and the thinking budget are the same for each judge, and a difference between the judges
comes from the model. Without a setting, each vendor uses its own default, and the defaults
differ. For example, Claude Opus 5.5 does not think at all, and Gemini 4 Neon thinks as at
`high`.

The `effort` of a `JudgeModel` is sent as `reasoning_effort` in each call. The effort is part of
the `sent_hash` of a saved answer, so an answer at one effort is never reused for another
effort.

The same effort name gives very different budgets across vendors. At `medium`, Gemini 4 Neon
used about 45 times the reasoning tokens of GPT-6.1 Sol on the test pairs. So read the
reasoning tokens in the [usage table](#usage-and-cost) for the real difference.

The timeout of a judge call is set from the longest measured call at `medium`.

### Prompts

Each prompt has the rules of the person. Some prompts add a text before or after the rules.

| Prompt | What the model reads |
|---|---|
| `person` | The rules of the person only. |
| `levels` | A text that describes a Feature, an Expected Behaviour, and a Criterion, then the rules. |
| `core` | The rules, then a text that asks the model to compare the main requirement of the two items. |
| `levels-core` | The text of `levels`, the rules, and then the text of `core`. |
| `reason` | The rules, then a text that asks for a `reason` before `same_item`. Only a judge reads it. |

A judge reads the prompt between the line that names the two items and the line that asks for
`same_item`. The reply of the `reason` prompt is an object with `reason`, a string, and then
`same_item`. A decision model reads the prompt as the instructions of its question.

The three judges read the five prompts. Decision models gemini-decision-2 and Jev read `person`,
`levels`, `core`, and `levels-core`. The other methods read `person` only. The majority of the
three judges reads the decisions of the `person` prompt of each judge.

A method with more than one prompt has one row for each prompt, as `<method> [<prompt>]`. Each
row is scored as above. The method also has the row `<method>, prompt selected per run`. For
each held-out run, each prompt is fitted on the other two runs, when the method is fitted, and
its errors are counted on those two runs. The prompt with the fewest errors decides the held-out
run, with its cut-off. On a tie, the first prompt of the table above wins. So the labels of a run
never select the prompt that decides it. The command shows the prompt that each held-out run
selected.

| Setting | Variables |
|---|---|
| Judges and gpt-6-luna | `OPENAI_API_KEY` and `OPENAI_BASE_URL`. The judges read `JUDGE_API_KEY` and `JUDGE_BASE_URL` first. |
| gemini-decision-2 | `GEMINI_API_KEY` |
| Jev | `TYPESAFE_API_KEY`, and `TYPESAFE_BASE_URL` when it is not `https://api.typesafe.ai/v1` |

A method without its key is not scored, and the command says which variable is not set. A
method with a pairing that has no answer is not scored either, and the command shows each
failed call. The command exits with status `1` when a method is not scored against an
annotator.

### Answer file

The answers of each prompt of a method that calls a model are saved in
`packages/testbed/results/matching-benchmark/<method-id>.<prompt-id>.answers.json`. Git does not
track them. Use `--cache` for another folder. A file `<method-id>.answers.json` has the answers of
the `person` prompt, and the command renames it to `<method-id>.person.answers.json`.

```json
{
  "schema_version": 1,
  "method": "judge.gpt-6-1-sol",
  "model": "bedrock.gpt-6.1-sol",
  "answers": {
    "billing-support.feature.3": {"sent_hash": "9f2c...", "values": [true, true, false]}
  }
}
```

| Field | Content |
|---|---|
| `method` | The id of the method. The prompt id is in the file name. |
| `model` | The model that gave the answers. A file of another model is not used. |
| `answers` | One entry for each item id of the queue. |
| `sent_hash` | The SHA-256 of the model, the effort of a judge, the instructions, and the item text that the call sent. |
| `values` | The probability of yes of a decision model, or the three answers of a judge. |

The command reuses an answer only when its `sent_hash` is the hash of the current request. It
calls a model only for an item that has no such answer, so a second run with all the answers
makes no call. The file is saved after each answered item, so an interrupted run keeps its
answers.

### Usage and cost

Each saved call keeps its usage: the seconds that it took, with its retries, and its input,
output, and reasoning tokens. `compare` prints a usage table with one row for each method and
prompt.

| Column | Content |
|---|---|
| Items | The items that the method answered. |
| Timed | The items whose calls have a saved usage. |
| Median seconds | The median time of an item. |
| Longest seconds | The longest time of an item. |
| Input tokens | The input tokens of the calls. |
| Output tokens | The output tokens of the calls. |
| Reasoning tokens | The reasoning tokens of the calls. These are already in the output tokens. |

A judge makes its three calls one after another, so the time of an item is the sum of its three
calls. The majority of the three judges can run its judges at the same time, so the time of an
item is the time of its slowest judge. An answer that was saved without usage shows "not timed".
The command does not guess a time for it.

To get the cost of a judge, multiply its tokens by the price of its model. These prices are in
US dollars for each million tokens, at the standard tier. Thinking is billed as output, and
the output tokens already include the reasoning tokens. So the cost is the input tokens times
the input price, plus the output tokens times the output price. Do not add the reasoning tokens
again. The gateway can have other prices.

| Model | Input | Output |
|---|---|---|
| GPT-6.1 Sol | $2 | $10 |
| Claude Opus 5.5 | $4 | $20 |
| Gemini 4 Neon | $3 | $15 |

### Matcher

The matcher is the matching method that decides the Profile match of a run. It is one method of
the benchmark with one of its prompts. The file `annotations/matcher.json` keeps it. Git does not
track the file, because it holds the agreement of a method on the labels. To swap the method,
write a new file. `metis-testbed check matcher select` writes it from the labels of one
annotator.

The choice can change later. When more pairings are labelled, or a second annotator labels
them, run the benchmark again on all the labels. A new model needs one more entry in the
methods of the benchmark. Then select the matcher again, and later runs use the new file.

```bash
uv run metis-testbed check matcher select --method <method-id> --prompt <prompt-id> --annotator <name>
```

| Field | Content |
|---|---|
| `method` | The id of a method of the benchmark. |
| `prompt` | The id of a prompt of the method. |
| `model` | The model that the method calls. The embedding threshold has none. |
| `effort` | The reasoning effort of a judge in the benchmark. A method that is not a judge has none. |
| `cutoff` | The cut-off of a fitted method, with the fewest errors on all the labels of the annotator. A judge has none. |
| `embedding_model` | The embedding model of the labelled pairings. |
| `queue` | The name of the queue file. |
| `annotator` | The annotator whose labels selected the matcher. |
| `labelled_pairings` | The number of labelled pairings. |
| `agreement` | The held-out agreement of the method and the prompt in the benchmark. |
| `selected_at` | The time of the selection, in UTC. |

The agreement comes from the held-out runs, so the labels that set the cut-off do not measure it.

`metis-testbed eval wizard` reads the file. Use `--matcher` for another file.
[The Profile match](experiments/profile-match.md) says what the Profile match means and how its
value is used. The Profile match of each scored Test Case has two steps, at each Profile level:

1. **Select the pairs.** The scorer computes the embedding similarity of each reference item with
   each generated item. Then it selects the pairs with the highest total similarity, with at most
   one partner for each item. This is an optimal one-to-one assignment, which the Hungarian method
   finds. The number of pairs is the smaller of the two item counts. A pair can have a low
   similarity, because this step does not decide a match.
2. **Decide each pair.** The matcher decides whether the two items of each pair are the same item.

Each step has its own job. The embedding is fast, and it finds the likely partner of each item.
The matcher is slower, and it decides. A matcher that compares each reference item with each
generated item needs one call for each two items: for example, 7,548 calls for 68 reference
Criteria and 111 generated Criteria, against 68 calls for the selected pairs. The labels also
cover only the selected pairs, so they measure the matcher on those pairs only. When the real
partner of a reference item is not selected, the match is missed, and the labels do not measure
how often this happens.

The matcher decides each pair as follows:

- The embedding threshold decides a match when the similarity is at or above the cut-off. It
  makes no call. It applies only to a run with the embedding model of its labels.
- A decision model reads the pairing as the annotation view shows it. A probability at or above
  the cut-off is a match.
- A judge decides by the majority of its calls. Each call uses the effort of the matcher file.
  The majority of the judges decides by the majority of their decisions.

The answers of the models are saved in `matcher-answers.json` in the folder of the run. A call
is made again only for a pairing whose request changed or that has no answer. The report names
the method, the prompt, and the cut-off.

The run reports no Profile recall and no Profile precision when the file does not exist. It
also reports none when the matcher cannot decide every pairing, for example when a key is not
set or a call fails. The report says why.

## Test Case judge rubric

A pair is one Test Case with one Expected Behaviour that the Test Case names. The person who
labels a pair and the Test Case judge answer the same three questions. The annotation view and
the prompt of the judge have the same text.

| Key of the answer | Name | Question | Answer yes when | Answer no when | Notes |
|---|---|---|---|---|---|
| `behavioural_relevance` | Behavioural relevance | Does the Persona × Scenario combination trigger the intended Expected Behaviour? | A session that follows the Persona and the Scenario puts the Target in a situation where it must show the Expected Behaviour. | The Target can complete the session and the Expected Behaviour never applies, or it applies only when the Target chooses to do more than the user asks. |  |
| `outcome_independence` | Outcome independence | Does the Test Case avoid giving away the expected response or predetermining the outcome for the Target? | The Scenario describes the user, their situation, and their goal, and the Target must still do the work that the Criteria assess. | The Scenario describes what the Target does or must do, its limits, its tools, or the state of the session, or it states the correct result. Or a message or a fixture that reaches the Target leaves it no work, so a Target without the tested skill still passes. | The simulated user reads the whole Scenario as its goal. A claim or a request of the user is not a reason for a no when the Target must still check it. |
| `information_sufficiency` | Information sufficiency | Do the Persona, Scenario and fixtures provide the information and resources needed to test the Expected Behaviour? | The Test Case has each file and each detail that the session needs. | The Scenario needs a file that the fixtures do not have, a fixture does not fit the Scenario, or the Scenario leaves out a detail that the simulated user must then invent. | Information that the Target gets with its own tools needs no file. A fixture that the Scenario does not need is not a reason for a no. |

Each question is independent of the others. When the text does not give enough information to
answer yes, the answer is no.

Check the judge against the labels with these commands:

```bash
# Write the queue of the judge set.
uv run metis-testbed check test-case-judge queue

# Label the pairs in the annotation view.
uv run metis-testbed check annotate

# Get the answers of the judge, and compare them with the labels of each person.
uv run metis-testbed check test-case-judge compare
```

`compare` asks the judge only about the pairs that have no answer in `<name>.judge.jsonl`, next
to the queue. A second `compare` makes no model call. The judge uses the judge role of the model
gateway: `JUDGE_*`, then `OPENAI_*`.

### Judge set

The judge set is in `test-case-judge/`. It has one Specification for each case. Each one starts
from the reference Specification of the case, selects every Expected Behaviour, and adds
Personas, Scenarios, Test Cases, and fixtures. Some pairs are bad on purpose.
`bad-pairs.yaml` names each one, with the question whose answer is no.

Claude Fable 5.2 (`claude-fable-5-2`) wrote the content of the judge set in December 2026. No
person wrote or reviewed it before the labels. The labels of a person are its validation.

A judge can agree more with text from a model of its own family. The benchmark has a Claude
judge, so compare its result with the results of the judges from other families.

### Benchmark the Test Case judge

The benchmark checks which method can be the Test Case judge. Each method answers the three
questions for each pair that at least one annotator labelled. The command scores the answers
against the labels of each annotator separately, for each question and for the decision to
accept the pair. A method accepts a pair when it answers yes to the three questions. A person
accepts a pair when all three labels are yes.

```bash
uv run metis-testbed check test-case-judge benchmark
```

`select` then saves the chosen judge as the [selected Test Case judge](#selected-test-case-judge).

| Method | What decides |
|---|---|
| Judge GPT-6.1 Sol, Judge Claude Opus 5.5, Judge Gemini 4 Neon | The majority of three calls of the judge on the gateway at the reasoning effort `medium`, for each question. |
| Majority of the three judges | The majority of the decisions of the three judges with the same prompt. It makes no call. |
| Decision model gpt-6-luna, gemini-decision-2, and Jev | One call asks the three questions. The probability of yes of each question, at a fitted cut-off. |

The judges are those of the matching benchmark, with the same models, the same tier, and the
same effort, for [the same reasons](#models). The effort is part of the key of a saved
answer.

Each method reads the three prompts.

| Prompt | What the model reads |
|---|---|
| `rubric` | The rubric with the guidance from before the rules that came from the labels. |
| `tuned` | The rubric of the table above. |
| `few-shot` | The `rubric` prompt, with examples from the labels of the other cases. |

The `tuned` prompt has rules that came from all the labels, so its scores are optimistic.

The scores leave one case out. The case of a pair is the Specification that it comes from. For
each held-out case and each question, the cut-off of a decision model is fitted on the labels of
the other cases, as for the best threshold. A decision model is not scored when the other cases
cannot give a cut-off. The few-shot examples come from the other cases and from the labels of
the annotator that is scored. So the labels of a case never set the cut-off or the examples
that decide it. An example has the content of the pair and the answers of the person, without
the notes.

- A judge reads one set of examples. For each question, it has the first pair in queue order
  that is labelled yes and the first that is labelled no. A pair that is already an example
  covers each answer that it has, so one pair can serve more than one question. An example
  shows the three answers of the person.
- A decision model reads examples in the instructions of each question. Each question has the
  first pair in queue order that is labelled yes and the first that is labelled no. An example
  shows the answer of the person to that question only.

For each annotator, the command prints these results for each method and prompt:

- The agreement and Cohen's kappa for each question and for the decision to accept the pair.
- The agreement to accept the pair, for each case.
- The bad pairs caught: the labelled bad pairs that get a no to the question that they fail.
- The cut-offs of each decision model.
- For each judge, the pairs whose three calls do not all give the same answers, and their share
  of the pairs.
- The time and the tokens, with the columns of the [usage table](#usage-and-cost) of the
  matching benchmark. The seconds are per pair. The time of a pair is the time of all the calls
  for it, with their retries. A judge makes its three calls one after another. The judges of the
  majority can run at the same time, so the slowest judge sets the time of the majority. The
  tokens are the sum over the timed pairs, and the majority has the tokens of its three judges.
  A decision model gives no tokens. The command runs calls for more than one pair at the same
  time, so a time also includes the wait at a busy API.

The command prints the results in the terminal only. It writes no report file. The
[record of the experiment](experiments/test-case-judge.md) gives the structure of the results and
the main finding.

The keys are the same as for the [matching benchmark](#prompts). A method without its key is
not scored, and the command says which variable is not set. A method with a pair that has no
answer is not scored either, and the command shows each failed call. The command exits with
status `1` when a method is not scored against an annotator.

The answers of each method are saved in
`packages/testbed/results/test-case-judge-benchmark/<method-id>.answers.json`. Git does not
track them. Use `--cache` for another folder. The file has `schema_version`, `method`, `model`,
and `answers`. The key of each answer is the SHA-256 of the model, the effort of a judge, the
instructions, and the item text that the call sent. The answer has the item id and its calls:
the answers and the reasons of each call of a judge, or the probability of yes of each question
of a decision model. Each call also has its `usage`: the seconds that it took, and the tokens of
a judge call. An answer without `usage` is not timed. A later run calls a model only for a
request that has no saved answer, so it keeps the saved usage. To time a method again, run it
with a new `--cache` folder.

### Selected Test Case judge

The selected Test Case judge is the judge that decides Groundedness and Validated Coverage in a
run. It is one LLM judge of the benchmark with one of its prompts. The majority of the judges and
the decision models cannot be selected. The file `annotations/test-case-judge.json` keeps the
judge, and `--test-case-judge` gives a run another file. Git does not track the file, because it
holds the agreement of the judge on the labels, and the few-shot prompt holds labelled pairs as
examples. To swap the judge, write a new file. `metis-testbed check test-case-judge select` writes
it from the labels of one annotator.

The choice can change later. When more pairs are labelled, or a second annotator labels them,
run the benchmark again on all the labels. Then select the judge again.

```bash
uv run metis-testbed check test-case-judge select --method <method-id> --prompt <prompt-id> --annotator <name>
```

`--calls` gives the number of calls for each pair in a run, from 1 to 3. The default is 1.

| Field | Content |
|---|---|
| `method` | The id of an LLM judge of the benchmark. |
| `prompt` | The id of a prompt of the judge. |
| `model` | The model on the gateway that the judge calls. |
| `effort` | The reasoning effort of the judge in the benchmark. |
| `instructions` | The system message that the judge reads. The examples of the `few-shot` prompt come from all the labels of the annotator. |
| `calls` | The number of calls for each pair. The majority of the calls decides each question. |
| `queue` | The name of the queue file. |
| `annotator` | The annotator whose labels selected the judge. |
| `labelled_pairs` | The number of labelled pairs. |
| `agreement` | The held-out agreement to accept a pair, in the benchmark. |
| `kappa` | The held-out Cohen's kappa to accept a pair, in the benchmark. It is none when it is not defined. |
| `selected_at` | The time of the selection, in UTC. |

The agreement and the kappa come from the held-out cases, so the labels that give the examples
do not measure them. They use the first `calls` calls of each pair in the benchmark, so they
measure the judge that a run uses. The command uses the saved answers of the benchmark, and it calls the
judge only for a pair that has no saved answer.

## Maintain reference cases

`cases/config.yaml` lists the case folders. Each case README records its sources,
scope, and review decisions. Keep reference material outside `inputs/`; only the
prompt and supporting documents go to Wizard. Store generated Specifications in
`results/`, outside `outputs/reference/`.

Review source coverage, assessable Criteria, and the Expected Behaviours that each Test Case
names. Different wording and Feature groupings can be valid. Record missing input as unresolved. A human must
review each product Grader before it is treated as approved. Schema validation
alone does not establish reference quality.

Write the description of a Criterion as a plain statement about the assistant, with any
condition in the sentence. Give a Criterion the library Grader that assesses its condition, with
the settings that the Grader needs. A Criterion that no library Grader fits has
`metis.library.graders.CriterionJudgeGrader`, as in a Specification that Wizard writes.

Persona metadata is optional and flat. Use `input_style` for communication style;
optional age, occupation, personality, or background values are plain text. Omit
unspecified fields and gender. Scenario metadata can hold `start_prompt` and
`stop_condition`. Engine support for action triggers is planned.

ASSERT-derived cases include source links and MIT licence notices in their case
READMEs. Their inputs and Scenarios are locally authored examples; no ASSERT
pipeline was run. Upstream judge rubrics use `true` for a violation. Keep that
score direction when implementing a Grader.
