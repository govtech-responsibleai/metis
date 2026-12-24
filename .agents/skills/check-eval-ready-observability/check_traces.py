"""Check a target's Langfuse traces for the check-eval-ready-observability skill.

The skill runs this with the Python of the METIS clone, from the clone's root, so that it
reads the same `.env` and the same readers as `metis engine evaluate`. It has three commands:

- *send* holds the test conversations through the runner that a Specification names.
- *mark* records the start of a check whose messages the user sends by hand.
- *check* finds the test conversations in Langfuse, checks them and prints the results
  as JSON. Given `--session`, it checks that one session instead.

The rules are the clauses of docs/trace-contract.md, and how each one is checked is in
checklist.md beside this file. Change the three together.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from metis.core.trace_processing import Turn
    from metis.core.traces import Observation, Trace

EXPECTED_CONVERSATIONS = {"A": 3, "B": 1}
"""The test conversations: three messages in A, one in B. B is the one-message case of T1."""

FIND_TIMEOUT_SECONDS = 180.0
"""How long `check` looks for every marked message before it checks what it found."""

FETCH_TIMEOUT_SECONDS = 180.0
"""The trace wait of each session fetch, as `metis engine evaluate` uses it."""

ROWS_PAGE_SIZE = 1000


# ---------------------------------------------------------------------------
# What was sent
# ---------------------------------------------------------------------------


@dataclass
class Conversation:
    """One test conversation, and the session ID a runner copied from the target's answers."""

    messages: list[str]
    runner_session_id: str | None = None
    send_errors: list[str] = field(default_factory=list)


@dataclass
class Sent:
    """What the check sent: written by `send` or `mark`, read by `check`."""

    token: str
    started_at: str
    """When the check started, in UTC ISO format. `check` reads rows stored after it."""
    way: str
    """`runner` or `hand`."""
    conversations: dict[str, Conversation]

    @classmethod
    def load(cls, path: Path) -> Sent:
        data = json.loads(path.read_text(encoding="utf-8"))
        conversations = {
            label: Conversation(**value)
            for label, value in data.pop("conversations").items()
        }
        return cls(conversations=conversations, **data)

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    def labels(self) -> list[str]:
        """Every message label in order, such as `A1`, `A2`, `A3` and `B1`."""
        return [
            f"{name}{index}"
            for name, conversation in self.conversations.items()
            for index in range(1, len(conversation.messages) + 1)
        ]


