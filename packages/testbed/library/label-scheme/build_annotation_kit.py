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
  font-family: var(--mono); font-size: 0.75rem; line-height: 1.6;
  white-space: pre-wrap; word-break: break-word; color: var(--text);
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius); padding: 1rem; margin-top: 1rem;
}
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
        type_cls = "obs-type-generation" if obs_type == "GENERATION" else "obs-type-tool"

        card = f'<div class="obs-card">'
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
    if obs_list:
        last_obs = obs_list[-1]
        renders = last_obs.get("renders", {})
        cumulative_render = renders.get("cumulative", renders.get("full", ""))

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

<h2>Cumulative session context</h2>
<div class="trace-render">{_escape_html(cumulative_render)}</div>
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


def _build_readme(scheme_order: list[str], trace_count: int) -> str:
    scheme_defs = ""
    for scheme in scheme_order:
        verdicts = _VERDICT_DEFINITIONS.get(scheme, {})
        scheme_defs += f"\n### {scheme.capitalize()}\n\n"
        for verdict, definition in verdicts.items():
            scheme_defs += f"- **{verdict}**: {definition}\n"

    est_minutes = trace_count * len(scheme_order)
    est_hours = est_minutes / 60

    return f"""# Annotation Kit — Label Scheme Experiment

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
2. Read the observations and the cumulative session context
3. For each label scheme, decide your verdict
4. Fill in `answer-sheet.csv` — one row per trace, one column per scheme
5. The **confidence** column is optional: high / medium / low
6. The **notes** column is optional: anything that influenced your decision

## Estimated time

{trace_count} traces × {len(scheme_order)} schemes ≈ {est_minutes} minutes ({est_hours:.1f} hours).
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
    key_path.write_text(
        json.dumps(key_data, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Saved key to {key_path}")

    # Build one zip per annotator
    for ann_idx in range(args.annotators):
        ann_name = f"annotator-{ann_idx + 1}"
        scheme_order = _scheme_order(ann_idx)

        zip_path = args.out_dir / f"{ann_name}.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            # README
            readme = _build_readme(scheme_order, len(trace_map))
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
