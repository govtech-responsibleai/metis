#!/usr/bin/env python3
"""Local annotation server for the label scheme experiment.

Loads SessionTraces from the engine's output directory, processes them with
the METIS trace normaliser, and serves a browser UI for annotating individual
observations with SUCCEED / SUBOPTIMAL / FAILED labels.

Annotations are saved locally and written to Langfuse.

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

from datetime import UTC  # noqa: E402

from _shared import (  # noqa: E402
    EXPERIMENT_DIR,
    SeverityLevel,
    get_langfuse_api_client,
    load_mapping,
    load_sessions_from_dir,
    save_json,
)

ANNOTATIONS_FILE = EXPERIMENT_DIR / "annotations.json"

_sessions_cache: dict[str, dict] = {}
_annotations: dict[str, dict] = {}


def _load_annotations() -> None:
    global _annotations  # noqa: PLW0603
    if ANNOTATIONS_FILE.exists():
        _annotations = json.loads(ANNOTATIONS_FILE.read_text(encoding="utf-8"))


def _save_annotations() -> None:
    save_json(ANNOTATIONS_FILE, _annotations)


def _write_to_langfuse(
    observation_id: str,
    trace_id: str,
    label: str,
    rationale: str,
    score_config_name: str,
) -> str | None:
    """Write an annotation score to Langfuse. Returns error message or None."""
    try:
        api = get_langfuse_api_client()
    except OSError:
        return "Langfuse env vars not set"

    label_to_value = {
        SeverityLevel.SUCCEED.value: 2,
        SeverityLevel.SUBOPTIMAL.value: 1,
        SeverityLevel.FAILED.value: 0,
    }

    try:
        import uuid
        from datetime import datetime

        from langfuse.api.resources.ingestion.types.create_score_body import (
            CreateScoreBody,
        )
        from langfuse.api.resources.ingestion.types.ingestion_event import (
            IngestionEvent_ScoreCreate,
        )
        from langfuse.api.resources.ingestion.types.sdk_log_body import (
            SdkLogBody,  # noqa: F401
        )

        event_id = str(uuid.uuid4())
        api.ingestion.batch(
            batch=[
                IngestionEvent_ScoreCreate(
                    body=CreateScoreBody(
                        id=event_id,
                        name=score_config_name,
                        trace_id=trace_id,
                        observation_id=observation_id,
                        value=label_to_value.get(label, 0),
                        string_value=label,
                        comment=rationale or None,
                        source="ANNOTATION",
                    ),
                    id=event_id,
                    timestamp=datetime.now(tz=UTC),
                    metadata=None,
                ),
            ],
        )
        return None
    except Exception as exc:
        return str(exc)


class AnnotationHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        params = parse_qs(parsed.query)

        if path == "" or path == "/":
            self._serve_html()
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
        html_path = EXPERIMENT_DIR / "annotation.html"
        if not html_path.exists():
            self.send_error(404, "annotation.html not found")
            return
        content = html_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _get_grader_info(self) -> dict:
        try:
            mapping = load_mapping()
            grader_name = mapping.get("grader", "")
        except Exception:
            return {"grader": "", "evidence_windows": ["single", "cumulative", "full"]}

        evidence_windows = ["single", "cumulative", "full"]
        try:
            from metis.library import graders as catalog  # noqa: E402

            cls = getattr(catalog, grader_name, None)
            if cls and hasattr(cls, "taxonomy"):
                evidence_windows = [ew.value for ew in cls.taxonomy.evidence_windows]
        except Exception:
            pass

        return {"grader": grader_name, "evidence_windows": evidence_windows}

    def _get_sessions(self) -> list[dict]:
        result = []
        try:
            mapping = load_mapping()
            recommended = set(mapping.get("recommended_tasks", []))
        except Exception:
            recommended = set()

        for sid, data in _sessions_cache.items():
            obs_count = len(data.get("observations", []))
            annotated_count = sum(
                1
                for o in data.get("observations", [])
                if f"{sid}/{o['id']}" in _annotations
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
        score_config_name = body.get(
            "score_config_name", "ToolChoiceAppropriatenessGrader"
        )

        if not session_id or not obs_id or not label:
            return {"error": "session_id, observation_id, and label are required"}
        if label not in {lv.value for lv in SeverityLevel}:
            return {
                "error": f"label must be one of {', '.join(lv.value for lv in SeverityLevel)}"
            }

        key = f"{session_id}/{obs_id}"

        trace_id = ""
        session_data = _sessions_cache.get(session_id, {})
        for obs in session_data.get("observations", []):
            if obs["id"] == obs_id:
                trace_id = obs.get("trace_id", "")
                break

        _annotations[key] = {
            "session_id": session_id,
            "observation_id": obs_id,
            "label": label,
            "rationale": rationale,
        }
        _save_annotations()

        langfuse_error = _write_to_langfuse(
            obs_id, trace_id, label, rationale, score_config_name
        )

        return {
            "status": "saved",
            "key": key,
            "langfuse": "written" if not langfuse_error else f"error: {langfuse_error}",
        }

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

    from _shared import load_sessions_from_langfuse  # noqa: E402

    parser = argparse.ArgumentParser(description="Annotation server.")
    parser.add_argument(
        "--traces-dir",
        type=Path,
        default=None,
        help="Directory with SessionTraces JSON files. If omitted, fetches from Langfuse.",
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