def load_plan(path: Path) -> tuple[str, dict[str, list[str]]]:
    """The token and messages the skill wrote, after checking they have the expected shape.

    Each message must start with the token and its label, such as `chk-4f9a A1:`, because
    that prefix is how `check` finds it in Langfuse.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    token = data["token"]
    conversations = data["conversations"]
    if {name: len(messages) for name, messages in conversations.items()} != (
        EXPECTED_CONVERSATIONS
    ):
        raise SystemExit(
            f"The plan needs conversations of sizes {EXPECTED_CONVERSATIONS}."
        )
    for name, messages in conversations.items():
        for index, message in enumerate(messages, start=1):
            if not message.startswith(f"{token} {name}{index}:"):
                raise SystemExit(
                    f"Message {name}{index} must start with '{token} {name}{index}:'."
                )
    return token, conversations


def _now() -> str:
    # A minute earlier, so a clock that runs a little ahead of Langfuse's loses no rows.
    return (datetime.now(UTC) - timedelta(minutes=1)).isoformat()


# ---------------------------------------------------------------------------
# preflight
# ---------------------------------------------------------------------------

LANGFUSE_KEYS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")
SANDBOX_HINT = (
    "If the app answers curl from your own terminal, Claude Code's sandbox is blocking "
    "this command's connection: run it outside the sandbox."
)


@dataclass
class Preflight:
    """One prerequisite of the check, with what to do when it is not met."""

    name: str
    status: str
    """`ok`, `missing`, `failed` or `can't tell`."""
    detail: str
    fix: str = ""


def compare_app_keys(
    app_env: Mapping[str, str | None], metis_env: Mapping[str, str | None]
) -> Preflight:
    """Whether the app sends its traces to the project METIS reads. Shows no key."""
    name = "app_langfuse_keys"
    fix = "Give the app the same LANGFUSE_PUBLIC_KEY and LANGFUSE_BASE_URL as METIS's .env."
    if not app_env.get("LANGFUSE_PUBLIC_KEY"):
        return Preflight(
            name,
            "can't tell",
            "the app's .env sets no LANGFUSE_PUBLIC_KEY; it may come from the app's "
            "deployment",
        )
    differ = [
        key
        for key in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_BASE_URL")
        if (app_env.get(key) or "").rstrip("/")
        != (metis_env.get(key) or "").rstrip("/")
    ]
    if differ:
        return Preflight(
            name,
            "failed",
            f"the app's {' and '.join(differ)} differ from METIS's, so its traces go to "
            "a project the check cannot read",
            fix,
        )
    return Preflight(name, "ok", "the app sends its traces to the project METIS reads")


def find_specifications(root: Path) -> list[Path]:
    """The Specifications under ``root`` that name a target binding, so a runner can send."""
    import yaml

    found: list[Path] = []
    for path in sorted(root.glob("evaluations/specifications/*/specification.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("target_binding"):
            found.append(path)
    return found


def _check_keys() -> Preflight:
    missing = [key for key in LANGFUSE_KEYS if not os.environ.get(key)]
    if missing:
        return Preflight(
            "langfuse_keys",
            "missing",
            f"not set in METIS's .env: {', '.join(missing)}",
            "Set them as website/docs-site/docs/install.md describes.",
        )
    return Preflight("langfuse_keys", "ok", "all three are set")


async def _check_project() -> Preflight:
    import httpx
    from langfuse.api.core.api_error import ApiError

    from metis.engine.extractor import get_langfuse_client

    langfuse = get_langfuse_client()
    try:
        projects = await langfuse.async_api.projects.get()
    except ApiError as exc:
        return Preflight(
            "langfuse_project",
            "failed",
            f"Langfuse refused the keys (status {exc.status_code})",
            "Check the LANGFUSE_* keys in METIS's .env.",
        )
    except httpx.HTTPError as exc:
        return Preflight(
            "langfuse_project",
            "failed",
            f"cannot reach {os.environ['LANGFUSE_BASE_URL']}: {exc}",
            SANDBOX_HINT,
        )
    finally:
        await langfuse.aclose()
    names = ", ".join(p.name for p in projects.data) or "no name"
    return Preflight("langfuse_project", "ok", f"the keys open the project {names}")


def _check_app_keys(app: Path) -> Preflight:
    from dotenv import dotenv_values

    env_file = app / ".env"
    if not env_file.is_file():
        return Preflight(
            "app_langfuse_keys",
            "can't tell",
            "the app has no .env; its Langfuse keys may come from its deployment",
            "Check that the app uses the same LANGFUSE_PUBLIC_KEY and LANGFUSE_BASE_URL "
            "as METIS's .env.",
        )
    return compare_app_keys(dotenv_values(env_file), os.environ)


def _check_specification(found: list[Path]) -> Preflight:
    if not found:
        return Preflight(
            "connected_target",
            "missing",
            "no Specification under evaluations/specifications/ names a target binding",
            "The runner needs only a Specification and a target binding file. See "
            "website/docs-site/docs/target-connection.md, or send the messages by hand.",
        )
    return Preflight("connected_target", "ok", "; ".join(str(path) for path in found))


async def _check_target(specification_path: Path) -> Preflight:
    import httpx
    import yaml

    from metis.engine.simulation.binding import load_target_binding
    from metis.engine.simulation.types import Specification

    specification = Specification.load_file(specification_path)
    relative = specification.target_binding or ""
    raw = yaml.safe_load((specification_path.parent / relative).read_text("utf-8"))
    transport = raw.get("transport", "http") if isinstance(raw, dict) else "http"
    try:
        loaded = load_target_binding(specification_path.parent, relative, transport)
    except Exception as exc:  # noqa: BLE001 - the message names what is wrong
        return Preflight("target_answers", "failed", str(exc))
    url = loaded.spec_url if transport == "http" else loaded.start_url
    if not url or not url.startswith(("http://", "https://")):
        return Preflight("target_answers", "ok", "the binding reads a local file")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
    except httpx.HTTPError as exc:
        return Preflight(
            "target_answers",
            "failed",
            f"no answer from {url}: {exc}",
            f"Start the app. {SANDBOX_HINT}",
        )
    return Preflight("target_answers", "ok", f"{url} answered {response.status_code}")


async def preflight(app: Path | None) -> list[Preflight]:
    """Check everything the skill needs, so each gap shows before the check starts."""
    checks = [_check_keys()]
    if checks[0].status == "ok":
        checks.append(await _check_project())
        if app is not None:
            checks.append(_check_app_keys(app))
    found = find_specifications(Path.cwd())
    checks.append(_check_specification(found))
    if found:
        checks.append(await _check_target(found[0]))
    return checks


# ---------------------------------------------------------------------------
# send and mark
# ---------------------------------------------------------------------------


def runner_action(message: str) -> str:
    """The action that asks a runner to send ``message`` word for word.

    A runner submits only text between its quote marks, so that the record can show the
    words reached the target unchanged. An action without them sends nothing.
    """
    from metis.engine.simulation.runners.spans import CLOSE, OPEN

    return f"Send this message: {OPEN}{message}{CLOSE}"


def send_problem(observation: Any) -> str | None:
    """Why a runner's turn sent nothing, or ``None`` if it sent the message.

    ``act`` returns normally even when the runner refused to submit, so its result has
    to be read. A notice alone is not a failure: the runner may have retried and sent
    the message, and the trace check shows whether it arrived.
    """
    if observation.sent_nothing:
        return "the runner sent nothing"
    return None


async def send(specification_path: Path, plan_path: Path, out: Path) -> Sent:
    """Hold each test conversation through a new runner, as a trial does."""
    from metis.core.trials import TrialConfig
    from metis.engine.simulation.artifacts import ArtifactLedger
    from metis.engine.simulation.runner_resolver import resolve_runner_factory
    from metis.engine.simulation.types import Specification

    token, plan = load_plan(plan_path)
    specification = Specification.load_file(specification_path)
    factory_cls = resolve_runner_factory(specification.runner_factory_ref)
    from_specification = getattr(factory_cls, "from_specification", None)
    factory = (
        from_specification(specification, specification_path.parent)
        if from_specification is not None
        else factory_cls()
    )
    sent = Sent(token=token, started_at=_now(), way="runner", conversations={})
    # The runners' logs stay beside the output, so a failed send can be looked into.
    log_root = out.parent / "runner-logs"
    await factory.start()
    try:
        for name, messages in plan.items():
            conversation = Conversation(messages=messages)
            sent.conversations[name] = conversation
            run_dir = log_root / name
            run_dir.mkdir(parents=True, exist_ok=True)
            runner = await factory.create(run_dir, run_dir, log_root)
            runner.use_ledger(ArtifactLedger(log_root, run_dir))
            defaults = specification.defaults
            await runner.setup(
                TrialConfig(
                    persona="observability check",
                    scenario="observability check",
                    user_agent_model=defaults.user_agent_model,
                    runner_agent_model=defaults.runner_agent_model,
                )
            )
            try:
                for message in messages:
                    try:
                        observation = await runner.act(runner_action(message), [])
                    except Exception as exc:  # noqa: BLE001 - each failure goes in the report
                        conversation.send_errors.append(f"{message[:40]}: {exc}")
                        continue
                    if (problem := send_problem(observation)) is not None:
                        conversation.send_errors.append(f"{message[:40]}: {problem}")
                conversation.runner_session_id = runner.session_id
            finally:
                await runner.teardown()
    finally:
        await factory.close()
    sent.save(out)
    return sent


def mark(plan_path: Path, out: Path) -> Sent:
    """Record the start of a check whose messages the user sends by hand."""
    token, plan = load_plan(plan_path)
    sent = Sent(
        token=token,
        started_at=_now(),
        way="hand",
        conversations={
            name: Conversation(messages=messages) for name, messages in plan.items()
        },
    )
    sent.save(out)
    return sent


# ---------------------------------------------------------------------------
# Finding the marked messages
# ---------------------------------------------------------------------------


def is_root(observation: Observation) -> bool:
    if observation.is_root_observation is not None:
        return observation.is_root_observation
    return observation.parent_observation_id is None


def label_of(observation: Observation, token: str, labels: list[str]) -> str | None:
    """The label of the marked message that this observation's input holds, if any."""
    text = (
        json.dumps(observation.input, ensure_ascii=False) if observation.input else ""
    )
    return next((label for label in labels if f"{token} {label}:" in text), None)


