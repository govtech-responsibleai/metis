---
name: check-eval-ready-observability
description: Check whether a target application records Langfuse traces that METIS can grade. It reads the app's code, sends two short test conversations, and checks the traces against docs/trace-contract.md. Use it when the user asks whether their app is eval-ready, or whether METIS can read its traces.
argument-hint: "[path to the target app] [--session <session ID>]"
---

<!--
This skill checks a target against docs/trace-contract.md. checklist.md holds how each item is
checked, check_traces.py runs the trace checks, and Set up observability
(website/docs-site/docs/set-up-observability.md) explains each fix. Change them together.
-->

# Check that an app's traces are eval-ready

Run this from the root of the METIS clone. It checks the user's own app, at the path they
give, against the trace contract. It changes nothing in the app until the user agrees.

Read these first:

- `docs/trace-contract.md`, for the rules. Cite clause IDs from it, and never restate a
  rule from memory.
- `.agents/skills/check-eval-ready-observability/checklist.md`, for how to check each item.

Use the files in `.agents/skills/`, not a copy in `.claude/skills/`, because a copy can be
older than the clone.

## Why there are two checks

Each check sees something the other cannot:

- *The code check* shows what the app means to record. It decides an item when the app opens
  its own observations, for example a tool function without `as_type="tool"` fails T13 at
  that line. It cannot tell when a framework records the traces for the app, because the
  framework then chooses each step's type.
- *The trace check* shows what actually reached Langfuse, so it decides an item for an app
  whose framework records the traces. It cannot see what Langfuse does not return, such as
  `tags` (T20), and it sometimes needs a fact that only the code holds. For T13, it needs the
  names of the app's tools.

So report can't tell from the code check rather than guess, and let the trace check decide.

## 1. Work out what to check

The arguments decide which checks run:

- *A path to the app:* run the code check.
- *Langfuse keys in the clone's `.env`:* run the trace check. Check only that
  `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` are set, and never show
  their values. Without them, say that the trace check needs them, and point to
  `website/docs-site/docs/install.md`.
- *The clone's `.venv`:* the trace check runs `check_traces.py` with `.venv/bin/python`.
  Without it, say that the trace check needs `make install` in the clone first, and run the
  code check alone.
- *`--session <ID>`:* check that one session instead of sending test conversations, for
  example to check again after a fix.

With neither a path nor keys, there is nothing to check: say so and stop.

The app is outside the open project, so Claude Code asks before reading its files. That is
expected.

## 2. Code check

Go through every item in `checklist.md` and follow its *Code check*. For each one, note pass,
fail or can't tell for a requirement or setup item, or set or not set for a recommendation,
with the file and line that decided it.

Note three more things, which the next steps use:

- *The tools the app's models can call,* by the names the app gives them, even when a
  framework records the traces. The trace check needs these names for T13. Some models ask
  for a tool in a format of their own, such as the toyapp's `{"kind": "search"}` for its
  `search_knowledge_base` tool, so a tool recorded as a span leaves nothing in the trace that
  names it as a tool.
- *Whether the app has sub-agents,* and how a request reaches each one.
- *Whether the app gives its models a system prompt.*

## 3. Send the test conversations

Skip this step with `--session`.

Make a check token, `chk-` and four random hex digits, and a folder for this check,
`evaluations/observability-checks/<token>/`, which git ignores. Write `plan.json` there:

```json
{
  "token": "chk-4f9a",
  "conversations": {
    "A": ["chk-4f9a A1: …", "chk-4f9a A2: …", "chk-4f9a A3: …"],
    "B": ["chk-4f9a B1: …"]
  }
}
```

Write questions a real user of the app would ask. Where the app has tools or sub-agents, ask
questions that need them, so the trace shows real calls. Keep each message to one line, and
start it with the token and its label exactly as above.

Send them in one of two ways:

- **Through a runner,** when the user has connected their target. Look for
  `evaluations/specifications/*/specification.yaml` with a `target_binding`, and ask the user
  which to use if there are several. Then run:

  ```bash
  .venv/bin/python .agents/skills/check-eval-ready-observability/check_traces.py send \
    --specification <specification.yaml> \
    --plan evaluations/observability-checks/<token>/plan.json \
    --out evaluations/observability-checks/<token>/sent.json
  ```

  The runner uses the same model keys as a METIS trial.

- **By hand,** when there is no binding, or `send` fails. Say why. Run `mark` in place of
  `send`, with the same `--plan` and `--out`. Then show the user the four messages, and ask
  them to start a new chat in their app, send A1 to A3 in it, start a second new chat and send
  B1. Wait until they say they are done.

  Suggest connecting the target afterwards (`website/docs-site/docs/target-connection.md`), so
  that the next check can send the messages itself.

## 4. Trace check

Run:

```bash
.venv/bin/python .agents/skills/check-eval-ready-observability/check_traces.py check \
  --sent evaluations/observability-checks/<token>/sent.json \
  --tool-name <tool> --tool-name <another tool>
```

With `--session`, pass `--session <ID>` in place of `--sent`. Pass one `--tool-name` for each
tool that the code check found. The command waits for Langfuse to store the traces, which
takes a minute or more. It prints JSON with one entry for each item that it checks, each with
a `result` and the `findings` behind it.

If the JSON has a `send_errors` entry, the runner could not send some messages. Report them
before anything else, because the items that depend on those messages are can't tell.

## 5. Report

Combine the two checks into one result per item:

- *A fail in either check fails the item.*
- *Can't tell in one check:* the other check decides. A requirement that both checks
  leave undecided stays can't tell, with both reasons.
- *T12:* the trace check decides, because the price is set in the Langfuse project, not in
  the code.
- *The SDK version, T20 and T23:* the code check decides, because the trace cannot show
  them.
- *T13 with no tool step in the sessions:* the trace check reports can't tell. If the code
  check found tools, say that the test messages called none, or that the app recorded them as
  something else, and suggest running again with a question that needs a tool.

Show a table with one row for each item: the item, the result, a reason of a few words and
the fix link. Turn each fix link into the published page,
`https://govtech-responsibleai.github.io/metis/docs/set-up-observability#<anchor>`. Put
requirements first, then the setup items, then the recommendations. Then, for each failure,
give the evidence (the file and line, or the trace and observation) and the suggested fix.

Say how the messages were sent, and which sessions were checked. A recommendation that is not
set is a suggestion, never a failure.

The toyapp (govtech-responsibleai/agentic-eval-toyapp) has two known failures. When checking
it, report them as known:

- *T9,* until govtech-responsibleai/agentic-eval-toyapp#104 is fixed.
- *T10 on its coordinator path,* in the code check, until
  govtech-responsibleai/agentic-eval-toyapp#107 is fixed.

## 6. Offer to fix

Ask whether to apply the suggested fixes. Go item by item: show the change, apply it only after
a yes, and move on to the next. Never edit the app without a yes.

After fixes to the app, suggest running the skill again to confirm them. After a fix to model
prices (T12), say that Langfuse prices a call only when it stores it, so the trials that ran
before the fix must run again.
