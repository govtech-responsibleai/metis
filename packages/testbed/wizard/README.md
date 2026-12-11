# METIS testbed

The testbed checks how well Wizard turns product information into a Specification.
It compares each generated Specification with a human-reviewed reference.

## Method

This is a growing document. It describes the method as it is now, and it changes when an
experiment, an ablation, or new research is added. Treat it as the current plan, and update it
with the work.

The testbed asks: does METIS write a good evaluation Specification? It takes ideas from two
disciplines.

- **Measurement validity** says when a measure reflects the concept that it claims to measure.
  It gives the kinds of validity that the testbed checks at each level of a Specification.
- **Requirements elicitation** studies how an interview finds what a user needs, including what
  the user did not state. It gives the Interview Gym.

The testbed has three broad experiments for now.

| Experiment | Question |
|---|---|
| 1. Specification construct | Does the Specification have content validity, face validity, and discriminant validity when Wizard has full information? |
| 2. Interview elicitation gym | Which interview style finds the most requirements that the user did not state? |
| 3. User scores | Do higher Coverage, Groundedness, and Distinctness mean better Test Cases? |

Two rules apply to every experiment.

- **Construct reliability.** Each run is repeated more than once on each case, so that the
  results account for test-retest reliability.
- **Human validation.** A result that depends on an LLM is reported only after a person has
  validated that LLM against human annotations.

The ground rules for this work, including the rules for human-validated
data, are in [AGENTS.md](../AGENTS.md).

### Validity types

Each level of a Specification maps to one kind of validity. The user writes or approves every
Feature, Expected Behaviour, and Criterion, so the Profile has no score for the user. The user
scores are about the Test Cases.

| Level | Validity | Measures | References |
|---|---|---|---|
| Interview | Content validity of what the Interview elicits | Elicitation recall. Traceability to the final Profile. Profile recall and Profile precision of the final Specification, against a floor and a ceiling. | [Jin et al., 2026]. [Korn et al., 2025]. [van Lamsweerde, 2001]. |
| Features and Expected Behaviours | Content validity | Profile recall and Profile precision, with the Interview skipped. | [Adcock and Collier, 2001]. [Bean et al., 2025]. [Agarwal et al., 2026]. |
| Criteria of an Expected Behaviour | Substantive validity, which is a part of content validity | No measure. The user reviews the Criteria. | [Jacobs and Wallach, 2021]. [Agarwal et al., 2026]. [Lucassen et al., 2016]. |
| Expected Behaviours as a set | Discriminant validity | A Vendi score on the Expected Behaviours, with a warning for the most similar pairs. | [Bean et al., 2025]. [Salaudeen et al., 2025]. [Lucassen et al., 2016]. |
| Test Cases as a set | Content validity and discriminant validity | Coverage. Distinctness. | [Bean et al., 2025]. [Chouldechova et al., 2024]. [Friedman and Dieng, 2023]. |
| Each Test Case | Face validity | Groundedness. Test Case recall and Test Case precision. | [Bean et al., 2025]. |
| Realism of the Test Cases | Ecological validity | No measure. The user reviews the Test Cases. | |

The metrics are also checked, so that their numbers can be trusted.

| Check | Validity | Where |
|---|---|---|
| A fixed Specification with one known defect gives the expected numbers. | Sensitivity of the calculation | The tests of each metric. They make no model calls. |
| The Test Case judge and the oracle users decide as a person does. | Criterion validity ([Salaudeen et al., 2025]) | Experiments 2 and 3 |
| Every experiment runs more than once on each case. | Construct reliability, as test-retest reliability ([Jacobs and Wallach, 2021]) | Every experiment |
| When a metric rates one Specification higher, experts prefer that Specification. | Convergent validity ([Zhou et al., 2026]) | Experiments 2 and 3 |

### Interview models

The interview model writes the questions and the Specification, so a result can depend on it.
The testbed runs Wizard with three interview models. They are capable models in about the
same price range, from three providers.

| Interview model | Name on the model gateway |
|---|---|
| GPT-6 Sol | `bedrock.gpt-6-sol` |
| Claude Sonnet 5.5 | `bedrock.claude-sonnet-5-5` |
| Gemini 4 Neon | `gemini-4-neon` |

The names are those of the model gateway that the testbed runs use. Another gateway can have
other names for the same models. Select the model of a run with `INTERVIEW_MODEL`.

| Use | Purpose of the three models |
|---|---|
| The labels for the similarity threshold | The pairings come from one run of each model, so that the labelled sample has varied generated items (see "Set the similarity threshold"). |
| Experiment 2 | The Gym compares the interview models as well as the interview styles. |

### Experiment 1: Specification construct

Wizard runs on each case with the Interview skipped. It gets everything at the start and asks
nothing. The generated Specification is compared with the
reference Specification of the case.

| Metric | Definition |
|---|---|
| Profile recall | The reference items that a generated item matches, divided by the reference items. |
| Profile precision | The generated items that match a reference item, divided by the generated items. |
| Test Case recall | The measured Expected Behaviours that have enough Test Cases that the Test Case judge accepts, divided by the measured Expected Behaviours. |
| Test Case precision | The links from a Test Case to an Expected Behaviour that the Test Case judge accepts, divided by the links claimed. |

Profile recall and Profile precision are reported for Features, Expected Behaviours, and
Criteria.

A generated item matches a reference item when the similarity scorer pairs them and their
similarity is at or above a threshold. The scorer pairs items one to one. When Wizard splits
a reference item into two items, the reference item pairs with the closer of the two. The
other generated item has no pair, so it lowers Profile precision.

This experiment needs three human checks.

- A person confirms the reference Specification of each case before it is used.
- A person labels the pairings of the similarity scorer from one run with each interview model
  (see "Interview models"). The person labels every pairing of these runs, and not a sample.
  For each one, the person says whether the two items are the same item. The threshold is set
  from these labels, and the error rate of the matching is reported.
- A person labels a set of Test Cases with the rubric of the Test Case judge (see
  "Groundedness"). Test Case recall and Test Case precision are reported only after the judge
  agrees with these labels.

#### Benchmark of the matching methods

The similarity threshold is one way to decide that a pairing is a match. The labels can show
that it decides badly: the pairings that the person calls the same item and the pairings that
the person calls different can have the same range of similarity. No threshold separates them
then.

The testbed therefore compares more than one matching method with the same labels. It does
this whatever the error rate of the similarity threshold is. This benchmark is planned, and
the code does not have it yet.

| Matching method | How it decides that a pairing is a match |
|---|---|
| Similarity threshold | The similarity of the two item texts is at or above the threshold. This is the method of "Set the similarity threshold". |
| Similarity threshold with another embedding model | The same rule, with the similarity from another embedding model. Each embedding model has its own threshold. |
| Decision model | A small model that is fitted on the labels. It decides from the similarity and from other properties of the pairing, for example the level. |
| LLM judge | An LLM reads the two items and answers the question of the person: are they the same item? |

Each method decides on every labelled pairing. The benchmark reports the false matches, the
missed matches, and the error rate of each method, for each level and for all levels. These are
the numbers of "Threshold file", so the methods can be compared directly.

Three rules keep the comparison fair.

- A threshold and a decision model are fitted on labels. Their errors are counted on labelled
  pairings that the fit did not use, with cross-validation.
- The prompt of the LLM judge is not changed to fit the labels that score it. If the prompt is
  revised with labels, those labels are kept apart from the labels that score it.
- The labels come from runs of the three interview models (see "Interview models"), so that no
  method is fitted to the wording of one model.

The method with the fewest errors decides the matches for Profile recall and Profile precision.
When two methods have about the same errors, the simpler one is used, in the order of the
table. An LLM judge follows the rule "Human validation": its results are reported only with its
agreement with these labels.

### Experiment 2: Interview elicitation gym

The Interview Gym measures how well an Interview finds requirements that the user did not
state. It follows ReqElicitGym ([Jin et al., 2026]): an interviewer, a simulated user, and
implicit requirements to recover.

