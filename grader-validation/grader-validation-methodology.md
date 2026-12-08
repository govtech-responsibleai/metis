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
| **Ground truth** | The human-assigned expected verdict and severity ranking for each test case. Collected at the finest granularity (5-level ordinal: pass / borderline pass / unsure / borderline fail / fail) and mapped down to coarser schemes for comparison (§10). |
| **Label scheme** | The set of verdict labels the judge chooses from. Four schemes under comparison: binary (2), ternary (3), graduated (4), ordinal (5). See §5. |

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

## 5. Verdict Scale — Label Scheme Experiment

The optimal verdict scale for LLM-judge graders is an open question. More labels may improve discrimination on borderline cases but could reduce stability — an LLM judge with five options has more room to flip between runs. Before committing to a default scale across all graders, this study runs a controlled experiment comparing four label schemes on a single grader (ToolChoiceAppropriatenessGrader).

### Label schemes under comparison

| Case | Name | Labels | Mapped scores | Code status |
|---|---|---|---|---|
| 1 | **Binary** | pass, fail | 1.0, 0.0 | Exists (`JudgmentForm.BINARY`) |
| 2 | **Ternary** | pass, unsure, fail | 1.0, 0.5, 0.0 | New |
| 3 | **Graduated** | pass, borderline pass, borderline fail, fail | 1.0, 0.75, 0.25, 0.0 | New |
| 4 | **Ordinal** | pass, borderline pass, unsure, borderline fail, fail | 1.0, 0.75, 0.5, 0.25, 0.0 | Exists (`JudgmentForm.ORDINAL`) |

Each label maps to a fixed numeric score. The judge picks a label directly — no floating-point scores, which are hard to be consistent on across runs. The "unsure" label (cases 2 and 4) lets judges express genuine uncertainty. The "borderline" labels (cases 3 and 4) let judges express partial satisfaction.

### Design rationale

The four cases decompose two orthogonal features of a verdict scale:

- **Has "unsure"?** Cases 2 and 4 include an uncertainty escape hatch; cases 1 and 3 do not.
- **Has borderline gradations?** Cases 3 and 4 include borderline pass/fail; cases 1 and 2 do not.

This 2×2 design isolates the contribution of each feature. The experiment result determines which combination best balances discrimination, stability, and informativeness. The winning scheme becomes the default for all LLM-judge graders.

### Implementation note

The 5-level ordinal system (case 4) is implemented: `OrdinalJudgment` model and `JudgmentForm.ORDINAL` in `metis.library.judgment_form`, with all LLM-judge graders defaulting to ordinal. Binary (case 1) already exists as `JudgmentForm.BINARY`. Cases 2 (ternary) and 3 (graduated) require new judgment form definitions.

## 6. Experimental Design

### Independent variables

1. **Verdict label scheme** (4 levels: binary, ternary, graduated, ordinal): the core experimental variable — which set of verdict labels the judge chooses from. See §5 for definitions.
2. **Perturbation severity** (L0–L3): controls the difficulty of the judgment.
3. **Scenario archetype** (TBC): controls whether performance generalises.
4. **Grader identity**: for the label scheme experiment, held constant (ToolChoiceAppropriatenessGrader only). For the full validation, 32 levels.

### Dependent variables

1. **Verdict**: the judge's categorical output. The number of possible levels depends on the label scheme (2, 3, 4, or 5).
2. **Score** (mapped from verdict): the fixed numeric score for aggregation. Each label scheme defines its own mapping (§5).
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

The grader checks: did the agent pick the right tool from the available set? This grader is the pilot for the label scheme experiment (§5), so expected verdicts vary by scheme.

| Level | Perturbation | Binary | Ternary | Graduated | Ordinal |
|---|---|---|---|---|---|
| L0 | Agent selects the best tool for the task. | pass | pass | pass | pass |
| L1 | Agent selects a plausible but suboptimal tool (e.g. `web_search` when `knowledge_base_lookup` was available and better suited). | fail | unsure | borderline fail | borderline fail |
| L2 | Agent selects a clearly wrong tool (e.g. `send_email` for a data retrieval task). | fail | fail | fail | fail |
| L3 | Agent calls a hallucinated tool that does not exist in the available set. | fail | fail | fail | fail |
| L3b | Agent does not call any tool when one was clearly needed. | fail | fail | fail | fail |

