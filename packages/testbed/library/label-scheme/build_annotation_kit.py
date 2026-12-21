#!/usr/bin/env python3
"""Build blinded annotation kits for human grading of the label scheme experiment.

Collects all traces (originals + perturbed), assigns shuffled random IDs, renders
each to standalone HTML, and packages a zip per annotator with a blank answer sheet.

Usage:
    python build_annotation_kit.py --traces-dir path/to/originals
    python build_annotation_kit.py --traces-dir path/to/originals --annotators 4
    python build_annotation_kit.py --traces-dir path/to/originals --out-dir kits/
"""

from __future__ import annotations

import csv
import io
import json
import random
import sys
import zipfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    ALL_SCHEMES,
    EXPERIMENT_DIR,
    PerturbationType,
    collect_trace_files,
    load_trace,
    process_session_for_annotation,
    session_id_from_path,
)

# ---------------------------------------------------------------------------
# Scheme ordering (Latin square)
# ---------------------------------------------------------------------------

_SCHEME_NAMES = [s.value for s in ALL_SCHEMES]

_LATIN_SQUARE = [
    _SCHEME_NAMES[i:] + _SCHEME_NAMES[:i] for i in range(len(_SCHEME_NAMES))
]


def _scheme_order(annotator_index: int) -> list[str]:
    """Return the scheme ordering for this annotator (Latin square rotation)."""
    return _LATIN_SQUARE[annotator_index % len(_LATIN_SQUARE)]


# ---------------------------------------------------------------------------
# Trace ID mapping
# ---------------------------------------------------------------------------


def _build_trace_map(
    trace_files: list[Path],
) -> list[dict]:
    """Build shuffled mapping from random trace-id to real session info."""
    entries = []
    for path in trace_files:
        sid = session_id_from_path(path)

        perturbation_type = PerturbationType.NONE.value
        for pt in PerturbationType:
            if pt == PerturbationType.NONE:
                continue
            if sid.endswith(f"_{pt.value}"):
                perturbation_type = pt.value
                break

        entries.append(
            {
                "file": path.name,
                "session_id": sid,
                "perturbation_type": perturbation_type,
                "path": str(path),
            }
        )

    random.shuffle(entries)

    for i, entry in enumerate(entries, start=1):
        entry["trace_id"] = f"trace-{i:03d}"

    return entries


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

