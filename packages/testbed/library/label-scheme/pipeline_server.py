#!/usr/bin/env python3
"""Unified pipeline server for grader validation experiments.

One server that orchestrates the first five steps:

1. Choose grader
2. Choose scenarios (with northstar alignment check)
3. Sanity check
4. Create perturbations
5. Build & download annotation kits

Usage:
    python pipeline_server.py
    python pipeline_server.py --port 8080 --traces-dir traces/originals
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    EXPERIMENT_DIR,
    MAPPING_JSON_PATH,
    NORTHSTAR_FIXTURES_DIR,
    PERTURBATION_TYPES,
    RECOMMENDED_TASKS_PATH,
    SANITY_CHECK_FILE,
    PerturbationType,
    SanityLabel,
    draft_fingerprint,
    get_confirmed_correct_observations,
    get_recommended_sessions,
    kind_in_use,
    load_perturbation_suggestions,
    load_sanity_suggestions,
    original_trace_path,
    parse_all_graders,
    parse_grader_mapping,
    recommended_session_ids,
    recommended_trials,
    request_is_local,
    save_json,
    save_mapping,
    save_sanity_check,
)

# ---------------------------------------------------------------------------
# Pipeline state
# ---------------------------------------------------------------------------

_state: dict = {
    "grader": None,
    "mapping": None,
    "sessions_cache": {},
    "sanity_check": {},
    "drafts": [],
}

_lock = threading.Lock()

DRAFTS_DIR = EXPERIMENT_DIR / "drafts"
MANIFEST_PATH = EXPERIMENT_DIR / "perturbations.json"
KITS_DIR = EXPERIMENT_DIR / "kits"


def _load_state(traces_dir: Path | None = None) -> None:
    """Load persisted state from JSON files."""
    if MAPPING_JSON_PATH.exists():
        _state["mapping"] = json.loads(MAPPING_JSON_PATH.read_text(encoding="utf-8"))
        _state["grader"] = _state["mapping"].get("grader")

    if SANITY_CHECK_FILE.exists():
        _state["sanity_check"] = json.loads(
            SANITY_CHECK_FILE.read_text(encoding="utf-8")
        )

    drafts_file = DRAFTS_DIR / "drafts.json"
    if drafts_file.exists():
        _state["drafts"] = json.loads(drafts_file.read_text(encoding="utf-8"))

    if traces_dir and traces_dir.is_dir():
        from _shared import load_sessions_from_dir

        mapping = _state.get("mapping") or {}
        recommended = mapping.get("recommended_tasks", [])
        session_ids = [
            s["session_id"]
            for s in mapping.get("all_sessions", [])
            if s["task"] in recommended
        ]
        _state["sessions_cache"] = load_sessions_from_dir(
            traces_dir, session_ids or None
        )
        _auto_skip_irrelevant()


def _auto_skip_irrelevant() -> None:
    """Auto-skip observations that have no tool choice decision."""
    count = 0
    for sid, data in _state["sessions_cache"].items():
        for obs in data.get("observations", []):
            key = f"{sid}/{obs['id']}"
            if key in _state["sanity_check"]:
                continue
            relevance = obs.get("relevance", "")
            if relevance in ("no_tool_choice", "tool_execution"):
                reason = (
                    "Auto-skipped: tool execution, not a choice"
                    if relevance == "tool_execution"
                    else "Auto-skipped: no tool choice decision"
                )
                _state["sanity_check"][key] = {
                    "session_id": sid,
                    "observation_id": obs["id"],
                    "label": "SKIPPED",
                    "rationale": reason,
                    "auto": True,
                }
                count += 1
    if count:
        save_sanity_check(_state["sanity_check"])
        print(f"Auto-skipped {count} irrelevant observations")


# ---------------------------------------------------------------------------
# API handlers
# ---------------------------------------------------------------------------


def _api_get_graders() -> list[dict]:
    """Return all graders from the northstar mapping with taxonomy info."""
    if not RECOMMENDED_TASKS_PATH.exists():
        return []

    grader_names = parse_all_graders()
    result = []

    for name in grader_names:
        info: dict = {
            "name": name,
            "measure": None,
            "scopes": [],
            "evidence_windows": [],
            "judgment_forms": [],
            "grader_types": [],
            "reference_types": [],
            "aggregations": [],
        }
        try:
            from metis.library import graders as catalog

            cls = getattr(catalog, name, None)
            if cls and hasattr(cls, "taxonomy"):
                tax = cls.taxonomy
                info["measure"] = tax.measure.value if tax.measure else None
                info["scopes"] = [s.value for s in tax.scopes]
                info["evidence_windows"] = [ew.value for ew in tax.evidence_windows]
                info["judgment_forms"] = [jf.value for jf in tax.judgment_forms]
                info["grader_types"] = [gt.value for gt in tax.grader_types]
                info["reference_types"] = [rt.value for rt in tax.reference_types]
                info["aggregations"] = [a.value for a in tax.aggregations]
        except Exception:
            pass

        result.append(info)
    return result


def _api_get_scenarios(grader_name: str) -> dict:
    """Return tasks and recommendations for a grader."""
    if not RECOMMENDED_TASKS_PATH.exists():
        return {"error": "recommended-tasks.json not found"}

    try:
        mapping = parse_grader_mapping(grader_name)
    except ValueError as exc:
        return {"error": str(exc)}

    current_mapping = _state.get("mapping")
    alignment = None
    if current_mapping and current_mapping.get("grader") == grader_name:
        current_rec = set(current_mapping.get("recommended_tasks", []))
        northstar_rec = set(mapping["recommended_tasks"])
        if current_rec != northstar_rec:
            alignment = {
                "current": sorted(current_rec),
                "recommended": sorted(northstar_rec),
                "added_not_recommended": sorted(current_rec - northstar_rec),
                "missing_recommended": sorted(northstar_rec - current_rec),
            }

    return {
        "grader": mapping["grader"],
        "task_count": mapping.get("task_count", 0),
        "tasks": mapping["tasks"],
        "recommended_tasks": mapping["recommended_tasks"],
        "all_sessions": mapping["all_sessions"],
        "current_selection": (
            current_mapping.get("recommended_tasks") if current_mapping else None
        ),
        "alignment": alignment,
    }


def _api_select_scenarios(body: dict) -> dict:
    """Save the selected tasks and create Langfuse resources."""
    grader_name = body.get("grader", "")
    tasks = body.get("tasks", [])

    if not grader_name or not tasks:
        return {"error": "grader and tasks are required"}

    try:
        mapping = parse_grader_mapping(grader_name)
    except ValueError as exc:
        return {"error": str(exc)}

    mapping["recommended_tasks"] = tasks
    save_mapping(mapping)

    with _lock:
        _state["mapping"] = mapping
        _state["grader"] = grader_name

    return {
        "status": "saved",
        "tasks": tasks,
        "session_count": len(get_recommended_sessions(mapping)),
    }


def _api_alignment_check(grader_name: str) -> dict:
    """Compare current selection against northstar recommendations."""
    if not grader_name:
        return {"mismatches": []}

    try:
        mapping = parse_grader_mapping(grader_name)
    except ValueError:
        return {"mismatches": []}

    northstar_rec = set(mapping["recommended_tasks"])
    current_mapping = _state.get("mapping")
    if not current_mapping or current_mapping.get("grader") != grader_name:
        return {"mismatches": []}

    current_rec = set(current_mapping.get("recommended_tasks", []))
    mismatches = []
    for task in sorted(northstar_rec - current_rec):
        mismatches.append({"type": "missing", "task": task})
    for task in sorted(current_rec - northstar_rec):
        mismatches.append({"type": "extra", "task": task})

    return {"mismatches": mismatches}


def _api_alignment_fix(body: dict) -> dict:
    """Apply the northstar recommended tasks, replacing current selection.

    Also fetches missing trace files from Langfuse for newly added sessions.
    """
    grader_name = body.get("grader", "")
    if not grader_name:
        return {"error": "grader is required"}

    try:
        mapping = parse_grader_mapping(grader_name)
    except ValueError as exc:
        return {"error": str(exc)}

    save_mapping(mapping)

    with _lock:
        _state["mapping"] = mapping
        _state["grader"] = grader_name

    originals_dir = EXPERIMENT_DIR / "traces" / "originals"
    originals_dir.mkdir(parents=True, exist_ok=True)
    recommended_sessions = get_recommended_sessions(mapping)
    missing = [
        s["session_id"]
        for s in recommended_sessions
        if not (originals_dir / f"{s['session_id']}.json").exists()
    ]

    fetched = 0
    if missing:
        try:
            from _shared import fetch_and_save_traces

            fetched = fetch_and_save_traces(missing, originals_dir)
        except Exception as exc:
            return {
                "status": "ok",
                "recommended_tasks": mapping["recommended_tasks"],
                "session_count": len(recommended_sessions),
                "warning": f"Mapping saved but failed to fetch {len(missing)} traces: {exc}",
            }

    return {
        "status": "ok",
        "recommended_tasks": mapping["recommended_tasks"],
        "session_count": len(recommended_sessions),
        "fetched_traces": fetched,
    }


def _api_get_sanity_observations() -> dict:
    """Return observations for the sanity check step.

    Only returns observations that still need a label — already-labelled
    and auto-skipped observations are filtered out.
    """
    sessions = _state.get("sessions_cache", {})
    annotations = _state.get("sanity_check", {})
    suggestions = load_sanity_suggestions()

    pending = []
    total = 0
    labelled = 0
    for sid, data in sessions.items():
        for obs in data.get("observations", []):
            key = f"{sid}/{obs['id']}"
            ann = annotations.get(key)
            total += 1
            if ann:
                labelled += 1
            else:
                pending.append(
                    {
                        **obs,
                        "session_id": sid,
                        "annotation": None,
                        "suggestion": suggestions.get(key),
                        "attachments": data.get("attachments", []),
                    }
                )

    return {
        "observations": pending,
        "total": total,
        "labelled": labelled,
        "next_index": 0,
    }


def _api_sanity_label(body: dict) -> dict:
    """Save a sanity check label."""
    session_id = body.get("session_id", "")
    obs_id = body.get("observation_id", "")
    label = body.get("label", "")
    rationale = body.get("rationale", "")

    if not session_id or not obs_id or not label:
        return {"error": "session_id, observation_id, and label required"}
    if label not in {lv.value for lv in SanityLabel}:
        return {
            "error": f"label must be one of {', '.join(lv.value for lv in SanityLabel)}"
        }

    key = f"{session_id}/{obs_id}"

    with _lock:
        _state["sanity_check"][key] = {
            "session_id": session_id,
            "observation_id": obs_id,
            "label": label,
            "rationale": rationale,
        }
        save_sanity_check(_state["sanity_check"])

    return {"status": "saved", "key": key}


def _api_accept_suggestions() -> dict:
    """Save the agent's suggestion as the label of every choice not yet labelled.

    The person presses the button that calls this, after a prompt that says
    what it will do. Choices whose suggestion is marked for review are left for
    the person to label one by one. Each saved label records that it came from
    an accepted suggestion, so the label file shows where it came from.
    """
    suggestions = load_sanity_suggestions()
    accepted = 0
    to_review = 0
    with _lock:
        for sid, data in _state.get("sessions_cache", {}).items():
            for obs in data.get("observations", []):
                key = f"{sid}/{obs['id']}"
                suggestion = suggestions.get(key)
                if key in _state["sanity_check"] or not suggestion:
                    continue
                if suggestion.get("review"):
                    to_review += 1
                    continue
                _state["sanity_check"][key] = {
                    "session_id": sid,
                    "observation_id": obs["id"],
                    "label": suggestion["suggestion"],
                    "rationale": "Accepted the agent's suggestion. "
                    + suggestion["reason"],
                    "accepted_suggestion": True,
                }
                accepted += 1
        if accepted:
            save_sanity_check(_state["sanity_check"])
    return {"status": "saved", "accepted": accepted, "to_review": to_review}


def _api_accept_perturbation_suggestions() -> dict:
    """Approve every pending draft that the agent's verdict passes.

    The person presses the button that calls this, after a prompt that says
    what it will do. Each approval goes through the same path as the Approve
    button, so the copy is made and checked the same way. A verdict only counts
    for the draft it was written for, which the draft's fingerprint confirms.
    """
    suggestions = load_perturbation_suggestions()
    approved, failed, left = 0, [], 0
    for index, draft in enumerate(list(_state["drafts"])):
        if draft.get("review"):
            continue
        suggestion = _draft_suggestion(draft, suggestions)
        if not suggestion or suggestion.get("verdict") != "approve":
            left += 1
            continue
        result = _api_review_perturbation({"index": index, "action": "approve"})
        if result.get("error"):
            failed.append(
                f"{draft['session_id'][:8]} {draft['perturbation_type']}: {result['error']}"
            )
        else:
            approved += 1
    return {"status": "ok", "approved": approved, "failed": failed, "left": left}


def _draft_suggestion(draft: dict, suggestions: dict[str, dict]) -> dict | None:
    """The agent's verdict on this draft, or None when there is none for this exact draft."""
    suggestion = suggestions.get(f"{draft['session_id']}:{draft['perturbation_type']}")
    if suggestion and suggestion.get("fingerprint") == draft_fingerprint(
        draft.get("perturbation", {})
    ):
        return suggestion
    return None


