#!/usr/bin/env python3
"""Local annotation server for the label scheme experiment — sanity check mode.

Loads SessionTraces from the engine's output directory, processes them with
the METIS trace normaliser, and serves a browser UI for a binary sanity check:
did the agent pick the correct tool? (CORRECT / INCORRECT per observation).

Annotations are saved locally to ``sanity_check.json``.

Usage:
    python annotation_server.py --traces-dir path/to/traces
    python annotation_server.py --traces-dir path/to/traces --port 9000
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    EXPERIMENT_DIR,
    SANITY_CHECK_FILE,
    SanityLabel,
    load_mapping,
    load_sessions_from_dir,
    save_json,
)

_sessions_cache: dict[str, dict] = {}
_annotations: dict[str, dict] = {}


def _load_annotations() -> None:
    global _annotations  # noqa: PLW0603
    if SANITY_CHECK_FILE.exists():
        _annotations = json.loads(SANITY_CHECK_FILE.read_text(encoding="utf-8"))


def _save_annotations() -> None:
    save_json(SANITY_CHECK_FILE, _annotations)


class AnnotationHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        params = parse_qs(parsed.query)

        if path == "" or path == "/":
            self._serve_html()
        elif path == "/trace_render.js":
            self._serve_static("trace_render.js", "text/javascript")
        elif path == "/api/sessions":
            self._json_response(self._get_sessions())
        elif path.startswith("/api/session/"):
            session_id = path[len("/api/session/") :]
            self._json_response(self._get_session(session_id))
        elif path.startswith("/api/observation/"):
            obs_id = path[len("/api/observation/") :]
            session_id = params.get("session", [""])[0]
            self._json_response(self._get_observation(session_id, obs_id))
        elif path == "/api/grader-info":
            self._json_response(self._get_grader_info())
        elif path == "/api/annotations":
            self._json_response(_annotations)
        else:
            self._not_found()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path == "/api/annotate":
            body = self._read_body()
            self._json_response(self._annotate(body))
        else:
            self._not_found()

    def _serve_html(self) -> None:
        self._serve_static("annotation.html", "text/html")

    def _serve_static(self, filename: str, content_type: str) -> None:
        path = EXPERIMENT_DIR / filename
        if not path.exists():
            self.send_error(404, f"{filename} not found")
            return
        content = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _get_grader_info(self) -> dict:
        """The grader and the evidence windows to offer as tabs.

        The tabs are the windows that ``process_session_for_annotation`` renders, which
        are the ones the observation scope allows, narrowed to those the grader
        declares, in the grader's order so that its default comes first.
        """
        from metis.library.scope import SCOPE_DEFINITIONS
        from metis.library.taxonomy import Scope

        rendered = [w.value for w in SCOPE_DEFINITIONS[Scope.OBSERVATION].windows]
        try:
            grader_name = load_mapping().get("grader", "")
        except FileNotFoundError:
            return {"grader": "", "evidence_windows": rendered}

        from metis.library import graders as catalog

        cls = getattr(catalog, grader_name, None)
        taxonomy = getattr(cls, "taxonomy", None)
        if taxonomy is None:
            return {"grader": grader_name, "evidence_windows": rendered}
        declared = [w.value for w in taxonomy.evidence_windows if w.value in rendered]
        return {"grader": grader_name, "evidence_windows": declared}

    def _get_sessions(self) -> list[dict]:
        result = []
        try:
            mapping = load_mapping()
            recommended = set(mapping.get("recommended_tasks", []))
        except Exception:
            recommended = set()

        _RELEVANT = {"tool_call", "no_tool_chosen"}
        for sid, data in _sessions_cache.items():
            all_obs = data.get("observations", [])
            relevant_obs = [o for o in all_obs if o.get("relevance") in _RELEVANT]
            obs_count = len(relevant_obs)
            annotated_count = sum(
                1 for o in relevant_obs if f"{sid}/{o['id']}" in _annotations
            )
            task = ""
            trial = ""
            for s in (mapping or {}).get("all_sessions", []):
                if s["session_id"] == sid:
                    task = s["task"]
                    trial = s["trial"]
                    break

            result.append(
                {
                    "session_id": sid,
                    "task": task,
                    "trial": trial,
                    "recommended": task in recommended,
                    "observation_count": obs_count,
                    "annotated_count": annotated_count,
                    "turn_count": data.get("turn_count", 0),
                }
            )
        return result

    def _get_session(self, session_id: str) -> dict:
        data = _sessions_cache.get(session_id)
        if not data:
            return {"error": f"Session {session_id} not found"}

        for obs in data.get("observations", []):
            key = f"{session_id}/{obs['id']}"
            obs["annotation"] = _annotations.get(key)

        return data

    def _get_observation(self, session_id: str, obs_id: str) -> dict:
        data = _sessions_cache.get(session_id)
        if not data:
            return {"error": f"Session {session_id} not found"}

        for obs in data.get("observations", []):
            if obs["id"] == obs_id:
                key = f"{session_id}/{obs_id}"
                obs["annotation"] = _annotations.get(key)
                return obs

        return {"error": f"Observation {obs_id} not found in session {session_id}"}

    def _annotate(self, body: dict) -> dict:
        session_id = body.get("session_id", "")
        obs_id = body.get("observation_id", "")
        label = body.get("label", "")
        rationale = body.get("rationale", "")

        if not session_id or not obs_id or not label:
            return {"error": "session_id, observation_id, and label are required"}
        if label not in {lv.value for lv in SanityLabel}:
            return {
                "error": f"label must be one of {', '.join(lv.value for lv in SanityLabel)}"
            }

        key = f"{session_id}/{obs_id}"

        _annotations[key] = {
            "session_id": session_id,
            "observation_id": obs_id,
            "label": label,
            "rationale": rationale,
        }
        _save_annotations()

        return {"status": "saved", "key": key}

    def _json_response(self, data: object) -> None:
        body = json.dumps(data, default=str).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _not_found(self) -> None:
        self.send_error(404, "Not found")

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        return json.loads(raw) if raw else {}

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


def main() -> None:
    import argparse

    from _shared import (  # noqa: E402
        fetch_and_save_traces,
        load_sessions_from_langfuse,
    )

    parser = argparse.ArgumentParser(description="Annotation server.")
    parser.add_argument(
        "--traces-dir",
        type=Path,
        default=None,
        help="Directory with SessionTraces JSON files. If omitted, fetches from Langfuse.",
    )
    parser.add_argument(
        "--save-traces",
        type=Path,
        default=None,
        help="Save fetched Langfuse traces to this directory for offline use.",
    )
    parser.add_argument("--port", type=int, default=8080, help="Port (default 8080).")
    args = parser.parse_args()

    try:
        mapping = load_mapping()
        recommended = mapping.get("recommended_tasks", [])
        session_ids = [
            s["session_id"]
            for s in mapping.get("all_sessions", [])
            if s["task"] in recommended
        ]
        print(f"Mapping loaded: {len(session_ids)} recommended sessions")
    except Exception:
        session_ids = []
        print("No mapping.json found. Run annotate_setup.py first.")
        sys.exit(1)

    global _sessions_cache  # noqa: PLW0603

    if args.save_traces and not args.traces_dir:
        print(f"Fetching traces from Langfuse and saving to {args.save_traces}...")
        saved = fetch_and_save_traces(session_ids, args.save_traces)
        print(f"Saved {saved}/{len(session_ids)} sessions")
        args.traces_dir = args.save_traces

    if args.traces_dir:
        if not args.traces_dir.is_dir():
            print(f"Not a directory: {args.traces_dir}")
            sys.exit(1)
        print(f"Loading traces from {args.traces_dir}...")
        _sessions_cache = load_sessions_from_dir(args.traces_dir, session_ids)
    else:
        print("Fetching traces from Langfuse...")
        _sessions_cache = load_sessions_from_langfuse(session_ids)

    print(f"Loaded {len(_sessions_cache)} sessions")

    total_obs = sum(len(d.get("observations", [])) for d in _sessions_cache.values())
    print(f"Total observations: {total_obs}")

    _load_annotations()
    print(f"Existing annotations: {len(_annotations)}")

    auto_skipped = 0
    for sid, data in _sessions_cache.items():
        for obs in data.get("observations", []):
            key = f"{sid}/{obs['id']}"
            if key in _annotations:
                continue
            relevance = obs.get("relevance", "")
            if relevance in ("no_tool_choice", "tool_execution"):
                reason = (
                    "Auto-skipped: tool execution, not a choice"
                    if relevance == "tool_execution"
                    else "Auto-skipped: no tool choice decision"
                )
                _annotations[key] = {
                    "session_id": sid,
                    "observation_id": obs["id"],
                    "label": "SKIPPED",
                    "rationale": reason,
                    "auto": True,
                }
                auto_skipped += 1
    if auto_skipped:
        _save_annotations()
        print(f"Auto-skipped {auto_skipped} irrelevant observations")

    server = HTTPServer(("127.0.0.1", args.port), AnnotationHandler)
    print(f"\nAnnotation server running at http://localhost:{args.port}")
    print("Press Ctrl+C to stop.\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        server.server_close()


if __name__ == "__main__":
    main()
