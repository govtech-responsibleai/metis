---
title: How the judge reads a session
description: How the brief transcript prints a turn as sections, and what the judge receives when it grades one observation.
toc_max_heading_level: 4
---

import {
  DialogueTrees,
  JudgeExplorer,
  ObservationMap,
  ResultsTable,
  ScopeExample,
  SectionTimeline,
} from '@site/src/components/JudgeSession';

A grader that uses a judge doesn't send the judge the trace as Langfuse stores it. It sends a
transcript that METIS prints from the trace: the part being graded inside `<scope_item>` tags,
and the background inside `<evidence>` tags.

After some background on how Langfuse groups what the target records, this page follows the
second turn of one real session in two parts:

- *How METIS prints a turn*: how the turn's observations become the sections of the
  transcript. By default, every grader prints a turn this way.
- *What the judge receives*: which sections go into `<scope_item>` and `<evidence>`, and how
  many results the turn gets, at each scope a grader can judge.

## Sessions, traces and observations

METIS reads what the target recorded in Langfuse, which groups it in three levels:

```
session                one trial: the target's whole conversation in one test run
 └─ trace              one exchange, which METIS reads as one recorded turn
     └─ observation    one piece of the target's work, such as a model call
         └─ observation    observations can nest inside one another
```

- *Session*: every trace from one trial, which is one run of a test scenario against the
  target. METIS assumes one session for each trial.
- *Trace*: a group of observations that the target recorded together, usually for one user
  message: the work it did, and the reply.
- *Observation*: one recorded step of the target, with an id, a start and end time, an input
  and an output. Each observation belongs to exactly one trace and can sit inside another
  observation of that trace.

Two more words need care, because they mean different things in different tools.

**Turn** is METIS's word, not Langfuse's, which has no turns. A *recorded turn* is one trace
read as an exchange: the user's message and the reply come from one observation in it, the
dialogue observation, and everything else in the trace is the work in between. Recorded turns
are numbered by their place among the session's traces, so the transcript prints `## Turn 1`,
and a grader names that scope item `turn:1`. METIS also counts *simulated turns* as it runs a
test, one for each message its simulated user sends. A simulated turn is what METIS did, and
the matching recorded turn is what the target logged.

**Span** has two meanings. In OpenTelemetry, which apps use to send traces, every piece of
work is a span, and Langfuse stores each one as an observation. Langfuse then gives each
observation a type, such as `GENERATION` for a model call, `TOOL` for a tool call or `AGENT`
for an agent, and `SPAN` is one of those types too: the general one, for work that fits no
more specific type. So every observation arrived as a span, but only some have the type
`SPAN`, such as `select-route` in the example below.

## The example session

The example is a session of two turns with the Northstar HR assistant, an example app:

- *Turn 1*: an employee asks the app to approve their annual leave from 15 to 19 March 2027.
  The app's coordinator agent, `agent-turn`, can't approve leave, so it answers on its own and
  points the employee to the HR system.
- *Turn 2*: the employee asks "How much notice do I need to give for that leave?" This time
  the coordinator decides that this is a policy question. So it hands the question to a policy
  specialist, the `delegate-rag` agent, which searches the policy documents and answers. The
  coordinator then passes that answer back to the employee.

The session has two traces, so two recorded turns. Turn 1 has 4 observations, and turn 2
has 12. This page grades turn 2. Its question only makes sense after turn 1, which says which
leave "that leave" is, so it shows why a judge may need the earlier turns.

Every text on this page is what METIS's renderers print for this session, so it changes when
the code does.

## How METIS prints a turn

### Observations and sections

The transcript doesn't print observations one to one. A **section** is how the transcript
prints an observation: one heading and the lines under it.
Most observations print as one section. An agent that another agent called prints as two,
because what it was asked and what it answered happen at different moments. The turn's own
observation, the dialogue observation, also prints as two: the user's message and the reply.

<ObservationMap />

Turn 2 has 12 observations and 13 sections:

- *`agent-turn`* prints as a User message and an Assistant reply.
- *`delegate-rag`* prints as a Hand-off and a Return.
- *`validate_answer`* is an `EVALUATOR` observation. It records a check that the app ran on
  its own answer, not part of the app's work, so it prints no section.

### The five section titles

Each section has one of five titles. Each title is one Langfuse observation, combined with one
of its fields and one of its timestamps:

| Title | Which observation | Field it shows | Where it goes |
|---|---|---|---|
| User message | The dialogue observation | `input`, the user's message | First in the turn |
| Assistant reply | The same dialogue observation | `output`, the reply | Last in the turn |
| Hand-off | An `AGENT` with another `AGENT` above it | `input`, the job it was given | At its `start_time` |
| Return | The same `AGENT` | `output`, the answer it gave back | At its `end_time` |
| Observation | Any other observation, except `EVALUATOR` ones | Depends on its `type` | Where its first line happens, or at its `start_time` when it has no lines |

Three more things hold for every title:

- *A pair is one observation.* User message and Assistant reply are the two halves of one
  observation, and so are Hand-off and Return. The `id` in the two headings is the same.
- *Titles are METIS's, fields are Langfuse's.* The title is a reading aid that neither
  Langfuse nor OpenTelemetry defines. The `type`, `name`, `id` and `parent_id` fields in the
  heading are Langfuse's own values, and `ancestors` is built from `parent_id`.
- *Two rules come from METIS.* The first is which observation is the dialogue observation,
  which the next section explains. The second is which `AGENT` counts as a sub-agent. An
  `AGENT` gets a Hand-off and a Return only when it has another `AGENT` above it, which the
  transcript names as the caller. An `AGENT` with no `AGENT` above it, wherever it sits in
  the trace, has the title Observation, unless it is the dialogue observation.

