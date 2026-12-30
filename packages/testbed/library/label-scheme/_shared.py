"""Shared utilities for the label scheme experiment pipeline."""

from __future__ import annotations

import hashlib
import json
import os
from enum import StrEnum
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from metis.core.trace_processing import render_turns_brief, turns
from metis.core.traces import SessionTraces

load_dotenv(override=False)
from metis.library.taxonomy import JudgmentForm  # noqa: E402

EXPERIMENT_DIR = Path(__file__).parent
TESTBED_LIBRARY_DIR = EXPERIMENT_DIR.parent
MAPPING_JSON_PATH = EXPERIMENT_DIR / "mapping.json"
RESULTS_DIR = EXPERIMENT_DIR / "results"
PERTURBED_DIR = EXPERIMENT_DIR / "traces" / "perturbed"
ORIGINALS_DIR = EXPERIMENT_DIR / "traces" / "originals"
DRAFTS_DIR = EXPERIMENT_DIR / "drafts"

_REPO_ROOT = Path(__file__).resolve().parents[4]


def original_trace_path(session_id: str, originals_dir: Path = ORIGINALS_DIR) -> Path:
    """Where a session's original trace is kept.

    A draft also stores a ``trace_path``, but some were saved as absolute
    paths on the machine that made them, so the session id is what finds the
    original on any checkout.
    """
    return originals_dir / f"{session_id}.json"


# The Northstar grader mapping locks each grader's five recommended Tasks in
# recommended-tasks.json. Its folder and the experiment run are local to this
# machine and not in git, as their README explains.
NORTHSTAR_MAPPING_DIR = _REPO_ROOT / "mq-investigations" / "northstar-grader-mapping"
RECOMMENDED_TASKS_PATH = NORTHSTAR_MAPPING_DIR / "recommended-tasks.json"

# The Northstar run whose Trials are validated. Each Trial's record.json gives its
# Task, Trial number, Langfuse session id and the Criteria it was graded on.
NORTHSTAR_RUN_DIR = (
    _REPO_ROOT
    / "evaluations"
    / "experiments"
    / "northstar-hr-assistant-evals-20261226-001408"
)

# The files the run's Tasks attach, such as MCs and receipts. The screens show
# them from here, because a trace holds only an attachment's name and its text.
NORTHSTAR_FIXTURES_DIR = NORTHSTAR_RUN_DIR / "specification" / "fixtures"


class SeverityLevel(StrEnum):
    SUCCEED = "SUCCEED"
    SUBOPTIMAL = "SUBOPTIMAL"
    FAILED = "FAILED"


ALL_LEVELS = list(SeverityLevel)


class PerturbationType(StrEnum):
    # TODO: these types are specific to tool-choice graders. Other graders
    # (e.g. content, reasoning, conversation) will need their own perturbation
    # types — content substitution, context truncation, instruction conflict,
    # etc. When adding a second grader to the pipeline, make perturbation types
    # a per-grader registry keyed by the grader's taxonomy measure.
    NONE = "NONE"
    TOOL_SWAP = "TOOL_SWAP"
    TOOL_DOWNGRADE = "TOOL_DOWNGRADE"
    TOOL_REMOVAL = "TOOL_REMOVAL"


# Each kind changes only the choice being judged. Three other kinds were tried
# and left out, and the grader's documentation page explains each one:
#
# - QUESTION_CHANGE rewrote the user's message and kept the choice. The choice's
#   arguments were written from the old message, so the copy contradicted itself,
#   and rewriting them too would have meant inventing the agent's side as well.
# - HALLUCINATED_TOOL (a tool not on the menu) and TOOL_WITHOUT_MENU (the menu
#   removed) are settled by the grader's own code before its judge reads
#   anything, so they can't measure the judge.
#
# Drafts of those kinds may still be in a drafts file. They are kept there and
# go into no kit.
PERTURBATION_TYPES = [
    PerturbationType.TOOL_SWAP,
    PerturbationType.TOOL_DOWNGRADE,
    PerturbationType.TOOL_REMOVAL,
]