def find_marked(
    rows: list[Observation], token: str, labels: list[str]
) -> dict[str, list[Observation]]:
    """Each label to the root observations whose input holds its message."""
    found: dict[str, list[Observation]] = {label: [] for label in labels}
    for row in rows:
        if is_root(row) and (label := label_of(row, token, labels)) is not None:
            found[label].append(row)
    return found


async def _rows_since(langfuse: Any, since: datetime) -> list[Observation]:
    from metis.core.traces import Observation

    rows: list[Observation] = []
    cursor: str | None = None
    while True:
        response = await langfuse.async_api.observations_v_2.get_many(
            fields="core,basic,io",
            from_start_time=since,
            limit=ROWS_PAGE_SIZE,
            cursor=cursor,
        )
        rows.extend(Observation.model_validate(raw) for raw in response.data)
        cursor = response.meta.cursor
        if not cursor:
            return rows


async def _find_marked_with_wait(
    langfuse: Any, sent: Sent
) -> tuple[dict[str, list[Observation]], int]:
    """Look again every few seconds until every message is found, or the time runs out.

    Also returns how many observations the project stored since the messages were sent,
    which tells a missing app apart from a misplaced message.
    """
    since = datetime.fromisoformat(sent.started_at)
    deadline = asyncio.get_running_loop().time() + FIND_TIMEOUT_SECONDS
    while True:
        rows = await _rows_since(langfuse, since)
        found = find_marked(rows, sent.token, sent.labels())
        if all(found.values()) or asyncio.get_running_loop().time() > deadline:
            return found, len(rows)
        await asyncio.sleep(10)


