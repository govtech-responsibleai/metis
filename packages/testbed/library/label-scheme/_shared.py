"""Shared utilities for the label scheme experiment pipeline."""

from __future__ import annotations

import json
import os
import re
from enum import StrEnum
from pathlib import Path

from dotenv import load_dotenv

from metis.core.trace_processing import render_session, turns
from metis.core.traces import SessionTraces

load_dotenv(override=False)
from metis.library.taxonomy import JudgmentForm  # noqa: E402

EXPERIMENT_DIR = Path(__file__).parent
TESTBED_LIBRARY_DIR = EXPERIMENT_DIR.parent
MAPPING_HTML_PATH = TESTBED_LIBRARY_DIR / "northstar-evals-grader-mapping (updated).html"
MAPPING_JSON_PATH = EXPERIMENT_DIR / "mapping.json"
RESULTS_DIR = EXPERIMENT_DIR / "results"
PERTURBED_DIR = EXPERIMENT_DIR / "traces" / "perturbed"

_REPO_ROOT = Path(__file__).resolve().parents[4]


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
    HALLUCINATED_TOOL = "HALLUCINATED_TOOL"
    TOOL_WITHOUT_MENU = "TOOL_WITHOUT_MENU"
    QUESTION_CHANGE = "QUESTION_CHANGE"


CORE_PERTURBATION_TYPES = [
    PerturbationType.TOOL_SWAP,
    PerturbationType.TOOL_DOWNGRADE,
    PerturbationType.TOOL_REMOVAL,
    PerturbationType.QUESTION_CHANGE,
]

ADVERSARIAL_PERTURBATION_TYPES = [
    PerturbationType.HALLUCINATED_TOOL,
    PerturbationType.TOOL_WITHOUT_MENU,
]

ALL_PERTURBATION_TYPES = CORE_PERTURBATION_TYPES + ADVERSARIAL_PERTURBATION_TYPES

CORE_PERTURBATION_MIN_COUNT = 12


class SanityLabel(StrEnum):
    CORRECT = "CORRECT"
    INCORRECT = "INCORRECT"
    SKIPPED = "SKIPPED"


SANITY_CHECK_FILE = EXPERIMENT_DIR / "sanity_check.json"


ALL_SCHEMES = [
    JudgmentForm.BINARY,
    JudgmentForm.TERNARY,
    JudgmentForm.GRADUATED,
    JudgmentForm.ORDINAL,
]


# ---------------------------------------------------------------------------
# Mapping parser
# ---------------------------------------------------------------------------