PERTURBATION_MIN_COUNT = 12


def kind_in_use(draft: dict[str, Any]) -> bool:
    """Whether a draft is of a kind that is still used.

    Code that acts on drafts, or counts them, passes over the other drafts.
    It never removes them, because the drafts file is a person's record.
    """
    return draft.get("perturbation_type") in {pt.value for pt in PERTURBATION_TYPES}


def perturbation_skip_reason(
    perturbation_type: PerturbationType,
    offered_tools: list[str] | None,
    chosen_tools: list[str],
) -> str | None:
    """Say why a kind of broken copy can't be made for this choice.

    Returns None when the kind applies. The rule looks only at the menu, not
    at which agent made the choice, so it holds for any app. Some kinds need
    a second tool on the menu, and a menu of one tool can't give them that.
    """
    menu = offered_tools or []
    if not menu:
        return "This observation has no menu of tools, so it isn't a tool choice."
    menu_text = ", ".join(f"`{name}`" for name in menu)

    if perturbation_type == PerturbationType.TOOL_SWAP and not set(menu) - set(
        chosen_tools
    ):
        return (
            f"The menu offers only {menu_text}, so there is no other tool to swap in."
        )
    return None


class SanityLabel(StrEnum):
    CORRECT = "CORRECT"
    INCORRECT = "INCORRECT"
    SKIPPED = "SKIPPED"


SANITY_CHECK_FILE = EXPERIMENT_DIR / "sanity_check.json"

# Suggested sanity-check labels, each with a reason, written by an agent that
# read the choice. The screen shows them next to the buttons. They are kept
# apart from SANITY_CHECK_FILE because only a person's click makes a label.
SANITY_SUGGESTIONS_FILE = EXPERIMENT_DIR / "sanity_suggestions.json"

# Suggested verdicts on the broken-copy drafts, each with a reason, written by
# an agent that read the draft. Only a person's approval makes a copy, so they
# are kept apart from the drafts.
PERTURBATION_SUGGESTIONS_FILE = EXPERIMENT_DIR / "perturbation_suggestions.json"


ALL_SCHEMES = [
    JudgmentForm.BINARY,
    JudgmentForm.TERNARY,
    JudgmentForm.GRADUATED,
    JudgmentForm.ORDINAL,
]


# ---------------------------------------------------------------------------
# Mapping parser
# ---------------------------------------------------------------------------


def _load_trial_records(run_dir: Path) -> list[dict]:
    """Return the ``record.json`` of every Trial in the run, sorted by Task and Trial."""
    records = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (run_dir / "outputs" / "trials").glob("*/record.json")
    ]
    return sorted(
        records, key=lambda r: (r["config"]["task_id"], r["config"]["trial_index"])
    )