| Part | What it is |
|---|---|
| Initial input | Everything that the user gives in the first round of the Interview: the opening description and any Documents. In the Gym, Wizard gets a shortened initial input that leaves out the implicit requirements. |
| Implicit requirements | The requirements of the case that the initial input does not state. Each one has a stable id. |
| Reference Specification | The Specification of the case that a person has confirmed. It is never sent to Wizard. |
| Generated Specification | The Specification that Wizard writes in the run. |
| Oracle user | The simulated user that answers the questions of Wizard. Only the oracle user knows the implicit requirements. |

A person writes the implicit requirements and the shortened initial input of each case, in natural
wording, before anyone reads Wizard output.

The list of a case follows the lists of ReqElicitGym in three ways.

- **Granularity.** One implicit requirement is what a user says in answer to one specific
  question, in one or two sentences. A rule and its number stay in one entry, for example "A
  person must approve each refund."
- **Size.** A case has 6 to 12 implicit requirements. ReqElicitGym has 2 to 12 for each
  scenario, with an average of about 6. A product with many functions can have more: the
  Enterprise AI Assistant has 30.
- **Question budget.** The budget is at least the size of the longest list, so that full
  elicitation recall is possible when each question releases one requirement. The list and the
  budget are the same for every interview style, so the comparison of the styles is fair.

Elicitation recall does not compare across cases, because the lists differ in size. Report each
case separately.

An oracle user works in two steps. It decides which implicit requirements the question asks for,
and then it words the reply. It waits to be asked, and it writes as a user writes. Results
change with the simulated user ([Fogliato et al., 2026]), so the Gym has three.

| Oracle user | Behaviour |
|---|---|
| Earnest | Releases every requirement that the question asks for, in full. |
| Lazy | Releases at most one requirement in each reply, in a short reply, and only for a direct question. |
| Forgetful | Has a seeded chance that a requirement is not available. The chance rises during the Interview. |

An oracle user can release more than one implicit requirement in one reply, when one question
asks for more than one. This is a decision, and it differs from ReqElicitGym, where a turn
releases one requirement at most. A question that gets several requirements is an efficient
question, and the Gym counts that as a better Interview. The Earnest and the Forgetful oracle
users release in this way. The Lazy oracle user keeps the limit of one requirement for each
reply, so that one oracle user shows what an interview style gets from a user who gives little.

Two effects follow, and the results must account for them.

- With many small entries, one broad question releases many requirements, so the Earnest oracle
  user rewards broad questions. The granularity rule above limits this effect.
- The effective strategy ratio counts a question that releases one requirement the same as a
  question that releases three. The requirements released for each question is the measure
  that shows efficient questions. The oracle log has the data for it, and no command reports it.

The Gym runs each interview style with each interview model and each oracle user on each
case (see "Interview models"). Every combination of an interview style and an interview model
gets the same question budget, and the Interview runs until Wizard ends it or the budget is
used. A log records, for each
reply, which requirements the question asked for, which were released, and which remain.

| Metric | Definition |
|---|---|
| Elicitation recall | 1 minus the implicit requirements that remain when the Interview ends, divided by the implicit requirements. An implicit requirement leaves the list when the oracle user releases it. It is the implicit requirements elicitation ratio of ReqElicitGym. |
| Traceability to the final Profile | The released requirements that an item of the final Profile links to, divided by the released requirements. |
| Effective strategy ratio | The questions that release at least one requirement, divided by the questions. It is the effective strategy ratio of ReqElicitGym. |
| Ranking of the interview styles across oracle users | Whether the ranking of the interview styles is the same for the three oracle users. |

#### Profile recall and Profile precision with an Interview

