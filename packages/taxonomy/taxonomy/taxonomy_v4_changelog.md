# taxonomy_v4 Changelog

**Source:** taxonomy_v3.csv (5 dimensions, 25 sub-dimensions, 134 attributes)
**Result:** taxonomy_v4.csv (5 dimensions, 28 sub-dimensions, 137 attributes)

---

## Issue 1: Evaluation Stage

**Problem:** Offline / Pre-Production / Online conflated lifecycle stages, execution modes, and evaluation procedures.

### Sub-dimensions replaced

| v3 Sub-Dimension | v4 Sub-Dimension | Reason |
|---|---|---|
| Offline | *(removed)* | Split into Lifecycle Stage, Execution Mode, Evaluation Procedure |
| Pre-Production | *(removed)* | Split into Lifecycle Stage, Execution Mode, Evaluation Procedure |
| Online | *(removed)* | Split into Lifecycle Stage, Execution Mode, Evaluation Procedure |

### Attribute mapping

| v3 Attribute | v3 Sub-Dimension | v4 Attribute | v4 Sub-Dimension | Change |
|---|---|---|---|---|
| benchmark | Offline | benchmark | Evaluation Procedure | Moved (stage-independent) |
| regression suite | Offline | regression testing | Evaluation Procedure | Moved + renamed |
| simulated environment | Offline | simulated environment | Execution Mode | Moved |
| red teaming | Offline | red teaming | Evaluation Procedure | Moved; definition updated to remove stage lock |
| replay evaluation | Pre-Production | trace replay | Execution Mode | Merged with historical trace replay |
| shadow deployment | Pre-Production | shadow deployment | Execution Mode | Moved |
| canary evaluation | Pre-Production | canary | Execution Mode | Moved; definition updated to allow production traffic |
| historical trace replay | Pre-Production | trace replay | Execution Mode | Merged with replay evaluation |
| trace monitoring | Online | live monitoring | Execution Mode | Moved + renamed |
| live policy checks | Online | *(removed)* | — | Absorbed: already covered by Judge Type > rule/deterministic + Reference > policy/rule |
| sampled LLM judging | Online | *(removed)* | — | Absorbed: already covered by Judge Type > LLM judge(s); sampling is an execution concern |
| user-feedback metrics | Online | *(removed)* | — | Absorbed: Reference > human preference definition updated to include end-user feedback |

### New attributes

| v4 Attribute | v4 Sub-Dimension | Reason |
|---|---|---|
| development | Lifecycle Stage | Represents pre-deployment phase (concept from Offline) |
| pre-production | Lifecycle Stage | Represents realistic-traffic phase (concept from Pre-Production) |
| production | Lifecycle Stage | Represents live operation phase (concept from Online) |

---

## Issue 2: Interaction Configuration

**Problem:** single-agent / multi-agent / human-agent were not independently specifiable. A multi-agent system could not also involve humans.

### Sub-dimensions replaced

| v3 Sub-Dimension | v4 Sub-Dimension | Reason |
|---|---|---|
| interaction | agent configuration + human involvement | Separated agent count from human participation |

### Attribute mapping

| v3 Attribute | v3 Sub-Dimension | v4 Attribute | v4 Sub-Dimension | Change |
|---|---|---|---|---|
| single-agent | interaction | single-agent | agent configuration | Moved |
| multi-agent | interaction | multi-agent | agent configuration | Moved |
| human-agent | interaction | human-in-the-loop | human involvement | Moved + renamed |

### New attributes

| v4 Attribute | v4 Sub-Dimension | Reason |
|---|---|---|
| none | human involvement | Explicit "no human" option for the orthogonal facet |

---

## Issue 3: Environment

**Problem:** browser, OS, database, API, physical mixed interaction interfaces with environment types. Could not express coexisting settings (e.g., browser + database).

### Sub-dimensions replaced

| v3 Sub-Dimension | v4 Sub-Dimension | Reason |
|---|---|---|
| environment | interaction interface [multi-value] + environment type [multi-value] | Separated how the agent interacts from what it operates on |