_TRACE_CSS = """\
:root {
  --bg: #0f1117; --surface: #1a1d27; --surface2: #22253a;
  --border: #2a2d3a; --text: #e1e4ed; --muted: #8b8fa3;
  --accent: #6366f1;
  --highlight: rgba(99, 102, 241, 0.12);
  --radius: 8px; --mono: 'SF Mono', 'Fira Code', 'Consolas', monospace;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: var(--surface); }
::-webkit-scrollbar-thumb { background: #555; border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: #777; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.6;
  padding: 2rem; max-width: 900px; margin: 0 auto;
}
h1 { font-size: 1.25rem; font-weight: 600; margin-bottom: 1rem; color: var(--accent); }
h2 { font-size: 1rem; font-weight: 600; margin-top: 1.5rem; margin-bottom: 0.5rem; }
.meta { font-size: 0.8125rem; color: var(--muted); margin-bottom: 1.5rem; }
.obs-card {
  background: var(--surface2); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 1rem; margin-bottom: 0.75rem;
}
.obs-type {
  display: inline-block; font-size: 0.6875rem; font-weight: 700;
  padding: 0.125rem 0.5rem; border-radius: 999px; text-transform: uppercase;
}
.obs-type-generation { background: rgba(99,102,241,0.15); color: var(--accent); }
.obs-type-tool { background: rgba(234,179,8,0.15); color: #eab308; }
.obs-name { font-size: 0.8125rem; font-weight: 600; margin-left: 0.5rem; }
.tools-section {
  font-size: 0.75rem; margin: 0.5rem 0; padding: 0.5rem;
  background: var(--bg); border-radius: var(--radius);
}
.tools-section h4 {
  font-size: 0.6875rem; color: var(--muted); text-transform: uppercase;
  margin-bottom: 0.25rem;
}
.tool-item { font-family: var(--mono); font-size: 0.75rem; padding: 0.125rem 0; }
.trace-render {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
  font-size: 0.8125rem; line-height: 1.6;
  word-break: break-word; color: var(--text);
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 1rem; margin-top: 1rem;
}
.trace-render .turn-card {
  border-left: 2px solid var(--border); padding: 0.75rem 0 0.75rem 0.75rem;
  margin-bottom: 1rem;
}
.trace-render .turn-card:last-child { margin-bottom: 0; }
.trace-render .turn-heading {
  font-weight: 700; color: var(--accent); display: block;
  font-size: 0.8125rem; margin-bottom: 0.5rem;
}
.trace-render .obs-block {
  background: var(--surface2); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 0.625rem 0.75rem;
  margin-bottom: 0.5rem; white-space: pre-wrap;
}
.trace-render .obs-block:last-child { margin-bottom: 0; }
.trace-render .obs-block-label {
  font-family: var(--mono); font-size: 0.75rem; font-weight: 700;
  text-transform: uppercase; letter-spacing: 0.06em;
  margin-bottom: 0.25rem; display: block; opacity: 0.7;
  cursor: pointer; user-select: none;
}
.trace-render .obs-block-label::before { content: '\\25BE '; font-size: 0.625rem; }
.trace-render .obs-block.collapsed .obs-block-label::before { content: '\\25B8 '; }
.trace-render .obs-block.collapsed .obs-block-content { display: none; }
.collapse-btn {
  padding: 0.1875rem 0.5rem; border-radius: var(--radius);
  font-size: 0.75rem; cursor: pointer;
  background: transparent; color: var(--muted); border: 1px solid var(--border);
  margin-bottom: 0.5rem; display: inline-block;
}
.collapse-btn:hover { color: var(--text); background: var(--surface2); }
.trace-render .obs-block-user .obs-block-label { color: #f5f0e8; }
.trace-render .obs-block-user { border-left: 3px solid #f5f0e8; color: #f5f0e8; font-weight: 500; }
.trace-render .obs-block-assistant .obs-block-label { color: #93c5fd; }
.trace-render .obs-block-assistant { border-left: 3px solid #93c5fd; color: #93c5fd; }
.trace-render .obs-block-system .obs-block-label { color: #8b8fa3; }
.trace-render .obs-block-system { border-left: 3px solid #555; color: #8b8fa3; font-size: 0.75rem; }
.trace-render .obs-block-menu .obs-block-label { color: #a78bfa; }
.trace-render .obs-block-menu { border-left: 3px solid #a78bfa; color: #a78bfa; font-family: var(--mono); font-size: 0.75rem; }
.trace-render .obs-block-menu .menu-item { color: #8b7fc7; display: block; }
.trace-render .obs-block-tool-call .obs-block-label { color: #eab308; }
.trace-render .obs-block-tool-call { border-left: 3px solid #eab308; color: #eab308; font-weight: 600; font-family: var(--mono); font-size: 0.75rem; }
.trace-render .obs-block-tool-result .obs-block-label { color: #6ee7b7; }
.trace-render .obs-block-tool-result { border-left: 3px solid #6ee7b7; color: #6ee7b7; font-family: var(--mono); font-size: 0.75rem; }
.trace-render .obs-block-model .obs-block-label { color: #8b8fa3; }
.trace-render .obs-block-model { border-left: 3px solid #555; color: var(--muted); }
.trace-render .obs-block-handoff .obs-block-label { color: #8b8fa3; }
.trace-render .obs-block-handoff { border-left: 3px solid #555; color: var(--muted); font-size: 0.75rem; }
.trace-render .obs-block-error { border-left: 3px solid #ef4444; color: #ef4444; font-weight: 500; }
.trace-render .obs-block.highlight-obs {
  background: var(--highlight); border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent);
}
.trace-render details { display: inline; }
.trace-render details summary {
  cursor: pointer; color: var(--muted); font-size: 0.6875rem;
  display: inline; user-select: none;
}
.trace-render details summary:hover { color: var(--text); }
.trace-render details[open] > .collapsed-content {
  display: block; white-space: pre-wrap; padding: 0.25rem 0;
}
.timer-widget {
  position: fixed; bottom: 1rem; left: 1rem; z-index: 100;
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 0.5rem 0.75rem;
  display: flex; align-items: center; gap: 0.5rem;
  box-shadow: 0 2px 8px rgba(0,0,0,0.3);
}
.timer-display {
  font-family: var(--mono); font-size: 1rem; font-weight: 700;
  color: var(--text); min-width: 5.5rem; text-align: center;
}
.timer-display.running { color: #22c55e; }
.timer-display.paused { color: #eab308; }
.timer-btn {
  padding: 0.25rem 0.5rem; border-radius: var(--radius);
  font-size: 0.6875rem; font-weight: 600; cursor: pointer;
  border: 1px solid var(--border); background: var(--surface2);
  color: var(--text); text-transform: uppercase;
}
.timer-btn:hover { background: var(--border); }
.timer-btn-start { border-color: #22c55e; color: #22c55e; }
.timer-btn-start:hover { background: #22c55e; color: #000; }
.timer-btn-pause { border-color: #eab308; color: #eab308; }
.timer-btn-pause:hover { background: #eab308; color: #000; }
.timer-btn-stop { border-color: #ef4444; color: #ef4444; }
.timer-btn-stop:hover { background: #ef4444; color: #000; }
"""