def _api_sanity_progress() -> dict:
    """Return sanity check completion state."""
    annotations = _state.get("sanity_check", {})
    sessions = _state.get("sessions_cache", {})

    total = 0
    annotated = 0
    correct = 0
    incorrect = 0
    skipped = 0

    for sid, data in sessions.items():
        for obs in data.get("observations", []):
            if obs.get("relevance") not in ("tool_call", "no_tool_chosen"):
                continue
            total += 1
            key = f"{sid}/{obs['id']}"
            ann = annotations.get(key)
            if ann:
                annotated += 1
                lbl = ann.get("label", "")
                if lbl == "CORRECT":
                    correct += 1
                elif lbl == "INCORRECT":
                    incorrect += 1
                elif lbl == "SKIPPED":
                    skipped += 1

    return {
        "total": total,
        "annotated": annotated,
        "correct": correct,
        "incorrect": incorrect,
        "skipped": skipped,
        "complete": annotated >= total,
    }


def _ui_target(session_id: str, ptype: PerturbationType) -> dict[str, Any] | str:
    """The choice the UI breaks for this session and kind, or why there is none.

    This is the same plan the command-line script uses, built from the choices
    marked correct in the sanity check, so the two always break the same one.
    """
    from perturb import plan_targets

    session_ids = [s["session_id"] for s in get_recommended_sessions(_state["mapping"])]
    correct_obs = get_confirmed_correct_observations(_state.get("sanity_check", {}))
    plan = plan_targets(
        EXPERIMENT_DIR / "traces" / "originals", session_ids, correct_obs
    )
    if session_id not in plan:
        return "This session is not one of the recommended Trials."
    return plan[session_id][ptype]