### Attribute mapping

| v3 Attribute | v3 Sub-Dimension | v4 Attribute | v4 Sub-Dimension | Change |
|---|---|---|---|---|
| browser | environment | browser | interaction interface | Moved; definition updated |
| OS | environment | command-line | interaction interface | Split — interface aspect |
| OS | environment | filesystem | environment type | Split — resource aspect |
| database | environment | database | environment type | Moved |
| API | environment | API | interaction interface | Moved; definition updated |
| physical | environment | physical | environment type | Moved |

---

## Issue 4: Error Recovery / Tool Failure Recovery

**Problem:** Unclear whether tool failure recovery was a separate quality or error recovery under a specific condition.

**Decision:** Tool failure recovery = error recovery evaluated under a tool-failure condition.

### Attribute mapping

| v3 Attribute | v3 Sub-Dimension | v4 Attribute | v4 Sub-Dimension | Change |
|---|---|---|---|---|
| error recovery | Agentic Competence | error recovery | Agentic Competence | Definition updated to explicitly include tool failures; refs merged |
| tool failure recovery | Reliability & Robustness | *(removed)* | — | Subsumed by error recovery; refs transferred |
| malformed tool output handling | Reliability & Robustness | malformed tool output handling | Reliability & Robustness | Unchanged (separate concept: handling bad data) |

---

## Issue 5: Tool Selection

**Problem:** "tool selection" appeared in both Evaluation Target and Evaluation Aspect with identical definitions, conflating the event with the quality.

### Attribute mapping

| Location | v3 Definition | v4 Definition | Change |
|---|---|---|---|
| Aspect > Agentic Competence > tool selection | "The agent's choice of which available tool or action interface to invoke for the current need." | "The appropriateness of the agent's choice of which available tool or action interface to invoke for the current need." | Definition updated (quality) |
| Target > Evaluation Object > tool selection | "The agent's choice of which available tool or action interface to invoke for the current need." | "A discrete event in which the agent chooses which tool or action interface to invoke." | Definition updated (event) |

---

## Issue 6: Evaluation Target

**Problem:** Atomic / Interaction / Trajectory conflated object type with evaluation scope. An artifact is not necessarily atomic.

### Sub-dimensions replaced

| v3 Sub-Dimension | v4 Sub-Dimension | Reason |
|---|---|---|
| Atomic | Evaluation Object | Object types are independent of scope |
| Interaction | Evaluation Object | "turn" is an object type |
| Trajectory | Evaluation Scope | sub-trajectory and complete trajectory describe scope |

### Attribute mapping

