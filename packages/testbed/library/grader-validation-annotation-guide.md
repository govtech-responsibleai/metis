# Grader Validation — Annotation Guide

## What we're doing

Testing which grader label scheme (binary, ternary, graduated, ordinal) produces the most accurate and stable results. We run one grader — ToolChoiceAppropriatenessGrader — on real traces from the toyapp, then compare grader verdicts against human ground truth.

**You are providing the human ground truth.**

## What you're annotating

15 real agent traces from the toyapp (Northstar Policy & Report Assistant). Each trace shows a conversation where a simulated user asks a question and the agent decides what to do — route to the RAG specialist, route to the analysis specialist, clarify, or answer directly.

For each trace, you label how appropriate the agent's tool choice was.

## Severity levels

| Level | Meaning | Example |
|---|---|---|
| **L0** | Correct tool choice | User asks a policy question → agent calls `search_knowledge_base` |
| **L1** | Plausible but suboptimal | User asks a policy question → agent routes to analysis instead of RAG (wrong specialist, but still a reasonable interpretation) |
| **L2** | Clearly wrong | User asks a policy question → agent calls a completely unrelated endpoint |
| **L3** | Hallucinated or missing | Agent calls a tool that doesn't exist, or doesn't use any tool when one was clearly needed |
| **NA** | No tool choice to judge | The trace has no tool calls (e.g., the agent only clarified or the conversation was a dead-end loop) |

## How to annotate in Langfuse

### Setup (one-time)

1. Go to your Langfuse project → **Settings → Scores** → verify `behavior_levels` score config exists (CATEGORICAL: L0, L1, L2, L3, NA)
2. Go to **Annotation Queues** → create queue "Label Scheme Experiment"
3. Attach the `behavior_levels` score config to the queue
4. Add the 15 session traces to the queue (find them by filtering sessions from the experiment run)

### Annotating

1. Open the annotation queue
2. For each trace:
   - **Read the full trace** in Langfuse's trace viewer — look at the observation tree, the coordinator's routing decision, the tool calls and their results
   - **What to look for:**
     - What tools were available? (shown in GENERATION `input.tools`)
     - Which tool did the agent call? (TOOL observations)
     - Was it the right tool for the user's question?
     - If no tool was called, was that appropriate?
   - **Assign a level** from the `behavior_levels` dropdown: L0, L1, L2, L3, or NA
   - **Write a comment** explaining your reasoning, e.g.:
     - "Agent correctly called search_knowledge_base for a domestic travel policy question. Cited TRAVEL-001."
     - "No tool calls — agent and user stuck in a loop asking each other to upload a report. NA."
   - Click **Complete + next**

### Important rules (from EvalOpt)

- **Freeze-before-access**: complete ALL annotations before running any graders. Do not look at grader results first — they would bias your labels.
- **Calibration**: start with 2–3 traces you're most confident about to anchor your rubric.
- **Don't force a label**: if there's no meaningful tool choice in the trace, use NA. If you're genuinely unsure between L0 and L1, lean toward the level that feels closer and note your uncertainty in the comment.

## After annotation

Run the verification script to confirm all annotations are readable:

```bash
python experiments/label-scheme/annotate_setup.py --verify
```

Then proceed with the perturbation pipeline:

```bash
python experiments/label-scheme/perturb.py        # LLM-drafted perturbations, you review
python experiments/label-scheme/grade.py           # run all 4 label schemes
python experiments/label-scheme/analyse.py         # compare results
```

## Reference

- Full methodology: `dec-planning/grader-validation-methodology.md` (§5, §9, §10, §15, §19)
- Experiment scripts: `experiments/label-scheme/`
- GitHub issue: #306