def _target_label(target: dict[str, Any]) -> str:
    """A short name for a choice, such as "coordinator-action in turn 2"."""
    return f"{target.get('name', '')} in turn {target.get('turn_index', 0) + 1}"


def _api_get_perturbation_coverage() -> dict:
    """Return perturbation coverage matrix.

    The HTML expects::

        {
            sessions: ["sid1", "sid2", ...],
            perturbation_types: ["TOOL_SWAP", ...],
            coverage: {
                "sid1": {
                    "TOOL_SWAP": {status: "approved"|"pending"|"missing"},
                    ...
                },
                ...
            }
        }
    """
    mapping = _state.get("mapping")
    if not mapping:
        return {"sessions": [], "perturbation_types": [], "coverage": {}}

    sessions = get_recommended_sessions(mapping)

    manifest: list[dict] = []
    if MANIFEST_PATH.exists():
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    existing: dict[str, set[str]] = {}
    for entry in manifest:
        sid = entry.get("session_id", "").split("_")[0]
        pt = entry.get("perturbation_type", "")
        existing.setdefault(sid, set()).add(pt)

    from perturb import describe_draft

    suggestions = load_perturbation_suggestions()
    drafts_by_key: dict[str, dict] = {}
    for draft in _state.get("drafts", []):
        key = f"{draft.get('session_id', '')}:{draft.get('perturbation_type', '')}"
        drafts_by_key[key] = draft

    session_ids = []
    labels: dict[str, str] = {}
    coverage: dict[str, dict[str, dict]] = {}
    for s in sessions:
        sid = s["session_id"]
        session_ids.append(sid)
        labels[sid] = f"{s.get('task', '')} Trial {s.get('trial', '')}"
        coverage[sid] = {}
        types_done = existing.get(sid, set())
        for pt in PERTURBATION_TYPES:
            draft_key = f"{sid}:{pt.value}"
            if pt.value in types_done:
                coverage[sid][pt.value] = {"status": "approved"}
            elif draft_key in drafts_by_key:
                draft = drafts_by_key[draft_key]
                review = draft.get("review", "pending") or "pending"
                perturbation = draft.get("perturbation", {})
                coverage[sid][pt.value] = {
                    "status": "approved"
                    if review == "approve"
                    else ("rejected" if review == "reject" else "pending"),
                    "draft": {
                        "observation_name": draft.get("observation_name", ""),
                        "turn": draft["turn_index"] + 1
                        if "turn_index" in draft
                        else None,
                        "change": describe_draft(pt, perturbation),
                        "error": draft.get("error", ""),
                        "suggestion": _draft_suggestion(draft, suggestions),
                        "reasoning": perturbation.get("reasoning", ""),
                    },
                }
            else:
                target = _ui_target(sid, pt)
                if isinstance(target, str):
                    coverage[sid][pt.value] = {
                        "status": "not_applicable",
                        "reason": target,
                    }
                else:
                    coverage[sid][pt.value] = {
                        "status": "missing",
                        "target": _target_label(target),
                    }

    return {
        "sessions": session_ids,
        "labels": labels,
        "perturbation_types": [pt.value for pt in PERTURBATION_TYPES],
        "coverage": coverage,
    }