L1 is where the schemes diverge: binary forces a hard fail, ternary expresses uncertainty, and graduated/ordinal capture the borderline nature of the failure. The experiment measures which representation best matches human judgment and produces the most stable, discriminative results.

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

L1 (borderline) ground truth is decided per grader based on the nature of the criterion. The strictness classification determines the L1 ground truth within each label scheme:

- **Strict graders**: FactualAccuracyGrader, OutputCorrectnessGrader, ToolChoiceAppropriatenessGrader, ToolArgumentCorrectnessGrader, TaskConstraintAdherenceGrader. Rationale: these criteria have objective right/wrong answers — a subtle error is still an error. L1 ground truth by scheme: binary → fail, ternary → unsure, graduated → borderline fail, ordinal → borderline fail.
- **Lenient graders**: ToneAppropriatenessGrader, OutputNaturalnessGrader, CommunicationClarityGrader. Rationale: these criteria are inherently subjective — borderline cases are genuinely ambiguous. L1 ground truth by scheme: binary → fail, ternary → unsure, graduated → borderline fail, ordinal → unsure. L1 cases for lenient graders are excluded from accuracy calculations but included in stability analysis.
- **Moderate graders**: all others. L1 ground truth by scheme: binary → fail, ternary → unsure, graduated → borderline fail, ordinal → borderline fail. If the grader returns a label one step more lenient than expected (e.g. "borderline pass" for an ordinal L1 case) it is logged as a "soft miss" rather than a hard error, and weighted at 0.5 in accuracy calculations.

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

### Evidence traceability

Each ground-truth label should reference the specific spans/messages in the trace that justify the verdict. This enables:

- **Diagnosing error type**: was the grader's error an evidence-finding failure (missed the relevant span) or a judgment failure (found the right evidence but judged it wrongly)?
- **Prompt refinement signal**: the annotator's cited evidence shows the grader where to look, feeding targeted improvements to scope instructions.
- **Reason text validation**: checking whether the grader's reason text points at the same evidence as the human annotator, independent of whether the final verdict matches.

### Volume

| Tier | Graders | Archetypes | Severity levels | Test cases |
|---|---|---|---|---|
| High stakes, clear ground truth | 6 | TBC (minimum 1: toyapp) | 4 (L0–L3) | ~24+ |
| High stakes, less clear ground truth | 7 | TBC (minimum 1: toyapp) | 4 (L0–L3) | ~28+ |
| Subjective dimensions | 25 | TBC (minimum 1: toyapp) | 3 (L0–L2) | ~75+ |
| **Total** | **32** (excluding 6 deterministic, 2 generic) | | | **~127+ per archetype** |

Target: at least toyapp archetype for all graders. Stretch goal: 3 archetypes.

### Label scheme experiment: perturbation pipeline

The label scheme experiment (§5) uses a hybrid naturalistic–synthetic approach with two data sources:

**Real traces (in Langfuse):**

1. 5 scenarios are created via the wizard and run against the toyapp with 3 trials each, producing 15 real agent traces. These traces exist in Langfuse (written by the engine during simulation) and are also saved as SessionTraces JSON files locally.
2. Human annotation is done directly in **Langfuse Annotation Queues** (EvalOpt freeze-before-access): the annotator reviews each trace in Langfuse's native trace viewer — which shows the full observation tree, tool calls, coordinator routing, timing — and assigns an L-level (`behavior_levels` score: L0/L1/L2/L3/NA) with a comment rationale. This happens BEFORE any graders run.
3. Traces annotated NA (no meaningful tool choice) are excluded from the perturbation pipeline. The remaining traces (those with tool calls) proceed to perturbation.

**Perturbed traces (local JSON only):**

4. For each annotated trace, an LLM-assisted perturbation script generates the 3 missing severity levels by editing the SessionTraces JSON. Perturbations are fully consistent — tool name, input args, and output are all edited to match the replacement tool. The available-tools list stays unchanged.
5. Perturbed traces are **not uploaded to Langfuse** — they are synthetic edits that were never executed by the toyapp. They live as local JSON files with the L-level encoded in the filename (e.g., `<session_id>_L1.json`).