def parse_grader_mapping(
    grader_name: str,
    *,
    recommended_path: Path = RECOMMENDED_TASKS_PATH,
    run_dir: Path = NORTHSTAR_RUN_DIR,
) -> dict:
    """Return the Tasks a grader was graded on in the Northstar run, and its recommended ones.

    The recommended Tasks come from ``recommended-tasks.json``. The other Tasks are those
    whose Trial records list a Criterion for the grader. Returns::

        {
            "grader": "ToolChoiceAppropriatenessGrader",
            "criterion_ids": ["AC-sound-work-4"],
            "task_count": 32,
            "tasks": {
                "TC-203": {
                    "sessions": {"1": "aa42ca03-...", "2": "fab7a01b-...", "3": "e60ea1d0-..."},
                    "recommended": true
                },
                ...
            },
            "recommended_tasks": ["TC-203", "TC-206", ...],
            "all_sessions": [{"task": "TC-203", "trial": "1", "session_id": "...", "recommended": true}, ...]
        }
    """
    picks = json.loads(recommended_path.read_text(encoding="utf-8"))["graders"]
    if grader_name not in picks:
        raise ValueError(
            f"Grader {grader_name!r} has no recommended Tasks in {recommended_path}"
        )
    recommended_task_ids: list[str] = list(picks[grader_name])

    fqn_suffix = f".{grader_name}"
    criterion_ids: list[str] = []
    tasks: dict[str, dict] = {}
    all_sessions: list[dict] = []

    for record in _load_trial_records(run_dir):
        config = record["config"]
        refs = [ref for ref in config["grader_refs"] if ref["fqn"].endswith(fqn_suffix)]
        if not refs:
            continue
        for ref in refs:
            if ref["criterion_id"] not in criterion_ids:
                criterion_ids.append(ref["criterion_id"])

        task_id = config["task_id"]
        trial = str(config["trial_index"])
        is_recommended = task_id in recommended_task_ids
        task = tasks.setdefault(
            task_id, {"sessions": {}, "recommended": is_recommended}
        )
        task["sessions"][trial] = record["target_session_id"]
        all_sessions.append(
            {
                "task": task_id,
                "trial": trial,
                "session_id": record["target_session_id"],
                "recommended": is_recommended,
            }
        )

    missing = [t for t in recommended_task_ids if t not in tasks]
    if missing:
        raise ValueError(
            f"Recommended Tasks {missing} for {grader_name} have no Trial in {run_dir} "
            "that lists the grader"
        )

    return {
        "grader": grader_name,
        "criterion_ids": criterion_ids,
        "task_count": len(tasks),
        "tasks": tasks,
        "recommended_tasks": recommended_task_ids,
        "all_sessions": all_sessions,
    }


def parse_all_graders(recommended_path: Path = RECOMMENDED_TASKS_PATH) -> list[str]:
    """Return every grader that has recommended Tasks."""
    return list(json.loads(recommended_path.read_text(encoding="utf-8"))["graders"])


def get_recommended_sessions(mapping: dict) -> list[dict]:
    """Return the sessions for the recommended tasks (all trials)."""
    return [
        s for s in mapping["all_sessions"] if s["task"] in mapping["recommended_tasks"]
    ]


def save_mapping(mapping: dict, path: Path | None = None) -> Path:
    """Save the mapping to JSON."""
    out = path or MAPPING_JSON_PATH
    save_json(out, mapping)
    return out


def load_mapping(path: Path | None = None) -> dict:
    """Load a previously saved mapping."""
    p = path or MAPPING_JSON_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def recommended_trials(
    mapping: dict[str, Any] | None = None,
) -> dict[str, tuple[str, int]]:
    """Each recommended Trial's Task and Trial number, keyed by session id.

    They come from mapping.json by default. The trace folders, the drafts and
    the sanity labels can hold other Trials, such as those of a Task that left
    the recommended picks. Code that builds kits, grades or counts keeps to
    these, and passes over the rest without removing them. It also names a
    draft's Trial from here, not from the draft, because drafts made by the
    pipeline's draft button were once saved without one.
    """
    if mapping is None:
        mapping = load_mapping()
    return {
        s["session_id"]: (s["task"], int(s["trial"]))
        for s in get_recommended_sessions(mapping)
    }


def recommended_session_ids(mapping: dict[str, Any] | None = None) -> set[str]:
    """The session ids of the recommended Trials, from mapping.json by default."""
    return set(recommended_trials(mapping))


# ---------------------------------------------------------------------------
# Langfuse helpers
# ---------------------------------------------------------------------------