def missing_reason(
    found: dict[str, list[Observation]], rows_seen: int, started_at: str
) -> str | None:
    """Why no test message was found, or ``None`` when at least one was."""
    if any(found.values()):
        return None
    if rows_seen == 0:
        return (
            f"Langfuse stored nothing in this project after {started_at}, so the app's "
            "traces are not reaching it. Check that LANGFUSE_PUBLIC_KEY and "
            "LANGFUSE_BASE_URL in the app's environment match the ones in METIS's .env, "
            "and look in the app's log for errors about exporting spans."
        )
    return (
        f"Langfuse stored {rows_seen} observations in this project after {started_at}, "
        "but no root observation's input holds a test message. The app may record the "
        "user's message somewhere other than the root's input (T5), or the observations "
        "came from another app."
    )


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


@dataclass
class Item:
    """One checklist item's trace-check result, with the reasons."""

    id: str
    result: str
    """`pass`, `fail` or `can't tell` for a requirement or setup item; `set`, `not set` or
    `not applicable` for a recommendation."""
    findings: list[str] = field(default_factory=list)


def _requirement(item_id: str, failures: list[str], unsure: Sequence[str] = ()) -> Item:
    """A requirement's result: any failure fails it, and otherwise any doubt leaves it can't tell."""
    if failures:
        return Item(item_id, "fail", [*failures, *unsure])
    if unsure:
        return Item(item_id, "can't tell", list(unsure))
    return Item(item_id, "pass")


def _where(trace: Trace, observation: Observation | None = None) -> str:
    if observation is None:
        return f"trace {trace.id}"
    return (
        f"trace {trace.id}, {observation.type} '{observation.name}' ({observation.id})"
    )


def _target_rows(trace: Trace) -> list[Observation]:
    # An EVALUATOR row is a check the app ran on its own work, such as the toyapp's
    # citation check. METIS does not count it as a step, so no check here counts it.
    return [o for o in trace.observations if o.type != "EVALUATOR"]


def _children(trace: Trace) -> dict[str, list[Observation]]:
    children: dict[str, list[Observation]] = {}
    for observation in _target_rows(trace):
        if observation.parent_observation_id:
            children.setdefault(observation.parent_observation_id, []).append(
                observation
            )
    return children


def _descendants(
    observation: Observation, children: dict[str, list[Observation]]
) -> list[Observation]:
    found: list[Observation] = []
    stack = list(children.get(observation.id, []))
    while stack:
        current = stack.pop()
        found.append(current)
        stack.extend(children.get(current.id, []))
    return found


def _generations(trace: Trace) -> list[Observation]:
    return [o for o in trace.observations if o.type == "GENERATION"]


def _is_media(problem: Any) -> bool:
    return "Langfuse media reference" in problem.detail


# ---------------------------------------------------------------------------
# Session-level checks (T1, T2, T3), which need to know what was sent
# ---------------------------------------------------------------------------


def check_sent(
    sent: Sent | None,
    found: dict[str, list[Observation]],
    sessions: dict[str, tuple[Trace, ...]],
) -> list[Item]:
    """T1 to T3 for the test conversations. Without `sent`, T2 and T3 cannot be decided."""
    t1_failures = [
        f"trace {trace.id}: its root has no session ID"
        for traces in sessions.values()
        for trace in traces
        if not trace.root.session_id
    ]
    if sent is None:
        reason = "a given session cannot show what was sent in it"
        return [
            _requirement("T1", t1_failures),
            Item("T2", "can't tell", [reason]),
            Item("T3", "can't tell", [reason]),
        ]

    missing = [label for label, roots in found.items() if not roots]
    unsure = [
        f"{label}: not found in Langfuse; the message may not have been sent as written"
        for label in missing
    ]
    for label, roots in found.items():
        t1_failures.extend(
            f"{label}: the root of trace {root.trace_id} has no session ID"
            for root in roots
            if not root.session_id
        )

    t2_failures: list[str] = []
    t2_unsure: list[str] = []
    t3_failures: list[str] = []
    session_of: dict[str, set[str]] = {}
    for name, conversation in sent.conversations.items():
        labels = [f"{name}{i}" for i in range(1, len(conversation.messages) + 1)]
        ids = {
            root.session_id
            for label in labels
            for root in found[label]
            if root.session_id
        }
        session_of[name] = ids
        if len(ids) > 1:
            t2_failures.append(
                f"conversation {name}'s messages are in {len(ids)} sessions: {sorted(ids)}"
            )
        if sent.way == "runner":
            returned = conversation.runner_session_id
            if returned is None:
                t2_failures.append(
                    f"conversation {name}: the runner found no session ID in the target's answers"
                )
            elif ids and returned not in ids:
                t2_failures.append(
                    f"conversation {name}: the target returned session ID '{returned}', "
                    f"but its traces carry {sorted(ids)}"
                )
        else:
            t2_unsure.append(
                "sent by hand, so the check cannot see the ID the target returns"
            )
        for session_id in ids:
            t3_failures.extend(
                _t3_session(session_id, sessions.get(session_id, ()), sent, labels)
            )
    shared = session_of.get("A", set()) & session_of.get("B", set())
    if shared:
        t2_failures.append(f"conversations A and B share session {sorted(shared)}")

    # A message that was not found could be in any session, so it leaves T2
    # undecided as well as T1 and T3.
    return [
        _requirement("T1", t1_failures, unsure),
        _requirement("T2", t2_failures, [*sorted(set(t2_unsure)), *unsure]),
        _requirement("T3", t3_failures, unsure),
    ]


