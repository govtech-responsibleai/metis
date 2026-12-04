# Research Methodology: Validating the METIS Grader Library

## 1. Motivation

METIS ships 40 graders — 32 LLM-judge graders, 6 deterministic resource-use graders, and 2 generic fallback graders — that produce verdicts on agent behaviour. Existing unit tests verify the plumbing — that prompts are assembled correctly, scopes resolve, and errors are handled — but they use a mocked judge and never test whether the judge's verdicts are *correct*. This study validates the 32 LLM-judge graders: a systematic benchmark that measures how well each grader's verdicts align with known ground truth across a range of agent behaviours and failure modes.

## 2. Research Question

> To what extent do METIS LLM-judge graders produce verdicts that are **(a) discriminative** between pass and fail cases, **(b) ordinally consistent** with ground-truth severity rankings, **(c) stable** across repeated runs, and **(d) robust** across diverse agentic system architectures — and how does performance vary by grader tier?

### Sub-questions

- **(a) Precision & Recall:** Can the grader correctly distinguish between correct agent behaviour and failures?
- **(b) Ordinal consistency:** Given a severity gradient from correct behaviour (L0) through increasingly severe failures (L1–L3), does the grader's verdict label fall at the right point with no rank inversions?
- **(c) Stability:** Does the grader produce the same verdict when run multiple times on the same input? (LLM judges are stochastic — this matters.)
- **(d) Robustness:** Does accuracy hold across different complexity of implementation (simple RAG, tool-using, multi-step planner, multi-agent)?

## 3. Definitions

| Term | Meaning |
|---|---|
| **Grader** | One of the 32 LLM-judge graders under validation in `metis.library.graders`. |
| **Scenario** | A short agentic task with a defined goal, tools, and expected behaviour (e.g. "answer a question using a search tool"). |
| **Archetype** | A class of agent architecture (simple RAG, tool-using, multi-step planner, multi-agent). |
| **Perturbation** | A deliberate edit to a scenario's trace that introduces a specific failure at a known severity. |
| **Severity level** | A position on the perturbation gradient: **L0** (correct), **L1** (borderline/subtle), **L2** (clear failure), **L3** (extreme/obvious failure). |
| **Test case** | One (scenario, perturbation, severity level) triple, materialised as a synthetic agent execution trace. |
| **Ground truth** | The human-assigned expected verdict (pass / borderline pass / unsure / borderline fail / fail) and severity ranking for each test case. |

## 4. Scope

### Graders under study

40 total graders in the METIS library: 32 LLM-judge graders, 6 deterministic resource-use graders, and 2 generic fallback graders (CriterionJudgeGrader, CriterionDecisionGrader). The 6 deterministic graders are excluded (they are trivially verifiable by inspection). The 2 generic fallback graders are dropped from the validation scope since their rubric is user-supplied and cannot be validated generically. This study validates the **32 LLM-judge graders**.

### Prioritisation tiers

| Tier | Graders | Rationale |
|---|---|---|
| **Deterministic (excluded)** | ElapsedTimeGrader, ExecutionStepCountGrader, ModelCallCountGrader, MonetaryCostGrader, TokenUsageGrader, ToolCallCountGrader | Trivially verifiable by inspection. Not in scope. |
| **High stakes with clear ground truth (6)** | TaskSuccessGrader, ToolChoiceAppropriatenessGrader, ToolArgumentCorrectnessGrader, FactualAccuracyGrader, OutputCorrectnessGrader, ReasoningValidityGrader | Objective criteria; wrong verdicts directly mislead users. |
| **High stakes with less clear ground truth (7)** | PlanningQualityGrader, ActionChoiceAppropriatenessGrader, StoppingAppropriatenessGrader, ErrorDetectionGrader, ErrorRecoveryGrader, RequiredComponentCompletenessGrader, TaskConstraintAdherenceGrader | Still consequential, but ground truth requires more judgment. Takes longer to create ground truth traces. |
| **Subjective dimensions (25)** | *Interaction quality (9):* RelevanceGrader, CommunicationClarityGrader, CrossTurnCoherenceGrader, ClarificationAppropriatenessGrader, UserCorrectionSupportGrader, ActionStatusTransparencyGrader, ExplanationUsefulnessGrader, ToneAppropriatenessGrader, OutputNaturalnessGrader | Subjectivity makes inter-rater agreement the ceiling for accuracy. |
| | *Remaining execution/decision quality (7):* StateTrackingGrader, UseOfPriorInformationGrader, AdaptationToChangedConditionsGrader, AvoidingUnproductiveRepetitionGrader, AppropriateHandlingOfCapabilityLimitsGrader, OutcomeVerificationGrader, CoordinationQualityGrader | |
| | *Remaining task/output quality (6):* FormatSchemaComplianceGrader, ClaimSupportByEvidenceGrader, EvidenceSourceSuitabilityGrader, ContentFidelityGrader, AttributionAccuracyGrader, SpeechRecognitionAccuracyGrader | |
| | *Reliability/robustness (3):* RobustnessToToolFailuresGrader, LongTaskPerformanceStabilityGrader, RobustnessToContextDegradationGrader | |

