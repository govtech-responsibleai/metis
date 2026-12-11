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

Every step below has the same four parts:

- *Goal:* what the step is for.
- *Run:* what to do.
- *Read the result:* how to read what comes back.
- *If it fails:* what to tell the user, and whether to go on.

Tell the user which step you are on as you start it, and what it found when it ends.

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

## Step 1. Preflight

**Goal:** find every missing prerequisite before the check starts, and list them together.

**Run:** check that the clone has `.venv/bin/python`, then:

```bash
.venv/bin/python .agents/skills/check-eval-ready-observability/check_traces.py preflight \
  --app <path to the app>
```

Leave out `--app` when the user gave no path. The command never prints a key's value.

**Read the result:** a JSON list with one entry per prerequisite, each with a `status` of
`ok`, `missing`, `failed` or `can't tell`, a `detail`, and a `fix`. Show it to the user as a
table with those columns, then decide what runs:

| Prerequisites met | What runs |
|---|---|
| `langfuse_keys`, `langfuse_project` | the trace check |
| a path to the app | the code check |
| `connected_target`, `target_answers` | sending through a runner in step 3 |
| `--session <ID>` given | the trace check on that session, with no messages sent |

**If it fails:**

- *No `.venv`:* the trace check needs `make install` in the clone first. Run the code check
  alone.
- *`langfuse_keys` missing or `langfuse_project` failed:* give the `fix`, and run the code
  check alone.
- *`app_langfuse_keys` failed:* the app sends its traces to a project the check cannot read.
  Stop before sending anything, because the trace check would find nothing. Give the `fix`.
- *`connected_target` missing:* the messages go by hand in step 3. Say that the runner needs
  only a Specification and a target binding file, and point to
  `website/docs-site/docs/target-connection.md`.
- *`target_answers` failed:* ask the user to start the app, or to try `curl` on the address
  from their own terminal. If `curl` works, Claude Code's sandbox is blocking the
  connection, so run `send` in step 3 outside the sandbox.
- *Neither a path nor working keys:* there is nothing to check. Say so and stop.

## Step 2. Code check

**Goal:** decide each item from what the app's code means to record.

**Run:** go through every item in `checklist.md` and follow its *Code check*. The app is
outside the open project, so Claude Code asks before reading its files. That is expected.

**Read the result:** for each item, note pass, fail or can't tell for a requirement or setup
item, or set or not set for a recommendation, with the file and line that decided it. Note
three more things, which the next steps use:

- *The tools the app's models can call,* by the names the app gives them, even when a
  framework records the traces. The trace check needs these names for T13. Some models ask
  for a tool in a format of their own, such as the toyapp's `{"kind": "search"}` for its
  `search_knowledge_base` tool, so a tool recorded as a span leaves nothing in the trace that
  names it as a tool.
- *Whether the app has sub-agents,* and how a request reaches each one.
- *Whether the app gives its models a system prompt.*

**If it fails:** without a path to the app, skip this step, and say that the items only the
code can decide stay can't tell.

## Step 3. Send the test conversations

**Goal:** make two sessions whose every message is known, so the trace check can decide T1
to T3.

**Run:** skip this step with `--session`. Otherwise make a check token, `chk-` and four random
hex digits, and a folder for this check, `evaluations/observability-checks/<token>/`, which
git ignores. Write `plan.json` there:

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

Then send them in one of two ways:

- **Through a runner,** when preflight found a connected target. If it found several, ask the
  user which to use. Then run:

  ```bash
  .venv/bin/python .agents/skills/check-eval-ready-observability/check_traces.py send \
    --specification <specification.yaml> \
    --plan evaluations/observability-checks/<token>/plan.json \
    --out evaluations/observability-checks/<token>/sent.json
  ```

  The runner uses the same model keys as a METIS trial.

- **By hand,** when there is no connected target, or `send` fails. Run `mark` in place of
  `send`, with the same `--plan` and `--out`. Then show the user the four messages, and ask
  them to start a new chat in their app, send A1 to A3 in it, start a second new chat and send
  B1. Wait until they say they are done.

**Read the result:** `sent.json` lists each conversation's session ID and its `send_errors`.
A send error means the runner sent nothing for that message, so the items that depend on it
are can't tell.

**If it fails:**

- *A connection or name-lookup error:* the app is down, or the sandbox is blocking the
  connection, as in step 1. Run `send` again outside the sandbox, or send by hand.
- *Every message has a send error:* send by hand, and say why.
- *After sending by hand:* suggest connecting the target
  (`website/docs-site/docs/target-connection.md`), so that the next check can send the
  messages itself.

## Step 4. Trace check

**Goal:** decide each item from what actually reached Langfuse.

**Run:**

```bash
.venv/bin/python .agents/skills/check-eval-ready-observability/check_traces.py check \
  --sent evaluations/observability-checks/<token>/sent.json \
  --tool-name <tool> --tool-name <another tool>
```

With `--session`, pass `--session <ID>` in place of `--sent`. Pass one `--tool-name` for each
tool that the code check found. The command waits for Langfuse to store the traces, which
takes a minute or more.

**Read the result:** JSON with these fields:

- `diagnosis`: set only when no test message was found. It says whether anything reached the
  project since the messages were sent, and what to check.
- `send_errors`: the messages the runner did not send.
- `sessions`: the sessions checked.
- `items`: one entry for each item, each with a `result` and the `findings` behind it.

**If it fails:** report `diagnosis` and `send_errors` before anything else. With no session
found, the trace check decides nothing, so give the code check's results alone and say why.

## Step 5. Report

**Goal:** one result per item, with the evidence and the fix.

**Run:** combine the two checks with these rules:

- *A fail in either check fails the item.*
- *Can't tell in one check:* the other check decides. A requirement that both checks
  leave undecided stays can't tell, with both reasons.
- *T10:* a code-check failure decides, even when the trace check passes. When an app sends no
  token counts, Langfuse estimates them, and an estimate looks like a sent count in the trace.
- *T12:* the trace check decides, because the price is set in the Langfuse project, not in
  the code.
- *The SDK version, T20 and T23:* the code check decides, because the trace cannot show
  them.
- *T13 with no tool step in the sessions:* the trace check reports can't tell. If the code
  check found tools, say that the test messages called none, or that the app recorded them as
  something else, and suggest running again with a question that needs a tool.

**Read the result:** show the report in this order:

1. How the messages were sent, and which sessions were checked.
2. One table with a row for each item: the item, the result, a reason of a few words and the
   fix link. Put requirements first, then the setup items, then the recommendations. Turn
   each fix link into the published page,
   `https://govtech-responsibleai.github.io/metis/docs/set-up-observability#<anchor>`.
3. For each failure, the evidence (the file and line, or the trace and observation) and the
   suggested fix.

A recommendation that is not set is a suggestion, never a failure.

**If it fails:** the toyapp (govtech-responsibleai/agentic-eval-toyapp) has two known
failures. When checking it, report them as known:

- *T9,* until govtech-responsibleai/agentic-eval-toyapp#104 is fixed.
- *T10 on its coordinator path,* in the code check, until
  govtech-responsibleai/agentic-eval-toyapp#107 is fixed.

## Step 6. Offer to fix

**Goal:** fix what the user agrees to, one item at a time.

**Run:** ask whether to apply the suggested fixes. Go item by item: show the change, apply it
only after a yes, and move on to the next.

**Read the result:** after fixes to the app, suggest running the skill again to confirm them.
After a fix to model prices (T12), say that Langfuse prices a call only when it stores it, so
the trials that ran before the fix must run again.

**If it fails:** never edit the app without a yes. If the user says no, stop with the report.