def _api_generate_perturbation(body: dict) -> dict:
    """Generate a perturbation draft via LLM."""
    session_id = body.get("session_id", "")
    perturbation_type = body.get("perturbation_type", "")

    if not session_id or not perturbation_type:
        return {"error": "session_id and perturbation_type required"}

    try:
        ptype = PerturbationType(perturbation_type)
    except ValueError:
        return {"error": f"Unknown perturbation type: {perturbation_type}"}

    originals_dir = EXPERIMENT_DIR / "traces" / "originals"
    originals_dir.mkdir(parents=True, exist_ok=True)
    trace_path = originals_dir / f"{session_id}.json"
    if not trace_path.exists():
        try:
            from _shared import fetch_and_save_traces

            fetched = fetch_and_save_traces([session_id], originals_dir)
            if fetched == 0:
                return {"error": f"Trace {session_id} not found on disk or in Langfuse"}
        except Exception as exc:
            return {"error": f"Trace not on disk and Langfuse fetch failed: {exc}"}

    try:
        from _shared import get_judge_model
        from perturb import _get_perturbation, draft_prompt

        target_obs = _ui_target(session_id, ptype)
        if isinstance(target_obs, str):
            return {"error": f"{ptype.value} is not applicable here. {target_obs}"}
        prompt = draft_prompt(trace_path, ptype, target_obs)

        import os

        from openai import OpenAI

        api_key = os.environ.get("JUDGE_API_KEY") or os.environ.get("OPENAI_API_KEY")
        base_url = os.environ.get("JUDGE_BASE_URL") or os.environ.get("OPENAI_BASE_URL")
        client = OpenAI(api_key=api_key, base_url=base_url)
        model = get_judge_model()
        perturbation = _get_perturbation(client, prompt, model)

        task, trial = recommended_trials()[session_id]
        draft = {
            "session_id": session_id,
            "task": task,
            "trial": trial,
            "perturbation_type": ptype.value,
            "observation_id": target_obs["id"],
            "observation_name": target_obs.get("name", ""),
            "turn_index": target_obs.get("turn_index", 0),
            "position": target_obs.get("position", ""),
            # Relative, so the drafts file reads the same on any checkout.
            "trace_path": str(trace_path.relative_to(EXPERIMENT_DIR)),
            "perturbation": perturbation,
            "review": None,
        }

        with _lock:
            _state["drafts"].append(draft)
            save_json(DRAFTS_DIR / "drafts.json", _state["drafts"])

        return {
            "status": "generated",
            "draft_index": len(_state["drafts"]) - 1,
            "draft": draft,
        }

    except Exception as exc:
        return {"error": str(exc)}


