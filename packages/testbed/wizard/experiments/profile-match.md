# Profile match

The testbed measures a Specification in two ways:

| Measure | Kind | What it does |
|---|---|---|
| [Profile match](profile-match.md) | With a reference | Compares the Profile of the generated Specification with the Profile of a reference Specification. A person confirmed each reference before it was used. |
| [Specification quality](specification-quality.md) | Without a reference | Scores the Test Cases and the Expected Behaviours of the generated Specification on their own. |

The Profile match is the measure with a reference. It finds the items of the generated Profile
and of the reference Profile that are the same item. Then it counts how many reference items the
generated Specification captured, and how many generated items are in the reference.

This document says what the Profile match means and how it is computed. The record of the
experiment that selected the matcher is in [the matching method record](matching-method.md). The
commands and the files are in [the README](../README.md#matcher).

## 1. Validity

The Profile match gives evidence for the content validity of the Profile ([Adcock and Collier,
2001], [Bean et al., 2025], [Agarwal et al., 2026]). Content validity asks whether a measure
covers all the parts of what it must measure, and nothing else. For the Profile, the question is:
which requirements of the target did the Specification capture? Profile recall shows the
requirements that the Specification has, and Profile precision shows the items that are not
requirements of the target.

The Criteria of an Expected Behaviour give evidence for substantive validity, a part of content
validity ([Jacobs and Wallach, 2021], [Lucassen et al., 2016]). Do the Criteria capture the
observable properties that the Expected Behaviour needs? The Profile match compares the Criteria
with the reference, and the user also reviews them.

A measure that depends on an LLM also needs a check. The matcher is an LLM, so it is used only
after it agrees with the labels of a person. The matching method record gives that check.

## 2. The levels

The Profile has three levels:

| Level | What is compared |
|---|---|
| Feature | The name and the description |
| Expected Behaviour | The name and the description, within the Feature pairs |
| Criterion | The name and the full description, within the Expected Behaviour pairs |

The Graders and the Test Cases are not part of the Profile match. The Specification quality
measures the Test Cases.

## 3. How a match is found

At each level, the match has two steps.

1. **Select the pairs.** The scorer computes the embedding similarity of each reference item with
   each generated item. Then it selects the pairs with the highest total similarity, with at most
   one partner for each item. The number of pairs is the smaller of the two item counts. A pair
   can have a low similarity, because this step does not decide a match.
2. **Decide each pair.** The matcher decides whether the two items of each pair are the same
   item. A pair that the matcher accepts is a match.

The embedding is fast, and it finds the likely partner of each item. The matcher is slower, and
it decides. The matcher is the method of the matching benchmark that agrees best with the labels
of a person.

## 4. Profile recall and Profile precision

At each level:

```text
Profile recall    = matches / reference items
Profile precision = matches / generated items
```

Profile recall asks: how many of the reference items did the Wizard find? Profile precision
asks: how many of the generated items are real items of the reference?

For example, a reference has 10 Features, and the Wizard writes 8. The matcher accepts 6 of the
pairs. Profile recall is 6 / 10 = 0.6, and Profile precision is 6 / 8 = 0.75. A missing Feature
lowers recall. An extra Feature that is not in the reference lowers precision.

For all the cases of a run, the counts of the cases are added, and then divided one time. So a
case with more items has more weight.

## 5. The one value

The one Profile match value is the mean over the three levels of the F1 of each level:

```text
F1 of a level        = 2 * recall * precision / (recall + precision)
Profile match value  = (F1 of Features + F1 of Expected Behaviours + F1 of Criteria) / 3
```

The F1 is high only when both recall and precision are high. In the example above, the F1 of the
Features is 2 * 0.6 * 0.75 / (0.6 + 0.75) = 0.67.

The run reports Profile recall and Profile precision. The Interview Gym computes the one value
from them.

## 6. How a run reports it

The run prints the table "Profile recall and Profile precision" for each case and for all the
cases, and it saves the values in `run.json` and `report.md`. The report names the matcher and
its agreement with the person.

The run reports no Profile recall and no Profile precision when no matcher is selected. It also
reports none when the matcher cannot decide every pair, for example when a key is not set or a
call fails. The report says why.

## 7. How the value is used

- **The selection of the Interview method.** Each Interview configuration of the Interview Gym
  gets the Profile match and the Specification quality. The two are reported side by side, and
  they are not combined. A configuration is the best only if it is first, or tied for first, on
  both. The selection rule, with the margin of a tie, is agreed before the comparison runs.
- **The skipped Interviews.** Each Interview is compared with the skipped Interview with the
  minimal input and with the skipped Interview with the full input. The skipped Interview with
  the full input shows how well the Wizard writes a Profile when it has all the information.

## 8. Limits

- The matcher results are reported only after the matcher agrees with the labels of a person.
  One person labelled the pairs, and the agreement is in the matching method record.
- The labels cover only the pairs that the scorer selected with `text-embedding-3-large`. When
  the real partner of a reference item is not selected, the match is missed, and the labels do
  not measure how often this happens.
- An Expected Behaviour is paired only within a Feature pair that the scorer selected, and a
  Criterion only within an Expected Behaviour pair. So a reference Feature with no partner also
  leaves its Expected Behaviours and its Criteria with no partner.
- The reference is one correct Profile. A generated item that is correct but is not in the
  reference lowers precision.

## References

- [Adcock and Collier, 2001]. Measurement Validity: A Shared Standard for Qualitative and Quantitative Research.
- [Agarwal et al., 2026]. AI-Assisted Systematization for Evaluating GenAI Systems.
- [Bean et al., 2025]. Measuring what Matters: Construct Validity in Large Language Model Benchmarks.
- [Jacobs and Wallach, 2021]. Measurement and Fairness.
- [Lucassen et al., 2016]. Improving Agile Requirements: The Quality User Story Framework and Tool.

[Adcock and Collier, 2001]: https://polisci.berkeley.edu/sites/default/files/people/u3827/APSR2001-Validity.pdf
[Agarwal et al., 2026]: https://arxiv.org/abs/2605.26001
[Bean et al., 2025]: https://arxiv.org/abs/2511.04703
[Jacobs and Wallach, 2021]: https://arxiv.org/abs/1912.05511
[Lucassen et al., 2016]: https://link.springer.com/article/10.1007/s00766-016-0250-x