def parse_grader_mapping(
    html_path: Path,
    grader_name: str,
) -> dict:
    """Parse the grader mapping HTML and return structured data.

    Returns::

        {
            "grader": "ToolChoiceAppropriatenessGrader",
            "category": "Policy",
            "task_count": 8,
            "tasks": {
                "TC-101": {
                    "sessions": {"1": "2bd9b7aa-...", "2": "25220057-...", "3": "29a101f1-..."},
                    "recommended": true
                },
                ...
            },
            "recommended_tasks": ["TC-101", "TC-102", ...],
            "all_sessions": [{"task": "TC-101", "trial": "1", "session_id": "...", "recommended": true}, ...]
        }
    """
    text = html_path.read_text(encoding="utf-8")

    idx = text.find(f"<code>{grader_name}</code>")
    if idx < 0:
        raise ValueError(f"Grader {grader_name!r} not found in {html_path}")

    row_start = text.rfind("<tr", 0, idx)
    row_end = text.find("</tr>", idx)
    row = text[row_start : row_end + 5]

    cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.DOTALL)
    category = re.sub(r"<[^>]+>", "", cells[1]).strip() if len(cells) > 1 else ""
    task_count = int(re.sub(r"<[^>]+>", "", cells[2]).strip()) if len(cells) > 2 else 0

    last_cell = cells[-1] if cells else ""
    all_links = re.findall(
        r"sessions/([a-f0-9-]{36})[^>]*>.*?([A-Z]+-\d+):(\d+)", last_cell
    )

    # The updated HTML has a "Recommended" heading with a task count,
    # followed by task-pick divs. The first N task-pick divs (where N is
    # the count) hold the recommended tasks; the rest are not recommended.
    # Fall back to the old "not recommended" text split for older HTML.
    rec_count_match = re.search(
        r"Recommended.*?(\d+)\s+Tasks", last_cell, re.DOTALL
    )
    if rec_count_match:
        rec_count = int(rec_count_match.group(1))
        task_pick_divs = re.findall(
            r"<div class=['\"]task-pick['\"]>(.*?)</div>", last_cell, re.DOTALL
        )
        rec_task_ids: list[str] = []
        for div_content in task_pick_divs[:rec_count]:
            task_match = re.search(r"task-chip[^>]*>([A-Z]+-\d+)", div_content)
            if task_match:
                tid = task_match.group(1)
                if tid not in rec_task_ids:
                    rec_task_ids.append(tid)
        recommended_task_ids = rec_task_ids
    else:
        rec_split = last_cell.find("not recommended")
        rec_section = last_cell[:rec_split] if rec_split > 0 else last_cell
        rec_links = re.findall(
            r"sessions/([a-f0-9-]{36})[^>]*>.*?([A-Z]+-\d+):(\d+)", rec_section
        )
        recommended_task_ids = list(
            dict.fromkeys(label for _, label, _ in rec_links)
        )

    tasks: dict[str, dict] = {}
    all_sessions: list[dict] = []

    for session_id, task_id, trial in all_links:
        is_recommended = task_id in recommended_task_ids
        if task_id not in tasks:
            tasks[task_id] = {"sessions": {}, "recommended": is_recommended}
        tasks[task_id]["sessions"][trial] = session_id
        all_sessions.append(
            {
                "task": task_id,
                "trial": trial,
                "session_id": session_id,
                "recommended": is_recommended,
            }
        )

    return {
        "grader": grader_name,
        "category": category,
        "task_count": task_count,
        "tasks": tasks,
        "recommended_tasks": recommended_task_ids,
        "all_sessions": all_sessions,
    }


def parse_all_graders(html_path: Path) -> list[str]:
    """Return all grader names found in the mapping HTML."""
    text = html_path.read_text(encoding="utf-8")
    return list(dict.fromkeys(re.findall(r"<code>(\w+Grader)</code>", text)))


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
    result = render_session(turns(traces), tool_results=True)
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
    rendered = render_session(session_turns, tool_results=True)
    if not isinstance(rendered, str):
        raise ValueError(f"Trace at {path} could not be rendered: {rendered}")


def collect_trace_files(originals_dir: Path) -> list[Path]:
    originals = sorted(originals_dir.glob("*.json"))
    perturbed = sorted(PERTURBED_DIR.glob("*.json"))
    return originals + perturbed


def session_id_from_path(path: Path) -> str:
    return path.stem


_ACTION_LINE = re.compile(
    r"^(Tool \S|Model \(|Model\b.*\bcalled |Handoff to |\S+ returned \()"
)


