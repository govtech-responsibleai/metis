# Test Case judge for Groundedness

Status: complete. The selected Test Case judge is the LLM judge Gemini 4 Neon with the prompt
`few-shot`, at the reasoning effort `medium`, with one call for each pair.

This record gives the structure of the experiment, for a later paper. It holds no result
numbers. [The Specification quality](specification-quality.md) says what Groundedness and
Validated Coverage mean and how they are computed.

## 1. Motivation

- The Specification quality reports Groundedness: the share of the Test Cases of a Specification
  whose pairs are all valid tests. A pair is one Test Case with one Expected Behaviour that the
  Test Case names. Validated Coverage counts only the valid pairs.
- A judge decides each pair. It answers three questions with yes or no, and it accepts the pair
  when all three answers are yes.
- Question: which method gives the same decision as a person most often?

## 2. Data

- The judge set has one Specification for each of the four cases. Each one starts from the
  reference Specification of the case, selects every Expected Behaviour, and adds Personas,
  Scenarios, Test Cases, and fixtures.
- Claude Fable 5.2 (`claude-fable-5-2`) wrote the content of the judge set in December 2026. No
  person wrote or reviewed it before the labels.
- Some pairs are bad on purpose. `test-case-judge/bad-pairs.yaml` names each one, with the
  question whose answer is no.
- The queue holds every claimed pair of the judge set: 100 pairs.
- One case, `enterprise-ai-assistant`, supplies 50 of the 100 pairs.

## 3. Human annotation

- One person labelled all 100 pairs in the annotation view, in December 2026.
- For each pair, the person answered the three questions of the rubric: Behavioural relevance,
  Outcome independence, and Information sufficiency. A note for each answer was optional.
- The person decided from the text only. The judges and the decision models receive the same
  text: the Test Case and the Expected Behaviour as the view shows them.
- The view showed no answer of a method, and it did not show which pairs are bad on purpose.
- The code accepts the labels of more annotators. The benchmark scores each annotator
  separately, so more human labels can be added to the evaluation later.

## 4. Methods

| Group | Method | What decides |
|---|---|---|
| LLM judge | GPT-6.1 Sol, `bedrock.gpt-6.1-sol` | The majority of three calls, at the reasoning effort `medium` |
| LLM judge | Claude Opus 5.5, `bedrock.claude-opus-5-5` | The majority of three calls, at the reasoning effort `medium` |
| LLM judge | Gemini 4 Neon, `gemini-4-neon` | The majority of three calls, at the reasoning effort `medium` |
| LLM judge | Majority of the three judges | The majority of the decisions of the three judges above. It makes no more calls |
| Decision model | `gpt-6-luna` (OpenAI Decisions API) | The probability of yes of each question, at a fitted cut-off |
| Decision model | `gemini-decision-2` (Gemini Decisions API) | The probability of yes of each question, at a fitted cut-off |
| Decision model | Jev, `jev-latest` (TypeSafe API) | The probability of yes of each question, at a fitted cut-off |

The judges are those of the matching benchmark. They are of one tier, and each runs at the
reasoning effort `medium`. So a difference between the judges comes from the model.

A judge can agree more with text from a model of its own family. A Claude model wrote the judge
set, and one judge is a Claude model.

### Prompts

Each method reads each prompt.

| Prompt | What the model reads |
|---|---|
| `rubric` | The rubric with the guidance from before the rules that came from the labels |
| `tuned` | The rubric with the rules that came from all the labels |
| `few-shot` | The `rubric` prompt, with examples from the labels of the other cases |

The `rubric` prompt was written before any label was read. The `tuned` prompt has rules that
came from all the labels, so its scores are optimistic. An example of the `few-shot` prompt has
the content of a pair and the three answers of the person, without the notes.

## 5. Evaluation protocol

- Held-out by case, in four folds. The case of a pair is the Specification that it comes from.
  For each held-out case, the cut-off of each question of a decision model is fitted on the
  other cases, and the few-shot examples come from the other cases. No method is scored on the
  labels that set its cut-off or give its examples.
- Measures: the agreement and Cohen's kappa for each question and for the decision to accept
  the pair, for all pairs and for each case. The bad pairs caught: the bad pairs that get a no
  to the question that they fail.
- Selection rule: the highest held-out Cohen's kappa of the decision to accept a pair. A gap of
  less than about 0.1 is a tie. In a tie, the more stable method wins: the one whose three calls
  differ on fewer pairs.

## 6. Results

- `metis-testbed check test-case-judge benchmark` prints the tables. The numbers are kept with
  the labels.
- Structure of the results:
  - agreement and Cohen's kappa of each method and prompt, for each question and to accept a
    pair;
  - agreement to accept a pair, for each case;
  - bad pairs caught;
  - the cut-offs of each decision model, for each held-out case;
  - repeat calls: the pairs whose three calls of a judge do not all give the same answers;
  - usage of each method and prompt: the median and the longest seconds of a pair, and the
    input, output, and reasoning tokens.
- Main finding: Gemini 4 Neon with the `few-shot` prompt agrees with the person most often, and
  its lead over the next method is more than the tie margin. Its three calls also differ on the
  fewest pairs.
- The examples of the `few-shot` prompt help each judge. The `tuned` prompt does not help any
  judge to accept a pair, although its rules came from the labels.
- The judge whose family wrote the judge set does not agree most often.
- Information sufficiency is the hardest question for every LLM judge.
- Gemini 4 Neon is the slowest judge per pair. Its cost per pair is close to that of Claude Opus
  5.5.
- The selected judge makes one call for each pair. The benchmark made three calls, and the
  agreement of the first call alone is close to that of the majority of three. One call costs a
  third as much, and a run can have more than a hundred pairs.
- The selected judge is saved with `metis-testbed check test-case-judge select`.

### Examples of the selected judge

A run judges a new Specification, which is not one of the four cases. So the selected judge
reads one set of examples, which comes from all the labels. For each question, the set has the
first pair in queue order that is labelled yes and the first that is labelled no.

This is not a limit of the result:

- The benchmark used this same set for one held-out case. For each of the other cases, one of
  the four examples was different. So the prompt of the selected judge differs from each
  measured prompt by at most one example.
- No score of the benchmark used an example from the case that it scored. So the examples do
  not make the held-out scores too high, and a different example has no known direction of
  effect.

## 7. Limits

- One person labelled the pairs.
- The pairs come from four cases, and one case supplies half of them. A small case gives a
  kappa that one or two pairs can change a lot.
- A model wrote the judge set, so its pairs can differ from the Test Cases that the Wizard
  writes.
- The same effort name gives very different thinking budgets across vendors. The reasoning
  tokens in the usage table show the real difference.
- The answers of the decision models were saved without their usage, so they are not timed.

## 8. Data and reproduction

- The labels, the queue, the answers of the models, the selected judge, and the results are not
  in the repository. The owner of the labels keeps them.
- The answers of the models are saved in `packages/testbed/results/test-case-judge-benchmark/`,
  one file for each method. A rerun calls a model only for a request that has no saved answer.
- With more labels, or with another model, run the benchmark again and select the judge again.
