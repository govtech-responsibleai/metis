# Matching method for the Profile match

Status: complete. The selected matcher is the decision model `gemini-decision-2` with the prompt
`levels-core`.

This record gives the structure of the experiment, for a later paper. It holds no result
numbers. [The Profile match](profile-match.md) says what the measure means and how it is
computed.

## 1. Motivation

- The Profile match counts how many reference items a run finds (Profile recall) and how many
  generated items are real (Profile precision).
- The scorer pairs each generated item with a reference item, but a similarity is not a
  decision. A pairing needs a yes or no: are the two items the same item?
- Question: which matching method gives the same answer as a person most often?

## 2. Data

- The Wizard ran on the four cases, one time with each of three interview models, with the
  Interview skipped, on 10 December 2026. The embedding model was `text-embedding-3-large`.
- The Profile match has two steps: the scorer selects the pairs, and then a method decides each
  pair. This experiment compares the methods for the second step only.
- The queue holds every pair that the scorer selected in the three runs: 158 pairings of
  Features, Expected Behaviours, and Criteria, with similarities from 0.27 to 0.92. The queue
  command takes a sample of at most 500 pairings, so no pairing was left out.
- The pairings are fixed. Each method decides only on the pairings that the scorer selected.

| Interview model | Features | Expected Behaviours | Criteria | All |
|---|---:|---:|---:|---:|
| GPT-6 Sol | 9 | 16 | 38 | 63 |
| Claude Sonnet 5.5 | 8 | 13 | 28 | 49 |
| Gemini 4 Neon | 7 | 13 | 26 | 46 |
| All | 24 | 42 | 92 | 158 |

| Case | Pairings |
|---|---:|
| `enterprise-ai-assistant` | 90 |
| `billing-support` | 30 |
| `travel-planner-langgraph` | 23 |
| `incident-triage` | 15 |

The runs and the queue came from these commands:

```bash
INTERVIEW_MODEL=bedrock.gpt-6-sol INTERVIEW_CONTEXT_TOKENS=300000 \
  uv run metis-testbed eval wizard --target-version threshold-gpt-6-sol
INTERVIEW_MODEL=bedrock.claude-sonnet-5-5 uv run metis-testbed eval wizard --target-version threshold-claude-sonnet-5-5
INTERVIEW_MODEL=gemini-4-neon uv run metis-testbed eval wizard --target-version threshold-gemini-4-neon

uv run metis-testbed check matcher queue <the three run folders> --size 500 --seed 0
```

GPT-6 Sol needs the higher `INTERVIEW_CONTEXT_TOKENS` for `enterprise-ai-assistant`, because
the default limit of 128,000 stops that case. Each run shows that case as `incomplete`: Wizard
completes the Specification and then waits at the review of the Test Cases, which the one-shot
run does not answer. The pairings of the case are used.

## 3. Human annotation

- One person labelled all 158 pairings in the annotation view, in December 2026.
- For each pairing, the person labelled whether the two selected items are the same item, and
  so a match. The question was "Are they the same item?".
- The person decided from the text only, with the parent item as context. The judges and the
  decision models receive the same text: the pairing as the view shows it, with the question,
  the detail, and the notes of the tab.
- The view showed no similarity, no run, and no answer of a method.
- The code accepts the labels of more annotators. Each label keeps the name of its annotator,
  the benchmark scores each annotator, and it reports the agreement between annotators. So more
  human labels can be added to the evaluation later.

## 4. Methods

| Group | Method | What decides |
|---|---|---|
| Embedding | Best threshold, `text-embedding-3-large` | The similarity, at a fitted cut-off |
| Decision model | `gpt-6-luna` (OpenAI Decisions API) | The probability of yes, at a fitted cut-off |
| Decision model | `gemini-decision-2` (Gemini Decisions API) | The probability of yes, at a fitted cut-off |
| Decision model | Jev, `jev-latest` (TypeSafe API) | The probability of yes, at a fitted cut-off |
| LLM judge | GPT-6.1 Sol, `bedrock.gpt-6.1-sol` | The majority of three calls, at the reasoning effort `medium` |
| LLM judge | Claude Opus 5.5, `bedrock.claude-opus-5-5` | The majority of three calls, at the reasoning effort `medium` |
| LLM judge | Gemini 4 Neon, `gemini-4-neon` | The majority of three calls, at the reasoning effort `medium` |
| LLM judge | Majority of the three judges | The majority of the decisions of the three judges above. It makes no more calls |