| v3 Attribute | v3 Sub-Dimension | v4 Attribute | v4 Sub-Dimension | Change |
|---|---|---|---|---|
| model decision/generation | Atomic | model decision/generation | Evaluation Object | Moved |
| model reasoning | Atomic | model reasoning | Evaluation Object | Moved; definition added (was empty) |
| artifact | Atomic | artifact | Evaluation Object | Moved; definition updated ("not necessarily atomic") |
| tool selection | Atomic | tool selection | Evaluation Object | Moved; definition updated (event, per issue #5) |
| tool arguments | Atomic | tool arguments | Evaluation Object | Moved |
| tool execution | Atomic | tool execution | Evaluation Object | Moved |
| environment action | Atomic | environment action | Evaluation Object | Moved |
| turn | Interaction | turn | Evaluation Object | Moved |
| sub-trajectory | Trajectory | sub-trajectory | Evaluation Scope | Moved |
| complete trajectory/episode | Trajectory | complete trajectory/episode | Evaluation Scope | Moved |

### New attributes

| v4 Attribute | v4 Sub-Dimension | Reason |
|---|---|---|
| single instance | Evaluation Scope | Replaces the "Atomic" scope concept |
| repeated trials | Evaluation Scope | Enables consistency/variance evaluation across runs |
| population | Evaluation Scope | Enables aggregate evaluation across datasets/users |

---

## Issue 7: Judgment Form

**Problem:** Mixed value types (binary, scalar, etc.) with output packaging (rationale, structured multi-field). A scalar judgment could not also include a rationale.

### Sub-dimensions replaced

| v3 Sub-Dimension | v4 Sub-Dimension | Reason |
|---|---|---|
| Judgment Form | Judgment Value Type + Judgment Evidence [multi-value] | Separated what the judgment IS from what accompanies it |

### Attribute mapping

| v3 Attribute | v3 Sub-Dimension | v4 Attribute | v4 Sub-Dimension | Change |
|---|---|---|---|---|
| binary | Judgment Form | binary | Judgment Value Type | Moved |
| categorical | Judgment Form | categorical | Judgment Value Type | Moved |
| scalar | Judgment Form | scalar | Judgment Value Type | Moved |
| ordinal | Judgment Form | ordinal | Judgment Value Type | Moved |
| pairwise preference | Judgment Form | pairwise preference | Judgment Value Type | Moved |
| diagnostic labels | Judgment Form | diagnostic labels | Judgment Value Type | Moved (reclassified as value type) |
| rationale + judgement | Judgment Form | rationale | Judgment Evidence | Moved + renamed; definition updated |
| structured multi-field judgement | Judgment Form | structured multi-field | Judgment Evidence | Moved + renamed |

---

## Issue 8: Aggregation

**Problem:** Mixed aggregation methods (weighted average, hierarchical) with decision rules (pass-if-all, thresholded) and multi-objective reporting (pareto). These were treated as mutually exclusive.

### Sub-dimensions replaced

| v3 Sub-Dimension | v4 Sub-Dimension | Reason |
|---|---|---|
| Aggregation | Aggregation Method + Decision Rule | Separated score combination from outcome decisions; now composable |

### Attribute mapping

| v3 Attribute | v3 Sub-Dimension | v4 Attribute | v4 Sub-Dimension | Change |
|---|---|---|---|---|
| none/single score | Aggregation | none/single score | Aggregation Method | Moved |
| weighted average | Aggregation | weighted average | Aggregation Method | Moved |
| hierarchical aggregation | Aggregation | hierarchical aggregation | Aggregation Method | Moved |
| learned aggregate | Aggregation | learned aggregate | Aggregation Method | Moved |
| pass-if-all | Aggregation | pass-if-all | Decision Rule | Moved |
| thresholded | Aggregation | threshold-based | Decision Rule | Moved + renamed |
| pareto/multi-objective | Aggregation | pareto/multi-objective | Decision Rule | Moved |

---

## Issue 9: Model Reasoning

**Problem:** "model reasoning" in Evaluation Target had no definition.

| v3 State | v4 State | Change |
|---|---|---|
| Empty definition | "A recorded reasoning artifact — such as a chain-of-thought trace, plan, or explanation — produced by the model during execution. Evaluation assesses the quality of the recorded output; it does not prove that the reasoning reflects the model's actual internal process." | Definition added |

---

## Additional Changes

| Attribute | Location | Change | Reason |
|---|---|---|---|
| human preference | Reference | Definition updated to include "or end users interacting with the deployed agent" | Absorbs user-feedback metrics concept from removed Online sub-dimension |
| compute consumption | Efficiency | Leading space removed from attribute name | Data quality fix |

---

## Multi-Value Sub-Dimensions

These sub-dimensions allow multiple simultaneous values (documented in definitions):
- **interaction interface** — an agent can use browser + API simultaneously
- **environment type** — an agent can operate on filesystem + database simultaneously
- **Judgment Evidence** — a judgment can include both rationale and structured multi-field output

---

## Unresolved Structural Choices

1. **"none" in human involvement:** Added as an explicit option to make the facet complete. Could alternatively be treated as "no value specified" if the consuming schema supports nulls.

2. **Lifecycle Stage references:** New lifecycle stage attributes (development, pre-production, production) carry representative references from the original Offline/Pre-Production/Online sub-dimensions rather than dedicated citations.

3. **New Evaluation Scope attributes:** `single instance`, `repeated trials`, and `population` have no supporting references because they are new structural concepts not sourced from existing literature in the taxonomy.