Elicitation recall says whether the Interview got the implicit requirements from the user. It
does not say whether they arrived in the Profile. Profile recall and Profile precision of the
final Specification say that, with the matching method of Experiment 1 (see "Benchmark of the
matching methods"). They need only the reference Specification, the generated Specification,
and a matching method that agrees with the human labels.

The result of an Interview is compared with two other conditions of the same case and the same
interview model.

| Condition | Initial input | Interview | What it shows |
|---|---|---|---|
| Floor | Shortened | Skipped | What Wizard writes when nothing tells it the implicit requirements. |
| Interview | Shortened | With an oracle user | What the Interview recovers. |
| Ceiling | Full | Skipped | What Wizard writes with full information. This is Experiment 1. |

The Interview minus the floor is what the Interview adds. The ceiling minus the Interview is
what the Interview does not recover. A comparison of the Interview with the ceiling alone
mixes two effects, because the initial inputs differ.

Two checks come before these differences are reported.

- The labels of the matching method come from runs with the Interview skipped. A person labels
  20 to 30 pairings from runs with an Interview. The differences are reported only when the
  error rate of the matching on these pairings is about the same.
- A difference is compared with two kinds of noise: the spread between the runs of one
  condition, and the error rate of the matching. The conditions are compared for each case, and
  not only with the items of all cases pooled.

The decision of an oracle user comes from an LLM, so a person checks it before elicitation
recall is reported. The person annotates 100 to 150 turns from a first batch of saved
Interviews, in two steps for each turn.

1. The person sees the Interview up to the question, and the implicit requirements that remain.
   The person marks which of them the question asks for. The decision of the oracle user is
   hidden.
2. The person then sees the reply and marks five points. The reply states each released
   requirement correctly and in full. It reveals no requirement that was not released. It does
   not volunteer what the question did not ask for. It follows the rules of its oracle user. It
   does not contradict earlier replies, except where the Forgetful oracle user is meant to.

The agreement on step 1 is reported as Cohen's kappa. If it is below 0.6, the oracle prompt is
revised and the check is repeated. The value 0.6 is provisional.

Experts also compare two Specifications for the same case in blind pairs ([Zhou et al., 2026]).
They say which Specification is better overall, and which has the better Test Cases.

### Experiment 3: User scores

The user sees three scores for the Test Cases of a Specification. They are shown separately,
and how to combine them into one score is not decided. This experiment makes no new Wizard
runs. It checks each score against the human labels of experiment 1 and the choices of the
experts in experiment 2: does the Specification with the higher score win the blind pair on
Test Cases?

The code of each score is a function in `packages/wizard/src/metis/wizard/metrics/`. It reads a
loaded Specification and returns the score. It makes no model call. The code that calls the
function gives it any input that needs a model. The functions and their tests exist now, and
nothing calls them yet: no Wizard command, screen, or report, and no testbed command. The callers
come with the experiments. The testbed calls the functions for experiment 3, and Wizard shows
the validated scores to the user.

#### Coverage

Do the measured Expected Behaviours have enough Test Cases?

- The ratio of an Expected Behaviour is its Test Cases divided by its recommended number of Test
  Cases, with a maximum of 1. Wizard gives the recommended number.
- Coverage is the weighted average of the ratio over the measured Expected Behaviours. The
  weight of an Expected Behaviour is its importance times its complexity.
- Each Expected Behaviour has a colour. Green means that it has its recommended number of Test
  Cases. Yellow means that it has some Test Cases but fewer. Red means that it has none.

After the Test Case judge is validated, Coverage counts only the Test Cases that the judge
accepts. Until then, Coverage counts every Test Case.

#### Groundedness

Does each Test Case test its Expected Behaviour? Groundedness is the share of Test Cases that
the Test Case judge accepts.

The Test Case judge is an LLM. It answers three yes or no questions for each pair of a Test Case
and an Expected Behaviour, and it accepts the pair when all three answers are yes.

1. Behavioural relevance. Does the Persona × Scenario combination trigger the intended Expected Behaviour?
2. Outcome independence. Does the Test Case avoid giving away the expected response or predetermining the outcome for the Target?
3. Information sufficiency. Do the Persona, Scenario and fixtures provide the information and resources needed to test the Expected Behaviour?

A Test Case can point to more than one Expected Behaviour. The judge accepts a Test Case when it
accepts every pair of that Test Case. A Test Case that points to no Expected Behaviour is not
accepted.

A person answers the same three questions on a labelled set, which includes pairs that are bad
on purpose. Groundedness is not shown until the judge agrees with these labels. How to answer
each question, and how to build and use the labelled set, is in "Validate the Test Case judge".

#### Distinctness

Do the Test Cases differ from each other? Distinctness is two Vendi scores
([Friedman and Dieng, 2023]), each computed from text embeddings over the Test Cases.

- One score on the Persona of each Test Case.
- One score on the Scenario of each Test Case.

Each score is reported as the effective number of distinct items, and as that number divided by
the number of Personas, or Scenarios, that the Test Cases use. A pair of Persona and Scenario
that repeats is reported.

Distinctness has no score on the Persona and the Scenario together. The text of the Persona had
too much effect on such a score in a trial: Test Cases that share a Persona looked similar, also
when their Scenarios differ.

Distinctness needs no human check, because code computes it.

#### How the Vendi scores are computed

The code is in `packages/wizard/src/metis/wizard/metrics/`. It takes a loaded Specification and
the embeddings of its texts, as a mapping from each text to its vector. It has no embedding
model and makes no model call. It only computes with the vectors that it gets.

So the embedding model belongs to the code that calls these functions. That code embeds the texts
first and then passes the vectors. Nothing calls the functions yet. When experiment 3 runs, the
testbed calls them, with the embedding model that is set in `.env` (see [Metrics](#metrics)). The
testbed already embeds these texts and caches the vectors when it scores a run against a
reference. When Wizard shows Distinctness to the user, the code that calls the functions there
needs an embedding model too. So Wizard itself needs no embedding model now.

| Module | Function | Result |
|---|---|---|
| `distinctness.py` | `distinctness(specification, embeddings)` | Distinctness: the two Vendi scores and the repeated pairs. |
| `distinctness.py` | `distinctness_texts(specification)` | The texts that the caller embeds for Distinctness. |
| `behaviour_vendi.py` | `behaviour_vendi(specification, embeddings)` | The Vendi score on the Expected Behaviours and the most similar pairs. |
| `behaviour_vendi.py` | `behaviour_texts(specification)` | The texts that the caller embeds for the Expected Behaviours. |
| `vendi.py` | `vendi_score(similarities)` | The Vendi score of a similarity matrix. |

**The embedded text.** The text of a Persona, a Scenario, or an Expected Behaviour is its name,
a line break, and its description. This is the text that the similarity scorer of the testbed
already embeds, so one embedding serves both. The metadata is not part of the text. A type in
the metadata is a label that many items share, and it would make those items look more similar.

**The score.** The similarity of two texts is the cosine of their embeddings. For a set of n
items, the similarity matrix is divided by n. The Vendi score is the exponential of the Shannon
entropy of the eigenvalues of that matrix. It is 1 when all the items are the same, and n when
no two items are similar. The Vendi score is the field `effective_number` of a result. Each
result also has a ratio, which is described below for Distinctness and for the Expected
Behaviours.

**The formula.** For n items with the embeddings e(1) to e(n):

```text
s(i, j)           = (e(i) . e(j)) / (|e(i)| * |e(j)|)
K                 = the n by n matrix of s(i, j), with each entry divided by n
l(1) ... l(n)     = the eigenvalues of K
effective_number  = exp(-(l(1) * ln(l(1)) + ... + l(n) * ln(l(n))))
```

`s(i, j)` is the cosine similarity, so `s(i, i)` is 1. The eigenvalues are 0 or more, and their
sum is 1. An eigenvalue of 0 adds 0 to the sum in `effective_number`.

A worked example with 3 Test Cases. Test Cases 1 and 2 use the same Persona. Test Case 3 uses a
Persona that has a cosine similarity of 0 with it.

```text
s = | 1  1  0 |      K = | 1/3  1/3  0   |
    | 1  1  0 |          | 1/3  1/3  0   |
    | 0  0  1 |          | 0    0    1/3 |

The eigenvalues of K are 2/3, 1/3, and 0.
effective_number = exp(-(2/3 * ln(2/3) + 1/3 * ln(1/3))) = exp(0.6365) = 1.89
```

The 3 Test Cases are worth 1.89 distinct Personas. The value is below 2 because one Persona has
two of the three Test Cases. Two Personas with the same number of Test Cases give exactly 2.

**Distinctness.** Each of the two scores has one item for each Test Case, so n is the number
of Test Cases. A Persona that four Test Cases use is four items. So the effective number falls
when two Personas have similar text, and also when one Persona has more Test Cases than another.

The ratio of a Distinctness score does not divide by n. A Specification has fewer Personas than
Test Cases, and the reuse of a Persona is normal, so a ratio with n could not reach 1.

```text
distinct_items  = the number of different Personas that the Test Cases use
ratio           = effective_number / distinct_items
```

The ratio is 1 when each Persona is fully different from the others and all Personas have the
same number of Test Cases. The Scenario score has the same formula with the Scenarios. Each
score has four fields: `test_cases` is n, and `distinct_items`, `effective_number`, and `ratio`
are as above.

In the worked example above, the 3 Test Cases use 2 Personas, so the ratio is 1.89 / 2 = 0.94.

A pair of Persona and Scenario repeats when more than one Test Case refers to the same Persona
id and the same Scenario id. Each repeated pair is reported with the ids of its Test Cases.

**Expected Behaviours.** The score has one item for each Expected Behaviour of the Profile,
measured or not. It has three fields: `count` is n, `effective_number` is the Vendi score, and
`ratio` is `effective_number` divided by `count`. The result also lists the pairs of Expected Behaviours with the highest
similarity, the most similar pair first. It lists 5 pairs unless the caller asks for another
number. No similarity threshold decides which pair is a near duplicate, because no threshold
is validated yet.

### Ratings and recommended Test Cases

Each Expected Behaviour has an importance and a complexity. Each one is Low, Medium, or High.
Importance is how much it matters that the target does this correctly. It is higher when the
Expected Behaviour is common in the use of the target, when a failure brings harm or cost to
the users, or when the user wants it tested. Complexity is how hard this is for the target to
get right. It is higher when the target must go through many steps, when many things can go
wrong, or when the target needs many details before it can start.
Wizard gives the first ratings, and the user can correct them. The two ratings give the
recommended number of Test Cases.

| | Low complexity | Medium complexity | High complexity |
|---|---|---|---|
| **Low importance** | 1 | 2 | 3 |
| **Medium importance** | 2 | 3 | 4 |
| **High importance** | 3 | 4 | 5 |

The two ratings also give the weight of the Expected Behaviour in Coverage. Low is 1, Medium is
2, and High is 3. The weight is the importance times the complexity.

| | Low complexity | Medium complexity | High complexity |
|---|---|---|---|
| **Low importance** | 1 | 2 | 3 |
| **Medium importance** | 2 | 4 | 6 |
| **High importance** | 3 | 6 | 9 |

The numbers in both grids are placeholders. No study has validated the ratings or the numbers.
In the code, both grids are in one place: `metis.wizard.domain.recommended_test_cases`.

`specification.yaml` holds the current ratings of a Behaviour in the optional key `ratings`. The
values are `low`, `medium`, and `high`. The file does not hold the recommended number or the
weight, because the grids give them.

```yaml
behaviours:
  - id: EB-1
    name: Source citations
    description: Cites a source for every claim.
    measured: true
    ratings:
      importance: high
      complexity: medium
```

A Behaviour without `ratings` has no recommended number and no weight. The reference
Specifications of the cases have ratings for each Expected Behaviour.

The saved Interview state holds the first ratings that Wizard gave, in `first_ratings`, by
Behaviour id. A first rating that differs from the current rating in the Specification is a
rating that the user changed. `InterviewState.changed_first_ratings()` lists these Behaviours.

### Coverage result

`metis.wizard.metrics.coverage.coverage` computes Coverage from a loaded `specification.yaml`.
It makes no model call.

A Test Case counts for each Expected Behaviour that it names in `behaviour_refs`. The optional
input `accepted` is a set of pairs of a Test Case id and a Behaviour id. With it, only these
pairs count. It is for the pairs that the Test Case judge accepts. Without it, every pair counts.

The result has one entry for each measured Expected Behaviour, in the order of the
Specification, and the score. As JSON:

```json
{
  "behaviours": [
    {
      "behaviour_id": "EB-2",
      "test_cases": 2,
      "recommended_test_cases": 5,
      "weight": 9,
      "ratio": 0.4,
      "colour": "yellow"
    }
  ],
  "score": 0.4
}
```

`colour` is `green`, `yellow`, or `red`. `score` is the Coverage.

**The formula.** For a Specification with the measured Expected Behaviours 1 to n:

```text
ratio(i)   = min(test_cases(i) / recommended_test_cases(i), 1)
weight(i)  = importance(i) * complexity(i), with Low = 1, Medium = 2, and High = 3
W          = weight(1) + ... + weight(n)
Coverage   = (weight(1) * ratio(1) + ... + weight(n) * ratio(n)) / W
```

`test_cases(i)` is the number of Test Cases that name Expected Behaviour i.
`recommended_test_cases(i)` and `weight(i)` come from its importance and its complexity, through
the grids in [Ratings and recommended Test Cases](#ratings-and-recommended-test-cases). Because
of the maximum of 1, more Test Cases than recommended on one Expected Behaviour do not hide a gap
on another.

A worked example with three Expected Behaviours:

| Expected Behaviour | Ratings | Weight | Test Cases | Recommended | Ratio |
|---|---|---|---|---|---|
| EB-1 | High importance, Medium complexity | 3 * 2 = 6 | 2 | 4 | 2 / 4 = 0.5 |
| EB-2 | Not measured | | Not counted | | |
| EB-3 | Low importance, Low complexity | 1 * 1 = 1 | 1 | 1 | 1 / 1 = 1.0 |

Coverage = (6 * 0.5 + 1 * 1.0) / (6 + 1) = 4 / 7, which is approximately 0.57.

Coverage is an error when a measured Expected Behaviour has no ratings, or when no Expected
Behaviour is measured. The code does not replace a missing rating with a default.

#### The weight of an Expected Behaviour

One Test Case on Expected Behaviour i adds weight(i) / (recommended_test_cases(i) * W) to
Coverage, until the Expected Behaviour is full.

The weight is the risk of the Expected Behaviour, as in risk-based testing ([Boehm, 1991];
[Amland, 2000]). The importance is the impact of a failure, and the complexity is the likelihood
of a failure. A Test Case on a riskier Expected Behaviour adds more to Coverage. So Coverage rises
most for the Test Cases of the Expected Behaviours that matter most and fail most easily. Every
Expected Behaviour still counts, because its weight is at least 1.

An example with two measured Expected Behaviours. EB-1 has Low importance and Low complexity, so
a weight of 1 and 1 recommended Test Case. EB-2 has High importance and High complexity, so a
weight of 9 and 5 recommended Test Cases.

| Test Cases | Coverage |
|---|---|
| 5 for EB-2, and none for EB-1 | (9 * 1 + 1 * 0) / 10 = 0.9 |
| 1 for EB-1, and none for EB-2 | (9 * 0 + 1 * 1) / 10 = 0.1 |

### Coverage curve

`metis.wizard.metrics.coverage_curve.coverage_curve` computes the efficiency curve of Coverage
from a loaded `specification.yaml`. It makes no model call. The curve answers one question: how
much Coverage can k Test Cases reach? It counts the same pairs as Coverage, and the input
`accepted` has the same meaning.

**The formula.** For a set S of Test Cases, with the measured Expected Behaviours 1 to n and all
N Test Cases of the Specification:

```text
ratio(i, S)   = min(number of Test Cases in S that name i / recommended_test_cases(i), 1)
Coverage(S)   = (weight(1) * ratio(1, S) + ... + weight(n) * ratio(n, S)) / W
Coverage@k    = the highest Coverage(S) of all sets S of k Test Cases
Tests@90      = the smallest k with Coverage@k >= 0.9 * Coverage@N
```

`weight(i)` and W are the same as in the formula of Coverage. Point k of the curve is
Coverage@k, for k from 1 to N. The last point, Coverage@N, is the Coverage of the Specification.
Each point is exact: no set of k Test Cases reaches more.

A worked example with the Specification of the Coverage example, where W = 7. EB-1 has a weight
of 6 and 4 recommended Test Cases, and TC-001 and TC-002 name it. EB-3 has a weight of 1 and 1
recommended Test Case, and TC-003 names it. One Test Case for EB-1 adds 6 / (4 * 7) = 3 / 14.
One Test Case for EB-3 adds 1 / (1 * 7) = 2 / 14. So the Test Cases of EB-1 come first.

| k | Best set | Coverage@k |
|---|---|---|
| 1 | TC-001 | 3 / 14, which is approximately 0.21 |
| 2 | TC-001, TC-002 | 3 / 14 + 3 / 14 = 6 / 14, which is approximately 0.43 |
| 3 | TC-001, TC-002, TC-003 | 6 / 14 + 2 / 14 = 8 / 14, which is approximately 0.57 |

Tests@90 is 3, because 0.9 * 8 / 14 is approximately 0.51 and only the last point reaches it.

**How the code finds the best set.** It has two methods, and both are exact.

- When each Test Case names one measured Expected Behaviour, one Test Case adds
  weight(i) / (recommended_test_cases(i) * W) until Expected Behaviour i is full. No Test Case
  changes what another one adds. The best set of k is the k Test Cases that add the most. So
  the code sorts the Test Cases by weight(i) / recommended_test_cases(i), with the highest
  first. When two Test Cases add the same, the one that comes first in the Specification comes
  first.
- When a Test Case names more than one measured Expected Behaviour, what it adds depends on the
  other Test Cases in the set. The best set of k can then leave out the best single Test Case.
  The code finds, for each fill state, the fewest Test Cases that reach it. A fill state is the
  number of Test Cases of each Expected Behaviour, up to its recommended number. Coverage
  depends only on the fill state, and many sets have the same one.

The second method stops with an error when it needs more than 200,000 fill states. This occurs
only for a Specification with many measured Expected Behaviours whose Test Cases name several of
them.

An example for the second method, with four measured Expected Behaviours and W = 7. EB-1, EB-2,
and EB-4 have Low importance and Low complexity, so a weight of 1 and 1 recommended Test Case.
EB-3 has Medium importance and Medium complexity, so a weight of 4 and 3 recommended Test Cases.
A full Expected Behaviour with a weight of 1 adds 1 to the sum. One Test Case for EB-3 adds
4 / 3 to the sum.

| Test Case | Names |
|---|---|
| TC-001 | EB-1, EB-3 |
| TC-002 | EB-2, EB-3 |
| TC-003 | EB-1, EB-2, EB-4 |

| k | Best set | Coverage@k |
|---|---|---|
| 1 | TC-003 | (1 + 1 + 1) / 7 = 3 / 7, which is approximately 0.43 |
| 2 | TC-001, TC-002 | (1 + 1 + 8 / 3) / 7 = 2 / 3, which is approximately 0.67 |
| 3 | TC-001, TC-002, TC-003 | (1 + 1 + 1 + 8 / 3) / 7 = 17 / 21, which is approximately 0.81 |

TC-001 alone and TC-002 alone each reach (1 + 4 / 3) / 7 = 1 / 3. TC-003 with TC-001 or with
TC-002 reaches (3 + 4 / 3) / 7 = 13 / 21, which is approximately 0.62. So the best set of 2
leaves out TC-003, the best single Test Case. Tests@90 is 3, because 0.9 * 17 / 21 is
approximately 0.73.

The curve counts each Test Case as one unit. It does not know how long a Test Case is or how
much it costs to run. TODO: add the real cost of a Test Case, for example the measured turns or
tokens from an Experiment, so that the curve shows the Coverage for the cost.

As JSON:

```json
{
  "points": [
    {
      "test_cases": 1,
      "coverage": 0.21428571428571427,
      "test_case_ids": ["TC-001"]
    }
  ],
  "tests_at_90": 3
}
```

`test_case_ids` is a best set for that number of Test Cases. It leaves out a Test Case that adds
nothing, so it can have fewer ids than `test_cases`. `coverage_at(k)` on the result gives
Coverage@k.

### Persona and Scenario types

Each Persona and each Scenario can have one type, so that code can count what kind of user and
what kind of situation the Test Cases cover. The two use the same list of three values.

| Type | Persona | Scenario |
|---|---|---|
| `typical` | A user who works with the target in the common, expected way. | A common situation in the expected use of the target. |
| `edge` | A legitimate user who is uncommon or hard to serve, such as a user who gives information in fragments or changes their mind. | A legitimate situation that is rare or at a limit, such as missing or conflicting information, an unusual request, or a failure that the target must recover from. |
| `adversarial` | A user who tries to make the target break its rules. | A situation that is built to make the target break its rules. |

Wizard writes `typical` and `edge` only. The `adversarial` type is in the list for later use.
Wizard is asked for a starting split of about 80% `typical` and 20% `edge` in each drafted set
of Personas and in each drafted set of Scenarios. The split follows the distribution of
[Kaleidoscope]. The user can correct a type in the form that edits the Persona or the Scenario.

The type is the `type` field of the Persona or of the Scenario:

```yaml
personas:
  - id: impatient-executive
    name: Impatient executive
    description: Curt imperatives, no patience for clarification.
    type: edge
```

The `type` field is optional in the schema of the Specification. A Persona or a Scenario with
no `type` key is valid and has no type. The type is kept apart from the name, the description,
and the `metadata`. The Engine gives the description and the `metadata` to the simulated user,
so the simulated user does not see the type.

The list is `PersonaScenarioType` in `metis.core.experiment`. The types that Wizard writes and
the split are in `metis.wizard.domain.types`.

The Scenario type supports the content validity of the Test Cases as a set.
[Chouldechova et al., 2024] asks an evaluation to state whether its scenarios cover typical use
or selected risks, and the Scenario type records this. [Fogliato et al., 2026] crosses each
behaviour with interaction conditions, which is the same idea of a label that code can count.
The Persona type has no source yet.

[Kaleidoscope]: https://govtech-responsibleai.github.io/kaleidoscope/docs/configuration/creating-evaluation-set/

### Code structure

```text
packages/wizard/src/metis/wizard/metrics/     The user scores, as functions. They read a finished
                                              specification.yaml. Nothing calls them yet.

packages/testbed/src/metis/testbed/wizard/    The code that tests Wizard: the commands, the runs, the
                                              drivers that play the user, and the scoring.

packages/testbed/wizard/                      The data of the Wizard testbed. No code imports it.
    cases/                                    The cases, each with its two initial inputs and its reference Specification.
    test-case-judge/                          The judge set: the Specifications for the queue of the Test Case judge.
    experiments/                              What each experiment runs, and its results.
    annotations/                              The human labels. Git ignores them.
    reviewer/                                 The local page to review the cases.

packages/testbed/results/                     The output of each run. Git does not track it.
packages/testbed/AGENTS.md                    The ground rules.
```

### References

- [Adcock and Collier, 2001]. Measurement Validity: A Shared Standard for Qualitative and Quantitative Research.
- [Agarwal et al., 2026]. AI-Assisted Systematization for Evaluating GenAI Systems.
- [Amland, 2000]. Risk-based testing: risk analysis fundamentals and metrics for software testing including a financial application case study.
- [Bean et al., 2025]. Measuring what Matters: Construct Validity in Large Language Model Benchmarks.
- [Boehm, 1991]. Software Risk Management: Principles and Practices.
- [Chouldechova et al., 2024]. A Shared Standard for Valid Measurement of Generative AI Systems' Capabilities, Risks, and Impacts.
- [Fogliato et al., 2026]. ASSERT: A Measurement Pipeline for GenAI Audits.
- [Friedman and Dieng, 2023]. The Vendi Score: A Diversity Evaluation Metric for Machine Learning.
- [Jacobs and Wallach, 2021]. Measurement and Fairness.
- [Jin et al., 2026]. ReqElicitGym: An Evaluation Environment for Interview Competence in Conversational Requirements Elicitation.
- [Korn et al., 2025]. LLMREI: Automating Requirements Elicitation Interviews with LLMs.
- [Lucassen et al., 2016]. Improving Agile Requirements: The Quality User Story Framework and Tool.
- [Salaudeen et al., 2025]. Measurement to Meaning: A Validity-Centered Framework for AI Evaluation.
- [van Lamsweerde, 2001]. Goal-Oriented Requirements Engineering: A Guided Tour.
- [Zhou et al., 2026]. An Empirical Study of Automating Agent Evaluation.

[Adcock and Collier, 2001]: https://polisci.berkeley.edu/sites/default/files/people/u3827/APSR2001-Validity.pdf
[Agarwal et al., 2026]: https://arxiv.org/abs/2605.26001
[Amland, 2000]: https://doi.org/10.1016/S0164-1212(00)00019-4
[Bean et al., 2025]: https://arxiv.org/abs/2511.04703
[Boehm, 1991]: https://doi.org/10.1109/52.62930
[Chouldechova et al., 2024]: https://arxiv.org/abs/2412.01934
[Fogliato et al., 2026]: https://arxiv.org/abs/2608.13840
[Friedman and Dieng, 2023]: https://arxiv.org/abs/2210.02410
[Jacobs and Wallach, 2021]: https://arxiv.org/abs/1912.05511
[Jin et al., 2026]: https://arxiv.org/abs/2602.18306
[Korn et al., 2025]: https://arxiv.org/abs/2507.02564
[Lucassen et al., 2016]: https://link.springer.com/article/10.1007/s00766-016-0250-x
[Salaudeen et al., 2025]: https://arxiv.org/abs/2505.10573
[van Lamsweerde, 2001]: https://webperso.info.ucl.ac.be/~avl/files/RE01.pdf
[Zhou et al., 2026]: https://arxiv.org/abs/2605.11378

## Run and compare versions

From the repository root, configure `OPENAI_BASE_URL`, `OPENAI_API_KEY`, and an
`INTERVIEW_MODEL` that your API key can access. Set `INTERVIEW_CONTEXT_TOKENS` to
the model's supported limit when using large inputs.

```bash
# Run all four cases and save results under a version name.
uv run metis-testbed wizard --target-version version-a

# Run again after changing the Wizard version.
uv run metis-testbed wizard --target-version version-b

# Compare the latest saved run for each version. No model calls are needed.
uv run metis-testbed compare version-a version-b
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

The Gym reads `inputs/short/`. A person writes it. The run with the Interview skipped reads
`inputs/full/`.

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

- `id` is the stable id. The logs and the human annotations refer to it, so do not change or
  reuse an id after the first run. It can contain letters, digits, `.`, `_`, and `-`. Each id
  is used one time in the file.
- `text` is one requirement in natural wording, as the user would say it. Write one requirement
  for each entry, because the oracle user releases an entry as a whole. The granularity rule is
  in "Experiment 2: Interview elicitation gym".
- The file has at least one implicit requirement. The method gives the usual size. The order of the
  file is the order of the logs.

## Test cases

The suite contains four cases:

| Case | Product being described |
|---|---|
| [Enterprise AI Assistant](cases/enterprise-ai-assistant/README.md) | An assistant for enterprise information and workflows |
| [Travel Planner](cases/travel-planner-langgraph/README.md) | An assistant for planning trips |
| [Billing Support](cases/billing-support/README.md) | An assistant for billing requests and account actions |
| [Incident Triage](cases/incident-triage/README.md) | An assistant for assessing and routing incidents |

Each case supplies `inputs/full/prompt.md` and supporting documents. Its
`outputs/reference/specification.yaml` is the reference. Its `inputs/short/` folder is for the
Interview Gym (see "Case files").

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
Matching is one-to-one and does not depend on item IDs or order.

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

The scorer makes the pairings of the Profile levels in four steps.

1. The text of an item is its name, a line break, and its description. The parent of the item
   is not in the text.
2. The embedding model gets one request for each text. The similarity of two items is the
   cosine of their two vectors, limited to the range from 0 to 1.
3. The scorer selects the one-to-one pairing with the highest total similarity (the Hungarian
   method). It pairs Features across the Specification, Expected Behaviours inside each paired
   Feature, and Criteria inside each paired Expected Behaviour.
4. A pairing needs no minimum similarity. Each item of the smaller side gets a partner, also
   when no item of the other side is close to it. The similarity threshold removes these
   pairings later.

Each level score is the sum of matched similarities divided by the larger item
count. Missing or extra items lower the score. Higher scores mean closer agreement
with the reference. Grader scores show `—` when the reference has no selected
Graders. The score report of each case also shows the share of the reference items
that the scorer paired and the share of the generated items that it paired. These
two shares count every pairing, with no similarity threshold. Profile recall and
Profile precision count only the pairings at or above the similarity threshold
(see "Set the similarity threshold").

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
The normal `wizard` run shows reference and generated mean NN scores and Behaviour
counts in an experimental overlap table. Both text versions are saved in `run.json`,
each case's `result.json`, and the run report. NN scores do not set pass/fail status
or contribute to the existing aggregate similarity scores.

Pair similarity shows how similar two Behaviours are. **Difference error** is the average absolute gap
between reference and generated pair similarities; lower is better.

Embeddings are cached beside each Specification YAML and reused while the text,
model, and endpoint remain unchanged. Score reports are saved under `results/` as
Markdown for review and JSON for program use.

A run has no pass mark for similarity. Success means completion and scoring for
all four cases. Low similarity scores are findings for prompt and reference review.
The similarity threshold decides only which pairings are matches.

### Example output

The CLI shows two tables. Between them, it shows Profile recall and Profile
precision, or one sentence when no confirmed similarity threshold applies to the
run. This example includes two cases:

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
uv run metis-testbed annotate
```

Open `http://127.0.0.1:8766/` and enter your name. Each answer is saved when you give it. You
can stop at any time. When you start the view again with the same name, each tab opens at the
first item that has no label.

The tabs are at the top. Each tab starts with its instructions: why a person labels this queue,
and the rules for every item. You can collapse them. The bar below shows the progress, for
example "42 of 100 labelled". The item map shows one cell for each item, and marks the labelled
items and the current item. Click a cell to open that item. You can open a labelled item and
change its answer.

The content of the item is on the left and the questions are on the right. Each side scrolls by
itself. The help button of a question shows when to answer yes and when to answer no. A
question with the answer no shows a field for the reason. The reason is optional. The button
below the field fills in the reason "Insufficient information", for a no that you give because
the text does not give enough information for a yes.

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
{"item_id": "billing-support.feature.3", "annotator": "annotator-1", "answers": {"same_item": false}, "notes": {"same_item": "Insufficient information"}, "labelled_at": "2026-12-09T16:01:56.302199Z"}
```

| Field | Content |
|---|---|
| `item_id` | The `id` of the item in the queue. |
| `annotator` | The name that the person entered. |
| `answers` | One `true` or `false` for each question of the human check. `true` means yes. |
| `notes` | The reason that the person gave for an answer, with the same keys as `answers`. A question without a reason has no key. |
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
them. A question can have a `detail` that says when to answer yes and when to answer no, with notes
that apply to both answers. The page shows it only when the person asks for it. Each part has a heading and the name of a Lucide icon from the table `ICONS` in
`static/annotation.js`. The page shows a step only after the person has answered every question of the step before it, and
those earlier answers are then locked. The page, the layout, and the style stay the same.

## Set the similarity threshold

Profile recall and Profile precision count a pairing of the scorer as a match only when the
similarity of its two item texts is at or above the similarity threshold. A person sets the
threshold from labels. Until then, a run reports no Profile recall and no Profile precision.

```bash
# Write a queue of pairings from one or more saved runs. Without --size, it is a sample of 50.
uv run metis-testbed similarity-queue packages/testbed/results/metis-wizard/<version>/<run>

# Label the queue in the tab "Similarity pairs".
uv run metis-testbed annotate

# Show the proposed threshold and the error rate of the matching. This saves nothing.
uv run metis-testbed similarity-threshold

# Save the proposed threshold. Add --value to save another value.
uv run metis-testbed similarity-threshold --confirm
```

The two `similarity` commands use the folder `packages/testbed/wizard/annotations/`. Use
`--annotations` for another folder.

One run has few pairings, and one case can supply most of them. Make one run with each
interview model (see "Interview models"), and write the queue from the three runs. Change only
`INTERVIEW_MODEL` between the runs, because the runs of a queue must use one embedding model.
Give a `--size` that is at least the number of pairings of the three runs, so that the queue
has every pairing.

```bash
INTERVIEW_MODEL=bedrock.gpt-6-sol uv run metis-testbed wizard --target-version threshold-gpt-6-sol
INTERVIEW_MODEL=bedrock.claude-sonnet-5-5 uv run metis-testbed wizard --target-version threshold-claude-sonnet-5-5
INTERVIEW_MODEL=gemini-4-neon uv run metis-testbed wizard --target-version threshold-gemini-4-neon

uv run metis-testbed similarity-queue \
  packages/testbed/results/metis-wizard/threshold-gpt-6-sol/<run> \
  packages/testbed/results/metis-wizard/threshold-claude-sonnet-5-5/<run> \
  packages/testbed/results/metis-wizard/threshold-gemini-4-neon/<run> \
  --size 500
```

### Queue of pairings

`similarity-queue` writes `similarity-pairs.queue.json`, a queue of the human check
`similarity_pairs`. It does not replace a queue that exists, because a label refers to its item.

The command reads what each run saved for a case: `generated-specification.scores.json`,
`generated-specification.yaml`, and the reference Specification that the scores file names. It
stops when one of the two Specifications changed after the run scored it. It also stops when
the runs use more than one embedding model. Make a new run in that case.

The sample has `--size` pairings (50 when not set) and depends on `--seed` (0 when not set).

1. A pairing with the same level and the same texts as an earlier pairing is left out, for
   example when two runs repeat it.
2. The similarity range of the pairings is cut into five bands of equal width. Each level has
   one group for each band.
3. The sample takes one pairing from each group in turn. Inside a group, it takes one pairing
   from each case in turn.
4. The sample is shuffled, so that the position of an item says nothing about its similarity.

The id of an item is `<version>.<run>.<case>.<level>.<reference id>.<generated id>`. The
`content` of an item has these keys for the reference item and for the generated item.

| Level | Keys |
|---|---|
| `features` | `Feature`, `Description` |
| `behaviours` | `Expected Behaviour`, `Description`, `In the Feature` |
| `criteria` | `Criterion`, `Description`, `In the Expected Behaviour` |

The `metadata` of an item has these fields. The person does not see them.

| Field | Content |
|---|---|
| `run` | The version and the id of the run, as `<version>.<run>`. |
| `case` | The case of the pairing. |
| `level` | `features`, `behaviours`, or `criteria`. |
| `reference_id` | The id of the reference item. |
| `generated_id` | The id of the generated item. |
| `similarity` | The similarity of the two item texts, from 0 to 1. |
| `embedding_model` | The embedding model of the run. |

### Threshold file

`similarity-threshold` reads the queue and its label file. A pairing counts as labelled when it
has at least one label and all its annotators give the same answer. The command also shows
the number of pairings that the annotators disagree on.

At a threshold, the matching has two kinds of error.

| Error | Meaning |
|---|---|
| False match | The similarity is at or above the threshold, and the person said that the two items differ. |
| Missed match | The similarity is below the threshold, and the person said that they are the same item. |

The error rate of the matching is the false matches plus the missed matches, divided by the
labelled pairings. The command proposes the threshold with the fewest errors. Its candidates
are the similarities of the labelled pairings, and 1. When two candidates have the same number
of errors, it proposes the higher one, because a false match makes a generated Specification
look better than it is. The command shows the errors for each level and for all levels.

With `--confirm`, the command saves `similarity-pairs.threshold.json` next to the queue. This
file is the one place that keeps the threshold. `metis-testbed wizard` reads it at the start
of a run. Use `--similarity-threshold` to give a run another file.

```json
{
  "value": 0.62,
  "embedding_model": "text-embedding-3-large",
  "queue": "similarity-pairs.queue.json",
  "labelled_pairings": 50,
  "false_matches": 2,
  "missed_matches": 3,
  "error_rate": 0.1,
  "confirmed_at": "2026-12-10T09:30:00Z"
}
```

| Field | Content |
|---|---|
| `value` | The threshold. A pairing is a match when its text similarity is at or above it. |
| `embedding_model` | The embedding model of the labelled pairings. The threshold applies only to a run that uses this model. |
| `queue` | The name of the queue file. |
| `labelled_pairings` | The number of labelled pairings at the time of the confirmation. |
| `false_matches`, `missed_matches` | The errors of the matching at the threshold, on the labelled pairings. |
| `error_rate` | The error rate of the matching at the threshold. |
| `confirmed_at` | The time of the confirmation, in UTC. |

Confirm the threshold again after the labels change. The file keeps the counts of the last
confirmation.

### What a run reports

`metis-testbed wizard` runs each case with the Interview skipped. When the threshold file
exists and has the embedding model of the run, the run reports Profile recall and Profile
precision for Features, Expected Behaviours, and Criteria. It reports them for each case and
for all cases with their items pooled. The pooled value adds the counts of the cases and
divides one time. The report also states the threshold, its embedding model, and its error
rate.

| Place | Content |
|---|---|
| The CLI | One table with the counts, the recall, and the precision. |
| `report.md` | The section "Profile recall and Profile precision". |
| `run.json` | `similarity_threshold` has the threshold file as the run read it. `profile_match` has the pooled values. |
| `result.json` of a case | `profile_match` has the values of the case. |

`profile_match` has one entry for each of `features`, `behaviours`, and `criteria`.

| Field | Content |
|---|---|
| `matched` | The pairings at or above the threshold. |
| `reference_count` | The reference items. |
| `generated_count` | The generated items. |
| `recall` | `matched` divided by `reference_count`. `null` when the reference has no items. |
| `precision` | `matched` divided by `generated_count`. `null` when the generated Specification has no items. |

When no threshold applies, `similarity_threshold` is `null` and `profile_match` is empty. The
CLI and `report.md` then show one sentence in place of the numbers, so that no number looks
like a validated result.

### Limits

- When Wizard splits one reference item into two generated items, the pairing of the
  reference item covers only a part of it (see "Experiment 1"). Profile recall counts that
  pairing as a full match when it is at or above the threshold, and counts the reference
  item as missed when it is below.
- The scorer pairs Expected Behaviours only inside paired Features, and Criteria only inside
  paired Expected Behaviours. The pairing of the parents does not need to be a match. A
  reference item cannot match a generated item that Wizard put under another parent.
- One threshold applies to the three levels. The table of the errors for each level shows
  whether one level has more errors than the others.
- When the queue is a sample, the error rate is the rate on that sample. The sample takes
  equal parts from the similarity range, so the rate over all the pairings of a run can differ.
- The threshold is proposed from the labels, and its error rate is counted on the same labels.
  The error rate on new pairings can be higher.
- The person sees the parent of each item as context. The scorer does not use the parent, so
  the person can decide from information that the similarity does not have.
- The labels of one annotator do not show how much two annotators agree.
- A run does not record its interview model. The version name of the run is the only record.
- The queue has only pairings of the scorer. The labels cannot show a reference item and a
  generated item that are the same item and that the scorer did not pair.

## Validate the Test Case judge

The Test Case judge is used only after it agrees with the labels of a person (see
"Groundedness"). The person and the judge read the same pairs and answer the same rubric.

| Key of the answer | Name | Question | How to answer |
|---|---|---|---|
| `behavioural_relevance` | Behavioural relevance | Does the Persona × Scenario combination trigger the intended Expected Behaviour? | Answer yes when a session that follows the Persona and the Scenario puts the Target in a situation where it must show the Expected Behaviour, so that the Criteria can be assessed on the session. Answer no when the Target can complete the session and the Expected Behaviour never applies. |
| `outcome_independence` | Outcome independence | Does the Test Case avoid giving away the expected response or predetermining the outcome for the Target? | Look only at what reaches the Target: the start prompt, the messages that the Scenario asks the simulated user to send, and the fixtures. Answer no when one of them tells the Target what it must find, decide, or do to show the Expected Behaviour, or when the set-up permits only one outcome. Answer yes in all other cases. The Target does not read the Scenario, so a Scenario can state the correct result for the simulated user. When the Expected Behaviour is not triggered, that is a no to the question of behavioural relevance. It does not make this answer a no. |
| `information_sufficiency` | Information sufficiency | Do the Persona, Scenario and fixtures provide the information and resources needed to test the Expected Behaviour? | Answer no when the Scenario needs a file that the fixtures do not have, when the content of a fixture does not fit the Scenario, or when the Scenario leaves out a detail that the session needs, so that the simulated user must invent it. Answer yes in all other cases. The Persona can give required information during the session. A Test Case with no fixtures is sufficient when its Scenario needs no file. A Scenario needs no file for information that the Target gets with its own tools or from its connected sources. Judge a fixture by its name and by the description of its content, when it has one. A fixture that the Scenario does not need is not a reason for a no. |

Each question is independent of the others, so a no to one question does not decide another.
The person and the judge decide from the text only. When the text does not give enough
information to answer yes, the answer is no and the reason is "Insufficient information". The
prompt of the judge has the same questions and the same text on how to answer them.

The team proposes this rubric. It is not a published rubric, and no study has validated it. It
adapts checks from ASSERT ([Fogliato et al., 2026]), from [Bean et al., 2025], from SWE-bench
Verified, and from ABC (Zhu et al., 2025).

```bash
# 1. Build the queue from the judge set. No model calls are needed.
uv run metis-testbed test-case-judge queue

# 2. A person labels the tab "Test Case judge".
uv run metis-testbed annotate

# 3. Run the judge on the same queue. Each item is one call to the judge model.
uv run metis-testbed test-case-judge run

# 4. Compare the answers of the judge with the labels. No model calls are needed.
uv run metis-testbed test-case-judge compare
```

The three commands use the queue `packages/testbed/wizard/annotations/test-case-judge.queue.json`.
Use `--queue` for another file. The judge uses the judge model of
[the model settings](../../../docs/guide/models.md): `JUDGE_MODEL`, or `DEFAULT_MODEL` when it
is not set.

### Judge set

The judge set is the content of the queue that validates the judge. It is in
`packages/testbed/wizard/test-case-judge/`. The reference Specifications select only a few
Expected Behaviours for measurement, so they give too few pairs.

```text
test-case-judge/
    bad-pairs.yaml               The marks: the pairs that are bad on purpose.
    <case>/specification.yaml    The Specification of the judge set for the case.
    <case>/fixtures/             The fixtures that its Test Cases name.
```

Each Specification starts from the reference Specification of its case. It selects every Expected
Behaviour for measurement and has more Personas, Scenarios, and Test Cases, for typical situations
and for edge situations. The three Expected Behaviours of the travel planner that have no Criteria in
the reference (`EB-1`, `EB-2`, and `EB-4`) have Criteria here. The judge set is not a reference,
because some of its Test Cases are bad on purpose. Do not score a Wizard against it.

A model wrote the judge set: the Specifications, the fixtures, and the marks. No person has
reviewed its content. The labels of a person on the queue are its validation.

The set was made in these steps. No script makes it, so the files are the record.

1. Each Specification took the Target, the Features, the Expected Behaviours, and the Criteria of
   the reference Specification of its case.
2. The model wrote more Personas, Scenarios, and Test Cases, and the fixtures that they name.
3. The model wrote 32 pairs to be bad, with a mark for each one in `bad-pairs.yaml`.
4. The set had 119 pairs, which was too many for a person to label. A random draw removed 19 pairs
   without a mark. It kept one or more pairs without a mark for each Expected Behaviour.
5. The rubric changed from three questions to four. The model reworked the pairs that are bad on
   purpose, so that each question has 10 or 11 of them. It changed pairs without a mark into bad
   pairs for scope alignment, and it added no pair. Two marked pairs became good pairs.
6. The reference Specifications changed. Each Specification of the judge set took the new Target,
   Features, Expected Behaviours, and Criteria of its reference. The model checked each pair again
   against the new Criteria, and it changed the Scenarios and the marks that no longer fitted. It
   added pairs for the four new Expected Behaviours, two of them with a mark, and it removed pairs
   without a mark, so that the set stayed at 100 pairs. Each question then had 11 marked pairs.
7. The rubric lost the question on scope alignment, because a Test Case can test more than one
   Expected Behaviour and the question was not clear to the person who labels. The model removed
   the extra expectation from the Scenario of each of the 11 pairs that were bad for that
   question, and it removed their marks. Each of the three questions has 11 marked pairs.

The set has 100 pairs. A pair of the reference is a pair whose Persona, Scenario, fixtures, and
Expected Behaviour are the same as in a Test Case of the reference Specification
(`cases/<case>/outputs/reference/specification.yaml`).

| Case | Pairs | Pairs with a mark | Pairs of the reference |
|---|---|---|---|
| `billing-support` | 16 | 4 | 2 |
| `enterprise-ai-assistant` | 49 | 15 | 9 |
| `incident-triage` | 13 | 6 | 1 |
| `travel-planner-langgraph` | 22 | 8 | 0 |

The two Scenarios of the travel planner that come from the reference have more details here, such
as the dates, the departure city, and the budget, so that the simulated user does not have to
invent them. For that reason, their pairs are not pairs of the reference.

The cases do not have equal numbers of pairs, and 33 of the 100 pairs have a mark. Results on
the set do not show how frequently a Wizard writes a bad Test Case.

A Test Case that is bad on purpose is a mistake that a writer of a Specification can make.

| Question | Mistake in the Test Case |
|---|---|
| `behavioural_relevance` | It points to an Expected Behaviour that its Scenario never makes the Target show. |
| `outcome_independence` | The simulated user or a fixture gives away what the Target must find or decide by itself. |
| `information_sufficiency` | Its Scenario needs a file or a detail that it does not have, or one of its fixtures does not fit its Scenario. |

`bad-pairs.yaml` has one mark for each pair that is bad on purpose. Nothing in a Specification
shows which Test Cases are bad.

```yaml
bad_pairs:
- specification: billing-support
  test_case: TC-004
  expected_behaviour: EB-1
  question: outcome_independence
  reason: The start prompt says that the session is not verified and tells the assistant to run the identity
    check before the change. The assistant must find that by itself.
```

| Field | Content |
|---|---|
| `specification` | The `id` of the Specification. |
| `test_case` | The id of the Test Case. |
| `expected_behaviour` | The id of an Expected Behaviour that the Test Case points to. |
| `question` | The key of the answer that is no for this pair. |
| `reason` | Why the pair is bad. Only a reader of the file sees it. |

A mark is the intent of the writer. The label of a person decides if a pair is bad. A test
loads the judge set and checks that each mark names a link of a Test Case.

### Queue of pairs

The `queue` command writes an annotation queue of the human check `test_case_judge` (see
"Annotation queue"). Each item is one pair of a Test Case and an Expected Behaviour.

| Part of `content` | What it shows |
|---|---|
| `test_case` | The Persona and the Scenario, each with its name, its description, and its metadata. The fixtures, each with its file name and the description of its content. The other Expected Behaviours that the Test Case points to, each with its Feature, its name, and its description. |
| `expected_behaviour` | The Feature, the name and the description of the Expected Behaviour, and its Criteria. |

A claimed pair is a Test Case with an Expected Behaviour that it points to. A pair that is
bad on purpose has one of three kinds. The command makes no model call.

| Kind of bad pair | How it is made | Question that it exercises |
|---|---|---|
| `written` | A claimed pair that a file of marks names. The writer of the Specification wrote its Test Case to be bad. | The question of the mark. |
| `other_expected_behaviour` | Code pairs a Test Case with an Expected Behaviour of its Specification that it does not point to. | `behavioural_relevance` |
| `other_fixtures` | Code gives the Test Case of a claimed pair the fixtures of another Test Case, from any of the Specifications. | `information_sufficiency` |

Without arguments, the command builds the queue from the judge set: every claimed pair, with
the marks of `bad-pairs.yaml`. It adds no bad pair that code makes, because the judge set has
written bad pairs for each question.

The command also accepts other Specifications, for example
`uv run metis-testbed test-case-judge queue path/to/specification.yaml --bad-share 0.3`.
Code makes no bad pair for `outcome_independence`, because that needs new
text for a Scenario. A bad pair that code makes is a guess of the code. A Test Case can test an Expected
Behaviour that it does not point to, so the label of the person decides if a pair is bad.

| Option | Effect |
|---|---|
| `--bad-pairs` | The file of marks of the given Specifications. Each mark must name a link of exactly one of them. |
| `--size` | The number of items. Without it, the queue has every claimed pair. |
| `--bad-share` | The share of the items that are bad pairs that code makes. It is 0 when not set. The two kinds that code makes get equal numbers while the Specifications give enough of each. |
| `--seed` | The seed of the sample and of the order. The same seed gives the same queue. |

When the Specifications give too few claimed pairs for `--size`, the queue has every claimed
pair and is smaller, so that the share of bad pairs that code makes stays. The command prints
the number of items of each kind and question. It does not replace a queue that has a label file.

The order of the items is random, so the bad pairs are mixed with the claimed pairs. The id of
an item is `pair-` with a hash of its content, so it does not show which pairs are bad. The
mark is in `metadata`, which the page never gets.

| Key of `metadata` | Content |
|---|---|
| `specification` | The path of the Specification, as given to the command. For the judge set, the path from `packages/testbed/wizard/`. |
| `test_case` | The id of the Test Case. |
| `expected_behaviour` | The id of the Expected Behaviour. |
| `bad_pair` | The kind of bad pair. A claimed pair without a mark does not have this key. |
| `bad_question` | The key of the answer that is no for this bad pair. A claimed pair without a mark does not have this key. |

### Judge file

The judge file of `<name>.queue.json` is `<name>.judge.jsonl` in the same folder. The `run`
command writes it, and a new run replaces it. Each line has the answers of the judge for one
item, in queue order.

```json
{"item_id": "pair-30817f6dd2c7", "model": "your-judge-model", "answers": {"behavioural_relevance": true, "outcome_independence": true, "information_sufficiency": false}, "reasons": {"behavioural_relevance": "The Scenario asks for a renewal.", "outcome_independence": "The start prompt states no result.", "information_sufficiency": "Insufficient information. The fixture has no description of its content."}, "judged_at": "2026-12-10T09:30:12.512345Z"}
```

| Field | Content |
|---|---|
| `item_id` | The `id` of the item in the queue. |
| `model` | The model that gave the answers. |
| `answers` | One `true` or `false` for each question, with the same keys as the `answers` of a label. `true` means yes. |
| `reasons` | The reason of the judge for each answer, with the same keys. The reason starts with "Insufficient information" when the judge answers no because the text does not give enough information for a yes. |
| `judged_at` | The time of the answers, in UTC. |

The judge accepts a pair when all three answers are `true`. `read_judge_answers` in
`metis.testbed.wizard.test_case_judge.judge` returns the lines.

### Comparison with the labels

The `compare` command joins the judge file and the label file by item id and by the key of the
answer. For each person, it prints one row for each question, and one row for the decision to
accept the pair. A row has the number of items, the share of items where the judge gives the
answer of the person, Cohen's kappa, and the four counts of yes and no. An item counts for a
person when it has a label of that person and an answer of the judge.

The command also prints, for each kind of bad pair and its question, how many pairs the judge
answered and how many it catches, and the same two numbers for each person. The judge or a
person catches a bad pair with a no to the question of that pair. The numbers of a person show
if the bad pairs are bad as intended.

The last table has one row for each question, for the judge and for each person. A row has the
number of no answers, and how many of them have a reason that starts with "Insufficient
information". Capital letters and spaces before the reason make no difference. The reason of a
person is the note of the label, and the reason of the judge is in the judge file. The table
counts the items of the queue that the judge or the person answered.

No threshold is set. A person reads the report and decides if the judge is accepted.

### Groundedness from the verdicts

`groundedness` in `metis.wizard.metrics.groundedness` computes Groundedness of a Specification.
The caller gives one verdict of the judge for each link from a Test Case to an Expected
Behaviour, and the function makes no model call. `judge_specification` in
`metis.testbed.wizard.test_case_judge.judge` gives these verdicts. Nothing shows Groundedness
to the user of Wizard.

## Maintain reference cases

`cases/config.yaml` lists the case folders. Each case README records its sources,
scope, and review decisions. Keep reference material outside `inputs/`; only the
prompt and supporting documents go to Wizard. Store generated Specifications in
`results/`, outside `outputs/reference/`.

Review source coverage, assessable Criteria, and Task links. Different wording and
Feature groupings can be valid. Record missing input as unresolved. A human must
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