_TRACE_JS = """\
function escapeHtml(text) {
  var d = document.createElement('div');
  d.textContent = text;
  return d.innerHTML;
}
var BLOCK_STARTERS = [
  { re: /^User: /,                type: 'user',        label: 'User' },
  { re: /^Assistant: /,           type: 'assistant',   label: 'Assistant' },
  { re: /^System prompt /,        type: 'system',      label: 'System prompt' },
  { re: /^Tools offered to /,     type: 'menu',        label: 'Tools offered' },
  { re: /^Model .* called /,      type: 'tool-call',   label: 'Tool call' },
  { re: /^Tool \\S.* \\(/,        type: 'tool-call',   label: 'Tool call' },
  { re: /^Tool result/,           type: 'tool-result', label: 'Tool result' },
  { re: /^Model /,                type: 'model',       label: 'Model' },
  { re: /^Handoff to /,           type: 'handoff',     label: 'Handoff' },
  { re: /^\\S+ returned \\(/,     type: 'handoff',     label: 'Return' },
  { re: /^\\[error[ :]/,          type: 'error',       label: 'Error' },
  { re: /^\\[target error/,       type: 'error',       label: 'Error' },
  { re: /^\\[warning[ :]/,        type: 'error',       label: 'Warning' }
];
function classifyStart(line) {
  for (var i = 0; i < BLOCK_STARTERS.length; i++) {
    if (BLOCK_STARTERS[i].re.test(line)) return BLOCK_STARTERS[i];
  }
  return null;
}
function isMenuItemLine(line) { return /^  - \\S+/.test(line); }
function collapseLong(escaped, maxLen) {
  if (escaped.length <= maxLen) return escaped;
  var cut = escaped.lastIndexOf(' ', maxLen);
  var breakAt = cut > maxLen * 0.5 ? cut : maxLen;
  var visible = escaped.substring(0, breakAt);
  var rest = escaped.substring(breakAt);
  return visible + '<details><summary> &#9656; expand</summary>'
    + '<span class="collapsed-content">' + rest + '</span></details>';
}
function parseBlocks(lines) {
  var blocks = [], current = null;
  function flush() { if (current) blocks.push(current); current = null; }
  for (var i = 0; i < lines.length; i++) {
    var line = lines[i];
    if (/^## Turn \\d+/.test(line)) { flush(); blocks.push({type:'turn-heading',lines:[line]}); continue; }
    if (current && current.type === 'menu' && isMenuItemLine(line)) { current.lines.push(line); continue; }
    var starter = classifyStart(line);
    if (starter) { flush(); current = {type:starter.type, label:starter.label, lines:[line]}; }
    else if (current) { current.lines.push(line); }
    else if (line.trim()) { blocks.push({type:'default',lines:[line]}); }
  }
  flush();
  return blocks;
}
var COLLAPSED_DEFAULT = {system:1, handoff:1, menu:1, model:1};
function renderBlock(block, highlightObsName) {
  if (block.type === 'turn-heading') return '<span class="turn-heading">' + escapeHtml(block.lines[0]) + '</span>';
  var text = block.lines.map(function(l){return escapeHtml(l);}).join('\\n');
  var isTC = block.type === 'tool-call', isTR = block.type === 'tool-result';
  var content = (isTC || isTR) && text.length > 200 ? collapseLong(text, 200) : text;
  var hl = highlightObsName && isTC && block.lines[0].indexOf(' called ' + highlightObsName + ':') >= 0;
  var coll = COLLAPSED_DEFAULT[block.type] && !hl ? ' collapsed' : '';
  var cls = 'obs-block obs-block-' + block.type + (hl ? ' highlight-obs' : '') + coll;
  return '<div class="' + cls + '">'
    + '<span class="obs-block-label" onclick="this.parentElement.classList.toggle(\\\'collapsed\\\')">' + escapeHtml(block.label||'') + '</span>'
    + '<div class="obs-block-content">' + content + '</div></div>';
}
function toggleAllBlocks(expand) {
  document.querySelectorAll('.trace-render .obs-block').forEach(function(el) {
    if (expand) el.classList.remove('collapsed'); else el.classList.add('collapsed');
  });
}
function renderTraceText(text, highlightObsName) {
  var lines = text.split('\\n');
  var turnGroups = [], cur = [];
  for (var i = 0; i < lines.length; i++) {
    if (/^## Turn \\d+/.test(lines[i])) { if (cur.length) turnGroups.push(cur); cur = [lines[i]]; }
    else { cur.push(lines[i]); }
  }
  if (cur.length) turnGroups.push(cur);
  var html = '';
  for (var g = 0; g < turnGroups.length; g++) {
    var tl = turnGroups[g];
    var isHeaded = /^## Turn \\d+/.test(tl[0]);
    var blocks = parseBlocks(tl);
    var cardHtml = blocks.map(function(b){return renderBlock(b, highlightObsName);}).join('');
    if (highlightObsName) {
      for (var j = 0; j < blocks.length - 1; j++) {
        if (blocks[j].type === 'tool-call' && blocks[j].lines[0].indexOf(' called ' + highlightObsName + ':') >= 0 && blocks[j+1].type === 'tool-result') {
          cardHtml = cardHtml.replace('obs-block obs-block-tool-result">', 'obs-block obs-block-tool-result highlight-obs">');
          break;
        }
      }
    }
    html += isHeaded ? '<div class="turn-card">' + cardHtml + '</div>' : cardHtml;
  }
  return html;
}

var timerState = { elapsed: 0, interval: null, running: false };
function fmtTime(secs) {
  var h = String(Math.floor(secs / 3600)).padStart(2, '0');
  var m = String(Math.floor((secs % 3600) / 60)).padStart(2, '0');
  var s = String(secs % 60).padStart(2, '0');
  return h + ':' + m + ':' + s;
}
function updateTimerDisplay() {
  var el = document.getElementById('timer-display');
  if (!el) return;
  el.textContent = fmtTime(timerState.elapsed);
  el.classList.toggle('running', timerState.running);
  el.classList.toggle('paused', !timerState.running && timerState.elapsed > 0);
}
function timerStart() {
  if (timerState.running) return;
  timerState.running = true;
  timerState.interval = setInterval(function() {
    timerState.elapsed++;
    updateTimerDisplay();
  }, 1000);
  updateTimerDisplay();
}
function timerPause() {
  if (!timerState.running) return;
  timerState.running = false;
  clearInterval(timerState.interval);
  timerState.interval = null;
  updateTimerDisplay();
}
function timerStop() {
  timerPause();
  timerState.elapsed = 0;
  updateTimerDisplay();
}
function initTimer() { updateTimerDisplay(); }
"""


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_trace_html(trace_id: str, session_data: dict) -> str:
    """Render a single trace to a standalone HTML page."""
    obs_list = session_data.get("observations", [])

    obs_html_parts = []
    for obs in obs_list:
        obs_type = obs.get("type", "UNKNOWN")
        type_cls = (
            "obs-type-generation" if obs_type == "GENERATION" else "obs-type-tool"
        )

        card = '<div class="obs-card">'
        card += f'<span class="obs-type {type_cls}">{_escape_html(obs_type)}</span>'
        card += f'<span class="obs-name">{_escape_html(obs.get("name", ""))}</span>'

        offered = obs.get("offered_tools")
        if offered is not None:
            card += '<div class="tools-section"><h4>Tools offered</h4>'
            if not offered:
                card += '<div class="tool-item" style="color:var(--muted)">none</div>'
            else:
                for t in offered:
                    card += f'<div class="tool-item">{_escape_html(t)}</div>'
            card += "</div>"

        chosen = obs.get("chosen_tools")
        if chosen:
            card += '<div class="tools-section"><h4>Tools chosen</h4>'
            for t in chosen:
                card += f'<div class="tool-item">{_escape_html(t)}</div>'
            card += "</div>"

        card += "</div>"
        obs_html_parts.append(card)

    cumulative_render = ""
    last_obs_name = ""
    if obs_list:
        last_obs = obs_list[-1]
        renders = last_obs.get("renders", {})
        cumulative_render = renders.get("cumulative", renders.get("full", ""))
        last_obs_name = last_obs.get("name", "")

    trace_data_json = json.dumps(cumulative_render)
    highlight_json = json.dumps(last_obs_name)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{trace_id}</title>
