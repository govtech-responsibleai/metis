#!/usr/bin/env python3
"""Build blinded annotation kits for human grading of the label scheme experiment.

The pages come from the approved drafts in ``drafts/drafts.json``. Each broken
copy gets a page, and so does the same choice in its original trace, so every
broken choice can be compared with its clean version.

Each kit is a self-contained zip that an annotator opens in a browser. It contains:
- ``index.html`` — the instructions, the label definitions, the sample list,
  progress tracking, and CSV export
- ``samples/sample-NNN.html`` — one page per sample, showing the judged observation
  with cumulative evidence window and in-browser verdict buttons for all 4 schemes

Usage:
    python build_annotation_kit.py --annotators 5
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
    DRAFTS_DIR,
    EXPERIMENT_DIR,
    PERTURBED_DIR,
    PerturbationType,
    load_trace,
    process_session_for_annotation,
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

# How each kind of change is described to annotators, in the kit's index page.
CHANGE_DESCRIPTIONS: dict[str, tuple[str, str]] = {
    PerturbationType.TOOL_SWAP.value: (
        "A tool that doesn't fit",
        "the assistant picks another tool from its list that clearly doesn't suit "
        "the request.",
    ),
    PerturbationType.TOOL_DOWNGRADE.value: (
        "An outdated tool",
        "a weaker tool, such as an outdated archive, is added to the assistant's "
        "list, and the assistant picks it.",
    ),
    PerturbationType.TOOL_REMOVAL.value: (
        "No tool",
        "the assistant replies directly instead of using a tool that it needed.",
    ),
    PerturbationType.QUESTION_CHANGE.value: (
        "A changed question",
        "the user's message is rewritten so that the assistant should have asked a "
        "clarifying question, and the assistant's choice stays as it was.",
    ),
}


VERDICT_COLORS: dict[str, str] = {
    "pass": "#16a34a",
    "borderline_pass": "#4ade80",
    "unsure": "#ca8a04",
    "borderline_fail": "#ea580c",
    "fail": "#dc2626",
}


# ---------------------------------------------------------------------------
# Sample pages
# ---------------------------------------------------------------------------


def _plan_pages(drafts_path: Path) -> list[dict[str, Any]]:
    """Return one page per choice to judge, in a random order with blinded ids.

    Each approved draft gives two pages: the broken copy, and the same choice
    in the original trace. A choice that several drafts broke gets one
    original page only. Each page names its choice by observation id, so the
    page shows the choice that was broken and not just the first one in the
    trace.
    """
    if not drafts_path.exists():
        return []
    drafts = json.loads(drafts_path.read_text(encoding="utf-8"))
    pages: list[dict[str, Any]] = []
    originals_seen: set[tuple[str, str]] = set()
    for draft in drafts:
        if draft.get("review") != "approve":
            continue
        sid = draft["session_id"]
        obs_id = draft["observation_id"]
        kind = draft["perturbation_type"]
        copy_path = PERTURBED_DIR / f"{sid}_{kind}.json"
        pages.append(
            {
                "file": copy_path.name,
                "session_id": copy_path.stem,
                "perturbation_type": kind,
                "observation_id": obs_id,
                "path": str(copy_path),
            }
        )
        if (sid, obs_id) not in originals_seen:
            originals_seen.add((sid, obs_id))
            original_path = Path(draft["trace_path"])
            pages.append(
                {
                    "file": original_path.name,
                    "session_id": sid,
                    "perturbation_type": PerturbationType.NONE.value,
                    "observation_id": obs_id,
                    "path": str(original_path),
                }
            )
    random.shuffle(pages)
    for i, page in enumerate(pages, start=1):
        page["sample_id"] = f"sample-{i:03d}"
    return pages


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

# The shared display script. Each kit page holds its own copy, so a kit works offline.
_TRACE_RENDER_JS = (Path(__file__).parent / "trace_render.js").read_text(
    encoding="utf-8"
)


# ---------------------------------------------------------------------------
# Sample page HTML
# ---------------------------------------------------------------------------


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_sample_html(
    kit_name: str,
    sample_id: str,
    sample_idx: int,
    total_samples: int,
    single_text: str,
    cumulative_text: str,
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

    # The question is the last user message in the evidence, a "- User: " line.
    user_question = ""
    for line in cumulative_text.split("\n"):
        if line.startswith("- User: "):
            user_question = line[len("- User: ") :]
    if len(user_question) > 300:
        user_question = user_question[:300] + "..."

    # Build tool chips for the decision panel
    _offered = offered_tools or []
    _chosen = chosen_tools or []

    # The list of tools offered marks none of them. A mark on the chosen tool
    # reads as "this one is correct" and could sway the verdict, and the
    # choice is already named under "Agent selected".
    if _offered:
        tool_chips_html = "".join(
            f'<span class="tool-chip">{_escape_html(t)}</span>' for t in _offered
        )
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
    schemes_json = json.dumps(scheme_order)
    sample_id_json = json.dumps(sample_id)
    kit_name_json = json.dumps(kit_name)

    # sample_idx counts from 0 and page names count from 1, so the page before
    # sample_idx is named sample_idx. Only the first page has no Prev.
    prev_link = f"sample-{sample_idx:03d}.html" if sample_idx > 0 else ""
    next_link = (
        f"sample-{sample_idx + 2:03d}.html" if sample_idx + 1 < total_samples else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{sample_id}</title>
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
  <h1>{sample_id}</h1>
  <span class="nav-info">{sample_idx + 1} / {total_samples}</span>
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
      <textarea id="comment-input" placeholder="Notes about this sample..." oninput="saveComment(this.value)"></textarea>
    </div>
  </div>
  <div class="panel" style="position:relative">
    <div class="skipped-overlay" id="skipped-overlay" style="display:none"><span>SKIPPED</span></div>
    <div class="panel-header">
      Evidence window
      <span style="margin-left:auto;display:flex;gap:0.25rem">
        <button class="collapse-btn" onclick="toggleAllBlocks(true)">Expand all</button>
        <button class="collapse-btn" onclick="toggleAllBlocks(false)">Collapse all</button>
        <button class="collapse-btn" onclick="toggleAllTurns(true)">Fold turns</button>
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
var SAMPLE_ID = {sample_id_json};
var SCHEMES = {schemes_json};
// Verdicts are saved under "<kit>:<sample>:<scheme>", so two kits opened in
// the same browser never see each other's answers.
function verdictKey(scheme) {{ return KIT_NAME + ':' + SAMPLE_ID + ':' + scheme; }}
document.getElementById('context-render').innerHTML = renderTraceText({trace_json});
markJudgedBlock(document.getElementById('context-render'));

function commentKey() {{ return KIT_NAME + ':' + SAMPLE_ID + ':comment'; }}
function skipKey() {{ return KIT_NAME + ':' + SAMPLE_ID + ':skipped'; }}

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
    pages: list[dict[str, Any]],
    scheme_order: list[str],
) -> str:
    sample_rows = ""
    for entry in sorted(pages, key=lambda e: e["sample_id"]):
        tid = entry["sample_id"]
        sample_rows += f'<tr data-tid="{tid}">'
        sample_rows += f'<td><a href="samples/{tid}.html">{tid}</a></td>'
        sample_rows += f'<td class="status" id="st-{tid}">—</td>'
        sample_rows += "</tr>\n"

    schemes_json = json.dumps(scheme_order)
    all_tids_json = json.dumps(
        [e["sample_id"] for e in sorted(pages, key=lambda e: e["sample_id"])]
    )
    kit_name_json = json.dumps(kit_name)
    verdicts_json = json.dumps({s: list(VERDICT_DEFINITIONS[s]) for s in scheme_order})
    export_name = _export_filename(kit_name)

    total_judgments = len(pages) * len(scheme_order)
    est_minutes = round(total_judgments * 0.5)

    # Each sample comes from one recorded conversation, either the original or
    # a copy with one change, so the samples are grouped by original session.
    per_conversation: dict[str, int] = {}
    for page in pages:
        kind = page["perturbation_type"]
        base = page["session_id"].removesuffix(f"_{kind}")
        per_conversation[base] = per_conversation.get(base, 0) + 1
    fewest, most = min(per_conversation.values()), max(per_conversation.values())
    kinds_used = sorted(
        {p["perturbation_type"] for p in pages} - {PerturbationType.NONE.value},
        key=list(CHANGE_DESCRIPTIONS).index,
    )
    change_items = "".join(
        f"<li><em>{CHANGE_DESCRIPTIONS[k][0]}</em>: {CHANGE_DESCRIPTIONS[k][1]}</li>"
        for k in kinds_used
    )

    label_defs = ""
    for scheme in scheme_order:
        rows = "".join(
            f'<li><span class="label-name" style="--v-color:{VERDICT_COLORS[verdict]}">'
            f"{verdict.replace('_', ' ')}</span> {_escape_html(definition)}</li>"
            for verdict, definition in VERDICT_DEFINITIONS[scheme].items()
        )
        label_defs += f"<h3>{scheme.capitalize()}</h3><ul>{rows}</ul>"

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
.instructions h3 {{ font-size: 0.8125rem; margin: 0.75rem 0 0.25rem; }}
.instructions ul {{ list-style: none; }}
.label-name {{
  display: inline-block; min-width: 8.5rem; font-weight: 700; color: var(--v-color);
}}
</style></head>
<body>
<h1>Label Scheme Experiment — Annotation Kit</h1>
<p class="subtitle">{len(pages)} samples &middot; {len(scheme_order)} schemes &middot; ~{est_minutes} min estimated</p>

<div class="instructions">
  <h2>What you are judging</h2>
  <p>
    Each sample shows one moment in a conversation with an AI assistant: the
    assistant chose a tool, or chose to answer without one. Your job is to judge
    whether that choice was right, given everything that came before it.
  </p>
  <p style="margin-top:0.5rem">
    You see the conversation up to that choice, then the choice. Nothing after the
    choice is shown, because the question is whether the choice was right given
    what the assistant knew at the time.
  </p>
</div>

<div class="instructions">
  <h2>How the samples were made</h2>
  <p>
    The samples come from {len(per_conversation)} recorded conversations. In each
    one, we picked some of the assistant's choices that were right, and made copies
    of the conversation in which one of those choices was changed so that it is
    wrong. Each copy has exactly one change, of one of these kinds:
  </p>
  <ul style="padding-left:1.25rem; margin-top:0.5rem">{change_items}</ul>
  <p style="margin-top:0.5rem">
    Each changed choice also appears unchanged, from the original conversation, so
    that it can be compared with its changed version. This is why you will see the
    same conversation several times, often stopping at the same point: each
    conversation gives {fewest} to {most} samples. The samples are shuffled, and
    you will not be told which ones were changed.
  </p>
  <p style="margin-top:0.5rem">
    Judge each sample on its own, as if you had not seen the others, and do not
    discuss your answers with other annotators.
  </p>
</div>

<div class="instructions">
  <h2>How to annotate</h2>
  <ol>
    <li>Click a sample below to open it</li>
    <li>Read the observation (left) and evidence window (right)</li>
    <li>For each label scheme, click your verdict — it saves automatically</li>
    <li>Use <strong>Skip</strong> if a sample cannot be judged, and add an optional comment</li>
    <li>Use Prev/Next to navigate between samples</li>
    <li><strong>At the end of every sitting</strong>, click <strong>Export CSV</strong> below and keep the file as a backup</li>
    <li>When all samples are done or skipped, click <strong>Export &amp; Finish</strong> and send the file back</li>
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

<div class="instructions">
  <h2>What the labels mean</h2>
  <p style="color:var(--muted)">Each page asks for one verdict on each of these scales.</p>
  {label_defs}
</div>

<div class="progress-bar">
  <div class="progress-text">
    <span id="progress-label">Loading...</span>
    <span id="progress-pct"></span>
  </div>
  <div class="bar-bg"><div class="bar-fill" id="bar-fill" style="width:0%"></div></div>
</div>

<table>
  <thead><tr><th>Sample</th><th>Status</th></tr></thead>
  <tbody>{sample_rows}</tbody>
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

// Same key layout as the sample pages: "<kit>:<sample>:<scheme>".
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
  label += ' / ' + ALL_TIDS.length + ' samples';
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
  var header = ['sample_id', 'annotator']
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
    var tidCol = header.indexOf('sample_id');
    var annCol = header.indexOf('annotator');
    if (tidCol < 0) {{ alert('That file is not an answer sheet from this kit (no sample_id column).'); return; }}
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
      + '<p>All samples must be annotated or skipped before finishing.</p>';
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
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Build blinded annotation kits.")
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

    drafts_path = DRAFTS_DIR / "drafts.json"
    pages = _plan_pages(drafts_path)
    if not pages:
        print(f"No approved drafts in {drafts_path}")
        sys.exit(1)
    print(f"Planned {len(pages)} pages from the approved drafts")

    # Render each page's judged choice. A choice that can't be found stops
    # the build, because a page showing some other choice would be graded as
    # if it were the broken one.
    print("Rendering samples...")
    rendered: set[str] = set()
    for entry in pages:
        session = load_trace(Path(entry["path"]))
        session_data = process_session_for_annotation(session)
        target_obs = next(
            (
                obs
                for obs in session_data.get("observations", [])
                if obs["id"] == entry["observation_id"]
                and obs.get("relevance") in ("tool_call", "no_tool_chosen")
            ),
            None,
        )
        if target_obs is None:
            sys.exit(
                f"The choice {entry['observation_id']} is missing from {entry['file']}."
            )
        # Each render is the judge's whole input under that evidence window:
        # the evidence, then the judged observation as the last block.
        cum_text = target_obs["renders"]["cumulative"]
        single_text = target_obs["renders"]["single"]

        entry["_single"] = single_text
        entry["_cumulative"] = cum_text
        entry["_offered_tools"] = target_obs.get("offered_tools")
        entry["_chosen_tools"] = target_obs.get("chosen_tools")
        rendered.add(entry["sample_id"])

    print(f"Processed {len(rendered)}/{len(pages)} samples")

    # Save key file
    args.out_dir.mkdir(parents=True, exist_ok=True)
    key_data = [
        {
            "sample_id": e["sample_id"],
            "session_id": e["session_id"],
            "perturbation_type": e["perturbation_type"],
            "observation_id": e["observation_id"],
            "file": e["file"],
        }
        for e in pages
    ]
    key_path = args.out_dir / "key.json"
    key_path.write_text(json.dumps(key_data, indent=2) + "\n", encoding="utf-8")
    print(f"Saved key to {key_path}")

    # Build one zip per annotator
    for ann_idx in range(args.annotators):
        ann_name = f"annotator-{ann_idx + 1}"
        scheme_order = _scheme_order(ann_idx)
        total = len([e for e in pages if e["sample_id"] in rendered])

        zip_path = args.out_dir / f"{ann_name}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # Index page
            renderable = [e for e in pages if e["sample_id"] in rendered]
            zf.writestr(
                f"{ann_name}/index.html",
                _build_index_html(ann_name, renderable, scheme_order),
            )

            # Sample pages
            sorted_entries = sorted(
                (e for e in pages if e["sample_id"] in rendered),
                key=lambda e: e["sample_id"],
            )
            for idx, entry in enumerate(sorted_entries):
                tid = entry["sample_id"]
                html = _render_sample_html(
                    ann_name,
                    tid,
                    idx,
                    total,
                    entry["_single"],
                    entry["_cumulative"],
                    scheme_order,
                    entry.get("_offered_tools"),
                    entry.get("_chosen_tools"),
                )
                zf.writestr(f"{ann_name}/samples/{tid}.html", html)

        print(
            f"  {zip_path.name}: {total} samples, "
            f"scheme order: {' → '.join(scheme_order)}"
        )

    print(f"\nDone. {args.annotators} kits saved to {args.out_dir}/")


if __name__ == "__main__":
    main()