def _t3_session(
    session_id: str, traces: tuple[Trace, ...], sent: Sent, labels: list[str]
) -> list[str]:
    """The T3 failures of one conversation's session: extra, doubled or reordered traces."""
    failures: list[str] = []
    seen: list[str] = []
    for trace in traces:
        label = label_of(trace.root, sent.token, sent.labels())
        if label is None:
            failures.append(
                f"session {session_id}: trace {trace.id} holds no test message, "
                f"so it is a turn the user never had (root '{trace.root.name}')"
            )
        else:
            seen.append(label)
    for label in sorted(set(seen)):
        if seen.count(label) > 1:
            failures.append(
                f"session {session_id}: {label} has {seen.count(label)} traces"
            )
    in_order = [label for label in seen if label in labels]
    if in_order != sorted(in_order, key=labels.index):
        failures.append(f"session {session_id}: the traces are in the order {in_order}")
    return failures


# ---------------------------------------------------------------------------
# Trace-level checks (T4 to T19), which any session can decide
# ---------------------------------------------------------------------------


def root_candidates(trace: Trace) -> list[Observation]:
    """The roots `Trace.root` chooses between, by its own rule. One is the only good answer."""
    observations = trace.observations
    if any(o.is_root_observation is not None for o in observations):
        candidates = [o for o in observations if o.is_root_observation]
        parentless = [o for o in candidates if o.parent_observation_id is None]
        if len(candidates) > 1 and len(parentless) == 1:
            return parentless
        return candidates
    return [o for o in observations if o.parent_observation_id is None]


def check_t4(traces: list[Trace]) -> Item:
    failures: list[str] = []
    root_types = {trace.root.type for trace in traces}
    for trace in traces:
        candidates = root_candidates(trace)
        if len(candidates) != 1:
            failures.append(f"{_where(trace)}: {len(candidates)} root observations")
        ids = {o.id for o in trace.observations}
        failures.extend(
            f"{_where(trace, o)}: its parent {o.parent_observation_id} is not in the trace"
            for o in _target_rows(trace)
            if o.parent_observation_id and o.parent_observation_id not in ids
        )
        if trace.root.type in ("GENERATION", "TOOL") and root_types & {"AGENT", "SPAN"}:
            failures.append(
                f"{_where(trace, trace.root)}: a step that became a trace of its own"
            )
    return _requirement("T4", failures)


# An event records one moment, so Langfuse can store it with no end time. The engine's
# trace wait makes the same exception when it lists the steps that never ended.
_POINT_IN_TIME_TYPES = frozenset({"EVENT"})


def check_t22(traces: list[Trace]) -> Item:
    """Every step records an end time, so the elapsed time covers the whole session."""
    return _requirement(
        "T22",
        [
            f"{_where(trace, o)}: no end time"
            for trace in traces
            for o in _target_rows(trace)
            if o.end_time is None and o.type not in _POINT_IN_TIME_TYPES
        ],
    )


def check_t5(all_turns: list[Turn]) -> Item:
    failures: list[str] = []
    unsure: list[str] = []
    for turn in all_turns:
        if not isinstance(turn.user, str):
            line = f"{_where(turn.trace)}: {turn.user.kind}: {turn.user.detail}"
            (unsure if _is_media(turn.user) else failures).append(line)
    return _requirement("T5", failures, unsure)


def check_t6(all_turns: list[Turn]) -> Item:
    failures: list[str] = []
    unsure: list[str] = []
    missing = [
        t
        for t in all_turns
        if not isinstance(t.reply, str) and t.reply.kind == "missing"
    ]
    if all_turns and len(missing) == len(all_turns):
        failures.append("no turn has an output on its root, so the output is never set")
    else:
        failures.extend(
            f"{_where(t.trace)}: no output; fine only if the target really gave no answer "
            f"(root level {t.trace.root.level}, status '{t.trace.root.status_message}')"
            for t in missing
        )
    for turn in all_turns:
        if not isinstance(turn.reply, str) and turn.reply.kind != "missing":
            line = f"{_where(turn.trace)}: {turn.reply.kind}: {turn.reply.detail}"
            (unsure if _is_media(turn.reply) else failures).append(line)
    return _requirement("T6", failures, unsure)