def _api_review_perturbation(body: dict) -> dict:
    """Approve, reject, or skip a perturbation draft.

    Accepts either ``{index, action}`` or ``{session_id, perturbation_type, action}``.
    """
    action = body.get("action", "")
    if action not in ("approve", "reject", "skip"):
        return {"error": "action must be approve, reject, or skip"}

    idx = body.get("index")
    if idx is None:
        sid = body.get("session_id", "")
        ptype = body.get("perturbation_type", "")
        if not sid or not ptype:
            return {"error": "index or (session_id + perturbation_type) required"}
        for i, d in enumerate(_state["drafts"]):
            if d.get("session_id") == sid and d.get("perturbation_type") == ptype:
                idx = i
        if idx is None:
            return {"error": f"No draft for {sid} / {ptype}"}

    with _lock:
        if not isinstance(idx, int) or idx < 0 or idx >= len(_state["drafts"]):
            return {"error": "invalid index"}

        draft = _state["drafts"][idx]
        if not kind_in_use(draft):
            return {"error": f"{draft.get('perturbation_type')} is no longer used."}
        draft["review"] = action

        if action == "approve":
            try:
                from perturb import _apply_perturbation

                source_path = original_trace_path(draft["session_id"])
                ptype_enum = PerturbationType(draft["perturbation_type"])
                _apply_perturbation(
                    source_path,
                    ptype_enum,
                    draft["observation_id"],
                    draft["perturbation"],
                )
            except Exception as exc:
                # A draft that can't make its copy stays unapproved, with the
                # reason, so an approval always means a saved copy.
                draft["review"] = None
                draft["error"] = str(exc)
                save_json(DRAFTS_DIR / "drafts.json", _state["drafts"])
                return {"error": f"The copy could not be made: {exc}"}
            draft.pop("error", None)

        save_json(DRAFTS_DIR / "drafts.json", _state["drafts"])

    return {"status": "ok", "index": idx, "action": action}


def _latest_kits() -> dict[str, Any] | None:
    """The newest version of the kit, with its builds, or None before a build.

    Each version is a folder, such as ``tool_choice_appropriateness_v2``,
    holding the version's zip and its ``key.json``. A rebuild replaces the zip,
    and the key lists every build with the commit it was built from, so the
    last build is the zip in the folder.
    """
    from build_annotation_kit import latest_version_dir

    folder = latest_version_dir(KITS_DIR)
    if folder is None:
        return None
    key = json.loads((folder / "key.json").read_text(encoding="utf-8"))
    return {
        "version": key["version"],
        "created_at": key["created_at"],
        # Every kit of a version holds the same samples as its key.
        "kits": [
            {
                "version": key["version"],
                "name": Path(kit["file"]).stem,
                "samples": len(key["samples"]),
                "git_commit": kit["git_commit"],
                "uncommitted_changes": kit["uncommitted_changes"],
                "built_at": kit["built_at"],
            }
            for kit in key["kits"]
        ],
    }