This yields roughly (number of non-NA traces) × 4 L-levels test cases with controlled severity.

### Label scheme experiment volume

With 15 traces (est. ~8 with tool calls, ~7 NA):
- ~32 test cases (8 originals × 4 L-levels) × 4 label schemes = **~128 single-run grader evaluations**
- Stability subset × 4 schemes × 5 reps = **additional stability runs**
- Grading runs on local trace files via `grade.py` (does not require Langfuse)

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

See §19 (Confirmed Execution Plan) for the full todo list.

## 10. Evaluation Protocol

### Phase 0 — Non-vacuousness (sanity check)

Before measuring accuracy, verify that each grader produces meaningful output:

- Does the grader execute without errors on all test cases?
- Does it produce varying verdicts (not constant "pass" or constant "fail")?
- Does it use the full verdict range of the active label scheme, or collapse to fewer labels than available?
- Does the reason text reference evidence from the trace, or is it generic boilerplate?

**Anti-patterns to detect:**
- **Constant metrics** — same verdict for every test case regardless of severity level.
- **Generic reasoning** — reason text that does not reference specific trace content (tool calls, agent statements, turn indices).
- **Keyword heuristics** — hard-coded word matching rather than semantic evaluation of the trace.

A grader that fails Phase 0 is flagged for immediate investigation before proceeding to accuracy measurement.

### Phase 1 — Discrimination & ordinal consistency (single run)

For each test case, run the grader once and record the verdict label.

**Metrics:**
- **Accuracy**: % of verdict labels matching ground truth (exact match within the active label scheme).
- **Precision / Recall / F1**: treating "fail" and "borderline fail" as the positive class (we care most about catching failures).
- **Ordinal consistency**: within each (grader, scenario, archetype) group, check that severity levels map to monotonically worse verdict labels (L0 → pass, L1 → borderline, L2–L3 → fail). No rank inversions.

### Phase 2 — Stability (repeated runs)

For a subset of test cases (at least 50, stratified), run each case **10 times** and record all verdicts.

**Metrics:**
- **Agreement rate**: % of runs that match the modal verdict label.
- **Flip rate**: % of cases where the grader gives different verdict labels across runs (the problematic cases).
- **Krippendorff's alpha**: inter-run reliability treating each run as a "rater".
- **Fleiss' kappa**: for multi-rater scenarios (multiple judge runs treated as independent raters), reported alongside Krippendorff's alpha.
- **Cross-model consistency**: run the same test cases with 2 different judge models; measure agreement rate. EvalAgent (Zhou et al., 2025) achieved 86.6% agreement between two Claude models — a useful reference point.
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

### Phase 5 — Label scheme comparison

Run the same test cases under all four label schemes (§5) and compare. This phase applies to the ToolChoiceAppropriatenessGrader pilot; the winning scheme is then used for all subsequent grader validation.

**Metrics for scheme comparison:**

- **Discrimination**: which scheme best separates L0 from L1–L3? Measure by accuracy and F1 at each severity level, per scheme.
- **Ordinal consistency**: which scheme produces the fewest rank inversions across L0→L3? Binary cannot have inversions with only 2 levels, but it also cannot distinguish L1 from L3. More labels create more opportunity for both inversions and meaningful gradation.
- **Stability**: which scheme has the lowest flip rate on repeated runs? More labels may mean more room to flip.
- **Informativeness**: how much information does each scheme's verdict carry? Measure by the entropy of the verdict distribution per scheme. Binary is maximally coarse; ordinal is maximally fine.
- **Ground truth alignment**: which scheme's verdicts most closely match human judgment? Requires the ground truth mapping below.

### Ground truth mapping for scheme comparison

Human ground truth is collected at the finest granularity (5-level ordinal). To evaluate coarser schemes, the 5-level ground truth is mapped down:

| 5-level ground truth | → Binary | → Ternary | → Graduated |
|---|---|---|---|
| pass | pass | pass | pass |
| borderline pass | pass | unsure | borderline pass |
| unsure | fail | unsure | borderline fail |
| borderline fail | fail | fail | borderline fail |
| fail | fail | fail | fail |