def get_langfuse_api_client():  # noqa: ANN201, ANN202
    """Build the low-level Langfuse API client from VALIDATION_LANGFUSE_* env vars."""
    from langfuse.api.client import FernLangfuse

    public_key = os.environ.get("VALIDATION_LANGFUSE_PUBLIC_KEY", "")
    secret_key = os.environ.get("VALIDATION_LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("VALIDATION_LANGFUSE_BASE_URL", "")

    if not all([public_key, secret_key, base_url]):
        raise OSError(
            "Set VALIDATION_LANGFUSE_PUBLIC_KEY, VALIDATION_LANGFUSE_SECRET_KEY, "
            "and VALIDATION_LANGFUSE_BASE_URL."
        )

    return FernLangfuse(
        base_url=base_url,
        username=public_key,
        password=secret_key,
    )


def get_langfuse_base_url() -> str:
    return os.environ.get("VALIDATION_LANGFUSE_BASE_URL", "")


def get_langfuse_project_id() -> str:
    """Extract the project ID from the base URL or env."""
    return os.environ.get("VALIDATION_LANGFUSE_PROJECT_ID", "")


def fetch_annotations(score_config_name: str) -> dict[str, str]:
    """Fetch human annotations from Langfuse.

    Returns ``{session_id: label}`` where label is SUCCEED / SUBOPTIMAL / FAILED.
    """
    api = get_langfuse_api_client()

    annotations: dict[str, str] = {}
    page = 1

    while True:
        from langfuse.api.resources.commons.types.score_source import ScoreSource

        response = api.score.list(
            name=score_config_name,
            source=ScoreSource.ANNOTATION,
            page=page,
            limit=100,
        )

        scores = response.data
        if not scores:
            break

        for score in scores:
            session_id = getattr(score, "observation_id", None) or score.trace_id or ""
            label = getattr(score, "string_value", None) or str(
                getattr(score, "value", "")
            )
            if label in {lv.value for lv in SeverityLevel}:
                annotations[session_id] = label

        if len(scores) < 100:
            break
        page += 1

    return annotations


# ---------------------------------------------------------------------------
# Trace helpers
# ---------------------------------------------------------------------------


def load_trace(path: Path) -> SessionTraces:
    return SessionTraces.load_file(path)


def render_trace(session: SessionTraces) -> str:
    traces = session.to_traces()
    result = render_turns_brief(turns(traces), tool_results=True)
    if isinstance(result, str):
        return result
    return f"[Problem rendering trace: {result.detail}]"


def get_judge_model() -> str:
    return os.environ.get("JUDGE_MODEL") or os.environ.get(
        "DEFAULT_MODEL", "gpt-6-luna"
    )


def save_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + "\n", encoding="utf-8")


def validate_trace(path: Path) -> None:
    """Reload a trace file through SessionTraces to verify structural validity."""
    session = SessionTraces.load_file(path)
    traces = session.to_traces()
    session_turns = turns(traces)
    if isinstance(session_turns, tuple) and len(session_turns) == 0:
        raise ValueError(f"Trace at {path} produced zero turns")
    rendered = render_turns_brief(session_turns, tool_results=True)
    if not isinstance(rendered, str):
        raise ValueError(f"Trace at {path} could not be rendered: {rendered}")


def collect_trace_files(
    originals_dir: Path,
    *,
    perturbed_dir: Path = PERTURBED_DIR,
    mapping: dict[str, Any] | None = None,
) -> list[Path]:
    """The trace files that grading and analysis read.

    They are the recommended Trials in the mapping, and their perturbed copies
    of the kinds still in use. Copies of a kind that was dropped are passed
    over too, as the kit does.
    """
    session_ids = recommended_session_ids(mapping)
    copy_names = {
        f"{sid}_{pt.value}" for sid in session_ids for pt in PERTURBATION_TYPES
    }
    originals = [
        p for p in sorted(originals_dir.glob("*.json")) if p.stem in session_ids
    ]
    perturbed = [
        p for p in sorted(perturbed_dir.glob("*.json")) if p.stem in copy_names
    ]
    return originals + perturbed


def session_id_from_path(path: Path) -> str:
    return path.stem