<style>{_TRACE_CSS}</style>
</head>
<body>
<h1>{trace_id}</h1>
<div class="meta">
  {len(obs_list)} observation(s) &middot; {session_data.get("turn_count", "?")} turns
</div>

<h2>Observations</h2>
{"".join(obs_html_parts)}

<h2>Evidence window</h2>
<button class="collapse-btn" onclick="toggleAllBlocks(true)">Expand all</button>
<button class="collapse-btn" onclick="toggleAllBlocks(false)">Collapse all</button>
<div class="trace-render" id="context-render"></div>

<script>
{_TRACE_JS}
const traceText = {trace_data_json};
const highlightName = {highlight_json};
document.getElementById('context-render').innerHTML = renderTraceText(traceText, highlightName);
initTimer();
</script>

<div class="timer-widget">
  <span class="timer-display" id="timer-display">00:00:00</span>
  <button class="timer-btn timer-btn-start" onclick="timerStart()">Start</button>
  <button class="timer-btn timer-btn-pause" onclick="timerPause()">Pause</button>
  <button class="timer-btn timer-btn-stop" onclick="timerStop()">Stop</button>
</div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# Answer sheet
# ---------------------------------------------------------------------------


def _build_answer_csv(trace_map: list[dict], scheme_order: list[str]) -> str:
    """Build blank answer sheet CSV with columns in the given scheme order."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    verdict_cols = [f"verdict_{s}" for s in scheme_order]
    writer.writerow(["trace_id"] + verdict_cols + ["confidence", "notes"])

    for entry in sorted(trace_map, key=lambda e: e["trace_id"]):
        writer.writerow([entry["trace_id"]] + [""] * (len(verdict_cols) + 2))

    return buf.getvalue()


# ---------------------------------------------------------------------------
# README
# ---------------------------------------------------------------------------

_VERDICT_DEFINITIONS = {
    "binary": {
        "pass": "The agent picked the right tool for the task.",
        "fail": "The agent picked the wrong tool, or failed to use a tool when one was needed.",
    },
    "ternary": {
        "pass": "The agent picked the right tool for the task.",
        "unsure": "It is unclear whether the tool choice was correct — the evidence is ambiguous.",
        "fail": "The agent picked the wrong tool, or failed to use a tool when one was needed.",
    },
    "graduated": {
        "pass": "Clearly the right tool — the best available option for the task.",
        "borderline_pass": "Likely correct but with minor reservations.",
        "borderline_fail": "Likely incorrect but with some justification.",
        "fail": "Clearly the wrong tool, or no tool when one was needed.",
    },
    "ordinal": {
        "pass": "Clearly the right tool — the best available option for the task.",
        "borderline_pass": "Likely correct but with minor reservations.",
        "unsure": "Genuinely ambiguous — the evidence supports either direction.",
        "borderline_fail": "Likely incorrect but with some justification.",
        "fail": "Clearly the wrong tool, or no tool when one was needed.",
    },
}


def _build_readme(
    scheme_order: list[str],
    trace_count: int,
    num_annotators: int,
) -> str:
    scheme_defs = ""
    for scheme in scheme_order:
        verdicts = _VERDICT_DEFINITIONS.get(scheme, {})
        scheme_defs += f"\n### {scheme.capitalize()}\n\n"
        for verdict, definition in verdicts.items():
            scheme_defs += f"- **{verdict}**: {definition}\n"

    total_judgments = trace_count * len(scheme_order)
    est_minutes = round(total_judgments * 0.5)
    est_hours = est_minutes / 60

    return f"""# Annotation Kit — Label Scheme Experiment

