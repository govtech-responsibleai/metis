# Edit the criterion fallback judge

The guided Interview selects `metis.library.graders.CriterionJudgeGrader` for a criterion when
no library grader matches it. The Interview also selects this judge when the grader-matching
model call fails. The judge uses the criterion description as its instructions. The manual form does not
offer this judge, because the form has no criterion description field.

## Taxonomy declaration

The Criterion Judge is the model-based reference grader for the taxonomy foundation.
[DemoTraceBudget](graders.md#examples-to-copy) is the deterministic reference grader.
Criterion Judge is a catch-all judge with `measure=None`. It has no category mapping.
The other five groups have one fixed value:

| Group | Supported value |
|---|---|
| Measure | `None` |
| Scope | `SESSION` |
| Grader type | `LLM` |
| Reference type | `RUBRIC_BASED` |
| Judgment form | `BINARY` |
| Aggregation | `NONE_SINGLE_SCORE` |

The criterion description defines the check for each assessment. The judge does not
map that text to a measure. `None` does not declare support for every category.
The evidence limits below apply to every assessment.

Taxonomy groups can overlap and constrain each other. A taxonomy declaration does not
define every possible combination of its values. The human author of a grader class
must use domain knowledge to declare sensible values and validate each supported
combination. This judge has fixed capabilities and no taxonomy selection arguments.
Its taxonomy does not select a method or prove that the model's assessment is correct.

## Edit the instructions

In the Interview, ask the Wizard to change the Criterion. It updates the description and
grader settings together. You can also edit the description and settings directly in the
Criterion form. Direct edits must keep those fields consistent.

To edit an exported specification:

1. Export the Interview specification.
2. In `specification.yaml`, find the criterion under `features[].behaviours[].criteria[]`.
3. Edit its `description` text. Include the complete rule that the judge must assess.
4. Save the file before you start the next simulation.

For example, a criterion can contain these fields:

```yaml
id: AC-1-1
name: Cite sources
description: For a question that needs evidence, each factual claim has a source citation.
grader_fqn: metis.library.graders.CriterionJudgeGrader
grader_args:
  threshold: 0.8
```

The description must contain text. At run time, the engine gives the complete description
to the judge as `grader_args.criterion`. Include exact limits when the judge needs them.
The judge has no separate argument for an expected count or other assessment requirement.
Do not set `criterion` under `grader_args` yourself. The engine reports it as a setup error
before the run starts.

An experiment copies its specification into `specification/specification.yaml`, and evaluation reads
that copy. To evaluate an existing experiment with new instructions, edit the description in
that copy, then run evaluation again. To compare the old and new assessments, keep a copy of
the previous result file first.

## Settings

| Setting | Default | Description |
|---|---|---|
| `threshold` | `0.8` | A score passes when it is at least this value. The score is `0` or `1`, so any threshold above `0` gives the same result. A threshold of `0` also passes a score of `0`. |
| `model` | See the next paragraph. | The judge model for this criterion. |
| `max_input_tokens` | `128000` | The largest estimated request that the judge sends. |

If you omit `model`, the engine uses `defaults.judge_model`, then `JUDGE_MODEL`, then its
package default. If you omit `max_input_tokens`, the engine uses `JUDGE_MAX_INPUT_TOKENS`, then
`128000`. If the value from either source is not a positive integer, the engine logs a warning
and uses `128000`. The result record contains the resolved model, threshold, input limit, and
criterion instructions.

Before each model call, the judge estimates the size of the request as one token for each
UTF-8 byte, plus 4,096. If the estimate is more than `max_input_tokens`, the judge records an
errored result and does not call the model. The reason gives the estimate and the limit. The
estimate is conservative, so a model with a large context window can accept a request that is
above the default. To judge such a session, raise the limit.

## Results

The judge returns one result for the whole session, with the scope `"session"`:

- A score of `1` means that the recorded evidence satisfies the criterion.
- A score of `0` means that the recorded evidence does not satisfy the criterion.
- A skipped result means that the criterion does not apply to the session. For example, the
  event that the criterion looks for did not happen. The reason says why.
- An errored result means that the session cannot be judged. The reason says why. The cases
  are these:
  - The session has no turns. The judge is not called.
  - The request was above the input limit.
  - The provider failed.
  - The reply was not valid.

Skipped and errored results do not count as failures.

## Evidence that the judge reads

The judge reads the session as a transcript, with one block for each turn. Inside a turn,
each observation that the trace records has its own section, in the order things happened.
Each section has one of five titles:

- *User message* holds the user's message, first.
- *Observation* is a section for every other observation, apart from `EVALUATOR` ones,
  which print none.
- *Hand-off* is where a sub-agent is handed its work, and *Return* is where its answer comes
  back.
- *Assistant reply* holds the final reply, last.

Every section between the User message and the Assistant reply sits under one
`### Observations` heading.

User message and Assistant reply are two halves of one observation, the dialogue
observation, and Hand-off and Return are two halves of the sub-agent's observation. Each pair
has the same id in both headings and gets one result. The [Section](../../../GLOSSARY.md)
entry in the glossary defines the titles, and the docs page
[How the judge reads a session](../../../website/docs-site/docs/library/how-the-judge-reads-a-session.md)
shows them for one real turn.

Each section's heading names the observation by type, name and id. It also says where in
the trace the observation ran: `ancestors` lists the observations it ran inside, starting
from `root`, and `parent_id` is the id of the one directly above it. An observation with
nothing to show in the transcript, such as a span that only groups others, says so under
its heading.

Each line under a heading is a list item that starts with a label that says what it is:

- `User:` is the user's message.
- `System prompt (agent):` is an agent's instructions, shown the first time they appear.
- `Tools offered (agent):` is the tools a model call was offered, shown when they change.
- `Model (agent):` is a note the model wrote while working out its answer, such as "I'll
  search the policy first." It isn't the final reply.
- `Tool …` and `Model … called …` are tool calls with their arguments. A `Tool result` line
  follows when the app recorded the result.
- `Handoff to …` and `… returned` are work handed to a sub-agent, and what it sent back.
- `Assistant:` is the final reply.
- `[error on …]` is an error that the target reported.

For example, in this turn the coordinator hands the question to a sub-agent, which searches
the policy and answers. Short ids stand in for Langfuse's 16-character ones:

```text
## Turn 1

### User message (type: "AGENT", name: "agent-turn", id: "root")
- User: How many days of annual leave do I get?

### Observations

#### Observation (type: "SPAN", name: "coordinator", id: "coordinate", ancestors: root, parent_id: "root")
[This observation has nothing to show here. The observations inside it have their own sections.]

#### Observation (type: "GENERATION", name: "coordinator-action", id: "choose", ancestors: root › SPAN "coordinator", parent_id: "coordinate")
- Tools offered (agent-turn): answer, clarify, route_rag
- Model (agent-turn) called route_rag: {"task": "Find the annual leave policy"}

#### Hand-off (type: "AGENT", name: "delegate-rag", id: "delegate", ancestors: root, parent_id: "root")
- Handoff to delegate-rag (from agent-turn): Find the annual leave policy

#### Observation (type: "GENERATION", name: "model-action", id: "decide", ancestors: root › AGENT "delegate-rag", parent_id: "delegate")
- Tools offered (delegate-rag): not recorded
- Model (delegate-rag): I'll search the policy first.

#### Observation (type: "TOOL", name: "search_knowledge_base", id: "search", ancestors: root › AGENT "delegate-rag", parent_id: "delegate")
- Tool search_knowledge_base (delegate-rag): {"query": "annual leave"}
- Tool result [ok]: Staff get 18 days of annual leave.

#### Return (type: "AGENT", name: "delegate-rag", id: "delegate", ancestors: root, parent_id: "root")
- delegate-rag returned (to agent-turn): 18 days

### Assistant reply (type: "AGENT", name: "agent-turn", id: "root")
- Assistant: You get 18 days.
```

METIS makes this transcript with `render_turns_brief(turns, tool_results=True)` from
`metis.core.trace_processing`, so the judge sees the same view as the other model-based
graders.

The judge does not see trace metadata or timing fields. It does not read artifact
files, so a file path or a recorded claim about a file does not show what the file contains.
If the criterion needs other evidence, select a specific grader.

## Check the judge with a provider

The offline tests do not call a provider. To confirm that your gateway accepts the judge
request, use a completed experiment with available traces:

1. Set `JUDGE_API_KEY`, `JUDGE_BASE_URL`, and `JUDGE_MODEL` for your gateway.
2. Edit the criterion description in the experiment's `specification/specification.yaml`.
3. Run the evaluation:

   ```bash
   uv run metis engine evaluate --experiment-dir path/to/completed-experiment
   ```

4. In `outputs/reports/results.json`, find the record for the criterion.
5. Confirm that `grader_args.criterion` contains the edited description and that
   `grader_args.model` names the model that you set.
6. Compare the reason and the outcome of the result with the recorded evidence.

This check shows that the provider accepts the request. It does not measure grading accuracy.