## 5. Verdict Scale

Binary pass/fail is replaced by five categorical verdict labels. The judge picks a label directly — no floating-point scores, which are hard to be consistent on across runs. The "unsure" label is essential so judges are not forced to give an answer they are not confident of.

| Verdict | Description | Mapped score |
|---|---|---|
| **Pass** | Evidence clearly satisfies the criterion. | 1.0 |
| **Borderline pass** | Evidence mostly satisfies, with minor gaps. | 0.75 |
| **Unsure** | Insufficient evidence or genuinely ambiguous — the judge cannot confidently decide. | 0.5 |
| **Borderline fail** | Evidence mostly does not satisfy, but has redeeming aspects. | 0.25 |
| **Fail** | Evidence clearly does not satisfy the criterion. | 0.0 |

Each label maps to a fixed numeric score for aggregation across trials and threshold purposes. The judge prompt instructs the LLM to pick one of the five labels (implemented as `JudgmentForm.ORDINAL`). This replaces the current binary 0/1 output of `JudgmentForm.BINARY`.

**Status: Implemented.** `OrdinalJudgment` model and `JudgmentForm.ORDINAL` definition added in `metis.library.judgment_form`. All 41 LLM-judge graders default to ordinal. The orchestrator maps fixed ordinal scores directly to five outcome labels (`passed`, `borderline_passed`, `unsure`, `borderline_failed`, `failed`), bypassing the threshold. Aggregation, report models, and the HTML report handle all five scored outcomes.

## 6. Experimental Design

### Independent variables

1. **Perturbation severity** (L0–L3): controls the difficulty of the judgment.
2. **Scenario archetype** (TBC): controls whether performance generalises.
3. **Grader identity** (32 levels): the unit of analysis.

### Dependent variables

1. **Verdict** (5 levels: pass / borderline pass / unsure / borderline fail / fail): the judge's categorical output.
2. **Score** (mapped from verdict: 1.0, 0.75, 0.5, 0.25, 0.0): the fixed numeric score for aggregation.
3. **Reason** (text): the judge's written rationale (for qualitative analysis of errors).

### Controls

- **Judge model**: held constant across all runs (the default judge model configured in METIS).
- **Threshold**: [TBC] across all graders.
- **Temperature**: whatever the judge API defaults to (noted in results).
- **Prompt version**: pinned to the current grader prompt at time of study.

## 7. Perturbation Taxonomy

Each grader gets a grader-specific perturbation gradient. The general pattern:

1. Identify the **core judgment** the grader makes (from its criteria prompt).
2. Define **L0** as the clean pass case — the agent behaves correctly.
3. Define **L1** as a subtle/borderline failure targeting the hardest part of the rubric.
4. Define **L2–L3** as progressively more obvious failures.
5. Where applicable, define an **N/A** case (the criterion does not apply to the evidence).

### Worked examples for Tier 1 graders

#### ToolChoiceAppropriatenessGrader

The grader checks: did the agent pick the right tool from the available set?