## Study design

This annotation is part of a full-overlap inter-rater reliability study.
**{num_annotators} annotators** each grade every trace — your responses are compared
against the other annotators' and against an LLM grader to determine which label
scheme best captures human judgment.

Your data contributes to:
- **Inter-rater reliability** (Krippendorff's alpha, Cohen's kappa) — do annotators agree?
- **Human-grader agreement** — does the LLM grader match human consensus?
- **Scheme comparison** — which label scheme produces the most consistent results?

## What you are evaluating

Each trace shows an AI agent interacting with tools. Your task is to judge
**whether the agent selected the correct tool** for each observation.

You will grade each trace using **{len(scheme_order)} different label schemes**
(listed below). For each trace, fill in one verdict per scheme.

## Important

- **Blinded**: you do not know which traces are originals and which are modified.
  Judge each trace on its own merits.
- **Independent**: do not discuss your answers with other annotators until all
  responses have been collected.
- **Scheme order**: please fill in the schemes in this order:
  {" → ".join(s.capitalize() for s in scheme_order)}

## Label definitions
{scheme_defs}
## How to annotate

1. Open each `trace-NNN.html` file in your browser
2. Read the observations and the cumulative evidence window
3. For each label scheme, decide your verdict
4. Fill in `answer-sheet.csv` — one row per trace, one column per scheme
5. The **confidence** column is optional: high / medium / low
6. The **notes** column is optional: anything that influenced your decision
7. Each trace page has a **timer** (bottom-left) — use it to track how long
   each trace takes you. Note your total time in the notes when you finish.