def check_t8(all_turns: list[Turn]) -> Item:
    failures: list[str] = []
    unsure: list[str] = []
    for turn in all_turns:
        trace = turn.trace
        children = _children(trace)
        for observation in _target_rows(trace):
            below = _descendants(observation, children)
            if observation.type == "GENERATION":
                if any(o.type in ("GENERATION", "TOOL") for o in below):
                    failures.append(
                        f"{_where(trace, observation)}: a generation with steps beneath it, "
                        "so it wraps more than one model call"
                    )
            elif (
                observation.raw.get("model") or observation.raw.get("usageDetails")
            ) and not any(o.type == "GENERATION" for o in below):
                failures.append(
                    f"{_where(trace, observation)}: records a model or usage, so it is a "
                    "model call recorded as another type"
                )
        if isinstance(turn.reply, str) and not _generations(trace):
            unsure.append(
                f"{_where(trace)}: no generation; the target made no model call, or did not trace it"
            )
    return _requirement("T8", failures, unsure)


def check_t9(traces: list[Trace]) -> tuple[Item, bool]:
    """T9, and whether any generation holds a `system` message, for the skill to compare
    with the code check."""
    from metis.core.trace_processing import Problem, messages_of

    failures: list[str] = []
    generations = [(t, g) for t in traces for g in _generations(t)]
    any_system = False
    for trace, generation in generations:
        messages = messages_of(generation.input)
        if isinstance(messages, Problem):
            failures.append(f"{_where(trace, generation)}: {messages.detail}")
            continue
        if isinstance(generation.input, dict) and "system" in generation.input:
            failures.append(
                f"{_where(trace, generation)}: a system prompt beside the messages, not in them"
            )
        any_system = any_system or any(m.role == "system" for m in messages)
    item = _requirement("T9", failures)
    if failures:
        item.findings.insert(0, f"{len(failures)} of {len(generations)} generations")
    return item, any_system


def _usage_numbers(observation: Observation) -> dict[str, float]:
    details = observation.raw.get("usageDetails")
    if not isinstance(details, dict):
        return {}
    return {
        str(key): value
        for key, value in details.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }


def check_usage(all_turns: list[Turn]) -> list[Item]:
    """T10, T11 and T12, which all read the generations' usage."""
    from metis.core.trace_processing import Problem, usage_of

    generations = [(t.trace, g) for t in all_turns for g in _generations(t.trace)]
    usage = usage_of(tuple(all_turns))

    t10 = [
        f"{_where(trace, g)}: no input or output token count"
        for trace, g in generations
        if not {"input", "output"} <= _usage_numbers(g).keys()
    ]
    if isinstance(usage, Problem):
        t10.insert(0, f"usage_of(): {usage.detail}")
    elif t10:
        t10.insert(
            0,
            f"{len(t10)} of {len(generations)} generations, which usage_of() sums past",
        )

    t11 = [
        f"{_where(trace, g)}: no model name"
        for trace, g in generations
        if not g.raw.get("model")
    ]

    t12: list[str] = []
    t12_unsure: list[str] = []
    if not isinstance(usage, Problem) and usage.cost is None:
        unpriced = [str(m.model) for m in usage.by_model if m.cost is None]
        t12.append(
            f"usage_of() gives no session cost; no cost on calls to {unpriced}, so no model "
            "definition in the Langfuse project matches them"
        )
    for trace, g in generations:
        counted = {k for k, v in _usage_numbers(g).items() if v > 0 and k != "total"}
        costs = (
            g.raw.get("costDetails")
            if isinstance(g.raw.get("costDetails"), dict)
            else {}
        )
        if not counted or not costs:
            continue
        if set(costs) <= {"total"}:
            t12_unsure.append(f"{_where(trace, g)}: the app sent only a total cost")
        elif unpriced_keys := sorted(counted - set(costs)):
            t12.append(
                f"{_where(trace, g)}: no price for {unpriced_keys}, so the cost is too low"
            )
    return [
        _requirement("T10", t10),
        _requirement("T11", t11),
        _requirement("T12", t12, sorted(set(t12_unsure))[:5]),
    ]


def _requested_tools(generation: Observation) -> list[str]:
    from metis.core.trace_processing import Problem, messages_of

    messages = messages_of(generation.output) if generation.output is not None else ()
    if isinstance(messages, Problem):
        return []
    return [call.name for m in messages for call in m.tool_calls]


