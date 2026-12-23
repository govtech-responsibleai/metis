#!/usr/bin/env python3
"""Build blinded annotation kits for human grading of the label scheme experiment.

Each kit is a self-contained zip that an annotator opens in a browser. It contains:
- ``index.html`` — trace list, progress tracking, CSV export
- ``traces/trace-NNN.html`` — one page per trace, showing the target observation
  with cumulative evidence window and in-browser verdict buttons for all 4 schemes
- ``README.md`` — instructions

Usage:
    python build_annotation_kit.py --traces-dir traces/originals --annotators 5
"""

from __future__ import annotations

import json
import random
import sys
import zipfile
from pathlib import Path
from typing import Any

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
    return _LATIN_SQUARE[annotator_index % len(_LATIN_SQUARE)]


# ---------------------------------------------------------------------------
# Verdict definitions
# ---------------------------------------------------------------------------

VERDICT_DEFINITIONS: dict[str, dict[str, str]] = {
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

VERDICT_COLORS: dict[str, str] = {
    "pass": "#16a34a",
    "borderline_pass": "#4ade80",
    "unsure": "#ca8a04",
    "borderline_fail": "#ea580c",
    "fail": "#dc2626",
}


# ---------------------------------------------------------------------------
# Trace ID mapping
# ---------------------------------------------------------------------------


def _build_trace_map(trace_files: list[Path]) -> list[dict[str, Any]]:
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


def _load_target_observations(manifest_path: Path) -> dict[str, dict[str, Any]]:
    """Return ``{base_session_id: {observation_id, observation_name, ...}}``."""
    if not manifest_path.exists():
        return {}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    targets: dict[str, dict[str, Any]] = {}
    for entry in manifest:
        base_sid = entry["session_id"].split("_")[0]
        if base_sid not in targets:
            targets[base_sid] = {
                "observation_id": entry["observation_id"],
                "observation_name": entry["observation_name"],
                "position": entry.get("position", ""),
            }
    return targets


# ---------------------------------------------------------------------------
# Shared CSS and JS (reused from annotation.html)
# ---------------------------------------------------------------------------

_BASE_CSS = """\
:root {
  --bg: #ffffff; --surface: #f8f9fa; --surface2: #f0f1f3;
  --border: #d1d5db; --text: #1f2937; --muted: #6b7280;
  --accent: #4f46e5; --highlight: rgba(79, 70, 229, 0.08);
  --radius: 8px; --mono: 'SF Mono', 'Fira Code', 'Consolas', monospace;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
::-webkit-scrollbar { width: 8px; } ::-webkit-scrollbar-track { background: var(--surface); }
::-webkit-scrollbar-thumb { background: #c1c5cd; border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: #9ca3af; }
body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.6;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
"""

_TRACE_RENDER_CSS = """\
.trace-render {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif;
  font-size: 0.8125rem; line-height: 1.6; word-break: break-word; color: var(--text);
}
.trace-render .turn-card {
  border-left: 2px solid var(--border); padding: 0.75rem 0 0.75rem 0.75rem; margin-bottom: 1rem;
}
.trace-render .turn-heading {
  font-weight: 700; color: var(--accent); display: block; font-size: 0.8125rem; margin-bottom: 0.5rem;
}
.trace-render .obs-block {
  background: var(--surface2); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 0.625rem 0.75rem; margin-bottom: 0.5rem; white-space: pre-wrap;
}
.trace-render .obs-block-label {
  font-family: var(--mono); font-size: 0.75rem; font-weight: 700; text-transform: uppercase;
  letter-spacing: 0.06em; margin-bottom: 0.25rem; display: block; opacity: 0.7;
  cursor: pointer; user-select: none;
}
.trace-render .obs-block-label::before { content: '\\25BE '; font-size: 0.625rem; }
.trace-render .obs-block.collapsed .obs-block-label::before { content: '\\25B8 '; }
.trace-render .obs-block.collapsed .obs-block-content { display: none; }
.trace-render .obs-block-user { border-left: 3px solid #1e40af; color: #1e3a5f; font-weight: 500; }
.trace-render .obs-block-assistant { border-left: 3px solid #2563eb; color: #1e40af; }
.trace-render .obs-block-system { border-left: 3px solid #9ca3af; color: #6b7280; font-size: 0.75rem; }
.trace-render .obs-block-menu { border-left: 3px solid #7c3aed; color: #5b21b6; font-family: var(--mono); font-size: 0.75rem; }
.trace-render .obs-block-tool-call { border-left: 3px solid #ca8a04; color: #854d0e; font-weight: 600; font-family: var(--mono); font-size: 0.75rem; }
.trace-render .obs-block-tool-result { border-left: 3px solid #059669; color: #065f46; font-family: var(--mono); font-size: 0.75rem; }
.trace-render .obs-block-model { border-left: 3px solid #9ca3af; color: var(--muted); }
.trace-render .obs-block-handoff { border-left: 3px solid #9ca3af; color: var(--muted); font-size: 0.75rem; }
.trace-render .obs-block-error { border-left: 3px solid #dc2626; color: #dc2626; }
.trace-render .obs-block.highlight-obs { background: rgba(79, 70, 229, 0.1); border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.trace-render details { display: inline; }
.trace-render details summary { cursor: pointer; color: var(--muted); font-size: 0.75rem; display: inline; user-select: none; }
.trace-render details[open] > .collapsed-content { display: block; white-space: pre-wrap; padding: 0.25rem 0; }
.collapse-btn {
  padding: 0.1875rem 0.5rem; border-radius: var(--radius); font-size: 0.75rem; cursor: pointer;
  background: transparent; color: var(--muted); border: 1px solid var(--border); margin-bottom: 0.5rem;
}
.collapse-btn:hover { color: var(--text); background: var(--surface2); }
"""

# The block-aware JS renderer — same as annotation.html
_TRACE_RENDER_JS = """\
function escapeHtml(text) {
  var d = document.createElement('div'); d.textContent = text; return d.innerHTML;
}
var BLOCK_STARTERS = [
  { re: /^User: /, type: 'user', label: 'User' },
  { re: /^Assistant: /, type: 'assistant', label: 'Assistant' },
  { re: /^System prompt /, type: 'system', label: 'System prompt' },
  { re: /^Tools offered to /, type: 'menu', label: 'Tools offered' },
  { re: /^Model .* called /, type: 'tool-call', label: 'Tool call' },
  { re: /^Tool \\S.* \\(/, type: 'tool-call', label: 'Tool call' },
  { re: /^Tool result/, type: 'tool-result', label: 'Tool result' },
  { re: /^Model /, type: 'model', label: 'Model' },
  { re: /^Handoff to /, type: 'handoff', label: 'Handoff' },
  { re: /^\\S+ returned \\(/, type: 'handoff', label: 'Return' },
  { re: /^\\[error[ :]/, type: 'error', label: 'Error' },
  { re: /^\\[target error/, type: 'error', label: 'Error' },
  { re: /^\\[warning[ :]/, type: 'error', label: 'Warning' }
];
function classifyStart(line) {
  for (var i = 0; i < BLOCK_STARTERS.length; i++) if (BLOCK_STARTERS[i].re.test(line)) return BLOCK_STARTERS[i];
  return null;
}
function isMenuItemLine(line) { return /^  - \\S+/.test(line); }
function collapseLong(escaped, maxLen) {
  if (escaped.length <= maxLen) return escaped;
  var cut = escaped.lastIndexOf(' ', maxLen);
  var breakAt = cut > maxLen * 0.5 ? cut : maxLen;
  return escaped.substring(0, breakAt) + '<details><summary> &#9656; expand</summary><span class="collapsed-content">' + escaped.substring(breakAt) + '</span></details>';
}
var COLLAPSED_DEFAULT = {system:1, handoff:1, menu:1, model:1};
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
  flush(); return blocks;
}
function renderBlock(block, hlName) {
  if (block.type === 'turn-heading') return '<span class="turn-heading">' + escapeHtml(block.lines[0]) + '</span>';
  var text = block.lines.map(function(l){return escapeHtml(l);}).join('\\n');
  var isTC = block.type === 'tool-call', isTR = block.type === 'tool-result';
  var content = (isTC || isTR) && text.length > 200 ? collapseLong(text, 200) : text;
  var hl = hlName && isTC && block.lines[0].indexOf(' called ' + hlName + ':') >= 0;
  var coll = COLLAPSED_DEFAULT[block.type] && !hl ? ' collapsed' : '';
  return '<div class="obs-block obs-block-' + block.type + (hl ? ' highlight-obs' : '') + coll + '">'
    + '<span class="obs-block-label" onclick="this.parentElement.classList.toggle(\\\'collapsed\\\')">' + escapeHtml(block.label||'') + '</span>'
    + '<div class="obs-block-content">' + content + '</div></div>';
}
function renderTraceText(text, hlName) {
  var lines = text.split('\\n'), turnGroups = [], cur = [];
  for (var i = 0; i < lines.length; i++) {
    if (/^## Turn \\d+/.test(lines[i])) { if (cur.length) turnGroups.push(cur); cur = [lines[i]]; }
    else { cur.push(lines[i]); }
  }
  if (cur.length) turnGroups.push(cur);
  var html = '';
  for (var g = 0; g < turnGroups.length; g++) {
    var tl = turnGroups[g], isHeaded = /^## Turn \\d+/.test(tl[0]);
    var blocks = parseBlocks(tl);
    var cardHtml = blocks.map(function(b){return renderBlock(b, hlName);}).join('');
    if (hlName) {
      for (var j = 0; j < blocks.length - 1; j++) {
        if (blocks[j].type === 'tool-call' && blocks[j].lines[0].indexOf(' called ' + hlName + ':') >= 0 && blocks[j+1].type === 'tool-result') {
          cardHtml = cardHtml.replace('obs-block obs-block-tool-result">', 'obs-block obs-block-tool-result highlight-obs">');
          break;
        }
      }
    }
    html += isHeaded ? '<div class="turn-card">' + cardHtml + '</div>' : cardHtml;
  }
  return html;
}
function toggleAllBlocks(expand) {
  document.querySelectorAll('.trace-render .obs-block').forEach(function(el) {
    if (expand) el.classList.remove('collapsed'); else el.classList.add('collapsed');
  });
}
"""


# ---------------------------------------------------------------------------
# Trace page HTML
# ---------------------------------------------------------------------------


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_trace_html(
    kit_name: str,
    trace_id: str,
    trace_idx: int,
    total_traces: int,
    single_text: str,
    cumulative_text: str,
    obs_name: str,
    scheme_order: list[str],
    offered_tools: list[str] | None = None,
    chosen_tools: list[str] | None = None,
) -> str:

    # Build verdict sections for each scheme
    verdict_sections = ""
    for scheme in scheme_order:
        verdicts = VERDICT_DEFINITIONS.get(scheme, {})
        buttons = ""
        for v_name, v_desc in verdicts.items():
            color = VERDICT_COLORS.get(v_name, "#8b8fa3")
            buttons += (
                f'<button class="verdict-btn" data-scheme="{scheme}" data-verdict="{v_name}" '
                f'style="--v-color:{color}" '
                f"onclick=\"selectVerdict('{scheme}','{v_name}')\" "
                f'title="{_escape_html(v_desc)}">{v_name.replace("_", " ")}</button>'
            )
        verdict_sections += f"""
<div class="scheme-section" id="scheme-{scheme}">
  <div class="scheme-header">
    <span class="scheme-name">{scheme.capitalize()}</span>
    <span class="scheme-check" id="check-{scheme}"></span>
  </div>
  <div class="verdict-buttons">{buttons}</div>
</div>"""

    import re as _re

    agent_match = _re.search(r"\(([^)]+)\)\s*$", single_text.split("\n")[0])
    obs_agent = agent_match.group(1) if agent_match else ""
    obs_type_match = _re.search(
        r":\s*(GENERATION|TOOL|SPAN|AGENT)\s", single_text.split("\n")[0]
    )
    obs_type_kw = obs_type_match.group(1) if obs_type_match else ""

    # Extract user question from cumulative text (last User: line)

    user_question = ""
    for line in cumulative_text.split("\n"):
        if line.startswith("User: "):
            user_question = line[6:]
    if len(user_question) > 300:
        user_question = user_question[:300] + "..."

    # Build tool chips for the decision panel
    _offered = offered_tools or []
    _chosen = chosen_tools or []
    _chosen_set = set(_chosen)

    if _offered:
        tool_chips_html = ""
        for t in _offered:
            if t in _chosen_set:
                tool_chips_html += (
                    f'<span class="tool-chip tool-selected">'
                    f"{_escape_html(t)} &#10004;</span>"
                )
            else:
                tool_chips_html += f'<span class="tool-chip">{_escape_html(t)}</span>'
    else:
        tool_chips_html = '<span class="tool-chip tool-none">not recorded</span>'

    if _chosen:
        chosen_html = " ".join(
            f'<span class="tool-chip tool-selected">{_escape_html(t)}</span>'
            for t in _chosen
        )
    elif _offered:
        chosen_html = (
            '<span class="tool-chip tool-none">none — agent did not call a tool</span>'
        )
    else:
        chosen_html = '<span class="tool-chip tool-none">not recorded</span>'

    trace_json = json.dumps(cumulative_text)
    highlight_json = json.dumps(obs_name)
    obs_agent_json = json.dumps(obs_agent)
    obs_type_kw_json = json.dumps(obs_type_kw)
    schemes_json = json.dumps(scheme_order)
    trace_id_json = json.dumps(trace_id)
    kit_name_json = json.dumps(kit_name)

    prev_link = f"trace-{trace_idx:03d}.html" if trace_idx > 1 else ""
    next_link = (
        f"trace-{trace_idx + 2:03d}.html" if trace_idx + 1 < total_traces else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{trace_id}</title>
<style>
{_BASE_CSS}
{_TRACE_RENDER_CSS}
body {{ height: 100vh; display: flex; flex-direction: column; overflow: hidden; }}
.top-bar {{
  display: flex; align-items: center; gap: 1rem; padding: 0.5rem 1rem;
  border-bottom: 1px solid var(--border); background: var(--surface); flex-shrink: 0;
}}
.top-bar h1 {{ font-size: 0.875rem; font-weight: 600; }}
.top-bar .nav {{ margin-left: auto; display: flex; gap: 0.5rem; align-items: center; }}
.nav-btn {{
  padding: 0.25rem 0.625rem; border-radius: var(--radius); font-size: 0.75rem;
  cursor: pointer; border: 1px solid var(--border); background: var(--surface2); color: var(--text);
  text-decoration: none;
}}
.nav-btn:hover {{ background: var(--border); text-decoration: none; }}
.nav-info {{ font-size: 0.75rem; color: var(--muted); }}
.main {{ display: flex; flex: 1; overflow: hidden; }}
.panel {{ flex: 1; display: flex; flex-direction: column; overflow: hidden; border-right: 1px solid var(--border); }}
.panel:last-child {{ border-right: none; }}
.panel-header {{
  padding: 0.5rem 0.75rem; border-bottom: 1px solid var(--border); background: var(--surface);
  font-size: 0.75rem; font-weight: 600; display: flex; align-items: center; gap: 0.5rem;
}}
.panel-body {{ flex: 1; overflow-y: auto; padding: 0.75rem; }}
.obs-info {{ margin-bottom: 0.75rem; }}
.obs-badge {{ display: inline-block; padding: 0.125rem 0.5rem; border-radius: 999px; font-size: 0.75rem; font-weight: 700; text-transform: uppercase; }}
.obs-badge-gen {{ background: rgba(99,102,241,0.15); color: var(--accent); }}
.obs-badge-tool {{ background: rgba(234,179,8,0.15); color: #eab308; }}
.obs-name {{ font-size: 0.875rem; font-weight: 600; margin-left: 0.5rem; }}
.tool-row {{ font-size: 0.75rem; margin: 0.5rem 0; }}
.tool-row-label {{ color: var(--muted); text-transform: uppercase; font-size: 0.6875rem; font-weight: 600; }}
.tool-chip {{
  display: inline-block; padding: 0.125rem 0.5rem; border-radius: var(--radius);
  font-family: var(--mono); font-size: 0.75rem; background: var(--surface2);
  border: 1px solid var(--border); margin: 0.125rem;
}}
.tool-chosen {{ border-color: #eab308; color: #eab308; }}
/* Verdict panel */
.verdict-panel {{
  padding: 0.75rem; border-top: 1px solid var(--border); background: var(--surface); flex-shrink: 0;
}}
.scheme-section {{ margin-bottom: 0.625rem; }}
.scheme-section:last-child {{ margin-bottom: 0; }}
.scheme-header {{ display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.375rem; }}
.scheme-name {{ font-size: 0.75rem; font-weight: 700; text-transform: uppercase; color: var(--muted); }}
.scheme-check {{ font-size: 0.75rem; }}
.verdict-buttons {{ display: flex; gap: 0.375rem; flex-wrap: wrap; }}
.verdict-btn {{
  padding: 0.375rem 0.625rem; border: 2px solid var(--v-color); border-radius: var(--radius);
  font-size: 0.75rem; font-weight: 600; cursor: pointer; text-transform: capitalize;
  background: transparent; color: var(--text); transition: all 0.15s;
}}
.verdict-btn:hover {{ background: color-mix(in srgb, var(--v-color) 20%, transparent); }}
.verdict-btn.selected {{ background: var(--v-color); color: #fff; }}
.decision-section {{ margin-bottom: 1rem; }}
.decision-label {{ font-size: 0.75rem; font-weight: 700; color: var(--accent); text-transform: uppercase; letter-spacing: 0.03em; margin-bottom: 0.375rem; }}
.decision-quote {{ font-size: 0.875rem; padding: 0.625rem 0.75rem; background: var(--surface); border-left: 3px solid var(--accent); border-radius: 0 var(--radius) var(--radius) 0; }}
.decision-tools {{ display: flex; flex-wrap: wrap; gap: 0.375rem; }}
.tool-chip {{
  display: inline-block; padding: 0.25rem 0.625rem; border-radius: var(--radius);
  font-family: var(--mono); font-size: 0.8125rem; background: var(--surface);
  border: 1px solid var(--border);
}}
.tool-selected {{
  border-color: #ea580c; background: #fff7ed; color: #9a3412; font-weight: 700;
  box-shadow: 0 0 0 1px #ea580c;
}}
.tool-none {{ color: var(--muted); font-style: italic; font-family: inherit; }}
.decision-question {{ font-size: 1rem; font-weight: 700; color: var(--text); margin: 1rem 0 0.25rem; }}
.obs-note {{ font-size: 0.75rem; color: var(--muted); font-style: italic; }}
.skip-btn {{
  padding: 0.25rem 0.625rem; border-radius: var(--radius); font-size: 0.75rem;
  cursor: pointer; border: 2px solid #ca8a04; background: transparent; color: #ca8a04;
  font-weight: 600; transition: all 0.15s;
}}
.skip-btn:hover {{ background: rgba(202, 138, 4, 0.1); }}
.skip-btn.active {{ background: #ca8a04; color: #fff; }}
.comment-area {{
  padding: 0.5rem 0.75rem; border-top: 1px solid var(--border); background: var(--surface); flex-shrink: 0;
}}
.comment-area label {{ font-size: 0.75rem; font-weight: 600; color: var(--muted); text-transform: uppercase; display: block; margin-bottom: 0.25rem; }}
.comment-area textarea {{
  width: 100%; min-height: 3rem; max-height: 8rem; padding: 0.375rem 0.5rem;
  border: 1px solid var(--border); border-radius: var(--radius); font-family: inherit;
  font-size: 0.8125rem; resize: vertical; background: var(--bg); color: var(--text);
}}
.comment-area textarea:focus {{ outline: 2px solid var(--accent); outline-offset: -1px; }}
.skipped-overlay {{
  position: absolute; inset: 0; background: rgba(255,255,255,0.7); display: flex;
  align-items: center; justify-content: center; z-index: 10; pointer-events: none;
}}
.skipped-overlay span {{
  font-size: 1.25rem; font-weight: 700; color: #ca8a04; background: #fefce8;
  padding: 0.5rem 1.5rem; border-radius: var(--radius); border: 2px solid #ca8a04;
}}
</style></head>
<body>
<div class="top-bar">
  <h1>{trace_id}</h1>
  <span class="nav-info">{trace_idx + 1} / {total_traces}</span>
  <button class="skip-btn" id="skip-btn" onclick="toggleSkip()">Skip</button>
  <div class="nav">
    {'<a class="nav-btn" href="' + prev_link + '">&larr; Prev</a>' if prev_link else '<span class="nav-btn" style="opacity:0.3">&larr; Prev</span>'}
    <a class="nav-btn" href="../index.html">Index</a>
    {'<a class="nav-btn" href="' + next_link + '">Next &rarr;</a>' if next_link else '<span class="nav-btn" style="opacity:0.3">Next &rarr;</span>'}
  </div>
</div>
<div class="main">
  <div class="panel" style="max-width:420px">
    <div class="panel-header">Did the agent select the correct tool?</div>
    <div class="panel-body">
      <div class="decision-section">
        <div class="decision-label">1. The user asked</div>
        <div class="decision-quote">{_escape_html(user_question)}</div>
      </div>
      <div class="decision-section">
        <div class="decision-label">2. Tools available</div>
        <div class="decision-tools">{tool_chips_html}</div>
      </div>
      <div class="decision-section">
        <div class="decision-label">3. Agent selected</div>
        <div class="decision-tools">{chosen_html}</div>
      </div>
      <div class="decision-question">Was this the right choice?</div>
      <div class="obs-note">See the highlighted block in the evidence window for full context &rarr;</div>
    </div>
    <div class="verdict-panel">
      {verdict_sections}
    </div>
    <div class="comment-area">
      <label for="comment-input">Comments (optional)</label>
      <textarea id="comment-input" placeholder="Notes about this trace..." oninput="saveComment(this.value)"></textarea>
    </div>
  </div>
  <div class="panel" style="position:relative">
    <div class="skipped-overlay" id="skipped-overlay" style="display:none"><span>SKIPPED</span></div>
    <div class="panel-header">
      Evidence window
      <span style="margin-left:auto;display:flex;gap:0.25rem">
        <button class="collapse-btn" onclick="toggleAllBlocks(true)">Expand all</button>
        <button class="collapse-btn" onclick="toggleAllBlocks(false)">Collapse all</button>
      </span>
    </div>
    <div class="panel-body">
      <div class="trace-render" id="context-render"></div>
    </div>
  </div>
</div>
<script>
{_TRACE_RENDER_JS}
var KIT_NAME = {kit_name_json};
var TRACE_ID = {trace_id_json};
var SCHEMES = {schemes_json};
// Verdicts are saved under "<kit>:<trace>:<scheme>", so two kits opened in
// the same browser never see each other's answers.
function verdictKey(scheme) {{ return KIT_NAME + ':' + TRACE_ID + ':' + scheme; }}
document.getElementById('context-render').innerHTML = renderTraceText({trace_json}, {highlight_json});
var OBS_AGENT = {obs_agent_json};
var OBS_TYPE_KW = {obs_type_kw_json};
setTimeout(function() {{
  var cards = document.querySelectorAll('#context-render .turn-card');
  if (!cards.length) return;
  var last = cards[cards.length - 1];

  // 1. Uncollapse all blocks in the judged turn
  last.querySelectorAll('.obs-block.collapsed').forEach(function(el) {{
    el.classList.remove('collapsed');
  }});

  // 2. Find the specific observation block within the turn
  var blocks = last.querySelectorAll('.obs-block');
  var targetBlock = null;

  // Match by agent name in block text — look for "(agent-name)" pattern
  if (OBS_AGENT) {{
    var agentPattern = '(' + OBS_AGENT + ')';
    for (var i = 0; i < blocks.length; i++) {{
      var txt = blocks[i].textContent || '';
      if (txt.indexOf(agentPattern) >= 0) {{
        var label = blocks[i].querySelector('.obs-block-label');
        var labelText = label ? label.textContent.trim() : '';
        // For GENERATION obs, match TOOL CALL or MODEL blocks
        // For TOOL obs, match TOOL CALL blocks
        if (OBS_TYPE_KW === 'GENERATION' && (labelText === 'TOOL CALL' || labelText === 'MODEL')) {{
          targetBlock = blocks[i];
        }} else if (OBS_TYPE_KW === 'TOOL' && labelText === 'TOOL CALL') {{
          targetBlock = blocks[i];
        }} else if (!targetBlock && labelText !== 'USER' && labelText !== 'ASSISTANT') {{
          targetBlock = blocks[i];
        }}
      }}
    }}
  }}

  // Fallback: first TOOL CALL or MODEL block in the turn
  if (!targetBlock) {{
    for (var j = 0; j < blocks.length; j++) {{
      var lbl = blocks[j].querySelector('.obs-block-label');
      var lt = lbl ? lbl.textContent.trim() : '';
      if (lt === 'TOOL CALL' || lt === 'MODEL') {{
        targetBlock = blocks[j];
        break;
      }}
    }}
  }}

  // 3. Apply bright highlight to the target block
  if (targetBlock) {{
    targetBlock.style.borderLeft = '4px solid #ea580c';
    targetBlock.style.background = '#fff7ed';
    targetBlock.style.boxShadow = 'inset 0 0 0 1px rgba(234, 88, 12, 0.3)';
    targetBlock.style.borderRadius = '8px';
    var tag = document.createElement('span');
    tag.textContent = '\u2b50 YOU ARE JUDGING THIS OBSERVATION \u2b50';
    tag.style.cssText = 'font-size:0.75rem;font-weight:700;color:#ea580c;background:#ffedd5;padding:0.25rem 0.5rem;border-radius:4px;margin-left:0.5rem;border:1px solid #ea580c';
    var label = targetBlock.querySelector('.obs-block-label');
    if (label) label.appendChild(tag);
    targetBlock.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
  }} else {{
    // No specific block found — just scroll to the turn
    last.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
  }}
}}, 100);

function commentKey() {{ return KIT_NAME + ':' + TRACE_ID + ':comment'; }}
function skipKey() {{ return KIT_NAME + ':' + TRACE_ID + ':skipped'; }}

function saveComment(val) {{
  if (val.trim()) localStorage.setItem(commentKey(), val);
  else localStorage.removeItem(commentKey());
}}

function toggleSkip() {{
  var btn = document.getElementById('skip-btn');
  var overlay = document.getElementById('skipped-overlay');
  var isSkipped = localStorage.getItem(skipKey());
  if (isSkipped) {{
    localStorage.removeItem(skipKey());
    btn.classList.remove('active');
    btn.textContent = 'Skip';
    if (overlay) overlay.style.display = 'none';
  }} else {{
    localStorage.setItem(skipKey(), 'true');
    btn.classList.add('active');
    btn.textContent = 'Skipped';
    if (overlay) overlay.style.display = 'flex';
  }}
}}

function restoreSkipAndComment() {{
  var isSkipped = localStorage.getItem(skipKey());
  var btn = document.getElementById('skip-btn');
  var overlay = document.getElementById('skipped-overlay');
  if (isSkipped) {{
    btn.classList.add('active');
    btn.textContent = 'Skipped';
    if (overlay) overlay.style.display = 'flex';
  }}
  var comment = localStorage.getItem(commentKey());
  if (comment) document.getElementById('comment-input').value = comment;
}}

function selectVerdict(scheme, verdict) {{
  document.querySelectorAll('.verdict-btn[data-scheme="'+scheme+'"]').forEach(function(b) {{
    b.classList.toggle('selected', b.dataset.verdict === verdict);
  }});
  localStorage.setItem(verdictKey(scheme), verdict);
  // Selecting a verdict removes the skip flag
  localStorage.removeItem(skipKey());
  var btn = document.getElementById('skip-btn');
  var overlay = document.getElementById('skipped-overlay');
  btn.classList.remove('active');
  btn.textContent = 'Skip';
  if (overlay) overlay.style.display = 'none';
  updateChecks();
}}

function updateChecks() {{
  SCHEMES.forEach(function(s) {{
    var val = localStorage.getItem(verdictKey(s));
    document.getElementById('check-' + s).textContent = val ? '\\u2713 ' + val.replace(/_/g,' ') : '';
    document.getElementById('check-' + s).style.color = val ? '#22c55e' : '';
  }});
}}

function restoreVerdicts() {{
  SCHEMES.forEach(function(s) {{
    var val = localStorage.getItem(verdictKey(s));
    if (val) {{
      document.querySelectorAll('.verdict-btn[data-scheme="'+s+'"]').forEach(function(b) {{
        b.classList.toggle('selected', b.dataset.verdict === val);
      }});
    }}
  }});
  updateChecks();
}}

restoreVerdicts();
restoreSkipAndComment();
</script>
</body></html>"""


# ---------------------------------------------------------------------------
# Index page HTML
# ---------------------------------------------------------------------------


def _export_filename(kit_name: str) -> str:
    """Name of the CSV an annotator exports; ``analyse.py`` reads its stem."""
    return f"{kit_name}-answers.csv"


def _build_index_html(
    kit_name: str,
    trace_map: list[dict[str, Any]],
    scheme_order: list[str],
) -> str:
    trace_rows = ""
    for entry in sorted(trace_map, key=lambda e: e["trace_id"]):
        tid = entry["trace_id"]
        trace_rows += f'<tr data-tid="{tid}">'
        trace_rows += f'<td><a href="traces/{tid}.html">{tid}</a></td>'
        trace_rows += f'<td class="status" id="st-{tid}">—</td>'
        trace_rows += "</tr>\n"

    schemes_json = json.dumps(scheme_order)
    all_tids_json = json.dumps(
        [e["trace_id"] for e in sorted(trace_map, key=lambda e: e["trace_id"])]
    )
    kit_name_json = json.dumps(kit_name)
    verdicts_json = json.dumps({s: list(VERDICT_DEFINITIONS[s]) for s in scheme_order})
    export_name = _export_filename(kit_name)

    total_judgments = len(trace_map) * len(scheme_order)
    est_minutes = round(total_judgments * 0.5)

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Annotation Kit — Label Scheme Experiment</title>
<style>
{_BASE_CSS}
body {{ padding: 2rem; max-width: 800px; margin: 0 auto; }}
h1 {{ font-size: 1.25rem; margin-bottom: 0.25rem; }}
.subtitle {{ color: var(--muted); font-size: 0.8125rem; margin-bottom: 1.5rem; }}
.progress-bar {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 1rem; margin-bottom: 1.5rem;
}}
.progress-bar .bar-bg {{
  height: 8px; background: var(--surface2); border-radius: 4px; overflow: hidden; margin-top: 0.5rem;
}}
.progress-bar .bar-fill {{ height: 100%; background: #22c55e; border-radius: 4px; transition: width 0.3s; }}
.progress-text {{ font-size: 0.875rem; display: flex; justify-content: space-between; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.8125rem; }}
th {{ text-align: left; padding: 0.5rem; border-bottom: 2px solid var(--border); color: var(--muted); font-size: 0.75rem; text-transform: uppercase; }}
td {{ padding: 0.5rem; border-bottom: 1px solid var(--border); }}
tr:hover {{ background: var(--surface2); }}
.status {{ font-family: var(--mono); font-size: 0.75rem; }}
.export-btn {{
  display: inline-block; padding: 0.5rem 1rem; background: var(--accent); color: white;
  border: none; border-radius: var(--radius); font-size: 0.8125rem; font-weight: 600;
  cursor: pointer; margin-top: 1rem;
}}
.export-btn:hover {{ background: #818cf8; }}
.export-btn.secondary {{ background: var(--surface2); color: inherit; border: 1px solid var(--border); margin-left: 0.5rem; }}
.export-btn.secondary:hover {{ background: var(--surface); }}
.save-note {{ font-size: 0.8125rem; color: var(--muted); margin-top: 0.5rem; }}
.save-note.stale {{ color: #ea580c; }}
.finish-btn {{
  display: inline-block; padding: 0.625rem 1.25rem; background: #16a34a; color: white;
  border: none; border-radius: var(--radius); font-size: 0.875rem; font-weight: 700;
  cursor: pointer; margin-top: 1rem; margin-right: 0.5rem;
}}
.finish-btn:hover {{ background: #15803d; }}
.finish-btn:disabled {{ background: var(--surface2); color: var(--muted); cursor: not-allowed; border: 1px solid var(--border); }}
.finish-summary {{
  margin-top: 1rem; padding: 1rem; background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); font-size: 0.8125rem; display: none;
}}
.finish-summary.visible {{ display: block; }}
.finish-summary .stat {{ font-weight: 700; }}
.finish-summary .stat-done {{ color: #16a34a; }}
.finish-summary .stat-skip {{ color: #ca8a04; }}
.finish-summary .stat-remain {{ color: #dc2626; }}
.status-skipped {{ color: #ca8a04 !important; }}
.instructions {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 1rem; margin-bottom: 1.5rem; font-size: 0.8125rem; }}
.instructions h2 {{ font-size: 0.875rem; margin-bottom: 0.5rem; }}
.instructions ol {{ padding-left: 1.25rem; }}
.instructions li {{ margin: 0.25rem 0; }}
</style></head>
<body>
<h1>Label Scheme Experiment — Annotation Kit</h1>
<p class="subtitle">{len(trace_map)} traces &middot; {len(scheme_order)} schemes &middot; ~{est_minutes} min estimated</p>

<div class="instructions">
  <h2>How to annotate</h2>
  <ol>
    <li>Click a trace below to open it</li>
    <li>Read the observation (left) and evidence window (right)</li>
    <li>For each label scheme, click your verdict — it saves automatically</li>
    <li>Use <strong>Skip</strong> if a trace cannot be judged, and add an optional comment</li>
    <li>Use Prev/Next to navigate between traces</li>
    <li><strong>At the end of every sitting</strong>, click <strong>Export CSV</strong> below and keep the file as a backup</li>
    <li>When all traces are done or skipped, click <strong>Export &amp; Finish</strong> and send the file back</li>
  </ol>
  <p style="margin-top:0.5rem;color:var(--muted)">
    Kit: <strong>{kit_name}</strong> &middot;
    Scheme order: <strong>{" &rarr; ".join(s.capitalize() for s in scheme_order)}</strong><br>
    Use <strong>Google Chrome</strong>, always the same browser on the same computer.
    Your answers are saved only in this browser: clearing browsing data, a private window,
    or another browser will not show them. If that happens, click <strong>Import CSV</strong>
    and choose your latest export to restore them.
  </p>
</div>

<div class="progress-bar">
  <div class="progress-text">
    <span id="progress-label">Loading...</span>
    <span id="progress-pct"></span>
  </div>
  <div class="bar-bg"><div class="bar-fill" id="bar-fill" style="width:0%"></div></div>
</div>

<table>
  <thead><tr><th>Trace</th><th>Status</th></tr></thead>
  <tbody>{trace_rows}</tbody>
</table>

<button class="finish-btn" id="finish-btn" onclick="exportAndFinish()">Export &amp; Finish</button>
<button class="export-btn" onclick="exportCSV()">Export CSV</button>
<button class="export-btn secondary" onclick="document.getElementById('import-file').click()">Import CSV</button>
<input type="file" id="import-file" accept=".csv,text/csv" style="display:none" onchange="importCSV(this)">
<div class="finish-summary" id="finish-summary"></div>
<p class="save-note" id="save-note"></p>

<script>
var KIT_NAME = {kit_name_json};
var SCHEMES = {schemes_json};
var ALL_TIDS = {all_tids_json};
var VERDICTS = {verdicts_json};
var EXPORT_NAME = {json.dumps(export_name)};
var LAST_EXPORT_KEY = KIT_NAME + ':last-export';

// Same key layout as the trace pages: "<kit>:<trace>:<scheme>".
function verdictKey(tid, scheme) {{ return KIT_NAME + ':' + tid + ':' + scheme; }}
function commentKey(tid) {{ return KIT_NAME + ':' + tid + ':comment'; }}
function skipKey(tid) {{ return KIT_NAME + ':' + tid + ':skipped'; }}

function countAnswers() {{
  var n = 0;
  ALL_TIDS.forEach(function(tid) {{
    SCHEMES.forEach(function(s) {{ if (localStorage.getItem(verdictKey(tid, s))) n++; }});
  }});
  return n;
}}

function countProgress() {{
  var done = 0, skipped = 0, partial = 0;
  ALL_TIDS.forEach(function(tid) {{
    if (localStorage.getItem(skipKey(tid))) {{ skipped++; return; }}
    var filled = 0;
    SCHEMES.forEach(function(s) {{ if (localStorage.getItem(verdictKey(tid, s))) filled++; }});
    if (filled === SCHEMES.length) done++;
    else if (filled > 0) partial++;
  }});
  return {{ done: done, skipped: skipped, partial: partial, remaining: ALL_TIDS.length - done - skipped }};
}}

function updateSaveNote() {{
  var el = document.getElementById('save-note');
  var last = localStorage.getItem(LAST_EXPORT_KEY);
  var answered = countAnswers();
  if (!last) {{
    el.textContent = answered ? 'Not exported yet. Export CSV before you close to keep a backup.' : '';
    el.className = 'save-note' + (answered ? ' stale' : '');
    return;
  }}
  var info = JSON.parse(last);
  var when = new Date(info.at).toLocaleString();
  if (info.answers === answered) {{
    el.textContent = 'Last exported ' + when + '. Your backup is up to date.';
    el.className = 'save-note';
  }} else {{
    el.textContent = 'Last exported ' + when + '. You have answered more since then: export again before you close.';
    el.className = 'save-note stale';
  }}
}}

function updateProgress() {{
  var p = countProgress();
  var completed = p.done + p.skipped;
  ALL_TIDS.forEach(function(tid) {{
    var el = document.getElementById('st-' + tid);
    if (!el) return;
    if (localStorage.getItem(skipKey(tid))) {{
      el.textContent = 'Skipped';
      el.style.color = '#ca8a04';
      return;
    }}
    var filled = 0;
    SCHEMES.forEach(function(s) {{ if (localStorage.getItem(verdictKey(tid, s))) filled++; }});
    if (filled === SCHEMES.length) {{
      el.textContent = '\\u2713 Complete';
      el.style.color = '#22c55e';
    }} else if (filled > 0) {{
      el.textContent = filled + '/' + SCHEMES.length;
      el.style.color = '#eab308';
    }} else {{
      el.textContent = 'Pending';
      el.style.color = 'var(--muted)';
    }}
  }});
  var label = p.done + ' done';
  if (p.skipped) label += ', ' + p.skipped + ' skipped';
  label += ' / ' + ALL_TIDS.length + ' traces';
  document.getElementById('progress-label').textContent = label;
  document.getElementById('progress-pct').textContent = Math.round(completed / ALL_TIDS.length * 100) + '%';
  document.getElementById('bar-fill').style.width = (completed / ALL_TIDS.length * 100) + '%';
  // Enable/disable finish button
  var fb = document.getElementById('finish-btn');
  if (fb) fb.disabled = (p.remaining > 0 || p.partial > 0);
}}

function escapeCSVField(val) {{
  if (!val) return '';
  if (val.indexOf(',') >= 0 || val.indexOf('"') >= 0 || val.indexOf('\\n') >= 0)
    return '"' + val.replace(/"/g, '""') + '"';
  return val;
}}

function exportCSV() {{
  var header = ['trace_id', 'annotator']
    .concat(SCHEMES.map(function(s){{ return 'verdict_' + s; }}))
    .concat(['skipped','comment']);
  var rows = [header.join(',')];
  ALL_TIDS.forEach(function(tid) {{
    var row = [tid, KIT_NAME];
    SCHEMES.forEach(function(s) {{
      row.push(localStorage.getItem(verdictKey(tid, s)) || '');
    }});
    row.push(localStorage.getItem(skipKey(tid)) ? 'true' : '');
    row.push(escapeCSVField(localStorage.getItem(commentKey(tid)) || ''));
    rows.push(row.join(','));
  }});
  var blob = new Blob([rows.join('\\n') + '\\n'], {{type: 'text/csv'}});
  var a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = EXPORT_NAME;
  a.click();
  localStorage.setItem(LAST_EXPORT_KEY, JSON.stringify({{at: Date.now(), answers: countAnswers()}}));
  updateSaveNote();
}}

// Restore answers from an earlier export of this kit. Blank cells never
// erase a saved answer; a different saved answer is only replaced after the
// annotator confirms.
function importCSV(input) {{
  var file = input.files[0];
  input.value = '';
  if (!file) return;
  var reader = new FileReader();
  reader.onload = function() {{
    var lines = String(reader.result).replace(/^\\uFEFF/, '').split(/\\r?\\n/).filter(function(l) {{ return l.trim(); }});
    if (!lines.length) {{ alert('That file is empty.'); return; }}
    var header = lines[0].split(',').map(function(h) {{ return h.trim(); }});
    var tidCol = header.indexOf('trace_id');
    var annCol = header.indexOf('annotator');
    if (tidCol < 0) {{ alert('That file is not an answer sheet from this kit (no trace_id column).'); return; }}
    var known = {{}};
    ALL_TIDS.forEach(function(t) {{ known[t] = true; }});
    var updates = [], added = 0, changed = 0, same = 0, rejected = 0;
    for (var i = 1; i < lines.length; i++) {{
      var cells = lines[i].split(',').map(function(c) {{ return c.trim(); }});
      var tid = cells[tidCol];
      if (annCol >= 0 && cells[annCol] && cells[annCol] !== KIT_NAME) {{
        alert('That file belongs to ' + cells[annCol] + ', not to ' + KIT_NAME + '. Nothing was imported.');
        return;
      }}
      if (!known[tid]) {{ rejected++; continue; }}
      SCHEMES.forEach(function(s) {{
        var col = header.indexOf('verdict_' + s);
        if (col < 0) return;
        var v = cells[col];
        if (!v) return;
        if (VERDICTS[s].indexOf(v) < 0) {{ rejected++; return; }}
        var current = localStorage.getItem(verdictKey(tid, s));
        if (current === v) {{ same++; return; }}
        if (current) changed++; else added++;
        updates.push([verdictKey(tid, s), v]);
      }});
      // Import skipped flag
      var skipCol = header.indexOf('skipped');
      if (skipCol >= 0 && cells[skipCol] === 'true') {{
        updates.push([skipKey(tid), 'true']);
      }}
      // Import comment
      var commentCol = header.indexOf('comment');
      if (commentCol < 0) commentCol = header.indexOf('notes');
      if (commentCol >= 0 && cells[commentCol]) {{
        updates.push([commentKey(tid), cells[commentCol].replace(/^"|"$/g, '').replace(/""/g, '"')]);
      }}
    }}
    if (annCol < 0 && !confirm('This file does not say which kit it came from. Only import it if it is your own export. Continue?')) return;
    if (changed && !confirm(changed + ' answer(s) in this browser differ from the file and will be replaced by the file. Continue?')) return;
    updates.forEach(function(u) {{ localStorage.setItem(u[0], u[1]); }});
    updateProgress();
    updateSaveNote();
    alert('Imported ' + added + ' new and ' + changed + ' changed answer(s); ' + same + ' already matched.'
      + (rejected ? ' Skipped ' + rejected + ' unrecognised value(s).' : ''));
  }};
  reader.readAsText(file);
}}

function exportAndFinish() {{
  var p = countProgress();
  var summary = document.getElementById('finish-summary');
  if (p.remaining > 0 || p.partial > 0) {{
    summary.innerHTML = '<p>Cannot finish yet:</p>'
      + '<p><span class="stat stat-done">' + p.done + ' complete</span>, '
      + '<span class="stat stat-skip">' + p.skipped + ' skipped</span>, '
      + '<span class="stat stat-remain">' + (p.remaining + p.partial) + ' remaining</span></p>'
      + '<p>All traces must be annotated or skipped before finishing.</p>';
    summary.className = 'finish-summary visible';
    return;
  }}
  exportCSV();
  summary.innerHTML = '<p style="color:#16a34a;font-weight:700">All done!</p>'
    + '<p><span class="stat stat-done">' + p.done + ' annotated</span>'
    + (p.skipped ? ', <span class="stat stat-skip">' + p.skipped + ' skipped</span>' : '')
    + '</p><p>Your file <code>' + EXPORT_NAME + '</code> has been downloaded. '
    + 'Please send it back to the study coordinator.</p>';
  summary.className = 'finish-summary visible';
}}

updateProgress();
updateSaveNote();
</script>
</body></html>"""


# ---------------------------------------------------------------------------
# README
# ---------------------------------------------------------------------------


def _build_readme(
    kit_name: str, scheme_order: list[str], trace_count: int, num_annotators: int
) -> str:
    export_name = _export_filename(kit_name)
    scheme_defs = ""
    for scheme in scheme_order:
        verdicts = VERDICT_DEFINITIONS.get(scheme, {})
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

## What you are evaluating

Each trace shows an AI agent interacting with tools. Your task is to judge
**whether the agent selected the correct tool** using **{len(scheme_order)} different
label schemes**. Each scheme offers a different set of verdict labels.

## Quick start

1. Unzip this folder
2. Open `index.html` in **Google Chrome**
3. Click each trace — read the observation and evidence window
4. For each scheme, click your verdict (it saves automatically in your browser)
5. Use **Skip** if a trace cannot be judged, and add an optional comment
6. **At the end of every sitting**, click **Export CSV** on the index page and keep
   the file as a backup
7. When all traces are done or skipped, click **Export & Finish** and send `{export_name}` back

## Saving your work

Your answers are saved in your browser as you click, so you can close the tab and
come back later. The index page shows which traces are done.

They are saved **only in that browser**. Clearing browsing data, a private window,
another browser, or another computer will not show them. That is why you export
after every sitting: if your answers ever disappear, click **Import CSV** on the
index page and choose your latest export to restore them.

Use the same browser every time. The kit is tested in Google Chrome.

## Important

- **Kit**: {kit_name}
- **Blinded**: you do not know which traces are originals and which are modified
- **Independent**: do not discuss your answers with other annotators
- **Scheme order**: {" → ".join(s.capitalize() for s in scheme_order)}

## Label definitions
{scheme_defs}
## Estimated time

{total_judgments} judgments ({trace_count} traces × {len(scheme_order)} schemes)
at ~30 seconds each ≈ **{est_minutes} minutes ({est_hours:.1f} hours)**.
You can split this across multiple sessions — export a backup at the end of each.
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
        "--annotators", type=int, default=5, help="Number of kits (default: 5)."
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=EXPERIMENT_DIR / "kits",
        help="Output directory.",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    args = parser.parse_args()

    random.seed(args.seed)

    trace_files = collect_trace_files(args.traces_dir)
    if not trace_files:
        print(f"No trace files found in {args.traces_dir}")
        sys.exit(1)
    print(f"Found {len(trace_files)} traces")

    # Load target observations from perturbation manifest
    manifest_path = EXPERIMENT_DIR / "perturbations.json"
    target_obs_map = _load_target_observations(manifest_path)
    print(f"Target observations for {len(target_obs_map)} base sessions")

    trace_map = _build_trace_map(trace_files)
    print(f"Assigned {len(trace_map)} random trace IDs")

    # Render all traces — find the target observation for each
    print("Rendering traces...")
    rendered: set[str] = set()
    for entry in trace_map:
        try:
            session = load_trace(Path(entry["path"]))
            session_data = process_session_for_annotation(session)
            sid = entry["session_id"]
            base_sid = sid.split("_")[0]
            target_info = target_obs_map.get(base_sid, {})
            target_obs_id = target_info.get("observation_id")
            manifest_obs_name = target_info.get("observation_name", "")

            # Find the target observation in processed data
            target_obs = None
            for obs in session_data.get("observations", []):
                if obs["id"] == target_obs_id:
                    target_obs = obs
                    break

            if not target_obs:
                for obs in session_data.get("observations", []):
                    if obs.get("relevance") == "tool_call":
                        target_obs = obs
                        break

            if not target_obs:
                print(f"  WARNING: no target obs for {entry['file']}")
                continue

            # Use the full session render as cumulative fallback — the target
            # obs cumulative may be incomplete for perturbed traces
            cum_text = target_obs.get("renders", {}).get("cumulative", "")
            if not cum_text:
                cum_text = session_data.get("full_session", "")

            # The single render is what render_observation produces — the
            # grader's actual input for this observation
            single_text = target_obs.get("renders", {}).get("single", "")

            # Use the manifest observation name for highlighting in the
            # evidence window (matches the original obs name before perturbation)
            obs_name = manifest_obs_name or target_obs.get("name", "")

            entry["_single"] = single_text
            entry["_cumulative"] = cum_text
            entry["_obs_name"] = obs_name
            entry["_offered_tools"] = target_obs.get("offered_tools")
            entry["_chosen_tools"] = target_obs.get("chosen_tools")
            rendered.add(entry["trace_id"])
        except Exception as exc:
            print(f"  WARNING: could not process {entry['file']}: {exc}")

    print(f"Processed {len(rendered)}/{len(trace_map)} traces")

    # Save key file
    args.out_dir.mkdir(parents=True, exist_ok=True)
    key_data = [
        {
            "trace_id": e["trace_id"],
            "session_id": e["session_id"],
            "perturbation_type": e["perturbation_type"],
            "file": e["file"],
        }
        for e in trace_map
    ]
    key_path = args.out_dir / "key.json"
    key_path.write_text(json.dumps(key_data, indent=2) + "\n", encoding="utf-8")
    print(f"Saved key to {key_path}")

    # Build one zip per annotator
    for ann_idx in range(args.annotators):
        ann_name = f"annotator-{ann_idx + 1}"
        scheme_order = _scheme_order(ann_idx)
        total = len([e for e in trace_map if e["trace_id"] in rendered])

        zip_path = args.out_dir / f"{ann_name}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # README
            zf.writestr(
                f"{ann_name}/README.md",
                _build_readme(ann_name, scheme_order, total, args.annotators),
            )

            # Index page
            renderable = [e for e in trace_map if e["trace_id"] in rendered]
            zf.writestr(
                f"{ann_name}/index.html",
                _build_index_html(ann_name, renderable, scheme_order),
            )

            # Trace pages
            sorted_entries = sorted(
                (e for e in trace_map if e["trace_id"] in rendered),
                key=lambda e: e["trace_id"],
            )
            for idx, entry in enumerate(sorted_entries):
                tid = entry["trace_id"]
                html = _render_trace_html(
                    ann_name,
                    tid,
                    idx,
                    total,
                    entry["_single"],
                    entry["_cumulative"],
                    entry["_obs_name"],
                    scheme_order,
                    entry.get("_offered_tools"),
                    entry.get("_chosen_tools"),
                )
                zf.writestr(f"{ann_name}/traces/{tid}.html", html)

        print(
            f"  {zip_path.name}: {total} traces, "
            f"scheme order: {' → '.join(scheme_order)}"
        )

    print(f"\nDone. {args.annotators} kits saved to {args.out_dir}/")


if __name__ == "__main__":
    main()