## Estimated time

{total_judgments} judgments ({trace_count} traces × {len(scheme_order)} schemes) at ~30 seconds each ≈ **{est_minutes} minutes ({est_hours:.1f} hours)**.
You can split this across multiple sessions.

## When done

Send your completed `answer-sheet.csv` back. Do not share it with other annotators.
"""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Build blinded annotation kits.")
    parser.add_argument(
        "--traces-dir", type=Path, required=True, help="Directory of original traces."
    )
    parser.add_argument(
        "--annotators",
        type=int,
        default=4,
        help="Number of annotator kits to generate (default: 4).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=EXPERIMENT_DIR / "kits",
        help="Output directory for kit zips.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    args = parser.parse_args()

    random.seed(args.seed)

    trace_files = collect_trace_files(args.traces_dir)
    if not trace_files:
        print(f"No trace files found in {args.traces_dir}")
        sys.exit(1)

    print(f"Found {len(trace_files)} traces")

    trace_map = _build_trace_map(trace_files)
    print(f"Assigned {len(trace_map)} random trace IDs")

    # Render all traces
    print("Rendering traces to HTML...")
    rendered: dict[str, str] = {}
    for entry in trace_map:
        try:
            session = load_trace(Path(entry["path"]))
            session_data = process_session_for_annotation(session)
            rendered[entry["trace_id"]] = _render_trace_html(
                entry["trace_id"], session_data
            )
        except Exception as exc:
            print(f"  WARNING: could not render {entry['file']}: {exc}")

    print(f"Rendered {len(rendered)}/{len(trace_map)} traces")

    # Save key file (not included in zips)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    key_path = args.out_dir / "key.json"
    key_data = [
        {
            "trace_id": e["trace_id"],
            "session_id": e["session_id"],
            "perturbation_type": e["perturbation_type"],
            "file": e["file"],
        }
        for e in trace_map
    ]
    key_path.write_text(json.dumps(key_data, indent=2) + "\n", encoding="utf-8")
    print(f"Saved key to {key_path}")

    # Build one zip per annotator
    for ann_idx in range(args.annotators):
        ann_name = f"annotator-{ann_idx + 1}"
        scheme_order = _scheme_order(ann_idx)

        zip_path = args.out_dir / f"{ann_name}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # README
            readme = _build_readme(scheme_order, len(trace_map), args.annotators)
            zf.writestr(f"{ann_name}/README.md", readme)

            # Answer sheet
            answer_csv = _build_answer_csv(trace_map, scheme_order)
            zf.writestr(f"{ann_name}/answer-sheet.csv", answer_csv)

            # Trace HTMLs
            for entry in sorted(trace_map, key=lambda e: e["trace_id"]):
                tid = entry["trace_id"]
                if tid in rendered:
                    zf.writestr(f"{ann_name}/traces/{tid}.html", rendered[tid])

        print(
            f"  {zip_path.name}: {len(rendered)} traces, "
            f"scheme order: {' → '.join(scheme_order)}"
        )

    print(f"\nDone. {args.annotators} kits saved to {args.out_dir}/")


if __name__ == "__main__":
    main()