def check_t13(all_turns: list[Turn], tool_names: frozenset[str] = frozenset()) -> Item:
    """T13. `tool_names` are the tools the code check found, because a model that asks for a
    tool in a format of its own leaves no name in the trace to look for."""
    from metis.core.trace_processing import (
        Problem,
        tool_arguments,
        tool_result,
        tools_offered,
    )

    traces = [t.trace for t in all_turns]
    offered = {tool.name for tool in tools_offered(traces)}
    failures: list[str] = []
    for trace in traces:
        rows = _target_rows(trace)
        recorded = {o.name for o in rows if o.type == "TOOL"}
        for o in rows:
            if o.type == "TOOL":
                for value in (tool_arguments(o), tool_result(o)):
                    if isinstance(value, Problem):
                        failures.append(f"{_where(trace, o)}: {value.detail}")
        requested = {name for g in _generations(trace) for name in _requested_tools(g)}
        for o in rows:
            if o.type == "SPAN" and o.name in (requested | offered | tool_names):
                failures.append(f"{_where(trace, o)}: a tool call recorded as a span")
        span_names = {o.name for o in rows if o.type == "SPAN"}
        failures.extend(
            f"{_where(trace)}: the model asked for '{name}', and no tool observation records it"
            for name in sorted(requested - recorded - span_names)
        )
    unsure = []
    if not any(o.type == "TOOL" for t in traces for o in t.observations):
        unsure.append(
            "no tool observation in these sessions; if the code check found tools, "
            "they were not called or not recorded as tools"
        )
    return _requirement("T13", failures, unsure)


def check_recommendations(all_turns: list[Turn]) -> list[Item]:
    """T7, T14 to T17 and T19. T18 and T20 have no trace check."""
    from metis.core.trace_processing import tools_offered

    traces = [t.trace for t in all_turns]
    items: list[Item] = []

    other_roots = [
        f"{_where(t, t.root)}" for t in traces if t.root.type not in ("AGENT", "SPAN")
    ]
    items.append(Item("T7", "not set" if other_roots else "set", other_roots))

    t14: list[str] = []
    for turn in all_turns:
        by_id = {o.id: o for o in turn.trace.observations}
        if not any(o.type == "AGENT" for o in turn.trace.observations):
            continue
        t14.extend(
            f"{_where(turn.trace, call.observation)}: no enclosing agent"
            for call in turn.tool_calls
            if call.agent is None
        )
        t14.extend(
            f"{_where(turn.trace, o)}: nested under a generation"
            for o in turn.trace.observations
            if o.type == "TOOL"
            and (parent := by_id.get(o.parent_observation_id or "")) is not None
            and parent.type == "GENERATION"
        )
    items.append(Item("T14", "not set" if t14 else "set", t14))

    sub_agents = [
        (t, o)
        for t in traces
        for o in _target_rows(t)
        if o.type == "AGENT" and o.id != t.root.id
    ]
    incomplete = [
        f"{_where(t, o)}: no input or no output"
        for t, o in sub_agents
        if o.input is None or o.output is None
    ]
    if not sub_agents:
        items.append(
            Item(
                "T15",
                "not applicable",
                ["no sub-agent observation; the code check decides"],
            )
        )
    else:
        items.append(Item("T15", "not set" if incomplete else "set", incomplete))

    declared = any(
        isinstance(g.input, dict) and isinstance(g.input.get("tools"), list)
        for t in traces
        for g in _generations(t)
    )
    names = sorted({tool.name for tool in tools_offered(traces)})
    items.append(
        Item("T16", "set" if declared else "not set", [f"tools seen: {names}"])
    )

    errors = [
        f"{_where(t.trace)}: {e.message}" for t in all_turns for e in t.target_errors
    ]
    items.append(
        Item("T17", "set", errors)
        if errors
        else Item(
            "T17",
            "not applicable",
            ["no step failed in these sessions; the code check decides"],
        )
    )

    no_user = [_where(t) for t in traces if not t.root.raw.get("userId")]
    items.append(Item("T19", "not set" if no_user else "set", no_user))
    return items


def check_traces(
    all_turns: list[Turn], tool_names: frozenset[str] = frozenset()
) -> list[Item]:
    traces = [t.trace for t in all_turns]
    t9, any_system = check_t9(traces)
    t9.findings.append(f"a generation holds a system message: {any_system}")
    return [
        check_t4(traces),
        check_t5(all_turns),
        check_t6(all_turns),
        check_t8(all_turns),
        t9,
        *check_usage(all_turns),
        check_t13(all_turns, tool_names),
        check_t22(traces),
        *check_recommendations(all_turns),
    ]


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------


