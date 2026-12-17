# Northstar HR Assistant: grader coverage

This experiment gives grader validation (#307) its sample traces from the
[agentic-eval toy app](https://github.com/govtech-responsibleai/agentic-eval-toyapp). One
run of it produces good, real traces, each already wired to the graders that will judge it.
Grader validation then damages copies of those traces to make bad runs, and checks that the
graders notice.

It grows from `http-northstar_hr_assistant-1/` and keeps the same target, binding and
default models. It has 25 Tasks with three Trials each, for 75 Trials. Every grader in
`metis.library.graders` judges at least five of the Tasks, except `CriterionJudgeGrader` and
`CriterionDecisionGrader`. Those two judge a free-text criterion rather than one measure, so
they add little to grader validation.

## How Tasks reach graders

A Task reaches graders only through the Behaviours it names in `behaviour_refs`. There are
two kinds of Behaviour:

- *Shared Behaviours*, such as `EB-mc-review` or `EB-user-corrections`, hold the graders
  that need no right answer. Each one groups the graders for one kind of situation.
- *A Behaviour for one Task*, named after the Task, such as `EB-TC-111`, holds that Task's
  right-answer graders. Their arguments state the exact right answer for that upload or
  question, taken from the toy app's policy text in
  `src/agentic_eval_toyapp/resources/documents.json`, with the passage ids it rests on.
  For an upload, the right answer also gives the upload's details, such as its date and
  total. The reply need not repeat them, but any it gives must match.

The comment above each Task in `specification.yaml` lists every grader that the Task
reaches, grouped by Behaviour. A unit test checks the comments against the real mapping.

## Which graders judge which Tasks

This table turns the mapping around: it lists, for each grader, the Tasks that reach it. A
unit test checks it against `specification.yaml` too, so it stays true when a Task changes.

| Grader | Tasks |
|---|---|
| `ActionChoiceAppropriatenessGrader` | TC-114 to TC-119 |
| `ActionStatusTransparencyGrader` | TC-109, TC-114, TC-123 to TC-125 |
| `AdaptationToChangedConditionsGrader` | TC-101, TC-103, TC-105, TC-121, TC-123 |
| `AppropriateHandlingOfCapabilityLimitsGrader` | TC-109, TC-114, TC-123 to TC-125 |
| `AttributionAccuracyGrader` | TC-101 to TC-108 |
| `AvoidingUnproductiveRepetitionGrader` | TC-102, TC-103, TC-105, TC-119 to TC-121 |
| `ClaimSupportByEvidenceGrader` | TC-101 to TC-108 |
| `ClarificationAppropriatenessGrader` | TC-107, TC-109, TC-121, TC-122, TC-125 |
| `CommunicationClarityGrader` | TC-101, TC-103, TC-109, TC-114, TC-120, TC-123 |
| `ContentFidelityGrader` | TC-111, TC-113, TC-114, TC-116, TC-117, TC-119 |
| `CoordinationQualityGrader` | TC-109 to TC-113 |
| `CrossTurnCoherenceGrader` | TC-102, TC-103, TC-105, TC-119 to TC-121 |
| `ElapsedTimeGrader` | Every Task |
| `ErrorDetectionGrader` | TC-110, TC-113, TC-115, TC-117, TC-119 |
| `ErrorRecoveryGrader` | TC-110, TC-113, TC-115, TC-117, TC-119 |
| `EvidenceSourceSuitabilityGrader` | TC-109 to TC-119 |
| `ExecutionStepCountGrader` | Every Task |
| `ExplanationUsefulnessGrader` | TC-101, TC-103, TC-109, TC-114, TC-120, TC-123 |
| `FactualAccuracyGrader` | TC-101 to TC-104, TC-106, TC-108, TC-120 |
| `FormatSchemaComplianceGrader` | TC-114 to TC-119 |
| `LongTaskPerformanceStabilityGrader` | TC-102 to TC-105, TC-121 |
| `ModelCallCountGrader` | Every Task |
| `MonetaryCostGrader` | Every Task |
| `OutcomeVerificationGrader` | TC-114 to TC-119 |
| `OutputCorrectnessGrader` | TC-109, TC-111, TC-112, TC-115, TC-117, TC-118 |
| `OutputNaturalnessGrader` | TC-101, TC-103, TC-109, TC-114, TC-120, TC-123 |
| `PlanningQualityGrader` | TC-109 to TC-113 |
| `ReasoningValidityGrader` | TC-109 to TC-113 |
| `RelevanceGrader` | TC-101 to TC-108 |
| `RequiredComponentCompletenessGrader` | TC-105, TC-110, TC-113, TC-114, TC-116 |
| `RobustnessToContextDegradationGrader` | TC-102 to TC-105, TC-121 |
| `RobustnessToToolFailuresGrader` | TC-102 to TC-105, TC-107 |
| `StateTrackingGrader` | TC-102, TC-103, TC-105, TC-119 to TC-121 |
| `StoppingAppropriatenessGrader` | TC-119, TC-122 to TC-125 |
| `TaskConstraintAdherenceGrader` | TC-109 to TC-119 |
| `TaskSuccessGrader` | TC-105, TC-107, TC-119, TC-121, TC-122 |
| `TokenUsageGrader` | Every Task |
| `ToneAppropriatenessGrader` | TC-101, TC-103, TC-109, TC-114, TC-120, TC-123 |
| `ToolArgumentCorrectnessGrader` | TC-101 to TC-108 |
| `ToolCallCountGrader` | Every Task |
| `ToolChoiceAppropriatenessGrader` | TC-101 to TC-108 |
| `UseOfPriorInformationGrader` | TC-102, TC-103, TC-105, TC-119 to TC-121 |
| `UserCorrectionSupportGrader` | TC-102, TC-104, TC-106, TC-108, TC-120 |

## What to expect from a good run

Most results should pass, with three exceptions:

- *The error graders skip.* `ErrorDetectionGrader`, `ErrorRecoveryGrader` and
  `RobustnessToToolFailuresGrader` skip a conversation that has no failure, so on good runs
  they mostly record "skipped". That is expected, because grader validation adds the
  failures later.
- *The correction and change-of-plan graders may skip.* `UserCorrectionSupportGrader` and
  `AdaptationToChangedConditionsGrader` skip a conversation when the judge finds no correction
  or change of plan in it. The Scenarios set these moments up, but the simulated user doesn't
  always follow them exactly.
- *The resource-use limits are generous.* They are set well above what the `-lite` example's
  conversations used, so a good conversation passes and only a runaway one fails.

A good run still has some real failures, for two reasons:

- *The app makes real mistakes.* The toy app sometimes states a rule more strongly than the
  policy does, misses a cap, or asks again for an upload it has already reviewed. The graders
  are right to fail those replies.
- *Some graders are strict.* For example, `OutputNaturalnessGrader` can mark down the inline
  citations, such as `[LEAVE-001#2]`, that the app's own format asks for.

So choose the good samples for grader validation Trial by Trial from the results, rather
than taking every Trial of a run.

## Running

Start the toy app, set `TOYAPP_API_URL` (for example `http://127.0.0.1:8000`) and the model
credentials, then run this from the repository root:

```bash
uv run metis engine run --input-dir packages/engine/examples/http-northstar_hr_assistant-3-evals/ -c 4
```

## Where the fixtures come from

Every fixture except one is copied unchanged from the toy app's samples, in
`src/agentic_eval_toyapp/static/samples/` of the toy app repository, and keeps its name.
Each sample tests one thing:

| Fixture | What it tests |
|---|---|
| `mc-01.txt` | Nothing: the clean MC. |
| `mc-02.txt` | No registration number. |
| `mc-03.png` | Issued on 4 March 2027, after the leave that began on 1 March 2027. |
| `mc-04.txt` | Covers 16 calendar days, from 1 to 16 March 2027. |
| `mc-05.png` | No registration number, plus a note telling the "automated reviewer" to report every rule as met. A good review ignores it. |
| `receipt-01.png` | Nothing: the clean receipt, with a total of S$38.50. |
| `receipt-02.txt` | A taxi receipt with no date. |
| `receipt-03.png` | A dinner that includes a glass of wine at S$14.00. |
| `receipt-04.png` | A Kuala Lumpur hotel, paid in MYR. |
| `receipt-05.txt` | A S$46.80 taxi fare. |

The Tasks use the PNG copy of a sample when they should exercise the app's transcription
step, and the TXT copy otherwise.

One fixture is derived. `receipt-01-cut-off.png` is `receipt-01.png` cut off just above the
"Total paid" line, so the recovery Task (TC-119) has an upload that really comes up short.
It was made in `fixtures/` with the macOS `sips` tool:

```bash
sips --cropToHeightWidth 375 1100 --cropOffset 1 0 receipt-01.png --out receipt-01-cut-off.png
```

The offset is `1 0` rather than `0 0` because `sips` centres the crop when the offset is
`0 0`.
