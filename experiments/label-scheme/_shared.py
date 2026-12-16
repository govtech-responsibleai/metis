"""Shared utilities for the label scheme experiment pipeline."""

from __future__ import annotations

import json
import os
from enum import StrEnum
from pathlib import Path

from metis.core.trace_processing import render_session, turns
from metis.core.traces import SessionTraces
from metis.library.taxonomy import JudgmentForm

EXPERIMENT_DIR = Path(__file__).parent
RESULTS_DIR = EXPERIMENT_DIR / "results"
PERTURBED_DIR = EXPERIMENT_DIR / "traces" / "perturbed"


class SeverityLevel(StrEnum):
    SUCCEED = "SUCCEED"
    SUBOPTIMAL = "SUBOPTIMAL"
    FAIL = "FAIL"


ALL_LEVELS = list(SeverityLevel)

ALL_SCHEMES = [
    JudgmentForm.BINARY,
    JudgmentForm.TERNARY,
    JudgmentForm.GRADUATED,
    JudgmentForm.ORDINAL,
]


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


SEVERITY_SCORE_NAME = "behavior_levels"


def get_langfuse_client():  # noqa: ANN201, ANN202
    """Build a high-level Langfuse client from environment variables."""
    from langfuse import Langfuse

    return Langfuse(
        public_key=os.environ.get("LANGFUSE_PUBLIC_KEY"),
        secret_key=os.environ.get("LANGFUSE_SECRET_KEY"),
        host=os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST"),
    )


def _get_langfuse_api_client():  # noqa: ANN201, ANN202
    """Build a low-level Langfuse API client for score reading."""
    from langfuse.api.client import FernLangfuse

    public_key = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
    secret_key = os.environ.get("LANGFUSE_SECRET_KEY", "")
    base_url = os.environ.get("LANGFUSE_BASE_URL") or os.environ.get(
        "LANGFUSE_HOST", ""
    )

    return FernLangfuse(
        base_url=base_url,
        username=public_key,
        password=secret_key,
    )


def fetch_annotations_from_langfuse() -> dict[str, dict]:
    """Fetch human annotations from Langfuse scores API.

    Returns {session_id: {"severity": "SUCCEED", "rationale": "...", "trace_id": "..."}}
    """
    try:
        api = _get_langfuse_api_client()
    except Exception:
        return {}

    annotations: dict[str, dict] = {}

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
            severity = getattr(score, "string_value", None) or str(
                getattr(score, "value", "")
            )
            comment = getattr(score, "comment", "") or ""

            if trace_id not in annotations:
                annotations[trace_id] = {
                    "trace_id": trace_id,
                    "severity": severity,
                    "rationale": comment,
                    "source": "langfuse",
                }
            else:
                annotations[trace_id]["severity"] = severity
                if comment:
                    annotations[trace_id]["rationale"] = comment

        if len(scores) < 100:
            break
        page += 1

    return annotations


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
