<!--
This checklist tells the check-eval-ready-observability skill how to check a target against
docs/trace-contract.md. It does not restate the contract's rules: read each clause there.
Every fix link points at a section of website/docs-site/docs/set-up-observability.md.
Change the contract, the page and this file together.
T21 has no item, because a filter that drops too much fails T4, T8 or T13.
-->

# Observability checklist

Each item below has:

- *Clause:* the contract clause it checks, or the page section for a setup item.
- *Record:* the result to report.
- *Code check:* what to look for in the target's source.
- *Trace check:* how to decide the item from the fetched sessions, and the reader it calls.
- *Fix:* the section of Set up observability that explains the fix. In the report, give the
  published page,
  `https://govtech-responsibleai.github.io/metis/docs/set-up-observability`, with the same
  anchor.

The results are:

- *Requirements and setup items:* pass, fail or can't tell, always with the reason.
- *Recommendations:* set or not set. They never fail.

## The test conversations

The trace check reads two short conversations that the check itself sends to the target, so it
knows exactly what Langfuse should hold. Every message starts with a check token made for this
run, such as `chk-4f9a`, which is how the script finds the messages in Langfuse:

- *Conversation A* has three messages, `chk-4f9a A1: …`, `A2: …` and `A3: …`.
- *Conversation B* has one message, `chk-4f9a B1: …`.

Write the questions after the code check, so that they make the target call a tool or a
sub-agent where it has one. The messages are sent in one of two ways:

- *Through a runner (preferred):* when the target has a `target-binding.yaml`, the script
  builds a runner from it, as a trial does, and uses a new runner for each conversation. Each
  action asks the runner to send the message exactly as written. After each conversation it
  reads `runner.session_id`, the ID the runner copied from the target's answer.
- *By hand (fallback):* when there is no binding, or the runner cannot start, the skill shows
  the user the messages and waits while they send them in the target's own interface. Say in
  the report which way was used, and why.

The script then reads the root observations stored since the check started, keeps those whose
`input` holds the token, and fetches each of their sessions with `fetch_session()`, reading it
with `turns()`. A marked message that never reaches a trace is reported as such, and not as a
failure of T3, because a runner may have reworded it.

A user can also give a session ID to check again after a fix. That session is checked for
every item except T2 and T3, which report can't tell, because the check does not know what was
sent in it.

A *loud* trace check reports the `Problem`s or errors that METIS's own readers return. A
*direct* trace check tests the observations itself, because the contract marks the break as
silent and no reader reports it.

No check counts `EVALUATOR` observations. An app records one for a check it runs on its own
work, such as the toyapp's `validate_answer` step, which checks an answer's citations. METIS
does not count it as a step, for example in `execution_step_count()`, so no check here counts
it either.

The script `check_traces.py` beside this file runs every trace check and prints the results as
JSON. The skill reads its JSON and adds the code check.

## Setup items

### Langfuse Server

- *Clause:* page section "Langfuse Server".
- *Record:* pass, fail or can't tell.
- *Code check:* if the target's repository runs Langfuse itself, for example in a Compose
  file, read the image tag. A major version below 4 fails. Otherwise, can't tell.
- *Trace check (loud):* ask the v2 observations endpoint for one row through
  `get_langfuse_client()`. A 404 fails, because a server older than v4 has no v2 endpoint.
  A 401 or 403 is can't tell, with "check the keys in `.env`". An `UnsupportedTraceError`
  from `fetch_session()` fails for that session only: the trace was recorded before the v4
  upgrade, and the fix is to run the trial again.