def _docs_numbers(
    sanity_file: Path,
    drafts_file: Path,
    kits_dir: Path,
    session_ids: set[str] | None = None,
) -> dict[str, Any]:
    """The counts that the documentation pages show, read fresh from the data.

    A group is None when its file doesn't exist yet, so a page can say the
    number isn't available instead of showing a misleading zero. Labels and
    drafts count only for the recommended Trials in ``session_ids``, which
    come from mapping.json by default.
    """
    from build_annotation_kit import latest_version_dir

    if session_ids is None:
        session_ids = recommended_session_ids()

    sanity = None
    if sanity_file.exists():
        # A label's key is "<session id>/<observation id>".
        entries = [
            e
            for key, e in json.loads(sanity_file.read_text(encoding="utf-8")).items()
            if key.split("/")[0] in session_ids
        ]
        correct = [e for e in entries if e.get("label") == SanityLabel.CORRECT.value]
        skipped = [e for e in entries if e.get("label") == SanityLabel.SKIPPED.value]
        sanity = {
            "correct": len(correct),
            # A person may accept a label that a model suggested instead of
            # writing one, and the documentation says how many were made so.
            "correct_from_suggestion": sum(
                bool(e.get("accepted_suggestion")) for e in correct
            ),
            "skipped_by_person": sum(not e.get("auto") for e in skipped),
            # The pipeline skips choices that hold no tool choice by itself.
            "skipped_automatically": sum(bool(e.get("auto")) for e in skipped),
        }

    drafts = None
    if drafts_file.exists():
        approved = [
            d
            for d in json.loads(drafts_file.read_text(encoding="utf-8"))
            if d.get("review") == "approve"
            and kind_in_use(d)
            and d.get("session_id") in session_ids
        ]
        drafts = {
            "approved_total": len(approved),
            # Every kind used starts at zero, so a kind with no approved drafts
            # reads 0 on the page rather than "not available yet".
            "approved_by_kind": {pt.value: 0 for pt in PERTURBATION_TYPES}
            | dict(Counter(d["perturbation_type"] for d in approved)),
        }

    kit = None
    folder = latest_version_dir(kits_dir)
    if folder is not None:
        key = json.loads((folder / "key.json").read_text(encoding="utf-8"))
        original = sum(
            s["perturbation_type"] == PerturbationType.NONE.value
            for s in key["samples"]
        )
        kit = {
            "version": key["version"],
            "builds": len(key["kits"]),
            "samples": len(key["samples"]),
            "perturbed": len(key["samples"]) - original,
            "original": original,
        }

    return {"sanity": sanity, "drafts": drafts, "kit": kit}


def _docs_samples(drafts_file: Path, example_group: str) -> dict[str, Any] | None:
    """How the approved perturbations become samples, as the kit builder plans them.

    The counts come from the builder's own planner, and the example is the
    conversation map that a kit shows on each sample page, so the documentation
    can't drift from what the kits contain. Returns None before any drafts exist.
    """
    import contextlib

    from build_annotation_kit import _conversation_grids, _grid_html, _plan_pages

    if not drafts_file.exists():
        return None
    # The drafts store trace paths relative to this folder.
    with contextlib.chdir(EXPERIMENT_DIR):
        pages = _plan_pages(drafts_file.resolve())
        grids = _conversation_grids(pages)

    trials: dict[str, dict[str, Any]] = {}
    for page in pages:
        trial = trials.setdefault(
            page["group"],
            {
                "group": page["group"],
                "perturbed": 0,
                "original": 0,
                "choice_ids": set(),
            },
        )
        if page["perturbation_type"] == PerturbationType.NONE.value:
            trial["original"] += 1
        else:
            trial["perturbed"] += 1
            trial["choice_ids"].add(page["observation_id"])
    rows = [
        {
            "group": t["group"],
            "choices": len(t.pop("choice_ids")),
            "perturbed": t["perturbed"],
            "original": t["original"],
            "samples": t["perturbed"] + t["original"],
        }
        for t in trials.values()
    ]
    perturbed = sum(r["perturbed"] for r in rows)
    original = sum(r["original"] for r in rows)

    example = None
    for page in pages:
        if page["group"] == example_group:
            kind = page["perturbation_type"]
            grid = grids[page["session_id"].removesuffix(f"_{kind}")]
            # The map's sample links point at kit pages, which don't exist here.
            grid_html = re.sub(r"<a [^>]*>(.*?)</a>", r"\1", _grid_html(grid, ""))
            example = {"group": example_group, "grid_html": grid_html}
            break

    return {
        "trials": rows,
        "totals": {
            "trials": len(rows),
            "kinds": len(PERTURBATION_TYPES),
            "perturbed": perturbed,
            "original": original,
            "samples": perturbed + original,
            "labels_per_annotator": (perturbed + original) * 4,
        },
        "example": example,
    }


def _api_get_kits_status() -> dict:
    """Return the status of annotation kits."""

    mapping = _state.get("mapping")
    if not mapping:
        return {"ready": False, "reason": "No mapping loaded"}

    from build_annotation_kit import _plan_pages

    # Count samples the way the builder makes them: one per approved broken
    # copy, and one per broken choice in the original sessions.
    samples = _plan_pages(DRAFTS_DIR / "drafts.json")
    broken = sum(1 for p in samples if p["perturbation_type"] != "NONE")

    return {
        "ready": broken > 0,
        "clean_samples": len(samples) - broken,
        "broken_samples": broken,
        "total_samples": len(samples),
        "perturbation_types": len(PERTURBATION_TYPES),
        "trials": _samples_by_trial(),
        "latest": _latest_kits(),
        "kits_dir": str(KITS_DIR),
    }