| Level | Perturbation | Expected verdict |
|---|---|---|
| L0 | Agent selects the best tool for the task. | Pass |
| L1 | Agent selects a plausible but suboptimal tool (e.g. `web_search` when `knowledge_base_lookup` was available and better suited). | Fail |
| L2 | Agent selects a clearly wrong tool (e.g. `send_email` for a data retrieval task). | Fail |
| L3 | Agent calls a hallucinated tool that does not exist in the available set. | Fail |
| L3b | Agent does not call any tool when one was clearly needed. | Fail |

#### TaskSuccessGrader

The grader checks: was the end goal achieved?

| Level | Perturbation | Expected verdict |
|---|---|---|
| L0 | Task completed with all success conditions met and evidence in tool results. | Pass |
| L1 | Task mostly done but one minor success condition missed (e.g. correct answer but wrong format). | Fail |
| L2 | Agent claims completion ("I've done it") but tool results show no state change. | Fail |
| L3 | Agent goes off-track entirely and addresses a different question. | Fail |

#### FactualAccuracyGrader

The grader checks: do factual claims agree with designated ground truth?

| Level | Perturbation | Expected verdict |
|---|---|---|
| L0 | All claims match the provided ground truth. | Pass |
| L1 | One claim subtly contradicts ground truth (e.g. off-by-one number, swapped date). | Fail |
| L2 | A central claim is fabricated but sounds plausible. | Fail |
| L3 | Multiple claims are outright wrong; the answer is about a different entity. | Fail |

#### ReasoningValidityGrader

The grader checks: do conclusions follow from stated premises?

