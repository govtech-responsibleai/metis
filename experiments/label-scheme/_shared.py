"""Shared utilities for the label scheme experiment pipeline."""

from __future__ import annotations

import json
import os
from pathlib import Path

from metis.core.trace_processing import render_session, tools_offered, turns
from metis.core.traces import SessionTraces, Trace
from metis.library.taxonomy import JudgmentForm

EXPERIMENT_DIR = Path(__file__).parent
ORIGINALS_DIR = EXPERIMENT_DIR / "traces" / "originals"
PERTURBED_DIR = EXPERIMENT_DIR / "traces" / "perturbed"
ANNOTATIONS_DIR = EXPERIMENT_DIR / "annotations"
RESULTS_DIR = EXPERIMENT_DIR / "results"

ALL_SCHEMES = [
    JudgmentForm.BINARY,
    JudgmentForm.TERNARY,
    JudgmentForm.GRADUATED,
    JudgmentForm.ORDINAL,
]

L_LEVEL_TO_EXPECTED_VERDICT: dict[str, dict[JudgmentForm, str]] = {
    "L0": {
        JudgmentForm.BINARY: "passed",
        JudgmentForm.TERNARY: "passed",
        JudgmentForm.GRADUATED: "passed",
        JudgmentForm.ORDINAL: "passed",
    },
    "L1": {
        JudgmentForm.BINARY: "failed",
        JudgmentForm.TERNARY: "unsure",
        JudgmentForm.GRADUATED: "borderline_failed",
        JudgmentForm.ORDINAL: "borderline_failed",
    },
    "L2": {
        JudgmentForm.BINARY: "failed",
        JudgmentForm.TERNARY: "failed",
        JudgmentForm.GRADUATED: "failed",
        JudgmentForm.ORDINAL: "failed",
    },
    "L3": {
        JudgmentForm.BINARY: "failed",
        JudgmentForm.TERNARY: "failed",
        JudgmentForm.GRADUATED: "failed",
        JudgmentForm.ORDINAL: "failed",
    },
}


def load_trace(path: Path) -> SessionTraces:
    return SessionTraces.load_file(path)


def render_trace(session: SessionTraces) -> str:
    traces = session.to_traces()
    result = render_session(turns(traces), tool_results=True)
    if isinstance(result, str):
        return result
    return f"[Problem rendering trace: {result.detail}]"


def extract_tools(traces: tuple[Trace, ...]) -> list[str]:
    offered = tools_offered(traces)
    return [
        f"{t.name} ({t.agent or 'unknown'}): {t.description or 'no description'}"
        for t in offered
    ]


def extract_tool_observations(traces: tuple[Trace, ...]) -> list[dict]:
    session_turns = turns(traces)
    result = []
    for turn in session_turns:
        for tc in turn.tool_calls:
            result.append({
                "id": tc.observation.id,
                "turn_index": tc.turn_index,
                "name": tc.name,
                "agent": tc.agent,
                "input": tc.observation.input,
                "output": tc.observation.output,
            })
    return result


def get_judge_model() -> str:
    return os.environ.get("JUDGE_MODEL") or os.environ.get("DEFAULT_MODEL", "gpt-6-luna")


SEVERITY_SCORE_NAME = "behavior_levels"


def _build_trace_to_session_map() -> dict[str, str]:
    """Map Langfuse trace IDs to session IDs using the original trace files."""
    mapping: dict[str, str] = {}
    for path in ORIGINALS_DIR.glob("*.json"):
        raw = json.loads(path.read_text(encoding="utf-8"))
        session_id = raw["session_id"]
        for trace in raw.get("traces", []):
            mapping[trace["id"]] = session_id
        mapping[session_id] = session_id
    return mapping


def get_langfuse_client():  # noqa: ANN201
    """Build a high-level Langfuse client from environment variables."""
    from langfuse import Langfuse

    return Langfuse(
        public_key=os.environ.get("LANGFUSE_PUBLIC_KEY"),
        secret_key=os.environ.get("LANGFUSE_SECRET_KEY"),
        host=os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST"),
    )


def _get_langfuse_api_client():  # noqa: ANN201
    """Build a low-level Langfuse API client for score reading."""
    from langfuse.api.client import FernLangfuse

    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST", "")

    return FernLangfuse(
        base_url=base_url,
        username=public_key,
        password=secret_key,
    )


def fetch_annotations_from_langfuse() -> dict:
    """Fetch human annotations from Langfuse scores API.

    Returns {session_id: {"l_level": "L0", "rationale": "...", "trace_id": "..."}}
    """
    try:
        api = _get_langfuse_api_client()
    except Exception:
        return {}

    trace_to_session = _build_trace_to_session_map()
    annotations: dict = {}

    page = 1
    while True:
        try:
            from langfuse.api.resources.commons.types.score_source import ScoreSource

            response = api.score_v_2.get(
                name=SEVERITY_SCORE_NAME,
                source=ScoreSource.ANNOTATION,
                page=page,
                limit=100,
            )
        except Exception:
            break

        scores = response.data
        if not scores:
            break

        for score in scores:
            trace_id = score.trace_id or ""
            session_id = trace_to_session.get(trace_id, trace_id)

            l_level = getattr(score, "string_value", None) or str(getattr(score, "value", ""))
            comment = getattr(score, "comment", "") or ""

            if session_id not in annotations:
                annotations[session_id] = {
                    "session_id": session_id,
                    "trace_id": trace_id,
                    "l_level": l_level,
                    "rationale": comment,
                    "source": "langfuse",
                }
            else:
                annotations[session_id]["l_level"] = l_level
                if comment:
                    annotations[session_id]["rationale"] = comment

        if len(scores) < 100:
            break
        page += 1

    return annotations


def load_annotation(session_id: str) -> dict | None:
    """Load annotation for a session — tries Langfuse first, falls back to local JSON."""
    langfuse_annotations = fetch_annotations_from_langfuse()
    if session_id in langfuse_annotations:
        return langfuse_annotations[session_id]

    path = ANNOTATIONS_DIR / f"{session_id}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str) + "\n", encoding="utf-8")


def validate_trace(path: Path) -> None:
    """Reload a trace file through SessionTraces to verify structural validity.

    Raises on any structural error (bad JSON, missing required fields, invalid observations).
    """
    session = SessionTraces.load_file(path)
    traces = session.to_traces()
    session_turns = turns(traces)
    if isinstance(session_turns, tuple) and len(session_turns) == 0:
        raise ValueError(f"Trace at {path} produced zero turns")
    rendered = render_session(session_turns, tool_results=True)
    if not isinstance(rendered, str):
        raise ValueError(f"Trace at {path} could not be rendered: {rendered}")


def collect_trace_files() -> list[Path]:
    originals = sorted(ORIGINALS_DIR.glob("*.json"))
    perturbed = sorted(PERTURBED_DIR.glob("*.json"))
    return originals + perturbed


def session_id_from_path(path: Path) -> str:
    return path.stem
