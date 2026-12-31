# Specification quality

The testbed measures a Specification in two ways:

| Measure | Kind | What it does |
|---|---|---|
| [Profile match](profile-match.md) | With a reference | Compares the Profile of the generated Specification with the Profile of a reference Specification. A person confirmed each reference before it was used. |
| [Specification quality](specification-quality.md) | Without a reference | Scores the Test Cases and the Expected Behaviours of the generated Specification on their own. |

The Specification quality is the measure without a reference. It says how good the Test Cases
and the Expected Behaviours of one Specification are. So it can score any Specification, also
one for a product that has no reference. A run also scores the reference, so the two scores can
be compared.

This document says what each score means and how it is computed. The record of the Test Case
judge is in [the Test Case judge record](test-case-judge.md). The commands and the files are in
[the README](../README.md#specification-quality).

## 1. The parts of the value

The one Specification quality value has three parts, with equal weights:

```text
Specification quality = (Validated Coverage + Groundedness + Distinctness) / 3
```

Each part is from 0 to 1, and higher is better. Each part asks a different question.

| Part | Question | Validity | References |
|---|---|---|---|
| Validated Coverage | Does each Expected Behaviour have enough good Test Cases? | Content validity of the Test Cases as a set | [Bean et al., 2025]. [Chouldechova et al., 2024]. |
| Groundedness | Of the Test Cases that the Wizard wrote, how many are correct? | Face validity of each Test Case | [Bean et al., 2025]. |
| Distinctness | Do the Test Cases and the Expected Behaviours differ from each other? | Discriminant validity of the Test Cases and of the Expected Behaviours as sets | [Bean et al., 2025]. [Salaudeen et al., 2025]. [Friedman and Dieng, 2023]. |

Each part gives evidence for one kind of validity ([Adcock and Collier, 2001], [Bean et al.,
2025]):

- **Content validity.** The measure covers all the parts of what it must measure. Here, the Test
  Cases test all the measured Expected Behaviours, each one as much as its risk needs.
  [Chouldechova et al., 2024] asks an evaluation to state whether its scenarios cover the typical
  use.
- **Face validity.** A person who reads an item agrees that it measures what it claims to
  measure. Here, a reader agrees that a Test Case tests the Expected Behaviours that it names.
  The Test Case judge reads each pair as that person does, and the benchmark checks it against
  the labels of a person.
- **Discriminant validity.** Each item measures a different thing. Here, the Expected Behaviours
  do not repeat each other, and the Test Cases do not repeat each other.

A pair is one Test Case with one Expected Behaviour that it names. A Test Case that names three
Expected Behaviours has three pairs.

## 2. The Test Case judge

Validated Coverage and Groundedness need a decision for each pair: is the Test Case a valid
test of the Expected Behaviour? The Test Case judge decides. It is an LLM that answers three
questions for each pair:

- **Behavioural relevance.** Does the combination of the Persona and the Scenario trigger the
  Expected Behaviour?
- **Outcome independence.** Does the Test Case avoid giving away the expected response, or
  deciding the outcome for the Target?
- **Information sufficiency.** Do the Persona, the Scenario, and the fixtures give what the
  session needs to test the Expected Behaviour?

The judge answers each pair three times, and the majority of the three calls decides each
question. The judge accepts a pair when the answer to all three questions is yes.

A person labelled pairs with the same three questions, and the benchmark selected the judge that
agrees best with the person. The README gives the rubric and the benchmark.

## 3. Validated Coverage

Wizard rates the importance and the complexity of each measured Expected Behaviour, and the
user can correct the ratings. The two ratings give the recommended number of Test Cases:

| Importance | Low complexity | Medium complexity | High complexity |
|---|---|---|---|
| Low | 1 | 2 | 3 |
| Medium | 2 | 3 | 4 |
| High | 3 | 4 | 5 |

The ratings also give the weight of the Expected Behaviour: its importance times its
complexity, where low is 1, medium is 2, and high is 3. So the weight is from 1 to 9.
The numbers in both are placeholders. Wizard also gives each Persona and each Scenario a type.

The computation has three steps:

1. For each measured Expected Behaviour, count its pairs that the judge accepts.
2. Divide the count by the recommended number. The highest ratio is 1, so extra Test Cases do
   not add more.
3. Take the average of the ratios, with the weights.

Coverage, without "Validated", counts every pair that a Test Case claims. The run reports both.
The difference between them shows how much of the Coverage the judge does not accept.

The Coverage efficiency curve gives, for each number k, the highest Coverage that any set of k
Test Cases reaches. The run reports how many Test Cases reach 90% of the Coverage of all the Test
Cases. The curve uses Coverage, which counts every claimed pair.

## 4. Groundedness

Groundedness is the number of Test Cases that the judge accepts, divided by the number of Test
Cases. The judge accepts a Test Case only when it accepts every pair of that Test Case. A Test
Case that names no Expected Behaviour is not accepted.

A Test Case counts as one unit, however many Expected Behaviours it names. A Test Case that makes
one wrong claim is not a correct Test Case, so it fails as a whole. Thus a Test Case that tests
several Expected Behaviours must be correct for each of them.

## 5. Distinctness

A distinctness comes from a Vendi score ([Friedman and Dieng, 2023]). The Vendi score is the
number of different items that a set is worth. A distinctness is the Vendi score divided by the
number of items. It is 1 when all the items differ, and 1 divided by the number of items when
they are all the same.

The computation has three steps:

1. Embed the text of each item, and compute the cosine similarity of each two items.
2. Divide the similarity matrix by the number of items, and find its eigenvalues.
3. The Vendi score is the exponential of the entropy of the eigenvalues.

For example, take three Scenarios. Two of them have the same text, and the third is not like
them. The eigenvalues are 2/3 and 1/3, the Vendi score is about 1.89, and the distinctness is
1.89 divided by 3, which is 0.63.

A Vendi score sees a group of items that repeat each other. An average of the similarity of each
two items does not. For example, a set of three Scenarios where each two have the similarity
0.33 has the distinctness 0.90. A set where two Scenarios are the same and the third is not like
them has the same average similarity, 0.33, but its distinctness is 0.63.

Distinctness has two parts:

- **The Test Case distinctness** is the mean of the Persona distinctness and the Scenario
  distinctness. The run also counts the repeated pairs: two or more Test Cases with the same
  Persona and the same Scenario.
- **The Expected Behaviour distinctness** is the distinctness of the Expected Behaviours. The run
  also names at most five sets of two Expected Behaviours that are most alike.

Distinctness is the mean of the two parts.

## 6. An example

A Specification has two Expected Behaviours, A and B. Each one needs two Test Cases, and they
have the same weight.

**Specification 1.** The Wizard writes one Test Case for A, and the judge accepts it.

- Validated Coverage: A has 1 of 2, and B has 0 of 2. The average is 0.25.
- Groundedness: 1 of 1 Test Case is accepted, which gives 1.0.

All its Test Cases are good, but there are not enough of them.

**Specification 2.** The Wizard writes two good Test Cases for A, two good Test Cases for B,
and two more Test Cases that the judge rejects.

- Validated Coverage: A has 2 of 2, and B has 2 of 2, which gives 1.0.
- Groundedness: 4 of 6 Test Cases are accepted, which gives 0.67.

There are enough good Test Cases, but the Specification also has bad ones.

With Validated Coverage only, Specification 2 gets a full score, and its bad Test Cases do not
show. With Groundedness only, Specification 1 gets a full score, and it leaves B with no Test
Case. Thus the value has both.

Validated Coverage and Groundedness are like a recall and a precision. A rejected Test Case
always lowers Groundedness. It also lowers Validated Coverage when an Expected Behaviour then has
fewer accepted Test Cases than it needs.

## 7. How a run computes and reports it

A testbed run computes the scores for the generated Specification and for the reference of each
case. The code scores, Coverage and Distinctness, make no model call apart from the embeddings.
After the cases run, the selected Test Case judge decides every pair of the generated
Specifications and the references. Then the run adds Validated Coverage, Groundedness, and the
one value.

The run prints the table "Specification quality", next to the Profile match, and saves the
scores in `run.json` and `report.md`. A score that cannot be computed shows "not computed", and
the run says why. Without a selected judge, the run reports no Validated Coverage, no
Groundedness, and no value.

The score functions are in `packages/wizard/src/metis/wizard/metrics/`. They are in the Wizard
package, so that the Wizard can show the scores to the user later.

## 8. How the value is used

- **The selection of the Interview method.** Each Interview configuration of the Interview Gym
  gets the Profile match and the Specification quality. The two are reported side by side, and
  they are not combined. A configuration is the best only if it is first, or tied for first, on
  both. The selection rule, with the margin of a tie, is agreed before the comparison runs.
- **The reference as a baseline.** The reference is the target that the Wizard tries to reach,
  so its scores are a baseline for the scores of a generated Specification. A low score of a
  reference is a reason to review the reference.
- **The user of the Wizard.** Later, the Wizard shows the user a chart of Distinctness and the
  Coverage efficiency chart. There, each Expected Behaviour gets a colour: green when it has its
  recommended number of Test Cases, yellow when it has fewer, and red when it has none.
  Validated Coverage needs the judge, so it can come after the first release.

## 9. Checks of the scores

Seeded defects check the scores that code computes. Each test puts one known defect into a small
Specification, computes the score again, and checks the change:

| Defect | Result |
|---|---|
| Remove the only Test Case of an Expected Behaviour | Coverage falls. |
| Add a Test Case with the same Persona and Scenario as another | The run reports a repeated pair. |
| Add a copy of an Expected Behaviour | The copy and the original are the most alike pair, and the Expected Behaviour distinctness falls. |

The tests give fixed vectors in place of the embeddings, so they make no model call. A fixed
vector cannot show that a real embedding model sees a paraphrase. A real check did that one time.
It added three paraphrases of Expected Behaviours to the reference of `enterprise-ai-assistant`,
and one exact copy as a control, and it embedded them with the embedding model of the run. Each
paraphrase was most alike to its original, and each pair was among the five pairs of the report.
For one paraphrase, the margin over the most alike pair of the reference was small. Three
paraphrases on one reference show that the check can work. They do not give a rate of detection.

The Test Case judge has its own check: the judge set has pairs that are bad on purpose, and the
benchmark compares the judge with the labels of a person.

## 10. Limits

- The judge results are reported only after the judge agrees with the labels of a person. One
  person labelled the pairs, and the agreement is in the record of the Test Case judge.
- The recommended numbers of Test Cases are placeholders. No study has validated them.
- No level of a good score is set. A score is read by comparison: between Interview
  configurations, and between a generated Specification and its reference.
- The equal weights of the three parts are a choice. They are not fitted to data.
- A distinctness depends on the embedding model. Compare distinctness values only when they use
  the same embedding model.
- Coverage counts the number of Test Cases. A higher number of Test Cases does not make a better
  Specification unless the Test Cases are good and they differ, so the value also has
  Groundedness and Distinctness.

## References

- [Adcock and Collier, 2001]. Measurement Validity: A Shared Standard for Qualitative and Quantitative Research.
- [Bean et al., 2025]. Measuring what Matters: Construct Validity in Large Language Model Benchmarks.
- [Chouldechova et al., 2024]. A Shared Standard for Valid Measurement of Generative AI Systems' Capabilities, Risks, and Impacts.
- [Friedman and Dieng, 2023]. The Vendi Score: A Diversity Evaluation Metric for Machine Learning.
- [Salaudeen et al., 2025]. Measurement to Meaning: A Validity-Centered Framework for AI Evaluation.

[Adcock and Collier, 2001]: https://polisci.berkeley.edu/sites/default/files/people/u3827/APSR2001-Validity.pdf
[Bean et al., 2025]: https://arxiv.org/abs/2511.04703
[Chouldechova et al., 2024]: https://arxiv.org/abs/2412.01934
[Friedman and Dieng, 2023]: https://arxiv.org/abs/2210.02410
[Salaudeen et al., 2025]: https://arxiv.org/abs/2505.10573