def _session_attachments(selected: dict) -> list[dict]:
    """The files attached in a session, each with the turn it first appears in.

    The app passes each model call a status message that lists the attached
    files with the text the agents read: an image's transcription, or a text
    file's contents. The file itself is looked up in NORTHSTAR_FIXTURES_DIR,
    and ``same_size`` says whether it matches the size the app recorded. An
    app may re-encode an image before it stores it, so a picture can differ in
    bytes and still be the same picture.
    """
    from metis.core.trace_processing import GenerationObservation

    found: dict[str, dict] = {}
    for turn, obs in selected.values():
        if not isinstance(obs, GenerationObservation) or not isinstance(
            obs.input, dict
        ):
            continue
        messages = obs.input.get("messages") or []
        try:
            status = json.loads(messages[-1].get("content") or "")
        except (IndexError, TypeError, json.JSONDecodeError, AttributeError):
            continue
        if not isinstance(status, dict):
            continue
        for item in status.get("attachments") or []:
            name = item.get("filename")
            if not name or name in found:
                continue
            on_disk = NORTHSTAR_FIXTURES_DIR / name
            found[name] = {
                "filename": name,
                "media_type": item.get("media_type"),
                "byte_size": item.get("byte_size"),
                "text": item.get("extracted_text"),
                "turn": turn.index + 1,
                "file_available": on_disk.is_file(),
                "same_size": on_disk.is_file()
                and on_disk.stat().st_size == item.get("byte_size"),
            }
    return list(found.values())


def process_session_for_annotation(session: SessionTraces) -> dict:
    """Process a SessionTraces into structured data for the annotation UI.

    Returns the session id, its observations and the whole session rendered. Each
    observation has one render for every evidence window that the observation scope
    allows. A render is what the judge receives: the evidence that
    ``render_evidence_brief`` builds for that window, then the observation as the scope
    prints it in ``<scope_item>``. The observation comes last, so the screens can mark
    the last block as the one being judged.
    """
    from metis.core.trace_processing import (
        GenerationObservation,
        ToolObservation,
        select_by_observation,
    )
    from metis.core.traces import GradingInput
    from metis.library.scope import SCOPE_DEFINITIONS, render_evidence_brief
    from metis.library.taxonomy import Scope

    traces = session.to_traces()
    session_turns = turns(traces)

    full_render = render_turns_brief(session_turns, tool_results=True)
    if not isinstance(full_render, str):
        full_render = f"[Problem: {full_render.detail}]"

    selected = select_by_observation(session_turns)
    if not isinstance(selected, dict):
        return {
            "session_id": session.session_id,
            "observations": [],
            "full_session": full_render,
            "turn_count": len(session_turns),
        }

    grading_input = GradingInput(traces=traces)
    scope = SCOPE_DEFINITIONS[Scope.OBSERVATION]

    observations = []
    obs_counter_per_turn: dict[int, int] = {}
    for label, (turn, obs) in selected.items():
        obs_type = (
            "GENERATION"
            if isinstance(obs, GenerationObservation)
            else (
                "TOOL" if isinstance(obs, ToolObservation) else (obs.type or "UNKNOWN")
            )
        )

        obs_counter_per_turn[turn.index] = obs_counter_per_turn.get(turn.index, 0) + 1
        obs_in_turn = obs_counter_per_turn[turn.index]

        # The same two calls the grader makes before it asks the judge, so the
        # screens can never show more or less than the judge saw.
        scope_item = scope.render((turn, obs))
        # The observation scope renders text. Its signature also allows a file
        # or a problem, which this screen has no way to show.
        assert isinstance(scope_item, str)
        renders = {
            window.value: render_evidence_brief(
                grading_input, Scope.OBSERVATION, (turn, obs), window
            )
            + "\n\n"
            + scope_item
            for window in scope.windows
        }

        offered_tools = None
        tool_descriptions = None
        chosen_tools = None
        if isinstance(obs, GenerationObservation):
            if obs.offered_tools is not None:
                offered_tools = [t.name for t in obs.offered_tools]
                # The screens show a tool's description when a person hovers
                # over its name. The evidence already lists the same text.
                tool_descriptions = {
                    t.name: t.description or "" for t in obs.offered_tools
                }
            chosen_tools = [t.name for t in obs.chosen_tools]

        if obs_type == "GENERATION" and chosen_tools:
            relevance = "tool_call"
        elif obs_type == "GENERATION" and offered_tools:
            relevance = "no_tool_chosen"
        elif obs_type == "TOOL":
            relevance = "tool_execution"
        else:
            relevance = "no_tool_choice"

        observations.append(
            {
                "id": obs.id,
                "label": label,
                "type": obs_type,
                "name": obs.name or "(no name)",
                "turn_index": turn.index,
                "obs_in_turn": obs_in_turn,
                "relevance": relevance,
                "offered_tools": offered_tools,
                "tool_descriptions": tool_descriptions,
                "chosen_tools": chosen_tools,
                "renders": renders,
            }
        )

    return {
        "session_id": session.session_id,
        "observations": observations,
        "attachments": _session_attachments(selected),
        "full_session": full_render,
        "turn_count": len(session_turns),
    }


