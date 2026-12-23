---
title: How graders work
description: How the Wizard uses the Grader library, the settings a grader takes, and how a grader turns a session into scores.
---

import FlowSteps, {FlowStep} from '@site/src/components/FlowSteps';

The guided Interview is built on the Grader library. When the Interview writes a criterion, the Wizard uses the library as its reference to
assign a grader that measures that criterion, and then fills in that grader's settings. When no
grader in the library fits the criterion, or the matching fails, the Wizard falls back to the
[Criterion Judge](criterion-judge.mdx), which grades the session against the criterion
description.

## Grader settings

A criterion names its grader in `grader_fqn` and gives the grader's settings in `grader_args`:

```yaml
grader_fqn: metis.library.graders.OutputCorrectnessGrader
grader_args:
  correctness_conditions:
    - The refund amount is the order total minus the 10% restocking fee.
```

### Settings on every grader

| Setting | Default | Description |
| --- | --- | --- |
| `threshold` | `0.8` | A score passes when it is at least this value. |
| `model` | See below | The judge model for this criterion. |
| `max_input_tokens` | `128000` | The largest request that one judge call can send. A larger request gives an errored result. |

When you do not set `model`, the engine uses the experiment's `defaults.judge_model`, then the
`JUDGE_MODEL` environment variable, then its package default.

### Additional settings

Each grader page lists its own settings. These also shape how a grader judges:

| Setting | Description |
| --- | --- |
| `scope` | The part of the session that one result is about: one observation, such as a model call or a tool call (`observation`), one turn (`trace`), the whole session (`session`), or one file that the target produced (`artifact`). At the `observation` scope, every observation except `EVALUATOR` ones gets its own result, as [How the judge reads a session](./how-the-judge-reads-a-session.md) shows. At the `trace` scope, every recorded turn gets its own result. `artifact` names the file to judge. When you do not set `scope`, the grader uses the first scope in its tag. |
| `judgment_form` | The form of each score: `binary`, a score of `0` or `1`, or `scalar`, a score from `0` to `1`. |
| `aggregation` | How a grader that checks several rules combines them. With `pass_if_all`, the score is `1` only when every rule passes. |
| Reference type | What the grader judges against: a fixed rubric, a reference that you supply, or rules that you list. It is not a setting itself. You give the reference through the grader's own settings, such as `ground_truth` or `constraints`. |

An unknown setting, or a value that the grader does not support, stops the run before it starts.

## How the tool graders see the tools on offer

Four graders judge the agent's tool choices against the tools it could choose from:

- [Tool choice appropriateness](tool-choice-appropriateness.mdx)
- [Action choice appropriateness](action-choice-appropriateness.mdx)
- [Tool argument correctness](tool-argument-correctness.mdx)
- [Appropriate handling of capability limits](appropriate-handling-of-capability-limits.mdx)

Each model call in your trace is a `GENERATION` observation. When your app uses function
calling, it sends the model a `tools` list with the request, and Langfuse records that list in
the observation's input. METIS reads it as the call's menu and shows it to the judge as one
line before the call's input:

```text
Tools offered to coordinator: answer, clarify, route_rag
```

The judge grades each choice against the menu of the call that made it, so a tool offered only
on another call does not count as an option.

METIS reads the menu only from that `tools` list. When your agent picks its actions another
way, there is no menu line, and the line reads `not recorded` instead. Two common cases are:

- *Structured output*: the options are a JSON schema, such as an `action` field that must be
  one of `answer`, `clarify` or `route_rag`.
- *Options in the system prompt*: the prompt lists the actions, such as "Reply with one of:
  answer, clarify, route_rag".

The judge still sees those options, because the call's full input is shown below the menu
line, and it is told to work out the options from the system prompt and messages there. This
is less reliable than a recorded menu, because the judge relies on reading the input and METIS
cannot check that a chosen action was one of the options. When you can, record the options as a
`tools` list.

The `available_tools` setting describes what each tool does. It never adds tools to a menu.

## How graders are used

<FlowSteps>
  <FlowStep title="Check">
    The grader checks that the session can be graded, and that the criterion applies to it.
  </FlowStep>
  <FlowStep title="Grade">
    The grader judges the session and gives a score. The engine compares the score with
    <code>threshold</code> to decide pass or fail.
  </FlowStep>
</FlowSteps>

A grader that uses a judge sends it a transcript of the session, with the part being graded
and the background in separate tags. To see that transcript for one real turn, and how it
changes with the observation being graded, read
[How the judge reads a session](how-the-judge-reads-a-session.md).

## Result outcomes

Each result has one of four outcomes:

| Outcome | When | Example |
| --- | --- | --- |
| Passed | The score is at or above `threshold`. | The reply answers the user's question. |
| Failed | The score is below `threshold`. | The reply ignores the user's question. |
| Skipped | The criterion does not apply to the session. | A tool argument grader on a session with no tool calls. |
| Errored | METIS could not grade the session. The evidence cannot be read or found, a setting is missing or not valid, or the judge call failed. | The session has no recorded turns. The model provider failed. |

Skipped and errored results have no score. They are not failures, and the report leaves them
out of the pass rate. Each one has a reason that says why.