The benchmark has eight methods. Each judge is a method of its own, and the majority of the
three judges combines their decisions. The three judges are of one tier, and each runs at the
reasoning effort `medium`. So the tier and the thinking budget are the same for each judge, and
a difference between the judges comes from the model. Without a setting, the default of each
vendor differs. For example, Claude Opus 5.5 does not think at all, and Gemini 4 Neon thinks as
at `high`.

Each judge is of the same family as one interview model of the runs. So a model family can
still favour its own run.

### Prompts

The models read the question, the detail, and the notes of the annotation tab, and the pairing
as the view shows it. This is the prompt `person`. Five methods also ran with more prompts: the
three judges GPT-6.1 Sol, Claude Opus 5.5, and Gemini 4 Neon, and the decision models Jev and
`gemini-decision-2`. The decision models do not read `reason`.

| Prompt | What it adds |
|---|---|
| `levels` | What a Feature, an Expected Behaviour, and a Criterion are |
| `core` | Compare the main requirement. More detail on one side does not make the items different |
| `levels-core` | Both of the above |
| `reason` | Judges only. A short reason before the answer |

All prompts were written before any label was read, and no prompt was changed after the
results.

## 5. Evaluation protocol

- Held-out by run, in three folds. A fitted method sets its cut-off on two runs and decides the
  third run. No method is scored on the labels that set its cut-off.
- The prompt is selected in the same way: for each fold, the prompt with the fewest errors on
  the two other runs decides the held-out run.
- Measures: false matches, missed matches, and agreement, the share of the pairings where the
  method gives the same answer as the person. They are counted for each level, for all levels,
  and for each run.
- Selection rule: the highest held-out agreement. When two methods are close, the cheaper and
  more stable one wins.

## 6. Results

- `metis-testbed check matcher compare` prints the tables. The numbers are kept with the labels.
- Structure of the results:
  - agreement of each method and prompt, for all levels and for each level;
  - agreement for each held-out run;
  - the cut-off and the prompt that each fold selected;
  - repeat calls: how often a second call gives a different answer;
  - usage of each method and prompt: the median and the longest seconds of an item, and the
    input, output, and reasoning tokens;
  - the cost of each judge, from its tokens and the price of its model.
- Main finding: the decision models agree with the person most often. `gemini-decision-2` has
  the highest held-out agreement, and it gives the same answer on a repeat call. Jev is close,
  but its best prompt changes from run to run, and `jev-latest` is not a fixed version.
- The judges make few false matches. Most of their errors are missed matches.
- The methods make their errors on the same pairings much more often than chance gives.
- The selected matcher is saved with `metis-testbed check matcher select`. The cut-off and the
  prompt are then set on all the labels.

## 7. Limits

- One person labelled the pairings.
- The labels come from three runs on four cases, and one case supplies most of the pairings.
  The Feature level has few pairings.
- A wrong pairing of the scorer is not measured.
- `gemini-decision-2` is in preview, so its answers can change.
- The same effort name gives very different thinking budgets across vendors. At `medium`, Gemini
  4 Neon used about 45 times the reasoning tokens of GPT-6.1 Sol on the test pairs. The
  reasoning tokens in the usage table show the real difference.

## 8. Data and reproduction

- The labels, the queue, the answers of the models, and the results are not in the repository.
  The owner of the labels keeps them and gives them on request. The run folders are run data and
  stay in the worktree of the experiment.
- To see the numbers, put the two files of the queue into `annotations/` and run
  `uv run metis-testbed check matcher compare`.
- The answers of the models are saved in `packages/testbed/results/matching-benchmark/`, one file
  for each method and prompt. A rerun calls a model only for a request that has no saved answer.
- With more labels, or with another model, run the benchmark again and select the matcher again.