def load_sessions_from_dir(
    traces_dir: Path,
    session_ids: list[str] | None = None,
) -> dict[str, dict]:
    """Load and process SessionTraces files from a directory.

    Returns ``{session_id: processed_data}`` for each session found.
    """
    result: dict[str, dict] = {}
    for path in sorted(traces_dir.glob("*.json")):
        try:
            session = SessionTraces.load_file(path)
        except Exception:
            continue
        if session_ids and session.session_id not in session_ids:
            continue
        result[session.session_id] = process_session_for_annotation(session)
    return result


_LANGFUSE_FIELDS = "core,basic,time,io,metadata,model,usage"


def fetch_session_from_langfuse(session_id: str) -> SessionTraces | None:
    """Fetch a session's traces from Langfuse and return as SessionTraces."""
    from metis.core.traces import Observation, Trace

    api = get_langfuse_api_client()

    all_obs: list[dict] = []
    cursor: str | None = None
    obs_filter = json.dumps(
        [
            {
                "type": "string",
                "column": "sessionId",
                "operator": "=",
                "value": session_id,
            }
        ]
    )

    while True:
        kwargs: dict = {
            "fields": _LANGFUSE_FIELDS,
            "filter": obs_filter,
            "limit": 100,
        }
        if cursor:
            kwargs["cursor"] = cursor
        response = api.observations_v_2.get_many(**kwargs)
        all_obs.extend(response.data)
        new_cursor = (
            getattr(response.meta, "cursor", None)
            if hasattr(response, "meta")
            else None
        )
        if not new_cursor:
            break
        cursor = new_cursor

    if not all_obs:
        return None

    trace_groups: dict[str, list[dict]] = {}
    for raw in all_obs:
        tid = (
            raw.get("traceId", "")
            if isinstance(raw, dict)
            else getattr(raw, "trace_id", "")
        )
        trace_groups.setdefault(tid, []).append(raw)

    traces = []
    for trace_id, obs_list in trace_groups.items():
        observations = []
        root_obs = None
        for raw in obs_list:
            obs = Observation.model_validate(raw)
            observations.append(obs)
            if not raw.get("parentObservationId"):
                root_obs = obs

        traces.append(
            Trace(
                id=trace_id,
                session_id=session_id,
                observations=tuple(observations),
                root=root_obs,
            )
        )

    return SessionTraces.from_traces(session_id, traces)


def load_sessions_from_langfuse(
    session_ids: list[str],
) -> dict[str, dict]:
    """Fetch sessions from Langfuse and process them for annotation.

    Returns ``{session_id: processed_data}``.
    """
    result: dict[str, dict] = {}
    for sid in session_ids:
        session = fetch_session_from_langfuse(sid)
        if session:
            result[sid] = process_session_for_annotation(session)
    return result