async def _check_server(langfuse: Any) -> Item:
    from langfuse.api.core.api_error import ApiError

    try:
        await langfuse.async_api.observations_v_2.get_many(fields="core", limit=1)
    except ApiError as exc:
        if exc.status_code == 404:
            return Item(
                "server",
                "fail",
                ["no v2 observations endpoint, so the server is older than v4"],
            )
        if exc.status_code in (401, 403):
            return Item(
                "server",
                "can't tell",
                ["Langfuse refused the keys; check the LANGFUSE_* keys in .env"],
            )
        raise
    return Item("server", "pass")


async def check(
    sent: Sent | None, session_id: str | None, tool_names: frozenset[str] = frozenset()
) -> dict[str, Any]:
    from metis.core.trace_processing import turns
    from metis.engine.extractor import (
        TracesNotReadyError,
        TraceWaitSettings,
        fetch_session,
        get_langfuse_client,
    )
    from metis.engine.extractor.langfuse import UnsupportedTraceError

    langfuse = get_langfuse_client()
    try:
        server = await _check_server(langfuse)
        if server.result != "pass":
            return {"items": [asdict(server)]}
        found: dict[str, list[Observation]] = {}
        diagnosis: str | None = None
        if sent is not None:
            found, rows_seen = await _find_marked_with_wait(langfuse, sent)
            diagnosis = missing_reason(found, rows_seen, sent.started_at)
            session_ids = sorted(
                {
                    r.session_id
                    for roots in found.values()
                    for r in roots
                    if r.session_id
                }
            )
        else:
            session_ids = [session_id or ""]

        settings = TraceWaitSettings.from_env(FETCH_TIMEOUT_SECONDS)
        sessions: dict[str, tuple[Trace, ...]] = {}
        fetch_failures: list[str] = []
        server_failures: list[str] = []
        root = Path.cwd()
        for sid in session_ids:
            try:
                grading_input = await fetch_session(
                    sid, langfuse, experiment_root=root, settings=settings
                )
            except TracesNotReadyError as exc:
                fetch_failures.append(f"session {sid}: {exc}")
            except UnsupportedTraceError as exc:
                server_failures.append(str(exc))
            else:
                sessions[sid] = grading_input.traces
    finally:
        await langfuse.aclose()

    if server_failures:
        server = Item("server", "fail", server_failures)
    all_turns = [turn for traces in sessions.values() for turn in turns(traces)]
    items = [server, *check_sent(sent, found, sessions)]
    if fetch_failures:
        items[1] = Item("T1", "fail", [*fetch_failures, *items[1].findings])
    items.extend(check_traces(all_turns, tool_names) if all_turns else [])
    return {
        "way": sent.way if sent else "session",
        "diagnosis": diagnosis,
        "sessions": session_ids,
        "send_errors": {
            name: c.send_errors
            for name, c in (sent.conversations.items() if sent else ())
            if c.send_errors
        },
        "items": [asdict(item) for item in items],
    }


def main(argv: list[str] | None = None) -> int:
    from metis.core.logging import configure_logging
    from metis.core.model_settings import load_env

    # The skill reads this script's stdout as JSON, so the engine's logs must go to
    # stderr. Without this call, structlog prints them to stdout.
    configure_logging()

    parser = argparse.ArgumentParser(
        description="Check a target's Langfuse traces for the check-eval-ready-observability skill."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    send_parser = commands.add_parser(
        "send", help="send the test conversations through a runner"
    )
    send_parser.add_argument("--specification", type=Path, required=True)
    send_parser.add_argument("--plan", type=Path, required=True)
    send_parser.add_argument("--out", type=Path, required=True)
    mark_parser = commands.add_parser(
        "mark", help="start a check whose messages are sent by hand"
    )
    mark_parser.add_argument("--plan", type=Path, required=True)
    mark_parser.add_argument("--out", type=Path, required=True)
    check_parser = commands.add_parser("check", help="check the traces and print JSON")
    source = check_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sent", type=Path)
    source.add_argument("--session")
    check_parser.add_argument(
        "--tool-name", action="append", default=[], help="a tool the code check found"
    )
    preflight_parser = commands.add_parser(
        "preflight", help="check everything the skill needs, and print JSON"
    )
    preflight_parser.add_argument("--app", type=Path, help="the target app's folder")
    args = parser.parse_args(argv)

    load_env()
    if args.command == "preflight":
        checks = asyncio.run(preflight(args.app))
        json.dump([asdict(c) for c in checks], sys.stdout, indent=2)
    elif args.command == "send":
        sent = asyncio.run(send(args.specification, args.plan, args.out))
        json.dump(asdict(sent), sys.stdout, indent=2)
    elif args.command == "mark":
        json.dump(asdict(mark(args.plan, args.out)), sys.stdout, indent=2)
    else:
        sent = Sent.load(args.sent) if args.sent else None
        report = asyncio.run(check(sent, args.session, frozenset(args.tool_name)))
        json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
