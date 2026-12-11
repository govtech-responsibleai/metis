# Similarity threshold: the labelling

Status: the labelling is complete. No threshold is confirmed.

This record belongs to Experiment 1 (see "Set the similarity threshold" in the README). It
states what was run and what was labelled. It holds no result.

## Question

The similarity scorer pairs each generated item with a reference item. Does a similarity
threshold separate the pairings that a person calls the same item from the pairings that a
person calls different?

## What was run

Wizard ran on the four cases with the Interview skipped, one time with each interview model,
on 10 December 2026. The embedding model was `text-embedding-3-large`.

```bash
INTERVIEW_MODEL=bedrock.gpt-6-sol INTERVIEW_CONTEXT_TOKENS=300000 \
  uv run metis-testbed eval wizard --target-version threshold-gpt-6-sol
INTERVIEW_MODEL=bedrock.claude-sonnet-5-5 uv run metis-testbed eval wizard --target-version threshold-claude-sonnet-5-5
INTERVIEW_MODEL=gemini-4-neon uv run metis-testbed eval wizard --target-version threshold-gemini-4-neon

uv run metis-testbed check matcher queue <the three run folders> --size 500 --seed 0
uv run metis-testbed check annotate
uv run metis-testbed check matcher threshold
```

GPT-6 Sol needs the higher `INTERVIEW_CONTEXT_TOKENS` for `enterprise-ai-assistant`, because
the default limit of 128,000 stops that case. Each run shows that case as `incomplete`: Wizard
completes the Specification and then waits at the review of the Test Cases, which the
one-shot run does not answer. The pairings of the case are used.

## What was labelled

The queue has every pairing of the three runs: 158 pairings, with similarities from 0.27 to
0.92. One person labelled all of them on 10 December 2026. The question was "Are they the
same item?", and the instruction was to decide from the text only, with the parent as context.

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

## Results

The results are not in this record. The answers of the person, the proposed threshold, and
its error rate are held with the labels until the benchmark of the matching methods is
complete. A result that is published before that benchmark could be read as the final one.

To see the current numbers, put the two files of the queue into `annotations/` and run
`uv run metis-testbed check matcher threshold`. The command saves nothing.

## Limits

- One person labelled the pairings, so the agreement between annotators is not measured.
- An error rate is counted on the labels that the threshold is proposed from. The rate on new
  pairings can be higher.
- The pairings come from four cases, and `enterprise-ai-assistant` supplies 90 of the 158.
- Each interview model has one run, and the runs use one embedding model.
- The limits of the method are in "Limits" of "Set the similarity threshold" in the README.

## Next step

The benchmark of the matching methods compares the similarity threshold, another embedding
model, a decision model, and an LLM judge with these labels (see "Benchmark of the matching
methods" in the README). The decision on the threshold waits for that result.

## Data

The queue and the label file are held-out data and are not in the repository (see "Labels
stay out of the repository" in the README). The owner of the labels holds them and gives them
on request. The run folders are run data and stay in the worktree of the
experiment.