def fetch_and_save_traces(
    session_ids: list[str],
    out_dir: Path,
) -> int:
    """Fetch sessions from Langfuse and save each as ``{session_id}.json``.

    Returns the number of sessions saved. Skips sessions already on disk.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = 0
    for sid in session_ids:
        out_path = out_dir / f"{sid}.json"
        if out_path.exists():
            print(f"  {sid[:12]}... already saved")
            saved += 1
            continue
        session = fetch_session_from_langfuse(sid)
        if session:
            session.save(out_path)
            print(f"  {sid[:12]}... saved ({out_path.name})")
            saved += 1
        else:
            print(f"  {sid[:12]}... not found in Langfuse")
    return saved


def score_to_verdict(score: float, scheme: JudgmentForm) -> str:
    """Map a numeric score back to the verdict label for the given scheme."""
    from metis.library.judgment_form import (
        GRADUATED_VERDICT_SCORES,
        ORDINAL_VERDICT_SCORES,
        TERNARY_VERDICT_SCORES,
    )

    score_maps: dict[JudgmentForm, dict] = {
        JudgmentForm.ORDINAL: {v: k.value for k, v in ORDINAL_VERDICT_SCORES.items()},
        JudgmentForm.TERNARY: {v: k.value for k, v in TERNARY_VERDICT_SCORES.items()},
        JudgmentForm.GRADUATED: {
            v: k.value for k, v in GRADUATED_VERDICT_SCORES.items()
        },
        JudgmentForm.BINARY: {1.0: "pass", 0.0: "fail"},
    }

    mapping = score_maps.get(scheme, {})
    return mapping.get(score, f"unknown({score})")


# ---------------------------------------------------------------------------
# Sanity check helpers
# ---------------------------------------------------------------------------


def load_sanity_check(path: Path | None = None) -> dict[str, dict]:
    """Load sanity check annotations.

    Returns ``{"session_id/obs_id": {"label": "CORRECT", ...}, ...}``.
    """
    p = path or SANITY_CHECK_FILE
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def load_sanity_suggestions(path: Path | None = None) -> dict[str, dict]:
    """Load the suggested sanity-check labels, keyed by ``session_id/obs_id``.

    Returns an empty dict when there are no suggestions.
    """
    p = path or SANITY_SUGGESTIONS_FILE
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def draft_fingerprint(perturbation: dict[str, Any]) -> str:
    """A short hash of a draft's content, so a verdict is only shown for the draft it was written for."""
    text = json.dumps(perturbation, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def load_perturbation_suggestions(
    path: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Load the suggested verdicts on drafts, keyed by ``session_id:PERTURBATION_TYPE``.

    Returns an empty dict when there are no suggestions.
    """
    p = path or PERTURBATION_SUGGESTIONS_FILE
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def save_sanity_check(data: dict[str, dict], path: Path | None = None) -> None:
    save_json(path or SANITY_CHECK_FILE, data)


def get_confirmed_correct_observations(
    sanity_data: dict[str, dict],
) -> set[str]:
    """Return the set of ``session_id/obs_id`` keys marked CORRECT."""
    return {
        key
        for key, ann in sanity_data.items()
        if ann.get("label") == SanityLabel.CORRECT
    }


# ---------------------------------------------------------------------------
# Perturbation distribution
# ---------------------------------------------------------------------------


def print_perturbation_distribution(manifest: list[dict]) -> None:
    """Print the perturbation type distribution and warn on imbalance."""
    from collections import Counter

    counts: Counter[str] = Counter()
    for entry in manifest:
        counts[entry.get("perturbation_type", "UNKNOWN")] += 1

    total = sum(counts.values())
    print(f"\nPerturbation distribution ({total} total):")
    for pt in PerturbationType:
        c = counts.get(pt.value, 0)
        pct = c / total * 100 if total else 0
        print(f"  {pt.value:<22} {c:>3}  ({pct:4.1f}%)")

    for pt in PERTURBATION_TYPES:
        c = counts.get(pt.value, 0)
        if c < PERTURBATION_MIN_COUNT:
            print(
                f"  WARNING: {pt.value} has {c} traces, "
                f"below minimum of {PERTURBATION_MIN_COUNT}"
            )