def _samples_by_trial(
    drafts_file: Path = DRAFTS_DIR / "drafts.json",
    trials: dict[str, tuple[str, int]] | None = None,
) -> list[dict[str, Any]]:
    """For each Trial, the choices its approved drafts broke and the samples they give.

    Each broken choice gives one broken sample per kind that broke it, and one
    clean sample from the original session. It lists the same drafts that a
    kit uses: approved, of a kind in use, and from a recommended Trial, whose
    Task and Trial come from ``trials`` (mapping.json by default).
    """
    if not drafts_file.exists():
        return []
    if trials is None:
        trials = recommended_trials()
    by_trial: dict[tuple[str, int], dict[str, Any]] = {}
    for draft in json.loads(drafts_file.read_text(encoding="utf-8")):
        if draft.get("review") != "approve" or not kind_in_use(draft):
            continue
        if draft.get("session_id") not in trials:
            continue
        task, number = trials[draft["session_id"]]
        trial = by_trial.setdefault(
            (task, number), {"label": f"{task} Trial {number}", "choices": {}}
        )
        choice = trial["choices"].setdefault(
            draft["observation_id"],
            {
                "choice": _target_label(
                    {
                        "name": draft["observation_name"],
                        "turn_index": draft["turn_index"],
                    }
                ),
                "kinds": [],
            },
        )
        choice["kinds"].append(draft["perturbation_type"])
    result = []
    for _, trial in sorted(by_trial.items()):
        choices = list(trial["choices"].values())
        result.append(
            {
                "label": trial["label"],
                "choices": choices,
                "samples": sum(len(c["kinds"]) + 1 for c in choices),
            }
        )
    return result


def _api_build_kits(body: dict) -> dict:
    """Build the next kit by running build_annotation_kit.py.

    One kit goes to every annotator, so a build makes one zip.
    """
    try:
        script = EXPERIMENT_DIR / "build_annotation_kit.py"
        result = subprocess.run(
            [
                sys.executable,
                str(script),
                "--out-dir",
                str(KITS_DIR),
            ],
            capture_output=True,
            text=True,
            cwd=str(EXPERIMENT_DIR),
            timeout=120,
        )

        if result.returncode != 0:
            return {"error": result.stderr or "Build failed", "output": result.stdout}

        return {"status": "ok", "latest": _latest_kits(), "output": result.stdout}
    except Exception as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------


