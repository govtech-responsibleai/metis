# Matching method: the benchmark

Status: the benchmark is complete. No matching method is selected yet.

This record belongs to the Profile match. It states what was run and how the matching methods
were compared. It holds no result. The labels are described in
[the similarity labelling](similarity-threshold.md).

## Question

The Profile match needs a decision for each pairing of the scorer: are the reference item and the
generated item the same item? Which matching method gives the same answer as a person most often?

## What was run

The command ran on 23 and 24 December 2026, on the 158 labelled pairings of
`similarity-pairs.queue.json`.

```bash
uv run metis-testbed check matcher compare
```

| Method | What decides | Calls for each pairing |
|---|---|---:|
| Best threshold, `text-embedding-3-large` | The similarity of the pairing, at a fitted cut-off | 0 |
| Decision model `gpt-6-luna` | The probability of yes from the OpenAI Decisions API, at a fitted cut-off | 1 |
| Decision model `gemini-decision-2` | The probability of yes from the Gemini Decisions API, at a fitted cut-off | 1 |
| Decision model Jev (`jev-latest`) | The probability of yes from the TypeSafe API, at a fitted cut-off | 1 |
| Judge GPT-6 Sol | The majority of three calls | 3 |
| Judge Claude Sonnet 5.5 | The majority of three calls | 3 |
| Judge Gemini 4 Neon | The majority of three calls | 3 |
| Majority of the three judges | The majority of the three judges | 0 more |

Each method decides only on the pairings that the scorer made, because the labels cover only those
pairings. A wrong pairing of the scorer is not measured.

A fitted method is fitted on the labels of two runs and decides the pairings of the third run, one
time for each run. So no fitted method is scored on the labels that set its cut-off. The judges are
not fitted.

The command reports, for each method, the false matches, the missed matches, and the agreement:
the share of the labelled pairings where the method gives the same answer as the person. It
reports them for each level, for all levels, and for each run. The judges and two decision models
are of the same family as an interview model, so the table for each run shows a preference for one
family.

### Prompts

The judges and the decision models read the question, the detail, and the notes of the annotation
tab, and the pairing as the annotation view shows it. This is the prompt `person`. Judge GPT-6 Sol,
Jev, and `gemini-decision-2` also ran with four more prompts:

| Prompt | What it adds to the rules of the person |
|---|---|
| `levels` | What a Feature, an Expected Behaviour, and a Criterion are |
| `core` | Compare the main requirement. More detail on one side does not make the items different |
| `levels-core` | Both of the above |
| `reason` | Judges only. The judge gives a short reason before its answer |

All prompts were written before any answer of a person was read, and none was changed after the
results. To try several prompts and keep the best one on all labels would give a number that is too
good. So the prompt is selected like the cut-off: for each run, the prompt with the fewest errors on
the other two runs decides the held-out run. The row "prompt selected per run" is the fair result.

### Checks of the run

- A second run read every answer from the cache, made no call, and printed the same tables.
- `gemini-decision-2` gave the same probability again on 20 of 20 pairings. Jev gave slightly
  different probabilities on a second call, so a pairing near its cut-off can change.
- The methods make their errors on the same pairings much more often than chance gives. So a
  pairing that is hard for one method is hard for the others too.

## Limits

- One person labelled the pairings, so the agreement between annotators is not measured.
- The labels come from three runs on four cases, and `enterprise-ai-assistant` supplies 90 of the
  158 pairings. The Feature level has 24 labelled pairings, so its numbers are coarse.
- The methods decide only on the pairings of the scorer. A wrong pairing is not measured.
- `gemini-decision-2` is in preview, and `jev-latest` is not a fixed version, so their answers can
  change.

## Next step

The owner of the labels selects the matching method. The selected method then becomes the matcher
of the testbed, and a testbed run reports Profile recall and Profile precision with it.

## Data

The results are not in the repository. The owner of the labels keeps them with the labels, and a
person who has the labels can run the command again to see them. The labels, the queue, and the
answers of the models are held-out data or run data, and are not in the repository either. In the
worktree of this experiment, the answers are in `packages/testbed/results/matching-benchmark/`,
with one file for each method and prompt.