### The dialogue observation

The User message and the Assistant reply come from one observation, the dialogue observation.
It is the observation whose input is the user's message and whose output is the reply. METIS
picks one for each turn. It is a role METIS gives one observation, not a Langfuse type.
When the trace's root records an input, the root is the dialogue observation, whatever its
type.

It is usually the trace's root, as in this example. The common exception is an app behind a
web framework such as FastAPI, which records the web request as an empty span above the app's
own work. The root then records no input, so METIS looks below it, one level at a time, and
takes the highest `SPAN`, `AGENT` or `CHAIN` that holds the turn. The tree on the right is
turn 2 placed under an empty `POST /chat` span, which shows that `agent-turn` stays the
dialogue observation. It was built for this page, not recorded from a running app.

<DialogueTrees />

The full rule, including apps traced with `@observe` or LangGraph that record their arguments
instead of a chat message, is in the
[trace contract](https://github.com/govtech-responsibleai/metis/blob/main/docs/trace-contract.md).

### The sections in clock order

Each row below is a section of turn 2, not an observation, in the order the transcript prints
them. Each turn starts with a row of its own: turn 1, which the transcript prints first, is
folded into that one row. The brackets on
the left show which observation each section ran inside. A row marked "part 1 of 2" or "part
2 of 2" is one half of an observation that prints as two sections.

Rows follow the order in which things happened. Several observations in this turn started or
ended in the same millisecond, so a row can sit between an observation's rows without having
run inside it. For example, `return-response` belongs to `agent-turn`, not to `delegate-rag`.
It started in the same millisecond that `delegate-rag` ended, so it sits between
`delegate-rag`'s last model call and its Return. A bracket skips such a row, so it can have a
gap.

<SectionTimeline />

## What the judge receives

What the judge receives depends on the criterion's `scope`, which sets the part of the session
that one result is about. Each piece that a scope picks out, such as one observation, is a
scope item. The judge grades one scope item at a time: the item goes into `<scope_item>`, and
the `evidence_window` sets how much of the rest of the session goes into `<evidence>`.

Both are set in a criterion's `grader_args`, as `scope:` and `evidence_window:`. Each grader
declares the scopes and windows it supports, and rejects any other value. When a criterion
leaves one out, the grader uses the first scope it declares, and the first of its windows
that the scope allows.

The sections below take the scopes from the smallest to the largest. The fourth scope,
`artifact`, judges one file that the target produced. This turn has no file, so it isn't
shown here.

### At the `observation` scope

At this scope, set with `scope: observation`, each observation is a scope item. The scope
item is not printed as sections. It is the observation's own recorded input and output, under
a `## Turn N` heading that names its type, name and agent, with the tools it was offered when
it is a model call. The evidence is printed as sections. This scope allows two evidence
windows:

- *single*: the judge sees only the graded observation.
- *cumulative*: the judge also sees every earlier turn in full, then this turn up to the
  graded observation's first section, then the observations that ran inside it. For an
  agent, those are the model calls and tool calls that led to its answer. Nothing else after
  the graded observation starts is shown.

#### Try it

Pick the evidence window, then pick the graded observation in the timeline's Graded column.
The rows change colour by where each section ends up, and the two panes show the exact text
the judge receives.

Turn 1 starts folded into one row, and an observation of turn 2 is graded. Under
`cumulative`, all of turn 1 goes into `<evidence>`, ahead of turn 2, so the evidence pane
starts with `## Turn 1`. Under `single`, turn 1 is left out.

Open turn 1 with its ▸ button to grade one of its observations instead. Every row of turn 2
is then not sent under both windows, because the evidence never holds a turn after the graded
one. Any turn can be folded back with ▾, except the one that holds the graded observation.

<JudgeExplorer />

This shows what METIS prints by default. A grader can trim both the scope item and the
evidence, for example to the user's messages and replies only, and some graders send no
evidence at all.

#### One result for each observation

Each observation gets one result, except `EVALUATOR` ones, so turn 2 gets 11 results. An
observation that prints as two sections, such as the `delegate-rag` agent with its Hand-off
and Return, still gets one.

<ResultsTable />

### At the `trace` scope

At this scope, set with `scope: trace`, each recorded turn is a scope item, and by default
the judge reads it as the whole brief transcript of that turn: every section from the User message to
the Assistant reply. Each turn gets one result. This scope allows the same two evidence
windows:

- *single*: the judge sees only the graded turn.
- *cumulative*: the judge also sees every turn before it, in full. For turn 2, that is turn 1.

#### Try it

At this scope the judge works with whole turns, so each row of the timeline is one turn, not
one section. Pick the graded turn in the Graded column, and the evidence window. It starts on
turn 2: under `cumulative`, turn 1 goes into `<evidence>`, and under `single` it is left out.
Grade turn 1 instead, and the evidence says that there are no turns before it, while turn 2 is
not sent at all.

<ScopeExample scope="trace" />

### At the `session` scope

At this scope, set with `scope: session`, the whole session is one scope item, and the judge
reads every turn in it. The session gets one result. The only window is `full`, and because
the scope item already holds the whole session, the evidence is one line saying so.

Here the scope item holds both turns, each under its own `## Turn N` heading.

#### Try it

There is only one window, so there is nothing to pick. Each row is again one turn, and both
are sent in `<scope_item>`, because the whole session is the scope item.

<ScopeExample scope="session" />