- *Fix:* [Langfuse Server](../../../website/docs-site/docs/set-up-observability.md#langfuse-server).

### Langfuse Client SDK

- *Clause:* page section "Langfuse Client SDK".
- *Record:* pass, fail or can't tell.
- *Code check:* read the locked version first (`uv.lock`, `poetry.lock`, `package-lock.json`,
  `pnpm-lock.yaml`), then the declared one (`pyproject.toml`, `requirements*.txt`,
  `package.json`). Python `langfuse` below 4.7.0 fails, and so do JS/TS `@langfuse/*` packages
  below 5.4.0 and the legacy `langfuse` or `langfuse-node` npm packages. A call to
  `langfuse.trace(`, `update_trace(` or `set_current_trace_io(` also fails. When the traces
  come from a framework's own exporter, such as OpenInference, report can't tell.
- *Trace check:* none. The code check decides.
- *Fix:* [Langfuse Client SDK](../../../website/docs-site/docs/set-up-observability.md#langfuse-client-sdk).

## Requirements

### T1

- *Clause:* T1.
- *Record:* pass, fail or can't tell.
- *Code check:* find where the session ID is set, usually `propagate_attributes(session_id=…)`
  around the root observation. Every path that handles a message must set it, including a
  conversation of one message. Fail if a path does not. Report can't tell when a framework
  sets it.
- *Trace check (loud and direct):*
  - *Loud:* a `TracesNotReadyError` with `NO_TRACES` from `fetch_session()` fails.
  - *Direct:* every marked root, including B1's, has a `sessionId`. A trace whose root has
    none fails, even when the trace was found through a child.
- *Fix:* [Session ID and attributes](../../../website/docs-site/docs/set-up-observability.md#session-id).

### T2

- *Clause:* T2.
- *Record:* pass, fail or can't tell.
- *Code check:* follow the session ID from where it is created to the response. It passes
  when the app creates one per conversation and returns it to the caller. It fails when it is
  a constant, one per process, the user ID reused, or an ID the app stamps but never returns.
- *Trace check (direct):* each of these fails:
  - A1, A2 and A3 do not share one `sessionId`.
  - B1 has the same `sessionId` as conversation A.
  - Through a runner only: the `sessionId` on a conversation's traces differs from
    `runner.session_id` for that conversation, so METIS would look under the wrong ID.

  When the messages were sent by hand, the last test is can't tell, and the code check decides
  whether the target returns the ID.
- *Fix:* [Session ID and attributes](../../../website/docs-site/docs/set-up-observability.md#session-id).

### T3

- *Clause:* T3.
- *Record:* pass, fail or can't tell.
- *Code check:* look for traces made outside a user's message while the session ID is set,
  such as background jobs, warm-up calls or a summary written after the reply. Look also for
  paths that handle a message without opening a root observation, such as an early return or
  an error handler before the `with` block. Two SDK settings also drop traces, and each one
  fails T3:
  - *Sampling.* A `sample_rate` below 1, passed to `Langfuse(...)` or set as
    `LANGFUSE_SAMPLE_RATE` in the app's environment or deployment files. The SDK then sends
    only that share of the traces.
  - *No flush where the process can stop between requests.* On a serverless platform, or any
    host that can freeze or kill the process after a reply, a request that ends without
    `flush()` loses the traces the SDK has not sent yet. A long-running server needs no
    `flush()`.
- *Trace check (direct):* conversation A's session holds exactly three traces, in the order
  A1, A2, A3, and conversation B's holds one. Each of these fails:
  - A trace in the session whose root `input` holds no token. It is an extra trace, such as
    one from a background job.
  - Two traces for one marked message.
  - The marked traces in the wrong order. `fetch_session()` orders traces by the start time
    of their roots.
- *Fix:* [One trace for each turn](../../../website/docs-site/docs/set-up-observability.md#root-observation).

### T4

- *Clause:* T4.
- *Record:* pass, fail or can't tell.
- *Code check:* look for work started outside the root observation without the tracing
  context: threads, `asyncio.create_task`, executors, callbacks or queues. Look also for a span
  filter that can drop a parent of a generation, tool or agent observation.
- *Trace check (direct):* test each trace in three ways, because `Trace.root` only logs a
  warning:
  - *Roots:* apply `Trace.root`'s rule. The candidates are the observations with
    `is_root_observation` set, narrowed to the parentless ones when there are several. Anything
    other than exactly one candidate fails.
  - *Orphans:* an observation whose `parent_observation_id` names no observation in the trace
    fails. A filtered or lost parent causes this.
  - *Stray steps:* a trace whose root is a `GENERATION` or `TOOL`, in a session whose other
    roots are `AGENT` or `SPAN`, fails. It is a step that lost the context and became a trace.
- *Fix:* [One trace for each turn](../../../website/docs-site/docs/set-up-observability.md#root-observation), and
  [Filtering noisy spans](../../../website/docs-site/docs/set-up-observability.md#noisy-spans) for orphans.

### T5

- *Clause:* T5.
- *Record:* pass, fail or can't tell.
- *Code check:* read what the root's `input` receives. A plain string or role-labelled
  messages pass. A dict without a role fails, and so does `@observe` left to record the
  function's arguments, because it records them as a dict of `args` and `kwargs`.
- *Trace check (loud):* `Turn.user` from `turns()`. A `Problem` fails, reported with its
  kind, detail and trace. A `Problem` about a media token is a limitation of METIS (#316), so
  report it as can't tell.
- *Fix:* [One trace for each turn](../../../website/docs-site/docs/set-up-observability.md#root-observation).

### T6

- *Clause:* T6.
- *Record:* pass, fail or can't tell.
- *Code check:* the root's `update(output=…)` runs on every path that answers, including a
  streamed answer and an error message shown to the user.
- *Trace check (loud):* `Turn.reply` from `turns()`.
  - A `missing` problem on every turn fails, because the output is never set.
  - A `missing` problem on some turns fails, unless the target really gave no answer on that
    turn. Show the root's `level` and `status_message` so the user can tell which.
  - An `unsupported` problem fails, unless it is about a media token, which is can't tell.
- *Fix:* [One trace for each turn](../../../website/docs-site/docs/set-up-observability.md#root-observation).

### T8

- *Clause:* T8.
- *Record:* pass, fail or can't tell.
- *Code check:* every call to a model goes through a Langfuse integration, such as the
  `langfuse.openai` drop-in, or runs inside an observation started with
  `as_type="generation"`. A model call inside a plain span fails, and so does `@observe()`
  without `as_type`, which records a span. One generation around a whole agent loop fails.
  Report can't tell when a framework records the calls.
- *Trace check (direct):* the readers count whatever is there, so test each trace:
  - A non-`GENERATION` observation with a `model` or `usageDetails`, and no `GENERATION`
    beneath it, fails. It is a model call recorded as a span.
  - A `GENERATION` with a `GENERATION` or `TOOL` beneath it fails. It wraps a loop.
  - A turn with a reply and no `GENERATION` is can't tell: the app may make no model call, or
    its calls are not traced.
- *Fix:* [Model calls](../../../website/docs-site/docs/set-up-observability.md#model-calls).

### T9

- *Clause:* T9.
- *Record:* pass, fail or can't tell.
- *Code check:* each generation's `input` is the message list sent to the model. A system
  prompt passed outside the list, as Anthropic's `system=` is, fails unless the code puts it
  into the list as a `system` message. A summary dict or a single prompt string fails.
- *Trace check (direct):* for each `GENERATION`, call `messages_of(observation.input)`.
  - A `Problem` fails.
  - An `input` dict with a top-level `system` key beside `messages` fails.
  - When the code check found a system prompt but no generation has a `system` message,
    fail.

  Report the result as k of n generations.
- *Fix:* [Model calls](../../../website/docs-site/docs/set-up-observability.md#model-calls).

### T10

- *Clause:* T10.
- *Record:* pass, fail or can't tell.
- *Code check:* an integration records usage. A generation the code opens itself must pass
  `usage_details` with `input` and `output` on every path. A streamed OpenAI call needs
  `stream_options={"include_usage": True}`, or it returns no usage.

  Check the name the counts are passed under against the SDK version in the lock file. The
  Python v4 SDK takes `usage_details=`, and drops any other keyword without an error, so
  `update(usage=...)` sends no counts. The toyapp's coordinator path does exactly that.
- *Why a code failure decides:* Langfuse can estimate token counts itself, from the
  recorded input and output, when an app sends none. The trace then has counts that look
  sent, and the trace check passes. So when the code check finds no counts sent, T10 fails,
  whatever the trace check says.
- *Trace check (loud and direct):*
  - *Loud:* `usage_of(turns(traces))` returning a `Problem` fails.
  - *Direct:* count the `GENERATION`s whose `usageDetails` lacks a number for `input` or for
    `output`. Any such generation fails, reported as k of n generations, because `usage_of()`
    sums past it.
- *Fix:* [Model calls](../../../website/docs-site/docs/set-up-observability.md#model-calls).

### T11

- *Clause:* T11.
- *Record:* pass, fail or can't tell.
- *Code check:* every generation the code opens itself passes `model=`.
- *Trace check (direct):* a `GENERATION` with no `model` fails, and so does a `ModelUsage`
  entry with `model` set to `None` in `usage_of()`'s `by_model`. Report k of n generations.
- *Fix:* [Model calls](../../../website/docs-site/docs/set-up-observability.md#model-calls).

### T12

- *Clause:* T12.
- *Record:* pass, fail or can't tell.
- *Code check:* can't tell, because the price usually lives in the Langfuse project. The
  exception is an app that sends `cost_details` on every generation, which passes.
- *Trace check (loud and direct):* this decides T12.
  - *Loud:* `usage_of()` returning `cost=None` fails. Name each `by_model` entry whose cost
    is `None`, since those are the models with no matching model definition.
  - *Direct:* for each counted generation, compare its `usageDetails` keys that have a count
    above 0, other than `total`, with its `costDetails` keys. A key with no cost fails, because
    the model definition prices only some keys. A `costDetails` holding only `total` is a cost
    the app sent, so that generation is can't tell.
- *Fix:* [Model prices in your Langfuse project](../../../website/docs-site/docs/set-up-observability.md#price-model-calls). After adding a model
  definition, run the affected trials again.

### T13

- *Clause:* T13.
- *Record:* pass, fail or can't tell.
- *Code check:* when the app opens its own observations, this decides T13. Each tool must
  run inside an observation of type `tool`, with the arguments as a dict `input` and the
  result as `output`. `@observe()` without `as_type` on a tool function fails, because it
  records a span. When a framework records the traces, report can't tell, because the
  framework chooses the type. In both cases, note the name of every tool, because the trace
  check needs them.
- *Trace check (loud and direct):* this decides T13 when the code check cannot, and confirms
  it when it can.
  - *Loud:* for each `TOOL` observation, a `Problem` from `tool_arguments()` or
    `tool_result()` fails.
  - *Direct:* a `SPAN` that carries a tool's name fails, because it is a tool call recorded
    as a span. The script takes tool names from three places: the tools the code check
    found, passed with `--tool-name`; the `tool_calls` of the messages that `messages_of()`
    reads from each generation's `output`; and `tools_offered()`. A tool that the model
    asked for with no `TOOL` observation also fails.
  - *Why the names from the code matter most:* a model that asks for a tool in a format of
    its own leaves no tool name in the trace. The toyapp's model writes
    `{"kind": "search"}`, and only the app's code turns that into a call to
    `search_knowledge_base`. Without `--tool-name search_knowledge_base`, a span of that
    name looks like any other span.
  - *No tool observation at all* is can't tell. If the code check found tools, the test
    messages called none, or the app recorded them as something else. Run again with a
    question that needs a tool.
- *Fix:* [Tool calls and sub-agents](../../../website/docs-site/docs/set-up-observability.md#tool-calls).

### T22

- *Clause:* T22.
- *Record:* pass, fail or can't tell.
- *Code check:* a step opened with a `with` block or `@observe()` ends on its own, and
  passes. A step started by hand, for example with `start_observation()`, fails where some
  path never calls `.end()` on it, such as an early return or an exception. When a framework
  records the traces, report can't tell.
- *Trace check (direct):* every observation except an `EVALUATOR` has an end time. An `EVENT`
  is the exception, because it records one moment. METIS prints a warning for each step that
  never ended, but the check tests it directly, because the contract makes it a requirement.
- *Fix:* [One trace for each turn](../../../website/docs-site/docs/set-up-observability.md#root-observation).

## Recommendations

### T7

- *Clause:* T7.
- *Record:* set or not set.
- *Code check:* the root observation's `as_type`.
- *Trace check:* `trace.root.type` is `AGENT` or `SPAN` on every trace.
- *Fix:* [One trace for each turn](../../../website/docs-site/docs/set-up-observability.md#root-observation).

### T14

- *Clause:* T14.
- *Record:* set or not set.
- *Code check:* tools and model calls run inside the agent observation that made them.
- *Trace check:* when a trace has an `AGENT` observation, every `ToolCall` from `turns()` has
  an `agent`, and no `TOOL` has a `GENERATION` as its parent.
- *Fix:* [Tool calls and sub-agents](../../../website/docs-site/docs/set-up-observability.md#tool-calls).

### T15

- *Clause:* T15.
- *Record:* set or not set, or not applicable for an app with one agent.
- *Code check:* each call to a sub-agent opens an observation with `as_type="agent"`, with
  the task as `input` and the result as `output`.
- *Trace check:* below the root, there is an `AGENT` observation with both `input` and
  `output` for each sub-agent the code check found.
- *Fix:* [Tool calls and sub-agents](../../../website/docs-site/docs/set-up-observability.md#tool-calls).

### T16

- *Clause:* T16.
- *Record:* set or not set, or not applicable for an app that offers no tools.
- *Code check:* the generation's `input` includes the `tools` sent to the model.
- *Trace check:* some `GENERATION` has an `input` dict with a `tools` list, and
  `tools_offered()` returns tools.
- *Fix:* [Tool calls and sub-agents](../../../website/docs-site/docs/set-up-observability.md#tool-calls).

### T17

- *Clause:* T17.
- *Record:* set or not set.
- *Code check:* error handlers update the observation with `level="ERROR"` and a
  `status_message`, or `WARNING` for a recovered problem.
- *Trace check:* list the `target_errors` from `turns()`, so the user can confirm each is a
  real failure. Sessions with no failure cannot show this, so the code check decides.
- *Fix:* [Tool calls and sub-agents](../../../website/docs-site/docs/set-up-observability.md#tool-calls).

### T18

- *Clause:* T18.
- *Record:* set or not set.
- *Code check:* a short-lived process calls `flush()` or `shutdown()` on the Langfuse client
  before it exits. Read the contract's "Differences from Langfuse's advice" first, so a
  difference is not reported against the app.
- *Trace check:* none.
- *Fix:* [Record what METIS reads](../../../website/docs-site/docs/set-up-observability.md#record-what-metis-reads).

### T19

- *Clause:* T19.
- *Record:* set or not set.
- *Code check:* `propagate_attributes(user_id=…)`.
- *Trace check:* the root's `userId` is set, and not empty, on every trace.
- *Fix:* [Session ID and attributes](../../../website/docs-site/docs/set-up-observability.md#session-id).

### T20

- *Clause:* T20.
- *Record:* set or not set.
- *Code check:* `propagate_attributes(tags=…)`.
- *Trace check:* none. Observations API v2 returns no `tags` field, so the code check
  decides.
- *Fix:* [Session ID and attributes](../../../website/docs-site/docs/set-up-observability.md#session-id).

### T23

- *Clause:* T23.
- *Record:* set or not set. Unlike the other recommendations, *set* here means the graded
  text is left alone: either the app passes no `mask`, or its `mask` leaves alone the user
  message, the reply, the model messages, and the tool inputs and results. *Not set* means a
  `mask` hides some of that text, so the judge grades what the mask left.
- *Code check:* look for `mask=` passed to `Langfuse(...)`, and read what the function
  replaces. A mask that replaces only a narrow pattern, such as an ID number, is set. Say
  what the mask hides either way, because a mask can be needed for privacy.
- *Trace check:* none. Masked text looks like any other text in the trace, so the code check
  decides.
- *Fix:* [Langfuse Client SDK](../../../website/docs-site/docs/set-up-observability.md#langfuse-client-sdk).