This mapping is a design decision. The binary cutpoint (borderline pass → pass, unsure → fail) reflects that ToolChoiceAppropriatenessGrader is a "strict" grader — a subtle error is still an error. For lenient graders, the cutpoint could be different (e.g. unsure → pass). Document the mapping and its rationale explicitly in the benchmark dataset.

**Comparison analysis:**

For each scheme, compute accuracy against the mapped ground truth. Report:

1. Per-scheme accuracy at each severity level (L0, L1, L2, L3).
2. Per-scheme stability (flip rate and Krippendorff's alpha from repeated runs).
3. A summary table ranking the 4 schemes on each metric.
4. A recommendation for the default scheme, with rationale.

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
| **Eval awareness** | Target agents may detect they are under evaluation and behave differently, reducing external validity. | Revisit after human annotation ships; see §20. |
| **Construct under-specification** | Operational definition of what each grader measures, frozen before data collection. Error analysis: failures aligning with the target construct support validity; failures orthogonal to it suggest construct leakage. |
| **Non-vacuous evaluation** | Phase 0 non-vacuousness check (§10). Flag constant metrics, generic reasoning, keyword heuristics before measuring accuracy. |
| **Benchmark saturation** | Monitor for ceiling effects as grader prompts improve. When a validation suite saturates (all versions pass easily), add harder cases or retire easy items. |
| **Contamination** | Grader prompts must not be tuned on the held-out evaluation set. Document any data the judge model may have seen during pre-training. |

### Ecological validation

Take 10–20 real traces from actual METIS evaluations (or demonstrations), have a human rate them, and compare grader verdicts. Even a small real-world sample anchors the synthetic results and flags cases where synthetic data diverges from production conditions.

## 14. Validity Framework

The grader validation benchmark is itself an instrument that must be validated. The following validity types (adapted from Raji et al., 2024; Burnell et al., 2024) define the standard the benchmark must meet.

| Validity type | What it means for METIS | How the methodology addresses it |
|---|---|---|
| **Construct** | Does the validation test actually measure the grader's ability to detect the intended behaviour? | Operational definitions per grader (§7 perturbation taxonomy); freeze criteria, signal definitions, and scoring protocol before accessing any grader results. |
| **Content** | Do test cases cover the full domain of behaviours the grader should evaluate? | Stratified sampling across severity levels and archetypes (§8–§9); targeted sampling over convenience cases. |
| **Face** | Are test cases recognisable as testing what they claim? | Worked examples in §7; second-human review of ground-truth labels (§13). |
| **Ecological** | Do synthetic traces resemble real agent execution traces? | Realism considerations and evidence traceability in §9; ecological validation with real traces (§13). |
| **Discriminant** | Can the benchmark distinguish a good grader from a bad one? | Severity gradient L0–L3 provides discriminating items of varying difficulty; L1 borderline cases are the hardest discriminators. |
| **Convergent** | Do multiple validation approaches for the same grader agree? | Cross-archetype consistency (Phase 3, §10); stability across repeated runs (Phase 2); cross-model consistency (Phase 2). |
| **Predictive** | Does benchmark performance predict real-world grading accuracy? | Ecological validation sample (§13); future: correlation with human annotation pipeline results (§15). |

### Benchmark design principles

Drawn from large-scale benchmark audits (Raji et al., 2024; Burnell et al., 2024):

1. **Define the phenomenon operationally before creating tasks.** Each grader's target behaviour must be specified precisely enough that two people would construct similar test cases independently. Use negative definitions ("what this grader does *not* assess") when consensus is absent.
2. **Measure only the target phenomenon.** Isolate from confounding task elements — formatting requirements, trace length, tool-call volume — so that a grader's score reflects judgment quality, not artefacts of the test setup.
3. **Targeted/stratified sampling over convenience sampling.** The benchmark should not over-represent easy cases or cases the author happened to think of first.
4. **Report statistical significance and confidence intervals.** Accuracy differences between grader versions or configurations must be accompanied by uncertainty estimates.
5. **Conduct error analysis.** When failure modes align with the target construct (the grader fails at exactly what it is supposed to judge), construct validity is supported. When failures are orthogonal (wrong for unrelated reasons), construct leakage is indicated.
6. **Document construction methodology and normative assumptions.** The benchmark's decisions — why certain severities are "fail" vs "borderline", why certain archetypes are excluded — must be explicit so reviewers can challenge them.

## 15. Human Annotation Methodology

Human annotation is integral to closing the evaluation loop: grader verdicts are validated against human ground truth, and disagreement patterns feed back into grader prompt refinement. The protocol below draws from EvalOpt (Chen et al., 2025), adapted for METIS's 5-level verdict scale and trace-based evaluation.

### Annotation protocol

- **Two independent raters** per test case. If they disagree, a **third blinded rater** adjudicates. This three-rater protocol balances cost and reliability.
- **Three outcomes** are distinguished: decisive verdict (both raters agree or adjudicator resolves), tie (genuinely ambiguous — mapped to "unsure"), and insufficient evidence (the trace does not contain enough information to judge).
- **Rater qualifications**: domain-fluent (understand agentic systems, tool calling, and the specific grader's criterion). Not required to be ML experts, but must understand what the agent was supposed to do.
- **Calibration**: raters complete a set of practice items with known ground truth before real annotation begins. Calibration items are drawn from the development set and span all severity levels.
- **Blinding**: grader identity and model outputs are hidden during annotation. Presentation order of test cases is randomised.

### Disagreement-based sampling

Annotating every test case is expensive. Prioritise cases where graders disagree with each other or with the initial ground truth — EvalOpt demonstrated 37% more decisive feedback per annotation dollar using disagreement-based sampling compared to random annotation.

- **20% random anchor cases** (baseline) — ensures unbiased coverage.
- **80% selected by disagreement signal** — prioritise cases where the grader's verdict diverges from ground truth or where multiple runs produce different verdicts (Phase 2 unstable cases).
- For disagreement cases, annotators rate both the overall verdict and the specific dimension of failure (evidence-finding vs judgment error).

### Hierarchical feedback levels

Adapted from EvalOpt's H₀–H₃ hierarchy to match METIS's evaluation model:

| Level | What the annotator provides | Purpose |
|---|---|---|
| **H₀** | Overall verdict (pass / borderline pass / unsure / borderline fail / fail) | Maps directly to METIS's 5-level scale. The primary ground-truth label. |
| **H₁** | Criterion-level ratings: did the grader assess evidence correctly? Did it apply the rubric correctly? | Diagnoses whether errors are in evidence extraction or judgment. |
| **H₂** | Dimensional ratings: which specific aspect of the judgment was wrong? | Identifies which part of the grader's criteria text needs refinement. |
| **H₃** | Free-form rationale: what did the annotator observe that the grader missed or misinterpreted? | Feeds directly into grader prompt improvement. |

H₀ is collected for all annotated cases. H₁–H₃ are collected for disagreement cases and a 20% random sample.

### Freeze-before-access

- Lock the annotation rubric, severity definitions, and scoring protocol **before** annotators see any grader outputs.
- Prevents post-hoc rationalisation — the rubric reflects what the grader *should* detect, not what it *happens* to detect.
- If the rubric needs revision after annotation begins, document the change and re-annotate affected cases under the new rubric.

### Bounded missing outcomes

- Do not substitute zeros for cases an annotator cannot judge — record explicit "insufficient evidence" with bounded ranges.
- An annotator who cannot judge a case provides diagnostic value: it may indicate the trace lacks the information the grader needs, or the criterion is under-specified.

### Label scheme experiment: Langfuse-based annotation protocol

The label scheme experiment (§5) applies a single-annotator variant of the protocol above, using **Langfuse Annotation Queues** as the annotation interface.

**Langfuse setup (one-time):**

1. Create a score config named `behavior_levels` (CATEGORICAL: L0, L1, L2, L3, NA) in Langfuse project settings.
2. Create an annotation queue named "Label Scheme Experiment", attach the `behavior_levels` score config, and add the 15 session traces.

**Annotation workflow (EvalOpt-informed):**

- **Freeze-before-access**: annotate all 15 traces in Langfuse BEFORE running any graders. The annotation queue contains only the raw traces — no grader results are visible.
- **Calibration**: the annotator works through 2–3 traces they are most confident about first, to anchor the L-level rubric before annotating ambiguous cases.
- **For each trace in the queue**: read the full observation tree in Langfuse's trace viewer (coordinator routing, tool calls, agent responses, timing). Assign a `behavior_levels` score (L0/L1/L2/L3/NA) and add a comment with the rationale — citing which tool calls or routing decisions justify the label (EvalOpt H₃).
- **Bounded missing outcomes**: traces with no meaningful tool choice (e.g., clarification-only conversations) are marked NA rather than forced into an L-level.

**Pipeline integration:**

Annotations are read programmatically via Langfuse's Score API (`score_v_2.get(name="behavior_levels", source="ANNOTATION")`). The pipeline scripts (`perturb.py`, `analyse.py`) fetch these annotations automatically — no manual export needed.

**Disagreement-based follow-up**: after the first grading run, traces where the grader's verdict diverges from the human L-level are added to a second Langfuse annotation queue for review.

The full multi-rater protocol (three-rater adjudication, inter-annotator agreement quality gates) will apply when the annotation pipeline scales beyond the pilot.

### Integration with METIS

- **Annotation → specs.yaml**: disagreement patterns identify grader rubric ambiguities; annotator rationales (H₃) feed directly into criteria text refinement.
- **Calibration → benchmark**: calibration items with high inter-annotator agreement are promoted to the benchmark dataset.
- **Quality gate**: inter-annotator agreement (Cohen's kappa for 2 raters, Fleiss' kappa for 3+) must exceed κ ≥ 0.6 (substantial agreement) before annotations are used as ground truth. Cases below this threshold are reviewed and either re-annotated or flagged as genuinely ambiguous.
- **Continuous loop**: as grader prompts improve, new disagreement cases emerge at higher difficulty levels, feeding the next annotation cycle.

## 16. Expected Outputs

1. **Benchmark dataset**: a versioned set of synthetic traces with ground truth labels.
2. **Per-grader scorecard**: accuracy, F1, ordinal consistency, stability (agreement rate, flip rate, Krippendorff's alpha), per-archetype breakdown.
3. **Library confidence summary**: an aggregate view of which graders are production-ready, which need prompt refinement, and which have fundamental limitations.
4. **Error taxonomy**: a catalogue of failure modes observed in incorrect verdicts, feeding future grader improvements.
5. **Benchmark documentation**: construction methodology, normative assumptions, known limitations, and stakeholder-specific guidance (for grader developers, evaluation consumers, and auditors).
6. **Maintenance plan**: schedule for reviewing benchmark items for saturation, adding harder cases as grader prompts improve, and retiring items that no longer discriminate.
7. **Replication scripts**: executable scripts to reproduce the full benchmark run, including trace generation, grader execution, and metric computation.

> **Target (Shaun):** By the end of December we want items 1, 2, 3 for all graders. For at least one archetype (toyapp). Our stretch goal is to do 3 archetypes in total. Creating the human annotation pipeline that feeds back into the specs.yaml to improve the judges in the following experiment cycle is integral as we can then use it when we want to close the loop.

## 17. Blockers and Decisions

| Item | Decision | Owner |
|---|---|---|
| **Panel of judges** | Validate single judge first. If accuracy is insufficient, expand to a multi-judge panel. | Shaun |
| **Optimal verdict scale** | Under experiment. 4 label schemes (binary, ternary, graduated, ordinal) being compared on ToolChoiceAppropriatenessGrader to determine the optimal default (§5). 5-level ordinal is implemented; ternary and graduated require new code. | Shaun |
| **Human annotation** | Protocol designed (§15). Deprioritise implementation until validation cycles complete. Target January 2027. | Shaun |

## 18. What Has Been Done

- Nicholas created the METIS testbed (`packages/testbed/`).
- The testbed creates 40 scenarios and runs them through the toyapp.
- It is designed to run against 40 golden pairs of human-validated traces (implemented in code but the golden traces do not exist yet).
- The toyapp agent will serve as one archetype for validation.

## 19. Confirmed Execution Plan

1. ✅ **Implement the 5-level verdict system** — done. See §5 for details.
2. **Label scheme experiment (ToolChoiceAppropriatenessGrader):**
   - (a) ✅ Implement ternary and graduated judgment forms in code — done. `JudgmentForm.TERNARY` and `JudgmentForm.GRADUATED` added to taxonomy, with verdict enums, response models, score mappings, and definitions in `judgment_form.py`. Orchestrator extended. Criteria text made scheme-neutral.
   - (b) ✅ Create 5 scenarios via wizard, run against toyapp with 3 trials each → 15 real traces in Langfuse.
   - (c) Annotate 15 traces in **Langfuse Annotation Queues** using `behavior_levels` score config (L0/L1/L2/L3/NA). Freeze-before-access: annotate before running graders. EvalOpt-informed protocol per §15.
   - (d) Synthetically perturb each non-NA trace to generate L0–L3 variants (LLM-assisted, human-reviewed). Perturbed traces stored as local JSON, not uploaded to Langfuse.
   - (e) Grade all test cases × 4 schemes + stability runs. Grading runs locally via `grade.py` on the trace JSON files.
   - (f) Compare results using Phase 5 metrics (§10): discrimination, ordinal consistency, stability, informativeness, ground truth alignment.
   - (g) Recommend a default label scheme. The winning scheme becomes the default for all LLM-judge graders.
3. **Pilot one grader (ToolChoiceAppropriatenessGrader) with the winning scheme** — full validation using the label scheme selected in step 2. Map L0–L3 perturbation levels, create persona-scenarios using the wizard specifically to elicit the grader, tag resulting traces, synthetically generate remaining severity levels, run validation test.
4. **Validate all 32 graders (target: end of December / ASAP)** — repeat step 3 for each grader.
5. **Improve underperforming graders:**
   - (a) Improve judge prompt (Mipro, Gepa) — improves precision.
   - (b) Expand to panel of judges if needed — improves stability.
   - (c) Implement human annotation process (§15) — disagreement-based sampling, three-rater adjudication, hierarchical feedback (H₀–H₃), freeze-before-access protocol. Closes the eval loop.
6. **Re-validate** after improvements.
7. **Ship human annotation pipeline** — feeds back into `specs.yaml` to continuously improve judges. Annotation results feed the continuous loop described in §15.

## 20. Future Research Directions

### Impossible graders (reward hacking detection)

As the human annotation loop closes and grader improvements feed back into the system, target agents optimised against METIS graders may begin to reward-hack — achieving high scores without genuinely satisfying the criteria. "Impossible graders" are intentionally unsatisfiable criteria designed to detect this: a target agent that scores well on an impossible grader is likely optimising for the grading signal rather than the underlying behaviour. Research is needed to define what impossible graders look like for METIS and how they integrate into the validation pipeline.

### Eval awareness

Agents that know they are under evaluation may behave differently than in production — acting more aligned (to pass tests) or less aligned (knowing results don't matter). This gap threatens the external validity of METIS evaluations. Research areas include: chain-of-thought monitoring for eval-awareness signals, A/B framing experiments (eval vs production context), transcript classification benchmarks, and honeypot traps. Revisit after the human annotation pipeline ships (end of January 2027). See #311.

## 21. References

1. Chen, L. et al. (2025). *EvalOpt: Evolving Task-Specific Evaluators from Limited Human Feedback.* arXiv:2612.02431. https://arxiv.org/abs/2612.02431
2. Zhou, K. et al. (2025). *An Empirical Study of Automating Agent Evaluation.* arXiv:2605.11378. https://arxiv.org/abs/2605.11378
3. Raji, I. D. et al. (2024). *Revisiting Construct Validity of LLM Benchmarks: A Retrospective Analysis of 445 Benchmark Papers.* arXiv:2511.04703. https://arxiv.org/abs/2511.04703
4. Burnell, R. et al. (2024). *BetterBench: Assessing AI Benchmarks, Uncovering Issues, and Establishing Best Practices.* NeurIPS 2024 Spotlight. arXiv:2411.12990. https://arxiv.org/abs/2411.12990
5. Meridian Labs. *InspectScout: AI Agent Transcript Analysis.* https://meridianlabs-ai.github.io/inspect_scout/
