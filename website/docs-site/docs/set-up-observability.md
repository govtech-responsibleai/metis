---
title: Set up observability
---

{/*
The fix links in .agents/skills/check-eval-ready-observability/checklist.md point at the
anchors on this page. Change the checklist and this page together, and keep every anchor.
*/}

METIS does not read your application's answers from the simulation itself. It reads the traces
that your application sends to Langfuse, so if a trace is missing, or is recorded in an old
format, the graders have nothing to grade. Four things have to be right: the Langfuse Server
that stores the traces, the Langfuse Client SDK that sends them, the model prices in your
Langfuse project, and the way you instrument your code.

The rules your traces must follow are in the
[trace contract](https://github.com/govtech-responsibleai/metis/blob/main/docs/trace-contract.md), where each rule has an ID such as T5. This page explains them and cites
their IDs. To check your application against every rule, run the
`check-eval-ready-observability` skill in Claude Code, as
[Check your setup](#verify-your-setup) explains.

## Set up Langfuse

### Langfuse Server {#langfuse-server}

Use Langfuse v4, self-hosted or Cloud. This is the version of the server, not of the Langfuse Client SDK.

A self-hosted Langfuse v4 server runs in `events_only` mode. In that mode, the server rejects the
legacy ingestion API and the `/api/public/traces`, `/spans`, `/generations` and `/events`
endpoints. It also no longer builds trace-level input, output and attributes for you.

### Langfuse Client SDK {#langfuse-client-sdk}

The Langfuse Client SDK is the library inside your application that sends its traces to the
Langfuse server. Use the Python `langfuse` package at 4.7.0 or later, or the JS/TS `@langfuse/*`
packages at 5.4.0 or later. These versions send traces over OpenTelemetry, which a v4 server
needs.

To check, run `pip show langfuse` (Python) or `npm ls @langfuse/tracing` (JS/TS) in your
application's environment, and upgrade if the version is lower.

Three SDK settings can hide what your application recorded:

- *Sampling.* Keep `sample_rate` (or `LANGFUSE_SAMPLE_RATE`) at 1. Below 1, the SDK drops a
  share of the traces, and each dropped turn leaves a gap in the session (T3).
- *Flushing.* The SDK sends traces in batches and sends the rest when your process exits
  normally. If the process can be killed or frozen between requests, as on a serverless
  platform, call `flush()` before each request ends (T3).
- *Masking.* If you pass a `mask` function, keep it off the user message, the answer, the model
  messages and the tool inputs and results. The judge grades whatever the mask leaves (T23).

### Model prices in your Langfuse project (T12) {#price-model-calls}

This step happens in your Langfuse project, not in your code, and needs someone with access to
the project.

METIS reads the cost of each model call from Langfuse, and Langfuse usually works it out for
you. When a `generation` records its token usage and its `model`, Langfuse looks for a model
definition whose pattern matches that model name, and multiplies its prices by the usage. It
ships definitions for popular OpenAI, Anthropic and Google models. A model it has no definition
for, such as one served under its own name through a gateway, gets no cost. METIS then cannot
tell what the session cost, and the monetary-cost grader reports an error (T12).

To check, once your application sends traces, open one `generation` from a test
conversation in the Langfuse web page, and look for
a cost next to its token usage. If there is none, fix it in one of two ways:

- *Add a model definition* in your Langfuse project, under Project Settings, then Models. Its
  match pattern must match the `model` name your application records, and it must price each
  usage key your application sends, such as `input` and `output`. A usage key the definition
  does not price adds nothing to the cost, so the cost is too low and nothing warns you. This is
  done in Langfuse, not in your code. See Langfuse's
  [token and cost tracking](https://langfuse.com/docs/observability/features/token-and-cost-tracking).
- *Send the cost from your application,* as `cost_details` on each `generation`. A cost you send
  takes priority over the one Langfuse would work out, but your code then has to know your prices.

Do this before you run trials. Langfuse prices a model call only when it stores it, so a model
definition added afterwards does not price the calls already recorded, and those trials must be
run again.

## Record what METIS reads {#record-what-metis-reads}

The [trace contract](https://github.com/govtech-responsibleai/metis/blob/main/docs/trace-contract.md) states what your traces must record for METIS to grade them. This
section explains each rule in the contract's order, and each heading names the rules it covers:

1. [The session ID](#session-id), which METIS finds the trial's traces by.
2. [One trace for each turn](#root-observation), with a root observation that the graders read
   the conversation from.
3. [Model calls](#model-calls).
4. [Tool calls and sub-agents](#tool-calls).
5. [Filtering noisy spans](#noisy-spans).

Beyond these rules, follow Langfuse's
[best practices](https://langfuse.com/docs/observability/best-practices) too (T18). Where they
differ from the contract, the contract wins. Its section "Differences from Langfuse's advice"
lists each case.

Every rule in this section is about your application's code, so the skill in
[Check your setup](#verify-your-setup) can check them and offer to fix them.

### Session ID and attributes (T1, T2, T19, T20) {#session-id}

The runner copies the session ID from your application's response, and METIS fetches every
trace that carries that ID. So your application must stamp the same ID on every trace of one
trial, and it must return that ID to the caller (T1 and T2). If each turn gets a new ID, METIS
finds one turn instead of the conversation.

Propagate `user_id`, `session_id` and `tags` with `propagate_attributes()`, so that every child
step inherits them. The example in the [next section](#root-observation) does this: `propagate_attributes()` wraps the root
observation, so the attributes are set before any child step starts. The call comes from Langfuse's
[instrumentation guide](https://langfuse.com/docs/observability/sdk/instrumentation).

Of these, METIS needs only the session ID, and only on the root observation of each turn (T1).
It fetches the rest of each trace by its trace ID, so a child step without the session ID is
still graded. Langfuse recommends `user_id` and `tags`, so set them anyway, but METIS does not
read them yet (T19 and T20).

To check, look for the right `sessionId` on the root observation. See
[Verify your setup yourself](#verify-your-setup).

### One trace for each turn, with a root observation (T3 to T7, T22) {#root-observation}

Each message your application receives must produce exactly one trace, and no other trace may
carry the trial's session ID (T3). METIS numbers the turns from the traces it finds, so an extra
trace, such as one from a background job, adds a turn the user never had.

Make sure every step ends, so that it records an end time (T22). A `with` block ends its step
for you. A step you start by hand must be ended with `.end()`, or the elapsed-time grader
measures the session as shorter than it was.

Wrap each turn in one enclosing root observation, of type `agent` or `span` (T4 and T7). Put the
user message in its `input` and the final answer in its `output` (T5 and T6). Record each as a
plain string or as a chat message with a `role`. A dict without a role, such as
`{"message": ...}`, is not read, and the judge sees the turn without the user's message.

To check, search your code for `langfuse.trace(`, `update_trace(` and `set_current_trace_io(`.
A v4 server no longer supports these calls, and they are how legacy code recorded the input and
output of a trace. If you find any, replace them as shown below.

Before, the legacy pattern. It fails on a server in `events_only` mode:

```python
# Legacy. Do not use.
trace = langfuse.trace(
    name="support-agent",
    user_id=user_id,
    session_id=session_id,
    input=user_message,
)
span = trace.span(name="retrieval")
trace.update(output=final_answer)
```

After, the v4 pattern:

```python
from langfuse import get_client, propagate_attributes

langfuse = get_client()


def handle_turn(user_id: str, session_id: str, user_message: str) -> str:
    # Attributes set here are inherited by everything started inside the block.
    with propagate_attributes(
        user_id=user_id,
        session_id=session_id,
        tags=["metis"],
        trace_name="support-agent",
    ):
        # One enclosing root observation per turn.
        with langfuse.start_as_current_observation(
            name="support-agent",
            as_type="agent",
            input=user_message,
        ) as root:
            # Your code. Its steps nest under root.
            final_answer = run_agent(user_message)
            root.update(output=final_answer)
            return final_answer
```

If you use the `@observe` decorator, put `@observe(as_type="agent")` on the function that handles
the whole turn, and make sure it records the user message as its input and the answer as its
output. By default, the decorator records the function's arguments as a dict of `args` and
`kwargs`, which METIS cannot read as the user's message (T5). If yours does, use the `with`
block above for the root observation instead. The examples on this page are Python. For JS/TS, follow the same steps with
[Langfuse's own guide](https://langfuse.com/docs/observability/sdk/instrumentation).

### Model calls (T8 to T11) {#model-calls}

Record each call to a model as its own `generation`, not as a `span`, and not as one generation
around a whole agent loop (T8). In each generation:

- *Record the messages sent to the model* as role-labelled messages, with the system prompt as a
  message with the role `system` inside the list (T9). Otherwise the judge never sees the system
  prompt, and nothing warns you.
- *Record the token usage,* with its `input` and `output` counts, on every generation (T10).
  When only some generations record it, the session's token total is too low, and nothing warns
  you. Send the counts the model returned. When you send none, Langfuse estimates them from what
  you recorded as the call's input and output, and an estimate does not meet T10. It is wrong
  whenever that input is not the full prompt, and nothing warns you then either.
- *Record the model name* (T11), which Langfuse also needs to work out the cost.

The Langfuse OpenAI integration (`from langfuse.openai import OpenAI`) records all three for
you. For a streamed call, pass `stream_options={"include_usage": True}`, because without it the
model returns no token counts to record.

If your code opens generations itself, it must pass all three. Here is one model call, recorded
inside the root observation of the turn:

```python
messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
    {"role": "user", "content": user_message},
]

# One generation for each model call, with the messages exactly as sent.
with langfuse.start_as_current_observation(
    name="answer",
    as_type="generation",
    model="gpt-4.1",
    input=messages,
) as generation:
    response = client.chat.completions.create(model="gpt-4.1", messages=messages)
    answer = response.choices[0].message.content
    generation.update(
        output=answer,
        usage_details={
            "input": response.usage.prompt_tokens,
            "output": response.usage.completion_tokens,
        },
    )
```

Three mistakes are common, and METIS reports none of them:

- *A model call inside a plain span,* including `@observe()` without `as_type`, which records a
  span. The judge then never sees what the model was told or what it wrote (T8).
- *One generation around a whole agent loop,* with the tool calls and later model calls inside
  it. Record each model call as its own generation instead (T8).
- *A system prompt kept outside the messages,* as Anthropic's API takes it, in `system=`. Add it
  to the recorded input as the first message, `{"role": "system", "content": system}` (T9).

The contract gives the exact rules and what METIS does when one is broken. Langfuse also needs a
price for each model, which you set in your Langfuse project, not in your code. See
[Model prices in your Langfuse project](#price-model-calls).

### Tool calls and sub-agents (T13 to T17) {#tool-calls}

Record each tool call as a `tool` observation, with the call's arguments as a JSON object in its
`input` and the result in its `output` (T13). A tool call recorded as a `span` is not shown to
the judge and not counted, and the graders that judge tool calls are skipped as though your
application made none. `@observe()` without `as_type` records a span, so pass
`as_type="tool"` on a tool function.

Name the observation after the tool, as the model knows it, and mark a failed call so the judge
sees the failure:

```python
def run_tool(name: str, arguments: dict[str, Any]) -> Any:
    with langfuse.start_as_current_observation(
        name=name,
        as_type="tool",
        input=arguments,
    ) as tool:
        try:
            result = TOOLS[name](**arguments)
        except Exception as exc:
            tool.update(level="ERROR", status_message=str(exc))
            raise
        tool.update(output=result)
        return result
```

A sub-agent is recorded the same way, as an `agent` observation, with the task it was given as
its `input` and what it returned as its `output`. Its own model calls and tool calls then nest
under it:

```python
def delegate(task: str) -> str:
    with langfuse.start_as_current_observation(
        name="research-agent",
        as_type="agent",
        input=task,
    ) as agent:
        result = research_agent.run(task)
        agent.update(output=result)
        return result
```

Langfuse also recommends these, and they improve what a judge sees:

- *Nest each step under the agent that ran it* (T14), so the transcript says which agent made
  each call.
- *Record each sub-agent as an `agent` observation,* with its task as `input` and what it
  returned as `output` (T15).
- *Record the tools the model was offered* as a `tools` list in the generation's `input`, in
  OpenAI or Anthropic request format, beside the messages:
  `input={"messages": messages, "tools": tools}` (T16).
- *Mark a failed step* with the level `ERROR` and the error text as its status message (T17).

### Filtering noisy spans (T21) {#noisy-spans}

You may filter out noisy HTTP, database and framework spans, as Langfuse suggests (T21). Keep the
root observation, every `generation`, `tool` and `agent` observation, and any span that has one
of those beneath it. A filter that drops one of them breaks T4, T8 or T13. For example, dropping
an HTTP span that a model call started inside leaves the model call attached to a step that does
not exist.

## What METIS cannot read yet {#limitations}

These are limits of METIS today, not mistakes in your instrumentation. The contract lists them in
"Limitations and conformance".

- *Images and files.* Langfuse replaces an image or file your application uploads with a
  reference token. METIS does not fetch the media yet, so a turn whose reply holds a token cannot
  be graded, and a user message or tool result that holds one is graded without the media.
  Support is tracked in [#316](https://github.com/govtech-responsibleai/metis/issues/316).
- *Retrieval steps and guardrails.* METIS shows the judge only `generation`, `tool` and `agent`
  observations. Steps recorded as `retriever`, `guardrail`, `chain`, `embedding` or `event` are
  left out. LangChain records each retrieval step as a `retriever`, so graders that check a reply
  against the documents your application found can't see them, and they grade the reply as
  unsupported without a warning. Support is tracked in
  [#321](https://github.com/govtech-responsibleai/metis/issues/321).
- *Tracing that records only model calls,* with no root observation for each turn. This breaks
  T4 to T6, so METIS cannot read the conversation. Support is tracked in
  [#289](https://github.com/govtech-responsibleai/metis/issues/289).
- *Agent frameworks.* Which of the payloads that agent frameworks record METIS can read is being
  researched in [#288](https://github.com/govtech-responsibleai/metis/issues/288). If your
  framework instruments your application for you, check its traces with the step below.

## Check your setup {#verify-your-setup}

Check your setup before your first evaluation. Without a check, a mistake shows up only after a
full simulation, when `metis engine evaluate` cannot find the traces, or grades less than your
application recorded.

Either way, first make sure `.env` in your METIS clone holds the keys of the Langfuse project
that your application sends its traces to. METIS reads the traces with the same keys. See
[Installation and Setup](install.md#required-to-grade-a-run).

### With Claude Code (recommended) {#check-with-claude-code}

The `check-eval-ready-observability` skill checks your application against every rule in the
trace contract, including the steps inside each turn. To run it:

1. Make the METIS skills available to Claude Code, from your METIS clone. Run this again after
   every pull, because Claude Code runs the copy, which does not update itself:

   ```bash
   mkdir -p .claude/skills && cp -R .agents/skills/. .claude/skills/
   ```

2. Open Claude Code in the clone, and run the skill with the path to your application:

   ```text
   /check-eval-ready-observability /path/to/your/app
   ```

Claude Code asks before it reads your application's files, because they are outside the clone.
The skill then:

- *Checks what it needs first:* your Langfuse keys, that your application sends its traces to
  the same Langfuse project, and whether your target is connected and answering. It lists
  everything missing at once, with the fix for each.
- *Reads your code,* and checks each rule it can see there.
- *Sends two short test conversations.* If you have [connected your target](target-connection.md),
  the skill sends them itself. Otherwise, it shows you four messages to send in your application,
  as a user would.
- *Checks the traces* that the conversations leave in Langfuse, with the same readers the graders
  use.
- *Reports each rule* as pass, fail or can't tell, with a link to the section of this page that
  explains the fix. Recommendations are reported as set or not set.
- *Offers to fix* what failed, one change at a time. It changes nothing without your yes.

The two checks fill each other's gaps. Your code shows what your application means to record,
so a tool function without `as_type="tool"` fails at that line. The traces show what actually
reached Langfuse, which is the only way to check an application whose agent framework records
the traces for it. A rule fails if either check fails it. When the code cannot settle a rule,
the traces decide, and the skill uses what it learned from the code, such as the names of
your tools, to read them.

Run the skill again after you connect your target, so that it can also check that your
application returns the session ID that it records (T2). To check one session again after a fix,
run `/check-eval-ready-observability --session <session ID>`.

### By hand {#check-by-hand}

This check tests the server, the Langfuse Client SDK and the root observation of each turn at
once. It does not check the steps inside a turn, such as model calls and tool calls.

1. Send one test conversation to your application.
2. Ask Langfuse for its root observations. This loads `.env` into your shell first:

   ```bash
   set -a; source .env; set +a
   curl -s -u "$LANGFUSE_PUBLIC_KEY:$LANGFUSE_SECRET_KEY" \
     "$LANGFUSE_BASE_URL/api/public/v2/observations?isRootObservation=true&limit=5"
   ```

The test conversation should appear with:

- `isRootObservation` set to `true`,
- a populated `input` that holds the user message and a populated `output` that holds the answer,
- the right `sessionId`.

You can also open the trace in the Langfuse web page and check the same three things. If they all
hold, METIS can find your application's turns and read each user message and answer. For the
steps inside a turn, run the skill [with Claude Code](#check-with-claude-code), or check your
traces against the rules the
[trace contract](https://github.com/govtech-responsibleai/metis/blob/main/docs/trace-contract.md)
lists for them.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| The root `input` or `output` is empty | The turn is not wrapped in a root observation, or `output` is never set on it | Wrap the turn as shown above and call `update(output=...)` before the block ends. Replace `update_trace()` and `set_current_trace_io()` (T5, T6) |
| Child steps show up as separate roots | They run outside the root observation, for example in a thread or task that lost the context | Start the work inside the `with` block, or pass the context to the worker (T4) |
| `userId`, `sessionId` or tags are missing | The attributes were set with a removed call, or set after the children started | Use `propagate_attributes()` around the root observation (T1, T19, T20) |
| `UnsupportedTraceError`, "recorded before this Langfuse server's v4 upgrade" | The trace was recorded before the server moved to v4 | Run that trial again. METIS still grades your other sessions |
| The session has fewer traces than turns | A framework overwrote the session ID on the root observation of some turns. A child step with the wrong ID does not matter, because METIS fetches each trace in full | Compare the `sessionId` of each turn's root observation in the Langfuse web page. Set the session ID after the framework starts its spans, or turn off the framework's own session handling (T1, T3) |
| The judge sees `[unreadable: ...]` in place of the user's message | The root observation's `input` is a dict without a `role`, such as `{"message": ...}` | Record the user message as a plain string or as a chat message with a `role` (T5) |
| Traces arrive minutes late | An older Langfuse Client SDK | Upgrade the Langfuse Client SDK first. See [Run the graders](run-graders.md#when-traces-are-missing) |

## Next step

[Check your environment](check-environment.md).
