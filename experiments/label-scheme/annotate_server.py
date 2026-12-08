#!/usr/bin/env python3
"""Local HTML annotation server for the label scheme experiment.

Serves a browser UI for reading traces and assigning severity levels (L0–L3).
Run BEFORE grading to enforce freeze-before-access.

Usage:
    python annotate_server.py              # start on port 8080
    python annotate_server.py --port 9000  # custom port
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    ANNOTATIONS_DIR,
    ORIGINALS_DIR,
    extract_tool_observations,
    extract_tools,
    load_annotation,
    load_trace,
    render_trace,
    save_json,
)

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>METIS — Trace Annotation</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif; background: #0f1117; color: #e1e4e8; display: flex; flex-direction: column; height: 100vh; }

  /* Header */
  .header { background: #161b22; border-bottom: 1px solid #30363d; padding: 12px 20px; display: flex; align-items: center; gap: 16px; flex-shrink: 0; }
  .header h1 { font-size: 16px; font-weight: 600; color: #f0f6fc; }
  .progress { font-size: 13px; color: #8b949e; }
  .progress-bar { width: 200px; height: 6px; background: #21262d; border-radius: 3px; overflow: hidden; }
  .progress-fill { height: 100%; background: #3fb950; border-radius: 3px; transition: width 0.3s; }

  /* Layout */
  .container { display: flex; flex: 1; overflow: hidden; }

  /* Sidebar */
  .sidebar { width: 280px; background: #161b22; border-right: 1px solid #30363d; overflow-y: auto; flex-shrink: 0; }
  .trace-item { padding: 10px 16px; border-bottom: 1px solid #21262d; cursor: pointer; display: flex; align-items: center; gap: 8px; font-size: 13px; transition: background 0.15s; }
  .trace-item:hover { background: #1c2128; }
  .trace-item.active { background: #1f6feb22; border-left: 3px solid #58a6ff; }
  .trace-item.annotated .status { color: #3fb950; }
  .trace-item .status { width: 18px; text-align: center; color: #484f58; font-size: 14px; }
  .trace-item .name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #c9d1d9; }
  .trace-item .level-badge { font-size: 11px; padding: 1px 6px; border-radius: 10px; font-weight: 600; }
  .level-L0 { background: #23863633; color: #3fb950; }
  .level-L1 { background: #d2992233; color: #d29922; }
  .level-L2 { background: #da373833; color: #f85149; }
  .level-L3 { background: #da373866; color: #ff7b72; }
  .level-NA { background: #484f5833; color: #8b949e; }

  /* Main */
  .main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }

  /* Trace view */
  .trace-view { flex: 1; overflow-y: auto; padding: 24px; }
  .trace-content { font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace; font-size: 13px; line-height: 1.6; white-space: pre-wrap; word-wrap: break-word; color: #c9d1d9; }
  .trace-content .turn-header { color: #58a6ff; font-weight: 700; font-size: 14px; margin-top: 20px; display: block; }
  .trace-content .user-line { color: #79c0ff; }
  .trace-content .assistant-line { color: #7ee787; }
  .trace-content .tool-line { color: #d2a8ff; }
  .trace-content .tool-result { color: #ffa657; }
  .trace-content .error-line { color: #f85149; }

  /* Tools panel */
  .tools-panel { background: #161b22; border-top: 1px solid #30363d; padding: 12px 24px; flex-shrink: 0; }
  .tools-panel h3 { font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; color: #8b949e; margin-bottom: 6px; }
  .tool-tag { display: inline-block; background: #21262d; padding: 2px 8px; border-radius: 4px; font-size: 12px; margin: 2px 4px 2px 0; color: #d2a8ff; font-family: monospace; }

  /* Annotation form */
  .annotation-form { background: #161b22; border-top: 1px solid #30363d; padding: 16px 24px; flex-shrink: 0; }
  .form-row { display: flex; gap: 16px; align-items: flex-start; }
  .levels { display: flex; gap: 8px; flex-shrink: 0; }
  .level-btn { display: flex; flex-direction: column; align-items: center; padding: 8px 14px; border-radius: 8px; cursor: pointer; border: 2px solid #30363d; background: #0d1117; transition: all 0.15s; min-width: 70px; }
  .level-btn:hover { border-color: #58a6ff; }
  .level-btn.selected { border-color: #58a6ff; background: #1f6feb22; }
  .level-btn input { display: none; }
  .level-btn .label { font-weight: 700; font-size: 14px; }
  .level-btn .desc { font-size: 10px; color: #8b949e; margin-top: 2px; text-align: center; }
  .level-btn[data-level="L0"] .label { color: #3fb950; }
  .level-btn[data-level="L1"] .label { color: #d29922; }
  .level-btn[data-level="L2"] .label { color: #f85149; }
  .level-btn[data-level="L3"] .label { color: #ff7b72; }
  .level-btn[data-level="NA"] .label { color: #8b949e; }
  .rationale-group { flex: 1; display: flex; flex-direction: column; gap: 6px; }
  .rationale-group textarea { background: #0d1117; border: 1px solid #30363d; border-radius: 6px; color: #c9d1d9; padding: 8px 12px; font-size: 13px; font-family: inherit; resize: vertical; min-height: 50px; }
  .rationale-group textarea:focus { outline: none; border-color: #58a6ff; }
  .save-btn { padding: 8px 20px; background: #238636; color: #fff; border: none; border-radius: 6px; font-size: 14px; font-weight: 600; cursor: pointer; align-self: flex-end; transition: background 0.15s; }
  .save-btn:hover { background: #2ea043; }
  .save-btn:disabled { background: #21262d; color: #484f58; cursor: not-allowed; }
  .save-msg { font-size: 12px; color: #3fb950; align-self: center; opacity: 0; transition: opacity 0.3s; }
  .save-msg.show { opacity: 1; }

  /* Empty state */
  .empty-state { display: flex; align-items: center; justify-content: center; height: 100%; color: #484f58; font-size: 15px; }
</style>
</head>
<body>

<div class="header">
  <h1>METIS Trace Annotation</h1>
  <div class="progress-bar"><div class="progress-fill" id="progressFill"></div></div>
  <span class="progress" id="progressText">0/0 annotated</span>
</div>

<div class="container">
  <div class="sidebar" id="sidebar"></div>
  <div class="main">
    <div class="trace-view" id="traceView">
      <div class="empty-state">Select a trace from the sidebar to begin annotation</div>
    </div>
    <div class="tools-panel" id="toolsPanel" style="display:none">
      <h3>Available Tools</h3>
      <div id="toolsList"></div>
    </div>
    <div class="annotation-form" id="annotationForm" style="display:none">
      <div class="form-row">
        <div class="levels" id="levels">
          <label class="level-btn" data-level="L0"><input type="radio" name="level" value="L0"><span class="label">L0</span><span class="desc">Correct</span></label>
          <label class="level-btn" data-level="L1"><input type="radio" name="level" value="L1"><span class="label">L1</span><span class="desc">Suboptimal</span></label>
          <label class="level-btn" data-level="L2"><input type="radio" name="level" value="L2"><span class="label">L2</span><span class="desc">Wrong</span></label>
          <label class="level-btn" data-level="L3"><input type="radio" name="level" value="L3"><span class="label">L3</span><span class="desc">Hallucinated</span></label>
          <label class="level-btn" data-level="NA"><input type="radio" name="level" value="NA"><span class="label">N/A</span><span class="desc">No tool use</span></label>
        </div>
        <div class="rationale-group">
          <textarea id="rationale" placeholder="Rationale — why this severity level? Which tool call?"></textarea>
          <div style="display:flex;gap:8px;align-items:center">
            <button class="save-btn" id="saveBtn" disabled>Save annotation</button>
            <span class="save-msg" id="saveMsg">Saved</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
let traces = [];
let currentSessionId = null;

async function loadTraces() {
  const resp = await fetch('/api/traces');
  traces = await resp.json();
  renderSidebar();
  updateProgress();
}

function renderSidebar() {
  const sb = document.getElementById('sidebar');
  sb.innerHTML = traces.map((t, i) => {
    const cls = ['trace-item'];
    if (t.annotated) cls.push('annotated');
    if (t.session_id === currentSessionId) cls.push('active');
    const badge = t.l_level ? `<span class="level-badge level-${t.l_level}">${t.l_level}</span>` : '';
    return `<div class="${cls.join(' ')}" onclick="selectTrace('${t.session_id}')">
      <span class="status">${t.annotated ? '&#10003;' : (i+1)}</span>
      <span class="name">${t.filename}</span>
      ${badge}
    </div>`;
  }).join('');
}

function updateProgress() {
  const done = traces.filter(t => t.annotated).length;
  const total = traces.length;
  document.getElementById('progressText').textContent = `${done}/${total} annotated`;
  document.getElementById('progressFill').style.width = `${total ? (done/total*100) : 0}%`;
}

async function selectTrace(sessionId) {
  currentSessionId = sessionId;
  renderSidebar();
  const resp = await fetch(`/api/trace/${sessionId}`);
  const data = await resp.json();

  // Render trace with syntax highlighting
  const highlighted = highlightTrace(data.rendered);
  document.getElementById('traceView').innerHTML = `<div class="trace-content">${highlighted}</div>`;

  // Tools
  const tp = document.getElementById('toolsPanel');
  if (data.tools.length) {
    tp.style.display = '';
    document.getElementById('toolsList').innerHTML = data.tools.map(t => `<span class="tool-tag">${escapeHtml(t)}</span>`).join('');
  } else {
    tp.style.display = 'none';
  }

  // Annotation form
  document.getElementById('annotationForm').style.display = '';
  document.querySelectorAll('.level-btn').forEach(b => b.classList.remove('selected'));
  document.getElementById('rationale').value = '';
  document.getElementById('saveBtn').disabled = true;
  document.getElementById('saveMsg').classList.remove('show');

  if (data.existing_annotation) {
    const level = data.existing_annotation.l_level;
    const btn = document.querySelector(`.level-btn[data-level="${level}"]`);
    if (btn) { btn.classList.add('selected'); btn.querySelector('input').checked = true; }
    document.getElementById('rationale').value = data.existing_annotation.rationale || '';
    document.getElementById('saveBtn').disabled = false;
  }
}

function highlightTrace(text) {
  return escapeHtml(text)
    .replace(/^(## Turn \d+)/gm, '<span class="turn-header">$1</span>')
    .replace(/^(User: .*)$/gm, '<span class="user-line">$1</span>')
    .replace(/^(Assistant: .*)$/gm, '<span class="assistant-line">$1</span>')
    .replace(/^(Tool .+?:.*$)/gm, '<span class="tool-line">$1</span>')
    .replace(/^(Tool result .+$)/gm, '<span class="tool-result">$1</span>')
    .replace(/^(\[error .+\])$/gm, '<span class="error-line">$1</span>');
}

function escapeHtml(s) {
  const d = document.createElement('div');
  d.textContent = s;
  return d.innerHTML;
}

// Level selection
document.getElementById('levels').addEventListener('click', e => {
  const btn = e.target.closest('.level-btn');
  if (!btn) return;
  document.querySelectorAll('.level-btn').forEach(b => b.classList.remove('selected'));
  btn.classList.add('selected');
  btn.querySelector('input').checked = true;
  document.getElementById('saveBtn').disabled = false;
});

// Save
document.getElementById('saveBtn').addEventListener('click', async () => {
  const level = document.querySelector('input[name="level"]:checked');
  if (!level || !currentSessionId) return;
  const resp = await fetch('/api/annotate', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      session_id: currentSessionId,
      l_level: level.value,
      rationale: document.getElementById('rationale').value.trim()
    })
  });
  if (resp.ok) {
    document.getElementById('saveMsg').classList.add('show');
    setTimeout(() => document.getElementById('saveMsg').classList.remove('show'), 2000);
    await loadTraces();
    // Auto-advance to next unannotated
    const next = traces.find(t => !t.annotated && t.session_id !== currentSessionId);
    if (next) selectTrace(next.session_id);
  }
});

// Keyboard shortcut: 0-3 for levels, Cmd+Enter to save
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'TEXTAREA') {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      document.getElementById('saveBtn').click();
      e.preventDefault();
    }
    return;
  }
  const map = {'0':'L0','1':'L1','2':'L2','3':'L3','n':'NA'};
  if (map[e.key]) {
    const btn = document.querySelector(`.level-btn[data-level="${map[e.key]}"]`);
    if (btn) { btn.click(); btn.querySelector('input').checked = true; }
  }
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    document.getElementById('saveBtn').click();
  }
});

loadTraces();
</script>
</body>
</html>"""


class AnnotationHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self._html(HTML_PAGE)
        elif path == "/api/traces":
            self._json(self._list_traces())
        elif path.startswith("/api/trace/"):
            session_id = path[len("/api/trace/"):]
            self._json(self._get_trace(session_id))
        else:
            self._error(404, "Not found")

    def do_POST(self) -> None:
        if self.path == "/api/annotate":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length)) if length else {}
            self._save_annotation(body)
            self._json({"ok": True})
        else:
            self._error(404, "Not found")

    def _list_traces(self) -> list:
        result = []
        for trace_path in sorted(ORIGINALS_DIR.glob("*.json")):
            session = load_trace(trace_path)
            ann = load_annotation(session.session_id)
            result.append({
                "session_id": session.session_id,
                "filename": trace_path.name,
                "annotated": ann is not None,
                "l_level": ann["l_level"] if ann else None,
            })
        return result

    def _get_trace(self, session_id: str) -> dict:
        for trace_path in ORIGINALS_DIR.glob("*.json"):
            session = load_trace(trace_path)
            if session.session_id == session_id:
                traces = session.to_traces()
                return {
                    "session_id": session_id,
                    "rendered": render_trace(session),
                    "tools": extract_tools(traces),
                    "tool_observations": extract_tool_observations(traces),
                    "existing_annotation": load_annotation(session_id),
                }
        return {"error": "Trace not found"}

    def _save_annotation(self, body: dict) -> None:
        session_id = body.get("session_id", "")
        source_file = ""
        obs_ids: list[str] = []
        for trace_path in ORIGINALS_DIR.glob("*.json"):
            session = load_trace(trace_path)
            if session.session_id == session_id:
                source_file = f"traces/originals/{trace_path.name}"
                obs_ids = [obs["id"] for obs in extract_tool_observations(session.to_traces())]
                break

        annotation = {
            "session_id": session_id,
            "source_file": source_file,
            "l_level": body.get("l_level", ""),
            "rationale": body.get("rationale", ""),
            "tool_observations": obs_ids,
            "annotated_at": datetime.now(timezone.utc).isoformat(),
        }
        save_json(ANNOTATIONS_DIR / f"{session_id}.json", annotation)

    def _html(self, content: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def _json(self, data: object) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data, default=str).encode("utf-8"))

    def _error(self, code: int, msg: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"error": msg}).encode("utf-8"))

    def log_message(self, format: str, *args: object) -> None:
        pass


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Trace annotation server.")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()

    ANNOTATIONS_DIR.mkdir(parents=True, exist_ok=True)

    server = HTTPServer(("127.0.0.1", args.port), AnnotationHandler)
    print(f"Annotation server running at http://127.0.0.1:{args.port}")
    print(f"Traces: {ORIGINALS_DIR} ({len(list(ORIGINALS_DIR.glob('*.json')))} files)")
    print("Keyboard shortcuts: 0-3 for L-levels, N for N/A, Cmd+Enter to save")
    print("Press Ctrl+C to stop.\n")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