class PipelineHandler(BaseHTTPRequestHandler):
    def _refuse_unless_local(self) -> bool:
        """Send 403 and return True when the request came from another site,
        so no other web page can read or change the pipeline's files."""
        # HTTPServer sets server_port, which the base class it is typed as lacks.
        port = getattr(self.server, "server_port", None)
        if request_is_local(self.headers.get("Origin"), self.headers.get("Host"), port):
            return False
        self.send_error(403, "Requests must come from this server's own pages.")
        return True

    def do_GET(self) -> None:  # noqa: N802
        if self._refuse_unless_local():
            return
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        params = parse_qs(parsed.query)

        if path == "" or path == "/":
            self._serve_file("landing.html", "text/html")
        elif path == "/pipeline":
            self._serve_file("pipeline.html", "text/html")
        elif path == "/docs":
            self._serve_file("docs.html", "text/html")
        elif path == "/docs/tool-choice-appropriateness":
            self._serve_file("docs-tool-choice-appropriateness.html", "text/html")
        elif path == "/docs_numbers.js":
            self._serve_file("docs_numbers.js", "text/javascript")
        elif path == "/docs_outline.js":
            self._serve_file("docs_outline.js", "text/javascript")
        elif path == "/trace_render.js":
            self._serve_file("trace_render.js", "text/javascript")
        elif path.startswith("/attachment/"):
            self._serve_attachment(path[len("/attachment/") :])
        elif path == "/api/graders":
            self._json_response(_api_get_graders())
        elif path == "/api/scenarios":
            grader = (params.get("grader") or [""])[0]
            self._json_response(_api_get_scenarios(grader))
        elif path == "/api/alignment-check":
            grader = (params.get("grader") or [""])[0]
            self._json_response(_api_alignment_check(grader))
        elif path == "/api/sanity-check/observations":
            self._json_response(_api_get_sanity_observations())
        elif path == "/api/sanity-check/progress":
            self._json_response(_api_sanity_progress())
        elif path == "/api/perturbations/coverage":
            self._json_response(_api_get_perturbation_coverage())
        elif path == "/api/docs/samples":
            example = params.get("example", ["TC-206 Trial 1"])[0]
            self._json_response(_docs_samples(DRAFTS_DIR / "drafts.json", example))
        elif path == "/api/docs/numbers":
            self._json_response(
                _docs_numbers(SANITY_CHECK_FILE, DRAFTS_DIR / "drafts.json", KITS_DIR)
            )
        elif path == "/api/kits/status":
            self._json_response(_api_get_kits_status())
        elif m := re.fullmatch(r"/api/kits/([\w-]+)/([\w-]+\.zip)", path):
            # Only a version folder and a kit name, so the path stays in KITS_DIR.
            kit_path = KITS_DIR / m.group(1) / m.group(2)
            self._serve_file(str(kit_path), "application/zip", absolute=True)
        elif path == "/api/session":
            sid = (params.get("id") or [""])[0]
            data = _state["sessions_cache"].get(sid)
            if data:
                for obs in data.get("observations", []):
                    key = f"{sid}/{obs['id']}"
                    obs["annotation"] = _state["sanity_check"].get(key)
                self._json_response(data)
            else:
                self._json_response({"error": f"Session {sid} not found"})
        elif path == "/api/state":
            sanity = _api_get_sanity_observations()
            self._json_response(
                {
                    "grader": _state.get("grader"),
                    "has_mapping": _state.get("mapping") is not None,
                    "sessions_loaded": len(_state.get("sessions_cache", {})),
                    "sanity_annotations": len(_state.get("sanity_check", {})),
                    "sanity_remaining": len(sanity.get("observations", [])),
                    "drafts_count": len(_state.get("drafts", [])),
                }
            )
        else:
            self.send_error(404, "Not found")

    def do_POST(self) -> None:  # noqa: N802
        if self._refuse_unless_local():
            return
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        body = self._read_body()

        if path == "/api/scenarios/select":
            self._json_response(_api_select_scenarios(body))
        elif path == "/api/alignment-fix":
            self._json_response(_api_alignment_fix(body))
        elif path == "/api/sanity-check/label":
            self._json_response(_api_sanity_label(body))
        elif path == "/api/sanity-check/accept-suggestions":
            self._json_response(_api_accept_suggestions())
        elif path == "/api/perturbations/generate":
            self._json_response(_api_generate_perturbation(body))
        elif path == "/api/perturbations/review":
            self._json_response(_api_review_perturbation(body))
        elif path == "/api/perturbations/accept-suggestions":
            self._json_response(_api_accept_perturbation_suggestions())
        elif path == "/api/kits/build":
            self._json_response(_api_build_kits(body))
        elif path == "/api/sessions/load":
            self._json_response(self._load_sessions(body))
        else:
            self.send_error(404, "Not found")

    def _load_sessions(self, body: dict) -> dict:
        """Load sessions from a traces directory or Langfuse."""
        traces_dir = body.get("traces_dir")
        if traces_dir:
            from _shared import load_sessions_from_dir

            path = Path(traces_dir)
            if not path.is_dir():
                return {"error": f"Not a directory: {traces_dir}"}

            mapping = _state.get("mapping") or {}
            recommended = mapping.get("recommended_tasks", [])
            session_ids = [
                s["session_id"]
                for s in mapping.get("all_sessions", [])
                if s["task"] in recommended
            ]

            with _lock:
                _state["sessions_cache"] = load_sessions_from_dir(
                    path, session_ids or None
                )
                _auto_skip_irrelevant()

            return {
                "status": "loaded",
                "sessions": len(_state["sessions_cache"]),
            }
        return {"error": "traces_dir is required"}

    def _serve_file(
        self,
        filename: str,
        content_type: str,
        absolute: bool = False,
    ) -> None:
        path = Path(filename) if absolute else (EXPERIMENT_DIR / filename)
        if not path.exists():
            self.send_error(404, f"{filename} not found")
            return
        content = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _serve_attachment(self, filename: str) -> None:
        """Serve a file that a loaded session attached, from the fixtures folder.

        Only names listed in a session's attachments are served, so the route
        can't be used to read any other file.
        """
        import mimetypes
        from urllib.parse import unquote

        filename = unquote(filename)
        attached = {
            a["filename"]
            for data in _state.get("sessions_cache", {}).values()
            for a in data.get("attachments", [])
        }
        path = NORTHSTAR_FIXTURES_DIR / filename
        if filename not in attached or not path.is_file():
            self.send_error(404, f"{filename} is not an attached file")
            return
        content = path.read_bytes()
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _json_response(self, data: object) -> None:
        body = json.dumps(data, default=str).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        return json.loads(raw) if raw else {}

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Unified grader validation pipeline server."
    )
    parser.add_argument(
        "--traces-dir",
        type=Path,
        default=EXPERIMENT_DIR / "traces" / "originals",
        help="Directory with original trace files.",
    )
    parser.add_argument("--port", type=int, default=8080, help="Port (default 8080).")
    args = parser.parse_args()

    print("Loading pipeline state...")
    _load_state(args.traces_dir if args.traces_dir.is_dir() else None)

    if _state.get("mapping"):
        grader = _state["mapping"].get("grader", "?")
        tasks = _state["mapping"].get("recommended_tasks", [])
        print(f"Grader: {grader}")
        print(f"Recommended tasks: {tasks}")
    else:
        print("No mapping.json found — start from Step 1.")

    print(f"Sessions loaded: {len(_state.get('sessions_cache', {}))}")
    print(f"Sanity annotations: {len(_state.get('sanity_check', {}))}")
    print(f"Perturbation drafts: {len(_state.get('drafts', []))}")

    server = HTTPServer(("127.0.0.1", args.port), PipelineHandler)
    print(f"\nPipeline server running at http://localhost:{args.port}")
    print(f"The pipeline itself is at http://localhost:{args.port}/pipeline")
    print("Press Ctrl+C to stop.\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        server.server_close()


if __name__ == "__main__":
    main()
