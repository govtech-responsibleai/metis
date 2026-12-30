#!/usr/bin/env python3
"""Browser UI for reviewing generated perturbation drafts.

Run ``perturb.py --generate`` first to create drafts, then use this server
to approve, reject, or redraft them in batch.

Usage:
    python review_perturbations.py --traces-dir traces/originals
    python review_perturbations.py --traces-dir traces/originals --port 8081
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    EXPERIMENT_DIR,
    PerturbationType,
    kind_in_use,
    original_trace_path,
    save_json,
)

DRAFTS_DIR = EXPERIMENT_DIR / "drafts"
MANIFEST_PATH = EXPERIMENT_DIR / "perturbations.json"

_drafts: list[dict] = []


def _load_drafts() -> None:
    global _drafts  # noqa: PLW0603
    drafts_file = DRAFTS_DIR / "drafts.json"
    if drafts_file.exists():
        _drafts = json.loads(drafts_file.read_text(encoding="utf-8"))


def _save_drafts() -> None:
    save_json(DRAFTS_DIR / "drafts.json", _drafts)


class ReviewHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/")

        if path == "" or path == "/":
            self._serve_html()
        elif path == "/api/drafts":
            from perturb import describe_draft

            self._json_response(
                [
                    {
                        **d,
                        "change": describe_draft(
                            PerturbationType(d["perturbation_type"]), d["perturbation"]
                        ),
                    }
                    for d in _drafts
                    if kind_in_use(d)
                ]
            )
        else:
            self.send_error(404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/")

        if path == "/api/review":
            body = self._read_body()
            self._json_response(self._review(body))
        elif path == "/api/approve-all":
            self._json_response(self._approve_all())
        else:
            self.send_error(404)

    def _review(self, body: dict) -> dict:
        idx = body.get("index")
        action = body.get("action", "")
        if idx is None or idx < 0 or idx >= len(_drafts):
            return {"error": "invalid index"}
        if action not in ("approve", "reject", "skip"):
            return {"error": "action must be approve, reject, or skip"}

        draft = _drafts[idx]
        if not kind_in_use(draft):
            return {"error": f"{draft.get('perturbation_type')} is no longer used."}
        draft["review"] = action

        if action == "approve":
            self._apply_draft(draft)

        _save_drafts()
        return {"status": "ok", "index": idx, "action": action}

    def _approve_all(self) -> dict:
        count = 0
        for draft in _drafts:
            if kind_in_use(draft) and draft.get("review") not in ("approve", "reject"):
                draft["review"] = "approve"
                self._apply_draft(draft)
                if draft.get("review") == "approve":
                    count += 1
        _save_drafts()
        self._save_manifest()
        return {"status": "ok", "approved": count}

    def _apply_draft(self, draft: dict) -> None:
        from perturb import _apply_perturbation

        source_path = original_trace_path(draft["session_id"])
        if not source_path.exists():
            draft["error"] = f"trace not found: {source_path}"
            return

        ptype = PerturbationType(draft["perturbation_type"])
        try:
            out_path = _apply_perturbation(
                source_path, ptype, draft["observation_id"], draft["perturbation"]
            )
            draft["output_path"] = str(out_path)
        except Exception as exc:
            # A draft that can't make its copy stays unapproved, with the
            # reason, so an approval always means a saved copy.
            draft["review"] = None
            draft["error"] = str(exc)

    def _save_manifest(self) -> None:
        approved = [
            {
                "session_id": d["session_id"],
                "perturbation_type": d["perturbation_type"],
                "observation_id": d["observation_id"],
                "observation_name": d["observation_name"],
                "position": d.get("position", ""),
                "original_tool": d["observation_name"],
                "replacement_tool": d["perturbation"].get("replacement_tool_name"),
                "reasoning": d["perturbation"].get("reasoning", ""),
            }
            for d in _drafts
            if d.get("review") == "approve"
        ]
        existing = []
        if MANIFEST_PATH.exists():
            existing = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        existing.extend(approved)
        save_json(MANIFEST_PATH, existing)

    def _serve_html(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(_REVIEW_HTML.encode("utf-8"))

    def _json_response(self, data: object) -> None:
        body = json.dumps(data, default=str).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        return json.loads(raw) if raw else {}

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass


_REVIEW_HTML = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Review Perturbations</title>
<style>
:root {
  --bg: #0f1117; --surface: #1a1d27; --surface2: #22253a;
  --border: #2a2d3a; --text: #e1e4ed; --muted: #8b8fa3;
  --accent: #6366f1; --correct: #22c55e; --incorrect: #ef4444;
  --radius: 8px; --mono: 'SF Mono', 'Fira Code', 'Consolas', monospace;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
::-webkit-scrollbar { width: 8px; } ::-webkit-scrollbar-track { background: var(--surface); }
::-webkit-scrollbar-thumb { background: #555; border-radius: 4px; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.5;
  height: 100vh; display: flex; flex-direction: column; overflow: hidden;
}
.header {
  display: flex; align-items: center; gap: 1rem;
  padding: 0.75rem 1.25rem; border-bottom: 1px solid var(--border);
  background: var(--surface); flex-shrink: 0;
}
.header h1 { font-size: 1rem; font-weight: 600; }
.header .stats { margin-left: auto; font-size: 0.8125rem; color: var(--muted); }
.btn {
  padding: 0.375rem 0.75rem; border-radius: var(--radius);
  font-size: 0.75rem; font-weight: 600; cursor: pointer;
  border: 1px solid var(--border); background: var(--surface2); color: var(--text);
}
.btn:hover { background: var(--border); }
.btn-approve { border-color: var(--correct); color: var(--correct); }
.btn-approve:hover { background: var(--correct); color: #000; }
.btn-reject { border-color: var(--incorrect); color: var(--incorrect); }
.btn-reject:hover { background: var(--incorrect); color: #000; }
.btn-approve-all { border-color: var(--correct); color: var(--correct); font-size: 0.8125rem; padding: 0.5rem 1rem; }
.btn-approve-all:hover { background: var(--correct); color: #000; }
.main { flex: 1; overflow-y: auto; padding: 1rem; }
.draft-card {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 1rem; margin-bottom: 0.75rem;
}
.draft-card.approved { border-left: 3px solid var(--correct); opacity: 0.6; }
.draft-card.rejected { border-left: 3px solid var(--incorrect); opacity: 0.4; }
.draft-header {
  display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.75rem; flex-wrap: wrap;
}
.draft-header .task { font-weight: 700; font-size: 0.875rem; }
.badge {
  display: inline-block; padding: 0.125rem 0.5rem; border-radius: 999px;
  font-size: 0.75rem; font-weight: 700; text-transform: uppercase;
}
.badge-swap { background: rgba(234,179,8,0.15); color: #eab308; }
.badge-downgrade { background: rgba(99,102,241,0.15); color: var(--accent); }
.badge-removal { background: rgba(239,68,68,0.15); color: var(--incorrect); }
.badge-approved { background: rgba(34,197,94,0.15); color: var(--correct); }
.badge-rejected { background: rgba(239,68,68,0.15); color: var(--incorrect); }
.badge-pending { background: rgba(139,143,163,0.08); color: var(--muted); font-style: italic; }
.detail { font-size: 0.8125rem; margin-bottom: 0.5rem; }
.detail-label { color: var(--muted); font-size: 0.75rem; text-transform: uppercase; }
.detail-value { font-family: var(--mono); font-size: 0.75rem; }
.reasoning { font-size: 0.8125rem; color: var(--muted); margin: 0.5rem 0; font-style: italic; }
.actions { display: flex; gap: 0.5rem; margin-top: 0.75rem; }
</style>
</head>
<body>
<div class="header">
  <h1>Review Perturbations</h1>
  <button class="btn btn-approve-all" onclick="approveAll()">Approve all pending</button>
  <span class="stats" id="stats">Loading...</span>
</div>
<div class="main" id="drafts-list"></div>

<script>
let drafts = [];

async function load() {
  const r = await fetch('/api/drafts');
  drafts = await r.json();
  render();
}

function ptBadge(type) {
  const cls = {
    TOOL_SWAP: 'badge-swap', TOOL_DOWNGRADE: 'badge-downgrade',
    TOOL_REMOVAL: 'badge-removal',
  }[type] || 'badge-pending';
  return `<span class="badge ${cls}">${type}</span>`;
}

function statusBadge(review) {
  if (review === 'approve') return '<span class="badge badge-approved">approved</span>';
  if (review === 'reject') return '<span class="badge badge-rejected">rejected</span>';
  return '<span class="badge badge-pending">pending</span>';
}

function escHtml(s) { const d = document.createElement('div'); d.textContent = s; return d.innerHTML; }

function render() {
  const pending = drafts.filter(d => !d.review || d.review === 'skip').length;
  const approved = drafts.filter(d => d.review === 'approve').length;
  const rejected = drafts.filter(d => d.review === 'reject').length;
  document.getElementById('stats').textContent =
    `${approved} approved, ${rejected} rejected, ${pending} pending — ${drafts.length} total`;

  const list = document.getElementById('drafts-list');
  list.innerHTML = drafts.map((d, i) => {
    const p = d.perturbation || {};
    const reasoning = p.reasoning || '';
    const reviewCls = d.review === 'approve' ? 'approved' : d.review === 'reject' ? 'rejected' : '';
    const isPending = !d.review || d.review === 'skip';

    return `<div class="draft-card ${reviewCls}">
      <div class="draft-header">
        <span class="task">${escHtml(d.task || '')}:${escHtml(d.trial || '')}</span>
        ${ptBadge(d.perturbation_type)}
        ${statusBadge(d.review)}
        <span style="color:var(--muted);font-size:0.75rem">obs: ${escHtml(d.observation_name || '')} (turn ${(d.turn_index||0)+1})</span>
      </div>
      <div class="detail">
        <span class="detail-label">Original tool:</span> <span class="detail-value">${escHtml(d.observation_name || '')}</span>
      </div>
      <div class="detail">
        <span class="detail-label">Change:</span> <span class="detail-value">${escHtml(d.change || '')}</span>
      </div>${d.error ? `
      <div class="detail"><span class="detail-label">Approving failed:</span> <span class="detail-value">${escHtml(d.error)}</span></div>` : ''}
      <div class="reasoning">${escHtml(reasoning)}</div>
      ${isPending ? `<div class="actions">
        <button class="btn btn-approve" onclick="review(${i},'approve')">Approve</button>
        <button class="btn btn-reject" onclick="review(${i},'reject')">Reject</button>
      </div>` : ''}
    </div>`;
  }).join('');
}

async function review(idx, action) {
  const r = await fetch('/api/review', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({index: idx, action}),
  });
  const result = await r.json();
  if (result.status === 'ok') {
    drafts[idx].review = action;
    render();
  }
}

async function approveAll() {
  if (!confirm('Approve all pending perturbations?')) return;
  const r = await fetch('/api/approve-all', {method: 'POST'});
  const result = await r.json();
  if (result.status === 'ok') {
    alert(`Approved ${result.approved} perturbations`);
    load();
  }
}

load();
</script>
</body>
</html>
"""


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Review perturbation drafts.")
    parser.add_argument("--port", type=int, default=8081, help="Port (default 8081).")
    args = parser.parse_args()

    _load_drafts()
    if not _drafts:
        print("No drafts found. Run `python perturb.py --generate` first.")
        sys.exit(1)

    pending = sum(1 for d in _drafts if not d.get("review"))
    approved = sum(1 for d in _drafts if d.get("review") == "approve")
    print(f"Loaded {len(_drafts)} drafts ({pending} pending, {approved} approved)")

    server = HTTPServer(("127.0.0.1", args.port), ReviewHandler)
    print(f"\nReview server running at http://localhost:{args.port}")
    print("Press Ctrl+C to stop.\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
        server.server_close()


if __name__ == "__main__":
    main()