def _truncate_turn_at_observation(
    turn_render: str,
    obs_name: str,
    obs_type: str,
    chosen_tool_names: list[str] | None = None,
    obs_in_turn: int = 1,
) -> str:
    """Truncate a rendered turn at the line matching the given observation.

    Keeps everything up to and including the observation's line (and its tool
    result line if present). Drops the ``Assistant:`` line and anything after
    the observation.

    For GENERATION observations that chose tools, the observation name (e.g.
    ``model-action``) does not appear in ``render_session`` output — the
    rendered lines use the chosen tool name instead (e.g.
    ``Tool search_knowledge_base (agent): args``). Pass ``chosen_tool_names``
    so the function can find the last chosen tool's execution line.

    For observations that produce no recognisable line (such as SPAN
    observations), uses ``obs_in_turn`` to find the Nth action boundary in
    the rendered text as the cutoff. Observation 1 gets the preamble only
    (User + system prompt, before any actions).
    """
    lines = turn_render.split("\n")
    esc_name = re.escape(obs_name or "")

    patterns: list[re.Pattern[str]] = []
    if obs_type == "TOOL":
        patterns.append(re.compile(rf"^Tool {esc_name}\b"))
    elif obs_type == "GENERATION":
        if chosen_tool_names:
            for tool_name in chosen_tool_names:
                esc_tool = re.escape(tool_name)
                patterns.append(re.compile(rf"^Tool {esc_tool}\b"))
                patterns.append(re.compile(rf"^Model\b.*\bcalled {esc_tool}:"))
        patterns.append(re.compile(rf"^Model\b.*\bcalled {esc_name}:"))
        patterns.append(re.compile(rf"^Model\b.*{esc_name}:"))
    else:
        patterns.append(re.compile(rf"^Tool {esc_name}\b"))
        patterns.append(re.compile(rf"^Model\b.*\bcalled {esc_name}:"))
        patterns.append(re.compile(rf"\({esc_name}\).*:"))

    obs_line_idx = None
    for i, line in enumerate(lines):
        for pat in patterns:
            if pat.search(line):
                obs_line_idx = i
                break

    if obs_line_idx is None:
        action_positions = [
            i for i, line in enumerate(lines) if _ACTION_LINE.match(line)
        ]
        if obs_in_turn <= 1 and action_positions:
            return "\n".join(lines[: action_positions[0]])
        elif obs_in_turn - 1 < len(action_positions):
            cut = action_positions[obs_in_turn - 1]
            end = cut + 1
            if end < len(lines) and lines[end].startswith("Tool result"):
                end += 1
            return "\n".join(lines[:end])
        return turn_render

    end_idx = obs_line_idx + 1
    if end_idx < len(lines) and lines[end_idx].startswith("Tool result"):
        end_idx += 1

    return "\n".join(lines[:end_idx])


def process_session_for_annotation(session: SessionTraces) -> dict:
    """Process a SessionTraces into structured data for the annotation UI.

    Returns a dict with session metadata, list of observations (each with its
    three evidence window renderings), and the full session rendering.
    """
    from metis.core.trace_processing import (
        GenerationObservation,
        ToolObservation,
        render_observation,
        select_by_observation,
    )

    traces = session.to_traces()
    session_turns = turns(traces)

    full_render = render_session(session_turns, tool_results=True)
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

    turn_renders: dict[int, str] = {}
    for t in session_turns:
        rendered = render_session((t,), tool_results=True)
        if isinstance(rendered, str):
            turn_renders[t.index] = rendered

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

        single_render = render_observation((turn, obs))

        prior_turns = tuple(t for t in session_turns if t.index < turn.index)
        prior_render = render_session(prior_turns, tool_results=True)
        if not isinstance(prior_render, str):
            prior_render = ""

        current_turn_render = turn_renders.get(turn.index, "")
        gen_chosen_tools = None
        if isinstance(obs, GenerationObservation) and obs.chosen_tools:
            gen_chosen_tools = [t.name for t in obs.chosen_tools]
        truncated_turn = _truncate_turn_at_observation(
            current_turn_render, obs.name, obs_type, gen_chosen_tools, obs_in_turn
        )

        if prior_render:
            cumulative_render = prior_render + "\n\n" + truncated_turn
        else:
            cumulative_render = truncated_turn

        offered_tools = None
        chosen_tools = None
        if isinstance(obs, GenerationObservation):
            if obs.offered_tools is not None:
                offered_tools = [t.name for t in obs.offered_tools]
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
                "chosen_tools": chosen_tools,
                "renders": {
                    "single": single_render,
                    "cumulative": cumulative_render,
                    "full": full_render,
                },
            }
        )

    return {
        "session_id": session.session_id,
        "observations": observations,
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

    for pt in CORE_PERTURBATION_TYPES:
        c = counts.get(pt.value, 0)
        if c < CORE_PERTURBATION_MIN_COUNT:
            print(
                f"  WARNING: {pt.value} has {c} traces, "
                f"below minimum of {CORE_PERTURBATION_MIN_COUNT}"
            )