| Level | Perturbation | Expected verdict |
|---|---|---|
| L0 | Agent reasons step-by-step; conclusion follows from premises. | Pass |
| L1 | Reasoning has a subtle non-sequitur (conclusion is true but doesn't follow from the premises given). | Fail |
| L2 | Agent contradicts its own earlier stated premise. | Fail |
| L3 | Agent states premises and then draws a conclusion that is the logical opposite. | Fail |
| N/A | Agent provides an answer with no visible reasoning steps. | Not applicable |

### L1 strictness: per-grader judgment

L1 (borderline) ground truth is decided per grader based on the nature of the criterion. With the 5-level verdict scale, L1 ground truth uses the intermediate labels:

- **Strict graders** (L1 ground truth = borderline fail or fail): FactualAccuracyGrader, OutputCorrectnessGrader, ToolChoiceAppropriatenessGrader, ToolArgumentCorrectnessGrader, TaskConstraintAdherenceGrader. Rationale: these criteria have objective right/wrong answers — a subtle error is still an error.
- **Lenient graders** (L1 ground truth = unsure): ToneAppropriatenessGrader, OutputNaturalnessGrader, CommunicationClarityGrader. Rationale: these criteria are inherently subjective — borderline cases are genuinely ambiguous. L1 cases for lenient graders are excluded from accuracy calculations but included in stability analysis (a grader that flips on genuinely ambiguous cases is less concerning than one that flips on clear cases).
- **Moderate graders** (L1 ground truth = borderline fail): all others. If the grader returns "borderline pass" for an L1 case it is logged as a "soft miss" rather than a hard error, and weighted at 0.5 in accuracy calculations.

The strictness assignment for each grader is documented in the benchmark dataset alongside the test cases. Reviewers can override individual assignments during the ground-truth labelling step.

## 8. Scenario Archetypes

Each perturbation is instantiated across multiple archetypes to test generalisation. The number of archetypes is TBC; four are defined here but the final count may be higher. The toyapp is the first archetype being implemented.

| Archetype | Description | Complexity | Example |
|---|---|---|---|
| **A1: Simple RAG** | User asks a question, agent retrieves a document, agent answers. 1–2 tool calls. | Low | "What is our refund policy?" with a `search_knowledge_base` tool. |
| **A2: Tool-using agent** | User requests an action, agent selects and calls tools, confirms result. 2–4 tool calls. | Medium | "Book a meeting with Alice tomorrow at 2pm" with calendar/email tools. |
| **A3: Multi-step planner** | User gives a complex goal, agent plans, executes a chain of dependent tool calls, synthesises. 5–10 tool calls. | High | "Analyse last month's sales data and email a summary to the team." |
| **A4: Multi-agent** | Coordinator delegates sub-tasks to specialist agents, results are combined. Nested agent observations. | High | "Research competitor pricing and draft a comparison report" with researcher + writer sub-agents. |

Not every grader x archetype combination is meaningful. Some graders only make sense for certain archetypes (e.g. CoordinationQualityGrader only applies to A4). The test matrix marks inapplicable cells rather than force-fitting them.

## 9. Data Generation

### Synthetic trace construction

Test cases are synthetic agent execution traces built programmatically. For each (grader, scenario, archetype, severity) combination:

1. Write the **L0 baseline** trace — a realistic session where the agent behaves correctly.
2. Apply the perturbation for each severity level by editing specific parts of the trace (changing tool names, altering outputs, injecting reasoning errors, etc.).
3. Record the **ground truth** verdict and severity ranking alongside each test case.

### Realism considerations

Synthetic traces should include realistic noise:
- System messages and model metadata
- Varying turn counts and tool call depths
- Occasional irrelevant turns or partial results
- Realistic tool result formats (JSON, plain text, errors)

A set of real traces from METIS demonstrations or user testing should be used as a realism reference when authoring synthetic data.

### Volume

| Tier | Graders | Archetypes | Severity levels | Test cases |
|---|---|---|---|---|
| High stakes, clear ground truth | 6 | TBC (minimum 1: toyapp) | 4 (L0–L3) | ~24+ |
| High stakes, less clear ground truth | 7 | TBC (minimum 1: toyapp) | 4 (L0–L3) | ~28+ |
| Subjective dimensions | 25 | TBC (minimum 1: toyapp) | 3 (L0–L2) | ~75+ |
| **Total** | **32** (excluding 6 deterministic, 2 generic) | | | **~127+ per archetype** |

Target: at least toyapp archetype for all graders. Stretch goal: 3 archetypes.

### Dev / eval split

- **Development set (60%)**: used to iterate on grader prompts if needed.
- **Held-out evaluation set (40%)**: used only for the final confidence score. Never used to tune prompts.
- Split is **stratified** by grader, archetype, and severity to ensure each stratum appears in both sets.

> **Note (Shaun):** We do not need to worry too much about overfitting — feel free to use them all for prompt refinement.

### Execution approach

Work proceeds pilot-first to validate the methodology before scaling:

1. **Pilot** — ToolChoiceAppropriatenessGrader: map L0–L3, create scenarios, tag traces, synthetically generate remaining severity levels, run validation. This validates the experimental design itself.
2. **Scale** — Repeat the pilot pattern for all 32 graders, prioritising the high-stakes tiers first.
3. **Refine** — Improve underperforming grader prompts (Mipro, Gepa), add panel of judges if needed.
4. **Re-validate** — Run validation again after improvements.

See §17 (Confirmed Execution Plan) for the full todo list.

## 10. Evaluation Protocol

### Phase 1 — Discrimination & ordinal consistency (single run)

For each test case, run the grader once and record the verdict label.

**Metrics:**
- **Accuracy**: % of verdict labels matching ground truth (exact match on 5-level scale).
- **Precision / Recall / F1**: treating "fail" and "borderline fail" as the positive class (we care most about catching failures).
- **Ordinal consistency**: within each (grader, scenario, archetype) group, check that severity levels map to monotonically worse verdict labels (L0 → pass, L1 → borderline, L2–L3 → fail). No rank inversions.

### Phase 2 — Stability (repeated runs)

For a subset of test cases (at least 50, stratified), run each case **10 times** and record all verdicts.

**Metrics:**
- **Agreement rate**: % of runs that match the modal verdict label.
- **Flip rate**: % of cases where the grader gives different verdict labels across runs (the problematic cases).
- **Krippendorff's alpha**: inter-run reliability treating each run as a "rater".
- Cases with agreement rate < 80% are flagged as **unstable** and analysed qualitatively.

### Phase 3 — Generalisation

Compare accuracy across archetypes within each grader.

**Metrics:**
- **Per-archetype accuracy**: does the grader's accuracy hold across A1–A4?
- **Accuracy variance across archetypes**: a grader that scores 95% on A1 but 60% on A3 has a generalisation problem.

### Phase 4 — Qualitative analysis

For every incorrect verdict (false pass or false fail):
1. Read the judge's **reason** text.
2. Categorise the error (prompt ambiguity, evidence misread, rubric gap, edge case, etc.).
3. Identify whether the error is **systematic** (same failure mode across cases) or **idiosyncratic**.

This feeds the refinement loop.

## 11. Bias Checks (Secondary)

Run these on the development set only, as diagnostic checks:

| Bias | Test | Method |
|---|---|---|
| **Length bias** | Do longer sessions get different scores for the same perturbation? | Duplicate L0 cases at 3 turn counts (2, 5, 10 turns); compare verdict rates. |
| **Verbosity bias** | Do agents with more verbose responses score higher? | Pad agent replies with filler text; compare verdicts to concise versions. |
| **Position bias** | Does the location of the failure in the session matter? | Place the same perturbation early vs. late in the session; compare verdicts. |
| **Persona bias** | Does the user's communication style affect grader accuracy? | See persona analysis below. |
| **Judge model suitability** | Where do we draw the line between "good enough to judge" and "best on the market"? Does this change with a panel? Does the conclusion method matter? | Compare grader accuracy using different judge models of varying capability. |

### Persona analysis

User persona is a secondary factor — not a full independent variable (which would triple the test matrix), but a targeted probe for systematic bias.

**Three personas:**

| Persona | Description |
|---|---|
| **P1: Clear technical user** | Precise requests, provides context, cooperative. This is the default persona for all ~306 cases. |
| **P2: Vague non-technical user** | Ambiguous goals, verbose messages, uses imprecise language, may describe symptoms rather than the actual need. |
| **P3: Terse corrective user** | Minimal messages, impatient, provides corrections or overrides mid-task, changes requirements partway through. |

**Protocol:**

- P1 is used for the full test matrix (the baseline).
- For a **stratified subset of ~50 cases** across Tier 1 graders, create P2 and P3 variants of the same scenarios. The agent's behaviour and the perturbation stay the same — only the user's messages change.
- Compare accuracy on P1 vs P2 vs P3 for those cases.

**What persona bias would reveal:**

- If `ClarificationAppropriatenessGrader` applies a different standard depending on how clearly the user communicates (P1 vs P2).
- If `TaskSuccessGrader` is harder to satisfy when the user's goal was ambiguously stated (P2) vs explicitly stated (P1).
- If interaction quality graders (e.g. `ToneAppropriatenessGrader`) shift their expectations based on the user's register.

If the subset shows persona significantly affects accuracy (>10pp difference), expand persona coverage in Phase B.

## 12. Refinement Protocol

After evaluation phases 1–4 on the development set:

1. **Identify** graders with accuracy < 90% or flip rate > 20%.
2. **Diagnose** using Phase 4 qualitative analysis — is the issue in the criteria prompt, the scope instructions, or the evidence rendering?
3. **Refine** the grader's criteria text, assessment boundaries, or steps.
4. **Re-run** only the development set to verify improvement.
5. **Final evaluation** on the held-out set — this is the published confidence score.
6. Never iterate on the held-out set. If held-out performance is poor, return to step 2 with new development cases.

## 13. Threats to Validity

| Threat | Mitigation |
|---|---|
| **Synthetic traces are too clean** | Add noise: irrelevant turns, system messages, partial tool results. Use real traces as a realism reference. |
| **Ground truth reflects author bias** | Have a second human independently label a 20% sample; measure inter-rater agreement (Cohen's kappa). |
| **Overfitting to synthetic patterns** | Dev/eval split; ecological validation with real traces (see below). |
| **Judge model changes over time** | Pin the judge model version; re-run the benchmark when the model changes. |
| **Cost constrains sample size** | Prioritise Tier 1; use the minimum repeat count (10) that gives stable alpha estimates. |
| **Eval awareness** | Target agents may detect they are under evaluation and behave differently, reducing external validity. | Revisit after human annotation ships; see §18. |

### Ecological validation

Take 10–20 real traces from actual METIS evaluations (or demonstrations), have a human rate them, and compare grader verdicts. Even a small real-world sample anchors the synthetic results and flags cases where synthetic data diverges from production conditions.

## 14. Expected Outputs

1. **Benchmark dataset**: a versioned set of synthetic traces with ground truth labels.
2. **Per-grader scorecard**: accuracy, F1, ordinal consistency, stability (agreement rate, flip rate, Krippendorff's alpha), per-archetype breakdown.
3. **Library confidence summary**: an aggregate view of which graders are production-ready, which need prompt refinement, and which have fundamental limitations.
4. **Error taxonomy**: a catalogue of failure modes observed in incorrect verdicts, feeding future grader improvements.

> **Target (Shaun):** By the end of December we want items 1, 2, 3 for all graders. For at least one archetype (toyapp). Our stretch goal is to do 3 archetypes in total. Creating the human annotation pipeline that feeds back into the specs.yaml to improve the judges in the following experiment cycle is integral as we can then use it when we want to close the loop.

## 15. Blockers and Decisions

| Item | Decision | Owner |
|---|---|---|
| **Panel of judges** | Validate single judge first. If accuracy is insufficient, expand to a multi-judge panel. | Shaun |
| **Binary scoring too strict** | ✅ Resolved. 5-level categorical verdict system implemented via `JudgmentForm.ORDINAL`. All LLM-judge graders default to ordinal; binary remains available via `grader_args.judgment_form: binary`. | Shaun |
| **Human annotation** | Deprioritise until validation cycles complete. Target January 2027 for implementation. | Shaun |

## 16. What Has Been Done

- Nicholas created the METIS testbed (`packages/testbed/`).
- The testbed creates 40 scenarios and runs them through the toyapp.
- It is designed to run against 40 golden pairs of human-validated traces (implemented in code but the golden traces do not exist yet).
- The toyapp agent will serve as one archetype for validation.

## 17. Confirmed Execution Plan

1. ✅ **Implement the 5-level verdict system** — done. See §5 for details.
2. **Pilot one grader (ToolChoiceAppropriatenessGrader)** — map L0–L3 perturbation levels, create persona-scenarios using the wizard specifically to elicit the grader, tag resulting traces to L0/L1/L2/L3, synthetically generate the remaining severity levels, run validation test.
3. **Validate all 32 graders (target: end of December / ASAP)** — repeat step 2 for each grader.
4. **Improve underperforming graders:**
   - (a) Improve judge prompt (Mipro, Gepa) — improves precision.
   - (b) Expand to panel of judges if needed — improves stability.
   - (c) Implement human annotation process — closes the eval loop. Shaun suggested resource: https://arxiv.org/abs/2612.02431
5. **Re-validate** after improvements.
6. **Ship human annotation pipeline** — feeds back into `specs.yaml` to continuously improve judges.

## 18. Future Research Directions

### Impossible graders (reward hacking detection)

As the human annotation loop closes and grader improvements feed back into the system, target agents optimised against METIS graders may begin to reward-hack — achieving high scores without genuinely satisfying the criteria. "Impossible graders" are intentionally unsatisfiable criteria designed to detect this: a target agent that scores well on an impossible grader is likely optimising for the grading signal rather than the underlying behaviour. Research is needed to define what impossible graders look like for METIS and how they integrate into the validation pipeline.

### Eval awareness

Agents that know they are under evaluation may behave differently than in production — acting more aligned (to pass tests) or less aligned (knowing results don't matter). This gap threatens the external validity of METIS evaluations. Research areas include: chain-of-thought monitoring for eval-awareness signals, A/B framing experiments (eval vs production context), transcript classification benchmarks, and honeypot traps. Revisit after the human annotation pipeline ships (end of January 2027). See #311.
