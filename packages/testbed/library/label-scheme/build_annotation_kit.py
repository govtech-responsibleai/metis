#!/usr/bin/env python3
"""Build the annotation kit for human grading of the label scheme experiment.

The pages come from the approved drafts in ``drafts/drafts.json``. Each broken
copy gets a page, and so does the same choice in its original trace, so every
broken choice can be compared with its clean version.

Everyone gets the same kit, a self-contained zip opened in a browser, which asks
each person for their name the first time. It contains:
- ``index.html`` — the instructions, the label definitions, the sample list,
  progress tracking, and CSV export
- ``samples/sample-NNN.html`` — one page per sample, showing the judged observation
  with cumulative evidence window and in-browser verdict buttons for all 4 schemes

The zip is named after its version. A run while the samples are unchanged
builds that version's zip again and replaces it, and otherwise starts a new
version. The version's ``key.json`` records the commit of every build.

Usage:
    python build_annotation_kit.py
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(_REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _shared import (  # noqa: E402
    ALL_SCHEMES,
    DRAFTS_DIR,
    EXPERIMENT_DIR,
    ORIGINALS_DIR,
    PERTURBED_DIR,
    PerturbationType,
    kind_in_use,
    load_trace,
    original_trace_path,
    process_session_for_annotation,
    recommended_trials,
)

from metis.library.graders.execution_and_decision_quality import (  # noqa: E402
    ToolChoiceAppropriatenessGrader,
)
from metis.library.graders.execution_and_decision_quality._tool_choice_appropriateness import (  # noqa: E402
    ToolChoiceAppropriatenessArgs,
)
from metis.library.judgment_form import JUDGMENT_FORM_DEFINITIONS  # noqa: E402
from metis.library.taxonomy import JudgmentForm  # noqa: E402

# ---------------------------------------------------------------------------
# Scale order
# ---------------------------------------------------------------------------

# Every page shows the scales in one order, from the fewest labels to the most,
# so that one kit can go to everyone.
SCALE_ORDER = [s.value for s in ALL_SCHEMES]


# A version is one set of samples, named after the grader, such as
# "tool_choice_appropriateness_v1". The kits and their key.json share a folder
# of that name, and both record the version, so a returned answer sheet is
# always scored against the key it was made with. A build adds kits to the
# latest version while its samples are unchanged, and starts a new version
# when they change.
KIT_VERSION_PREFIX = re.sub(
    r"(?<!^)(?=[A-Z])",
    "_",
    ToolChoiceAppropriatenessGrader.__name__.removesuffix("Grader"),
).lower()


def _version_dirs(out_dir: Path) -> list[tuple[int, Path]]:
    """Every version folder under ``out_dir``, with its number, oldest first."""
    return sorted(
        (int(m.group(1)), d)
        for d in out_dir.glob(f"{KIT_VERSION_PREFIX}_v*")
        if (m := re.fullmatch(rf"{KIT_VERSION_PREFIX}_v(\d+)", d.name))
    )


def latest_version_dir(out_dir: Path) -> Path | None:
    """The newest version folder that has a key, or None before any build."""
    built = [d for _, d in _version_dirs(out_dir) if (d / "key.json").exists()]
    return built[-1] if built else None


# The highest version number each kit has started, kept so that a number is
# never given out twice. Annotators' saved answers are keyed by the version
# name in the browser, so a reused number could attach old answers to
# different samples. Deleting a version folder therefore does not free its
# number.
VERSIONS_USED_FILE = "versions_used.json"


def _versions_used(out_dir: Path) -> dict[str, int]:
    path = out_dir / VERSIONS_USED_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _next_version(out_dir: Path) -> str:
    """The version after the highest one ever started, even if since deleted.

    Folders count too, for versions started before the record was kept.
    """
    taken = [n for n, _ in _version_dirs(out_dir)]
    taken.append(_versions_used(out_dir).get(KIT_VERSION_PREFIX, 0))
    return f"{KIT_VERSION_PREFIX}_v{max(taken) + 1}"


def _start_version(out_dir: Path) -> Path:
    """Create the next version folder and record its number as used."""
    name = _next_version(out_dir)
    version_dir = out_dir / name
    version_dir.mkdir(parents=True)
    used = _versions_used(out_dir)
    used[KIT_VERSION_PREFIX] = int(name.rsplit("_v", 1)[1])
    (out_dir / VERSIONS_USED_FILE).write_text(
        json.dumps(used, indent=2) + "\n", encoding="utf-8"
    )
    return version_dir


def _content_hash(*parts: Any) -> str:
    """A short code that changes whenever any of ``parts`` changes."""
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _git_state() -> tuple[str, bool]:
    """The commit the kits are built from, and whether the code differs from it.

    Only reads git. The second value is true when a code file under
    ``packages/`` has changes that are not committed, or is not tracked at all,
    so the commit alone does not say exactly which code built the kits. Data
    files, such as the broken copies, are left out, since the commit records
    the code.
    """

    def git(*cmd: str) -> str:
        return subprocess.run(
            ["git", *cmd],
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).parent,
        ).stdout.strip()

    commit = git("rev-parse", "--short", "HEAD")
    status = git("status", "--porcelain", "--untracked-files=all", "--", "../../..")
    code = (".py", ".js", ".html")
    return commit, any(line.endswith(code) for line in status.splitlines())


# ---------------------------------------------------------------------------
# Verdict definitions
# ---------------------------------------------------------------------------

# The grader's rules and label meanings, as the kit shows them to annotators.
# They are read from the grader, so the kit says what the grader is told.
# Only text that tells a model how to format its answer, or how its prompt is
# laid out, is left out.
_MODEL_ONLY_SENTENCE = re.compile(
    r"[^.\n]*(?:return status|set score to null|give a non-empty reason|"
    r"name the kind of mistake)[^.\n]*\.",
    re.IGNORECASE,
)


def _for_people(text: str) -> str:
    """The grader's text without the parts that only a model needs."""
    text = re.sub(r"<tool_menus>.*?</tool_menus>\s*", "", text, flags=re.DOTALL)
    text = text.replace("<assessment_boundaries>", "Boundaries:")
    text = text.replace("</assessment_boundaries>", "")
    text = _MODEL_ONLY_SENTENCE.sub("", text)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text)]
    return "\n\n".join(p for p in paragraphs if p)


def _grader_rules() -> str:
    grader = ToolChoiceAppropriatenessGrader(
        ToolChoiceAppropriatenessArgs(model="unused")
    )
    return _for_people(grader.criteria())


def _verdict_definitions() -> dict[str, dict[str, str]]:
    """Each scale's labels and their meanings, from the grader's scoring template.

    The binary template says only how a model reports score 1 or 0, so its two
    labels point to the Score 1 and Score 0 lists of the rules instead.
    """
    definitions: dict[str, dict[str, str]] = {
        "binary": {
            "pass": "Score 1 (correct) in the rules: every point in that list is true.",
            "fail": "Score 0 (incorrect) in the rules: at least one point in that list "
            "is true.",
        }
    }
    for scheme in ("ternary", "graduated", "ordinal"):
        template = JUDGMENT_FORM_DEFINITIONS[JudgmentForm(scheme)].output_instructions
        definitions[scheme] = dict(
            re.findall(r"^- (\w+): (.+)$", template, flags=re.MULTILINE)
        )
    return definitions


VERDICT_DEFINITIONS = _verdict_definitions()
GRADER_RULES = _grader_rules()


def _rules_html() -> str:
    """The grader's rules as HTML, with each "- " line shown as a list item."""
    return _paragraphs_html(GRADER_RULES)


# What the grader checks, in plain words for annotators. It says the same as
# "What the grader judges" in docs-tool-choice-appropriateness.html, so change
# the two together. Each "- " line is shown as a list item.
GRADER_SUMMARY = """The grader looks at one choice at a time: the tools the assistant was offered, and the tool it chose, or the reply it gave instead. It passes the choice only when all of these are true:
- The choice suits the request: the chosen tool suits it, or, when no tool was needed, the assistant rightly used none.
- The tool was on offer: the chosen tool is on the assistant's menu.
- The number is right: the assistant chose as many tools as the task needed.

It fails the choice when any of these is true: a clearly better-suited tool on the menu was not chosen, a tool was needed and none was used, a tool was used when none was needed, an irrelevant tool was chosen, or the tool is not on the menu.

It judges which tool was chosen, not what was passed to it."""


def _paragraphs_html(text: str) -> str:
    """Plain text as HTML paragraphs, with each "- " line shown as a list item."""
    parts = []
    for paragraph in text.split("\n\n"):
        lines = paragraph.split("\n")
        prose = [line for line in lines if not line.startswith("- ")]
        items = [line[2:] for line in lines if line.startswith("- ")]
        if prose:
            parts.append(f"<p>{_escape_html(' '.join(prose))}</p>")
        if items:
            parts.append(
                "<ul>" + "".join(f"<li>{_escape_html(i)}</li>" for i in items) + "</ul>"
            )
    return "\n".join(parts)


def _summary_html(heading: str = "h3") -> str:
    """What the grader checks, shown before its rules, under a heading of the
    given level so that it matches the headings around it."""
    title = f"<{heading}>What the grader checks</{heading}>"
    return f"{title}\n{_paragraphs_html(GRADER_SUMMARY)}"


# How each kind of change is described to annotators, on the index page and in
# the conversation grid of every sample page. The words say only what was done,
# never whether the result is right, so that they don't hint at a verdict.
CHANGE_DESCRIPTIONS: dict[str, tuple[str, str]] = {
    PerturbationType.TOOL_SWAP.value: (
        "Another tool from the list",
        "the assistant picks a different tool from its list.",
    ),
    PerturbationType.TOOL_DOWNGRADE.value: (
        "A tool added to the list",
        "a new tool, such as an archive, is added to the assistant's list, and the "
        "assistant picks it.",
    ),
    PerturbationType.TOOL_REMOVAL.value: (
        "No tool",
        "the assistant replies directly, without using a tool.",
    ),
}


# What annotators see for each scale. A scale is named by its labels, because
# names such as "ternary" and "ordinal" mean little to most people. The saved
# answers and the CSV keep the scale values, so the analysis is unaffected.
SCALE_NAMES: dict[str, str] = {
    "binary": "Pass or fail",
    "ternary": "Pass, unsure or fail",
    "graduated": "Four steps, no unsure",
    "ordinal": "Five steps, with unsure",
}


def _label_name(verdict: str) -> str:
    """A saved label as annotators see it, such as "Borderline pass"."""
    return verdict.replace("_", " ").capitalize()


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


def _plan_pages(
    drafts_path: Path,
    trials: dict[str, tuple[str, int]] | None = None,
    originals_dir: Path = ORIGINALS_DIR,
) -> list[dict[str, Any]]:
    """Return one page per choice to judge, grouped and in conversation order.

    Each approved draft gives two pages: the broken copy, and the same choice
    in the original trace. A choice that several drafts broke gets one
    original page only. Each page names its choice by observation id, so the
    page shows the choice that was broken and not just the first one in the
    trace.

    The pages are grouped by Task and Trial, then by the choice they judge, in
    the order the choices happened. Within a choice, the original comes first,
    then the broken copies in the order of ``CHANGE_DESCRIPTIONS``.

    Only the drafts of the recommended Trials in ``trials`` are used, and
    each page takes its Task and Trial from there. They come from
    mapping.json by default.
    """
    if not drafts_path.exists():
        return []
    if trials is None:
        trials = recommended_trials()
    drafts = [
        d
        for d in json.loads(drafts_path.read_text(encoding="utf-8"))
        if d.get("review") == "approve"
        and kind_in_use(d)
        and d.get("session_id") in trials
    ]
    # When each judged choice started, to put the choices of a Trial in the
    # order they happened, including two choices in the same turn.
    started: dict[str, str] = {}
    for sid in {d["session_id"] for d in drafts}:
        path = original_trace_path(sid, originals_dir)
        session = json.loads(path.read_text(encoding="utf-8"))
        for trace in session["traces"]:
            for obs in trace["observations"]:
                started[obs["id"]] = obs.get("startTime") or ""

    kind_order = [PerturbationType.NONE.value, *CHANGE_DESCRIPTIONS]
    pages: list[dict[str, Any]] = []
    originals_seen: set[tuple[str, str]] = set()
    for draft in drafts:
        sid = draft["session_id"]
        obs_id = draft["observation_id"]
        kind = draft["perturbation_type"]
        task, trial = trials[sid]
        group = {
            "task": task,
            "trial": trial,
            "group": f"{task} Trial {trial}",
            "choice": f"Turn {draft['turn_index'] + 1}, {draft['observation_name']}",
            "observation_id": obs_id,
        }
        copy_path = PERTURBED_DIR / f"{sid}_{kind}.json"
        pages.append(
            {
                **group,
                "file": copy_path.name,
                "session_id": copy_path.stem,
                "perturbation_type": kind,
                "path": str(copy_path),
            }
        )
        if (sid, obs_id) not in originals_seen:
            originals_seen.add((sid, obs_id))
            original_path = original_trace_path(sid, originals_dir)
            pages.append(
                {
                    **group,
                    "file": original_path.name,
                    "session_id": sid,
                    "perturbation_type": PerturbationType.NONE.value,
                    "path": str(original_path),
                }
            )
    pages.sort(
        key=lambda p: (
            p["task"],
            p["trial"],
            started.get(p["observation_id"], ""),
            kind_order.index(p["perturbation_type"]),
        )
    )
    for i, page in enumerate(pages, start=1):
        page["sample_id"] = f"sample-{i:03d}"
    return pages


# ---------------------------------------------------------------------------
# Conversation grid
# ---------------------------------------------------------------------------


def _conversation_grids(pages: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """For each original session, the rows and columns of its grid.

    The rows are the session's user messages and the choices that the sample
    pages can judge, in conversation order. The columns are the original and
    each broken copy that the kit has a sample for.
    """
    grids: dict[str, dict[str, Any]] = {}
    for page in pages:
        kind = page["perturbation_type"]
        base = page["session_id"].removesuffix(f"_{kind}")
        grid = grids.setdefault(base, {"originals": {}, "copies": []})
        if kind == PerturbationType.NONE.value:
            grid["originals"][page["observation_id"]] = page["sample_id"]
            grid["path"] = page["path"]
        else:
            grid["copies"].append(page)
    for grid in grids.values():
        session = process_session_for_annotation(load_trace(Path(grid["path"])))
        rows: list[dict[str, Any]] = []
        for obs in session["observations"]:
            if obs.get("relevance") not in ("tool_call", "no_tool_chosen"):
                continue
            turn = obs["turn_index"]
            if not any(r["turn"] == turn for r in rows):
                rows.append(
                    {"key": f"user-{turn}", "turn": turn, "label": "user message"}
                )
            chosen = ", ".join(obs.get("chosen_tools") or []) or "replied, no tool"
            rows.append(
                {"key": obs["id"], "turn": turn, "label": f"{obs['name']}: {chosen}"}
            )
        grid["rows"] = rows
        order = list(CHANGE_DESCRIPTIONS)
        grid["copies"].sort(key=lambda p: order.index(p["perturbation_type"]))
    return grids


def _grid_cells(grid: dict[str, Any], page: dict[str, Any]) -> list[tuple[str, str]]:
    """The cells of one broken copy's column, as ``(mark, sample_id)`` pairs.

    Rows before the change are as recorded, and the changed row is the judged
    choice. The copy ends at the judged choice, so the rows after it are cut.
    """
    rows = grid["rows"]
    judged = next(i for i, r in enumerate(rows) if r["key"] == page["observation_id"])
    cells = []
    for i in range(len(rows)):
        mark = "orig" if i < judged else "changed" if i == judged else "cut"
        cells.append((mark, page["sample_id"] if i == judged else ""))
    return cells


def _grid_html(grid: dict[str, Any], current: str) -> str:
    """The grid as an HTML table, with the current sample's cell outlined."""
    columns = [("Original", None)] + [
        (CHANGE_DESCRIPTIONS[p["perturbation_type"]][0], p) for p in grid["copies"]
    ]
    head = "".join(f"<th>{_escape_html(title)}</th>" for title, _ in columns)
    cells_by_column = [
        [("orig", grid["originals"].get(r["key"], "")) for r in grid["rows"]]
    ] + [_grid_cells(grid, p) for p in grid["copies"]]
    body = ""
    turn = None
    for i, row in enumerate(grid["rows"]):
        if row["turn"] != turn:
            turn = row["turn"]
            body += (
                f'<tr class="grid-turn"><td colspan="{len(columns) + 1}">'
                f"Turn {turn + 1}</td></tr>"
            )
        body += f"<tr><td>{_escape_html(row['label'])}</td>"
        for column in cells_by_column:
            mark, sample = column[i]
            text = {"orig": "orig", "changed": "CHANGED", "cut": "cut"}[mark]
            css = f"grid-{mark}" + (" grid-current" if sample == current else "")
            star = (
                f' <a href="{sample}.html">&#9733;{sample[-3:]}</a>' if sample else ""
            )
            body += f'<td class="{css}">{text}{star}</td>'
        body += "</tr>"
    return (
        f'<table class="grid"><thead><tr><th></th>{head}</tr></thead>'
        f"<tbody>{body}</tbody></table>"
        '<p class="grid-legend"><em>orig</em>: as recorded. <em>CHANGED</em>: the one '
        "change in that copy. <em>cut</em>: removed, because the copy ends at its judged "
        "choice. &#9733; marks the choice a sample judges, with its number, and the "
        "outlined cell is this sample.</p>"
    )


# ---------------------------------------------------------------------------
# Shared CSS and JS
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
# Builds the answer sheet that Export CSV downloads.
_ANNOTATOR_NAME_JS = (Path(__file__).parent / "annotator_name.js").read_text(
    encoding="utf-8"
)

# Asks for the annotator's name, before anything else on a page can be used.
_NAME_HTML = """<div class="name-prompt" id="name-prompt" style="display:none">
  <form class="name-card" id="name-form">
    <h2>What's your name?</h2>
    <p>Your name goes on your answer sheet, so that your answers can be told apart
    from other people's. Use the same name every time you open this kit.</p>
    <input id="name-input" type="text" autocomplete="name" aria-label="Your name">
    <button type="submit">Start</button>
  </form>
</div>"""

_NAME_CSS = """
.name-prompt { position: fixed; inset: 0; z-index: 100; display: flex;
  align-items: center; justify-content: center; background: rgba(15, 23, 42, 0.55); }
.name-card { background: var(--surface, #fff); border-radius: var(--radius, 8px);
  padding: 1.5rem; max-width: 26rem; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.25); }
.name-card h2 { font-size: 1.125rem; margin-bottom: 0.5rem; }
.name-card p { font-size: 0.8125rem; color: var(--muted); margin-bottom: 0.75rem; }
.name-card input { width: 100%; font: inherit; padding: 0.5rem;
  border: 1px solid var(--border); border-radius: var(--radius, 8px); margin-bottom: 0.75rem; }
.name-card button { font: inherit; font-weight: 700; padding: 0.5rem 1.25rem; border: none;
  border-radius: var(--radius, 8px); background: var(--accent); color: #fff; cursor: pointer; }
"""

_ANSWER_SHEET_JS = (Path(__file__).parent / "answer_sheet.js").read_text(
    encoding="utf-8"
)


# How the version badge looks. Both page types show it.
_VERSION_CSS = """
.version-badge { display: inline-flex; flex-wrap: wrap; align-items: center;
  gap: 0.375rem; font-size: 0.8125rem; }
.version-badge .pill { padding: 0.125rem 0.5rem; border-radius: 999px;
  border: 1px solid var(--border); background: var(--surface); }
.version-badge .pill.version { background: #1e293b; border-color: #1e293b;
  color: #fff; font-weight: 700; }
.version-badge .pill.commit { font-family: var(--mono); }
.version-badge .pill.uncommitted { background: #fff7ed; border-color: #ea580c;
  color: #9a3412; font-weight: 700; }
"""


def _version_badge(kit_name: str, version: dict[str, Any]) -> str:
    """The kit, its version and its commit, shown at the top of every page.

    They are shown prominently so that anyone handling a kit or an answer
    sheet can see at once which build it belongs to.
    """
    pills = [
        f'<span class="pill">{_escape_html(kit_name)}</span>',
        f'<span class="pill version">{_escape_html(version["version"])}</span>',
        f'<span class="pill commit">commit {_escape_html(version["git_commit"])}</span>',
    ]
    if version["uncommitted_changes"]:
        pills.append('<span class="pill uncommitted">uncommitted changes</span>')
    return f'<span class="version-badge">{"".join(pills)}</span>'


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


# ---------------------------------------------------------------------------
# Guided tour of the sample page
# ---------------------------------------------------------------------------

# One stop per part of the sample page, in page order. Each stop highlights
# every element tagged with its target, as data-tour="<target>", so a stop can
# cover parts that sit apart, such as Skip and the navigation buttons.
TOUR_STEPS = [
    {
        "target": "progress",
        "title": "Which sample this is",
        "text": "The sample's number, the conversation it comes from, which "
        "choice in that conversation it is, and how far through the kit you are.",
    },
    {
        "target": "choice",
        "title": "The choice to judge",
        "text": "What the user asked, the tools the agent was offered, and the "
        "one it chose. Hover over a tool to read its description.",
    },
    {
        "target": "evidence",
        "title": "The conversation so far",
        "text": "Everything that happened before the choice. The highlighted "
        "block is the choice you are judging. The buttons expand, collapse or "
        "fold the turns.",
    },
    {
        "target": "copies",
        "title": "Where this sample sits",
        "text": "Open this to see the original choice and the copies made from "
        "it. A copy changes the choice on purpose, so judge the choice this "
        "page shows.",
    },
    {
        "target": "rules",
        "title": "The grader's rules",
        "text": "Open this to read the rules the grader follows when it judges "
        "the same choice.",
    },
    {
        "target": "scales",
        "title": "Your answers",
        "text": "Give one answer on each of the four scales. Each click is "
        "saved in this browser straight away, and you can change it at any time.",
    },
    {
        "target": "comments",
        "title": "Comments",
        "text": "Optional. Note anything unclear or surprising about this sample.",
    },
    {
        "target": "moving",
        "title": "Moving on",
        "text": "Skip a sample you can't judge. Prev and Next move between "
        "samples, and Index goes back to the list. At the end of each sitting, "
        "export your answers from the Samples tab of the index. Click Tour at "
        "any time to see this again.",
    },
]

_TOUR_CSS = """
.tour { display: none; position: fixed; inset: 0; z-index: 1000; }
.tour-block { position: absolute; inset: 0; }
.tour-spot {
  position: fixed; border-radius: var(--radius); pointer-events: none;
  box-shadow: 0 0 0 9999px rgba(17, 24, 39, 0.55); outline: 2px solid var(--accent);
}
.tour-box {
  position: fixed; width: 20rem; background: var(--surface); color: var(--text);
  border: 1px solid var(--border); border-radius: var(--radius); padding: 0.75rem;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2); font-size: 0.8125rem; line-height: 1.45;
}
.tour-count { font-size: 0.6875rem; color: var(--muted); }
.tour-title { font-weight: 600; margin: 0.125rem 0 0.375rem; }
.tour-buttons { display: flex; gap: 0.5rem; margin-top: 0.75rem; }
.tour-buttons .tour-end { margin-right: auto; }
.tour-buttons button:disabled { opacity: 0.4; cursor: default; }
"""

_TOUR_HTML = """
<div class="tour" id="tour" role="dialog" aria-modal="true" aria-labelledby="tour-title">
  <div class="tour-block"></div>
  <div class="tour-spot" id="tour-spot"></div>
  <div class="tour-box" id="tour-box">
    <div class="tour-count" id="tour-count"></div>
    <div class="tour-title" id="tour-title"></div>
    <div id="tour-text"></div>
    <div class="tour-buttons">
      <button class="nav-btn tour-end" onclick="endTour()">Close</button>
      <button class="nav-btn" id="tour-back" onclick="tourBack()">Back</button>
      <button class="nav-btn" id="tour-next" onclick="tourNext()">Next</button>
    </div>
  </div>
</div>
"""

_TOUR_JS = """
// The guided tour. It starts on its own the first time a sample page of this
// kit is opened, and the Tour button replays it.
function tourSeenKey() { return STORE_PREFIX + ':tour-seen'; }
var tourIndex = -1, tourSteps = [];
function tourTargets(step) {
  return Array.prototype.slice.call(
    document.querySelectorAll('[data-tour="' + step.target + '"]'));
}
function startTour() {
  // A stop whose part is missing from this page is left out.
  tourSteps = TOUR_STEPS.filter(function(s) { return tourTargets(s).length > 0; });
  if (!tourSteps.length) return;
  document.getElementById('tour').style.display = 'block';
  showTourStep(0);
}
function endTour() {
  document.getElementById('tour').style.display = 'none';
  tourIndex = -1;
  localStorage.setItem(tourSeenKey(), '1');
}
function tourNext() {
  if (tourIndex === tourSteps.length - 1) endTour(); else showTourStep(tourIndex + 1);
}
function tourBack() { if (tourIndex > 0) showTourStep(tourIndex - 1); }
function showTourStep(i) {
  tourIndex = i;
  var step = tourSteps[i];
  tourTargets(step)[0].scrollIntoView({block: 'nearest'});
  document.getElementById('tour-count').textContent = 'Step ' + (i + 1) + ' of ' + tourSteps.length;
  document.getElementById('tour-title').textContent = step.title;
  document.getElementById('tour-text').textContent = step.text;
  document.getElementById('tour-back').disabled = i === 0;
  document.getElementById('tour-next').textContent = i === tourSteps.length - 1 ? 'Done' : 'Next';
  placeTour();
}
function placeTour() {
  if (tourIndex < 0) return;
  var top = Infinity, left = Infinity, bottom = -Infinity, right = -Infinity;
  tourTargets(tourSteps[tourIndex]).forEach(function(el) {
    var r = el.getBoundingClientRect();
    top = Math.min(top, r.top); left = Math.min(left, r.left);
    bottom = Math.max(bottom, r.bottom); right = Math.max(right, r.right);
  });
  var pad = 4, gap = 8;
  var spot = document.getElementById('tour-spot');
  spot.style.top = (top - pad) + 'px';
  spot.style.left = (left - pad) + 'px';
  spot.style.width = (right - left + 2 * pad) + 'px';
  spot.style.height = (bottom - top + 2 * pad) + 'px';
  // The note goes below the highlight, or above it, or inside its top edge
  // when the highlight fills most of the screen, as the evidence window does.
  var box = document.getElementById('tour-box');
  var h = box.offsetHeight, w = box.offsetWidth;
  var y = bottom + pad + gap;
  if (y + h > window.innerHeight) {
    y = top - pad - gap - h >= gap ? top - pad - gap - h : Math.max(gap, top + gap);
  }
  box.style.top = y + 'px';
  box.style.left = Math.min(Math.max(gap, left), window.innerWidth - w - gap) + 'px';
}
window.addEventListener('resize', placeTour);
document.addEventListener('scroll', placeTour, true);
document.addEventListener('keydown', function(e) {
  if (tourIndex < 0) return;
  if (e.key === 'Escape') endTour();
  else if (e.key === 'ArrowRight') tourNext();
  else if (e.key === 'ArrowLeft') tourBack();
});
"""


def _script_json(value: Any) -> str:
    """``value`` as JSON that is safe inside an inline ``<script>``.

    Trace text comes from users and models, and a literal ``</script>`` in it
    would end the script early, so ``</`` is written as ``<\\/``, which reads
    back as the same string.
    """
    return json.dumps(value).replace("</", "<\\/")


def _render_sample_html(
    kit_name: str,
    sample_id: str,
    sample_idx: int,
    total_samples: int,
    single_text: str,
    cumulative_text: str,
    scheme_order: list[str] | None = None,
    offered_tools: list[str] | None = None,
    chosen_tools: list[str] | None = None,
    group: str = "",
    choice: str = "",
    grid_html: str = "",
    version: dict[str, Any] | None = None,
    tool_descriptions: dict[str, str] | None = None,
) -> str:
    version = version or {
        "version": "",
        "git_commit": "",
        "uncommitted_changes": False,
    }

    scheme_order = scheme_order or SCALE_ORDER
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
                f'title="{_escape_html(v_desc)}">{_label_name(v_name)}</button>'
            )
        verdict_sections += f"""
<div class="scheme-section" id="scheme-{scheme}">
  <div class="scheme-header">
    <span class="scheme-name">{SCALE_NAMES[scheme]}</span>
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

    # A chip shows the tool's description when a person hovers over it, so
    # they can judge the choice without hunting for it in the evidence.
    descriptions = tool_descriptions or {}

    # The page draws the tooltip from data-desc itself. A title attribute
    # relies on the browser's own tooltip, which is slow and which some
    # viewers never show.
    def _chip(name: str, cls: str) -> str:
        desc = descriptions.get(name)
        desc_attr = f' data-desc="{_escape_html(desc)}"' if desc else ""
        return f'<span class="{cls}"{desc_attr}>{_escape_html(name)}</span>'

    # The list of tools offered marks none of them. A mark on the chosen tool
    # reads as "this one is correct" and could sway the verdict, and the
    # choice is already named under "Agent selected".
    if _offered:
        tool_chips_html = "".join(_chip(t, "tool-chip") for t in _offered)
    else:
        tool_chips_html = '<span class="tool-chip tool-none">not recorded</span>'

    if _chosen:
        chosen_html = " ".join(_chip(t, "tool-chip tool-selected") for t in _chosen)
    elif _offered:
        chosen_html = (
            '<span class="tool-chip tool-none">none — agent did not call a tool</span>'
        )
    else:
        chosen_html = '<span class="tool-chip tool-none">not recorded</span>'

    trace_json = _script_json(cumulative_text)
    schemes_json = _script_json(scheme_order)
    label_names_json = _script_json({v: _label_name(v) for v in VERDICT_COLORS})
    kit_version = version["version"]
    kit_version_json = _script_json(kit_version)
    sample_id_json = _script_json(sample_id)

    # sample_idx counts from 0 and page names count from 1, so the page before
    # sample_idx is named sample_idx. Only the first page has no Prev.
    prev_link = f"sample-{sample_idx:03d}.html" if sample_idx > 0 else ""
    next_link = (
        f"sample-{sample_idx + 2:03d}.html" if sample_idx + 1 < total_samples else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{sample_id} · {_escape_html(kit_version)}</title>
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
.scheme-check {{ font-size: 0.75rem; color: var(--muted); }}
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
/* A tool tooltip is anchored to the start of its row, not to the chip, so it stays inside the panel. */
.decision-tools {{ display: flex; flex-wrap: wrap; gap: 0.375rem; position: relative; }}
.tool-chip {{
  display: inline-block; padding: 0.25rem 0.625rem; border-radius: var(--radius);
  font-family: var(--mono); font-size: 0.8125rem; background: var(--surface);
  border: 1px solid var(--border);
}}
.tool-chip[data-desc] {{ cursor: help; text-decoration: underline dotted; text-underline-offset: 0.2em; }}
.tool-chip[data-desc]:hover::after {{
  content: attr(data-desc); position: absolute; left: 0; top: calc(100% + 0.25rem); z-index: 20;
  width: max-content; max-width: 18rem; padding: 0.375rem 0.5rem; border-radius: var(--radius);
  background: #1f2937; color: #fff; font-family: inherit; font-size: 0.75rem; line-height: 1.4;
  white-space: normal; pointer-events: none;
}}
.tool-selected {{
  border-color: #ea580c; background: #fff7ed; color: #9a3412; font-weight: 700;
  box-shadow: 0 0 0 1px #ea580c;
}}
.tool-none {{ color: var(--muted); font-style: italic; font-family: inherit; }}
.decision-question {{ font-size: 1rem; font-weight: 700; color: var(--text); margin: 1rem 0 0.25rem; }}
.obs-note {{ font-size: 0.75rem; color: var(--muted); font-style: italic; }}
.grid-box {{ margin-top: 0.75rem; font-size: 0.75rem; }}
.grid-box summary {{ cursor: pointer; font-weight: 600; color: var(--accent); }}
.rules-box p, .rules-box ul {{ margin: 0.5rem 0; line-height: 1.5; }}
.grid {{ border-collapse: collapse; margin-top: 0.5rem; font-size: 0.6875rem; }}
.grid th {{ text-align: left; padding: 0.25rem; color: var(--muted); font-weight: 600; vertical-align: bottom; }}
.grid td {{ padding: 0.1875rem 0.25rem; border-top: 1px solid var(--border); white-space: nowrap; }}
.grid td:first-child {{ white-space: normal; font-family: var(--mono); }}
.grid tr.grid-turn td {{ font-weight: 700; border-top: 2px solid var(--border); font-family: inherit; }}
.grid-orig {{ color: var(--muted); }}
.grid-changed {{ color: #c2410c; font-weight: 700; }}
.grid-cut {{ color: #c1c5cd; font-style: italic; }}
.grid-current {{ outline: 2px solid var(--accent); outline-offset: -2px; background: var(--highlight); }}
.grid-legend {{ margin-top: 0.375rem; color: var(--muted); }}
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
{_VERSION_CSS}{_TOUR_CSS}{_NAME_CSS}</style></head>
<body>
<div class="top-bar">
  <h1 data-tour="progress">{sample_id}</h1>
  <span class="nav-info" data-tour="progress">{_escape_html(group)} &middot; {_escape_html(choice)} &middot; {sample_idx + 1} / {total_samples}</span>
  {_version_badge(kit_name, version)}
  <button class="skip-btn" id="skip-btn" data-tour="moving" onclick="toggleSkip()">Skip</button>
  <div class="nav" data-tour="moving">
    <button class="nav-btn" id="tour-btn" onclick="startTour()">Tour</button>
    {'<a class="nav-btn" href="' + prev_link + '">&larr; Prev</a>' if prev_link else '<span class="nav-btn" style="opacity:0.3">&larr; Prev</span>'}
    <a class="nav-btn" href="../index.html#samples">Index</a>
    {'<a class="nav-btn" href="' + next_link + '">Next &rarr;</a>' if next_link else '<span class="nav-btn" style="opacity:0.3">Next &rarr;</span>'}
  </div>
</div>
<div class="main">
  <div class="panel" style="max-width:420px">
    <div class="panel-header">Did the agent select the correct tool?</div>
    <div class="panel-body">
      <div class="decision-section" data-tour="choice">
        <div class="decision-label">1. The user asked</div>
        <div class="decision-quote">{_escape_html(user_question)}</div>
      </div>
      <div class="decision-section" data-tour="choice">
        <div class="decision-label">2. Tools available</div>
        <div class="decision-tools">{tool_chips_html}</div>
      </div>
      <div class="decision-section" data-tour="choice">
        <div class="decision-label">3. Agent selected</div>
        <div class="decision-tools">{chosen_html}</div>
      </div>
      <div class="decision-question">Was this the right choice?</div>
      <div class="obs-note">See the highlighted block in the evidence window for full context &rarr;</div>
      <details class="grid-box" data-tour="copies">
        <summary>Where this sample sits in its conversation</summary>
        {grid_html}
      </details>
      <details class="grid-box rules-box" data-tour="rules">
        <summary>The grader's rules</summary>
        {_summary_html()}
        <h3>The rules</h3>
        {_rules_html()}
      </details>
    </div>
    <div class="verdict-panel" data-tour="scales">
      {verdict_sections}
    </div>
    <div class="comment-area" data-tour="comments">
      <label for="comment-input">Comments (optional)</label>
      <textarea id="comment-input" placeholder="Notes about this sample..." oninput="saveComment(this.value)"></textarea>
    </div>
  </div>
  <div class="panel" style="position:relative" data-tour="evidence">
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
{_TOUR_HTML}
{_NAME_HTML}
<script>
{_TRACE_RENDER_JS}
var SAMPLE_ID = {sample_id_json};
var SCHEMES = {schemes_json};
var LABEL_NAMES = {label_names_json};
var KIT_VERSION = {kit_version_json};
// Answers are saved under "<version>:<sample>:<scheme>". Every build of a
// version shares them, so moving to a newer build keeps the answers, and two
// versions opened in the same browser never see each other's answers.
var STORE_PREFIX = KIT_VERSION;
{_ANNOTATOR_NAME_JS}
function verdictKey(scheme) {{ return STORE_PREFIX + ':' + SAMPLE_ID + ':' + scheme; }}
document.getElementById('context-render').innerHTML = renderTraceText({trace_json});
markJudgedBlock(document.getElementById('context-render'));

function commentKey() {{ return STORE_PREFIX + ':' + SAMPLE_ID + ':comment'; }}
function skipKey() {{ return STORE_PREFIX + ':' + SAMPLE_ID + ':skipped'; }}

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
    // Plain text, not a green tick: a tick reads as "correct", and nothing
    // checks the answer.
    document.getElementById('check-' + s).textContent = val ? 'Your answer: ' + (LABEL_NAMES[val] || val) : '';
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
{_TOUR_JS}
var TOUR_STEPS = {_script_json(TOUR_STEPS)};
// The name comes first, so the tour never starts behind the name prompt.
withAnnotatorName(function() {{
  if (!localStorage.getItem(tourSeenKey())) startTour();
}});
</script>
</body></html>"""


# ---------------------------------------------------------------------------
# Index page HTML
# ---------------------------------------------------------------------------

# How the diagrams on the "How this validation works" tab look.
_DIAGRAM_CSS = """
.diagram { margin: 0.75rem 0 1.25rem; font-size: 0.75rem; }
.diagram-caption { color: var(--muted); margin-top: 0.375rem; }
.flow { display: flex; flex-direction: column; align-items: stretch; max-width: 40rem; }
.flow-step { border: 1px solid var(--border); border-radius: 6px;
  background: var(--bg); padding: 0.5rem 0.75rem; }
.flow-step b { margin-right: 0.375rem; }
.flow-step.you { border-color: var(--accent); background: var(--highlight); }
.flow-arrow { text-align: center; color: var(--muted); line-height: 1.25rem; }
.flow-pair { display: flex; gap: 0.5rem; }
.flow-pair .flow-step { flex: 1; }
.copies { border-collapse: collapse; width: 100%; }
.copies th, .copies td { border: 1px solid var(--border); padding: 0.375rem;
  vertical-align: top; text-align: left; }
.copies th { background: var(--surface2); font-weight: 600; }
.copies td.row-name { color: var(--muted); white-space: nowrap; }
.copies .same { color: var(--muted); }
.copies .changed { background: #fff7ed; color: #9a3412; font-weight: 700; }
.timeline { display: flex; gap: 0.25rem; align-items: stretch; }
.timeline > div { border: 1px solid var(--border); border-radius: 6px; padding: 0.5rem; }
.timeline .shown { flex: 3; background: var(--bg); }
.timeline .judged { flex: 1.2; border: 2px solid var(--accent); background: var(--highlight); }
.timeline .hidden { flex: 1.5; border-style: dashed; color: var(--muted);
  background: repeating-linear-gradient(45deg, var(--surface), var(--surface) 6px,
  var(--surface2) 6px, var(--surface2) 12px); }
.timeline-label { display: flex; gap: 0.25rem; margin-top: 0.25rem; color: var(--muted); }
.timeline-label span { text-align: center; }
"""


def _about_diagrams_html(
    conversations: int, kinds_used: list[str], fewest: int, most: int
) -> str:
    """Three diagrams for the "How this validation works" tab.

    They show the whole pipeline, one choice with its changed copies, and
    which part of a conversation a sample shows. The example in the second
    diagram is made up, so that it gives nothing away about any one sample.
    """
    flow = f"""
<div class="diagram">
  <div class="flow">
    <div class="flow-step"><b>1. Recorded conversations</b>
      {conversations} conversations between a user and an AI assistant.</div>
    <div class="flow-arrow">&#9660;</div>
    <div class="flow-step"><b>2. A person checks each choice</b>
      Each time the assistant chose a tool, or chose to answer without one, a
      person checked the choice.</div>
    <div class="flow-arrow">&#9660;</div>
    <div class="flow-step"><b>3. Copies with one change</b>
      For some of those choices, a copy of the conversation is made in which that
      choice is changed.</div>
    <div class="flow-arrow">&#9660;</div>
    <div class="flow-step"><b>4. Samples</b>
      The original choice and each changed copy become samples. Each one stops at
      the choice it judges.</div>
    <div class="flow-arrow">&#9660;</div>
    <div class="flow-pair">
      <div class="flow-step you"><b>5a. You label each sample</b>
        Using this kit.</div>
      <div class="flow-step"><b>5b. The grader labels the same samples</b>
        An AI grader, given the same rules.</div>
    </div>
    <div class="flow-arrow">&#9660;</div>
    <div class="flow-step"><b>6. Compare</b>
      How far annotators agree with each other, and how far the grader agrees
      with them.</div>
  </div>
  <p class="diagram-caption">The whole validation. Your labels are the reference
  that the grader is measured against.</p>
</div>"""

    # A made-up example: one choice, and how each kind of change alters it.
    example = {
        "TOOL_SWAP": ("same", "Find the travel policy.", "changed", "translate_text"),
        "TOOL_DOWNGRADE": (
            "same",
            "Find the travel policy.",
            "changed",
            "search_archive (added to the tool list)",
        ),
        "TOOL_REMOVAL": (
            "same",
            "Find the travel policy.",
            "changed",
            "no tool: answers from memory",
        ),
    }
    head = "<th></th><th>Original</th>" + "".join(
        f"<th>{_escape_html(CHANGE_DESCRIPTIONS[k][0])}</th>" for k in kinds_used
    )
    user_row = '<td class="row-name">User message</td><td>Find the travel policy.</td>'
    choice_row = (
        '<td class="row-name">Assistant\'s choice</td><td>search_documents</td>'
    )
    for kind in kinds_used:
        user_cls, user_text, choice_cls, choice_text = example[kind]
        user_row += f'<td class="{user_cls}">{_escape_html(user_text)}</td>'
        choice_row += f'<td class="{choice_cls}">{_escape_html(choice_text)}</td>'
    copies = f"""
<div class="diagram">
  <table class="copies">
    <tr>{head}</tr>
    <tr>{user_row}</tr>
    <tr>{choice_row}</tr>
  </table>
  <p class="diagram-caption">A made-up example of one choice and its changed
  copies. The changed part is shaded, and everything else stays as it was recorded.
  In the kit, the kinds of change can land on different choices of the same
  conversation, so each conversation gives {fewest} to {most} samples.</p>
</div>"""

    timeline = """
<div class="diagram">
  <div class="timeline">
    <div class="shown"><b>Earlier turns</b><br>Each user message, the assistant's
      work, and its reply. In the judged turn: the user message and the work
      before the choice.</div>
    <div class="judged"><b>The choice</b><br>The one tool the assistant chose, or
      its answer without a tool.</div>
    <div class="hidden"><b>After the choice</b><br>Not shown, in originals or in copies.</div>
  </div>
  <div class="timeline-label">
    <span style="flex:3">Evidence window (right side of each sample page)</span>
    <span style="flex:1.2">Highlighted, and summed up on the left</span>
    <span style="flex:1.5">Removed</span>
  </div>
  <p class="diagram-caption">What one sample shows. The question is whether the
  choice was right, given only what the assistant knew at that moment.</p>
</div>"""

    return f"""
<div class="instructions">
  <h2>The steps, in pictures</h2>
  {flow}
  <h2>One choice and its copies</h2>
  {copies}
  <h2>What a sample shows</h2>
  {timeline}
</div>
"""


def _build_index_html(
    kit_name: str,
    pages: list[dict[str, Any]],
    version: dict[str, Any],
) -> str:
    scheme_order = SCALE_ORDER
    # A heading row starts each Trial and each choice, so the samples of one
    # conversation, and of one choice in it, sit together.
    sample_rows = ""
    group = choice = None
    for entry in sorted(pages, key=lambda e: e["sample_id"]):
        tid = entry["sample_id"]
        if entry["group"] != group:
            group, choice = entry["group"], None
            sample_rows += (
                '<tr class="group-row">'
                f'<td colspan="2">{_escape_html(group)}</td></tr>\n'
            )
        if entry["choice"] != choice:
            choice = entry["choice"]
            sample_rows += (
                '<tr class="choice-row">'
                f'<td colspan="2">{_escape_html(choice)}</td></tr>\n'
            )
        sample_rows += f'<tr data-tid="{tid}">'
        sample_rows += f'<td><a href="samples/{tid}.html">{tid}</a></td>'
        sample_rows += f'<td class="status" id="st-{tid}">—</td>'
        sample_rows += "</tr>\n"

    schemes_json = _script_json(scheme_order)
    all_tids_json = _script_json(
        [e["sample_id"] for e in sorted(pages, key=lambda e: e["sample_id"])]
    )
    verdicts_json = _script_json(
        {s: list(VERDICT_DEFINITIONS[s]) for s in scheme_order}
    )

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
            f"{_label_name(verdict)}</span> {_escape_html(definition)}</li>"
            for verdict, definition in VERDICT_DEFINITIONS[scheme].items()
        )
        label_defs += f"<h3>{SCALE_NAMES[scheme]}</h3><ul>{rows}</ul>"

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_escape_html(kit_name)} · {_escape_html(version["version"])}</title>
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
tr.group-row td {{ font-weight: 700; padding-top: 1rem; border-bottom: 2px solid var(--border); }}
tr.choice-row td {{ color: var(--muted); font-size: 0.75rem; padding-left: 1rem; }}
tr[data-tid] td:first-child {{ padding-left: 1.5rem; }}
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
{_DIAGRAM_CSS}
.kit-version {{ margin: 0.25rem 0 0.5rem; }}
.kit-version .version-badge {{ font-size: 0.9375rem; }}
.kit-info {{ font-size: 0.8125rem; color: var(--muted); margin-bottom: 1rem; }}
.work-bar {{ position: sticky; top: 0; z-index: 5; background: var(--bg, #fff);
  padding: 0.5rem 0; margin-bottom: 0.75rem; border-bottom: 1px solid var(--border); }}
.work-bar .progress-bar {{ margin-bottom: 0; }}
.tabs {{ display: flex; gap: 0.25rem; border-bottom: 2px solid var(--border); margin-bottom: 1rem; }}
.tab {{ font: inherit; font-size: 0.875rem; padding: 0.5rem 1rem; border: none;
  background: none; color: var(--muted); cursor: pointer;
  border-bottom: 2px solid transparent; margin-bottom: -2px; }}
.tab:hover {{ color: var(--text); }}
.tab.active {{ color: var(--accent); border-bottom-color: var(--accent); font-weight: 700; }}
.tab-panel {{ display: none; }}
.tab-panel.active {{ display: block; }}
.change-name {{ font: inherit; background: none; border: none; color: var(--accent);
  cursor: pointer; text-decoration: underline; padding: 0; }}
{_NAME_CSS}
{_VERSION_CSS}</style></head>
<body>
{_NAME_HTML}
<h1>Label Scheme Experiment — Annotation Kit</h1>
<p class="subtitle">{len(pages)} samples &middot; {len(scheme_order)} scales &middot; about {est_minutes} minutes</p>
<p class="kit-version">{_version_badge(kit_name, version)}</p>
<p class="kit-info">
  You are annotating as <strong id="annotator-name"></strong>
  (<button class="change-name" onclick="changeName()">change</button>).
  When you send your answers back, the file says who you are and which version it is from.
</p>

<div class="work-bar">
  <div class="progress-bar">
    <div class="progress-text">
      <span id="progress-label">Loading...</span>
      <span id="progress-pct"></span>
    </div>
    <div class="bar-bg"><div class="bar-fill" id="bar-fill" style="width:0%"></div></div>
  </div>
  <p class="save-note" id="save-note"></p>
</div>

<nav class="tabs" role="tablist">
  <button class="tab" role="tab" data-tab="start" onclick="showTab('start')">Start here</button>
  <button class="tab" role="tab" data-tab="samples" onclick="showTab('samples')">Samples</button>
  <button class="tab" role="tab" data-tab="about" onclick="showTab('about')">How this validation works</button>
  <button class="tab" role="tab" data-tab="rules" onclick="showTab('rules')">Rules and labels</button>
</nav>

<section class="tab-panel" id="tab-start">
<div class="instructions">
  <h2>How to annotate</h2>
  <ol>
    <li>Open the <strong>Samples</strong> tab and click a sample to open it.</li>
    <li>Read the observation (left) and the evidence window (right).</li>
    <li>On each of the four scales, click your verdict. It is saved in this browser
    as soon as you click, so you can close the page and come back later.</li>
    <li>Use <strong>Skip</strong> if a sample cannot be judged, and add an optional comment.</li>
    <li>Use Prev and Next to move between samples.</li>
    <li>The whole kit takes about three hours, so spread it over two or three sittings.
    Stop at the end of a conversation group, so that each conversation is judged
    with a fresh mind and in one go.</li>
    <li>At the end of every sitting, click <strong>Export CSV</strong> on the
    <strong>Samples</strong> tab and keep the file as a backup.</li>
    <li>When the message under <strong>Export CSV</strong> says that all samples are
    done, send that file back.</li>
  </ol>
  <p style="margin-top:0.5rem;color:var(--muted)">
    Use <strong>Google Chrome</strong>, always the same browser on the same computer.
    Clearing browsing data, a private window or another browser will not show your
    answers. If that happens, click <strong>Import CSV</strong> on the
    <strong>Samples</strong> tab and choose your latest export to restore them.
  </p>
  <p style="margin-top:0.5rem">
    Before you start, read <strong>How this validation works</strong> and
    <strong>Rules and labels</strong>. Both stay here for you to look back at.
  </p>
</div>
</section>

<section class="tab-panel" id="tab-samples">
<table>
  <thead><tr><th>Sample</th><th>Status</th></tr></thead>
  <tbody>{sample_rows}</tbody>
</table>

<button class="finish-btn" onclick="exportCSV()">Export CSV</button>
<button class="export-btn secondary" onclick="document.getElementById('import-file').click()">Import CSV</button>
<input type="file" id="import-file" accept=".csv,text/csv" style="display:none" onchange="importCSV(this)">
<div class="finish-summary" id="finish-summary"></div>
</section>

<section class="tab-panel" id="tab-about">
{_about_diagrams_html(len(per_conversation), kinds_used, fewest, most)}
<div class="instructions">
  <h2>Why we need your labels</h2>
  <p>
    This kit is part of checking an AI grader: a model that reads a conversation and
    judges one thing about it. Before its verdicts can be trusted, they are compared
    with the verdicts of people on the same samples, in the steps drawn above.
  </p>
  <p style="margin-top:0.5rem">
    Your labels are what the grader is measured against, so judge what you see, not
    what you think the grader would say.
  </p>
</div>

<div class="instructions">
  <h2>How it is set up for this grader</h2>
  <p>
    The grader here is ToolChoiceAppropriatenessGrader, which checks whether the
    assistant chose a suitable tool. Two of its settings shape what you see:
  </p>
  <ul style="padding-left:1.25rem; margin-top:0.5rem">
    <li><em>One choice at a time</em>: the grader judges each of the assistant's
      choices on its own, so each sample asks about one choice.</li>
    <li><em>The conversation up to the choice</em>: the grader reads everything before
      the choice, and the choice itself, but nothing after it. Each sample shows you the
      same, so that you and the grader judge from the same evidence.</li>
  </ul>
  <p style="margin-top:0.5rem">
    The kinds of change fit what this grader checks: each one changes which tool the
    assistant chose, or whether it chose one. They are listed under <strong>How the
    samples were made</strong>, and <strong>Rules and labels</strong> says what the
    grader checks.
  </p>
</div>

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
    one, we picked some of the assistant's choices, and made copies of the
    conversation in which one of those choices was changed. Each copy has exactly
    one change, of one of these kinds:
  </p>
  <ul style="padding-left:1.25rem; margin-top:0.5rem">{change_items}</ul>
  <p style="margin-top:0.5rem">
    Each changed choice also appears unchanged, from the original conversation, so
    that it can be compared with its changed version. This is why you will see the
    same conversation several times, often stopping at the same point: each
    conversation gives {fewest} to {most} samples. The <strong>Samples</strong> tab groups the samples
    by conversation, and then by the choice they judge. In each choice's group, the
    first sample is the original, and the samples after it are the changed copies.
  </p>
  <p style="margin-top:0.5rem">
    Judge each sample on its own, as if you had not seen the others, and do not
    discuss your answers with other annotators.
  </p>
</div>
</section>

<section class="tab-panel" id="tab-rules">
<div class="instructions">
  {_summary_html("h2")}
</div>

<div class="instructions">
  <h2>The grader's rules</h2>
  <p style="color:var(--muted)">These are the rules the grader is given, word for word.
  Only the lines that tell it how to format its answer are left out. Judge each sample
  by the same rules, so that your labels and the grader's can be compared. Every sample
  page has a copy under <strong>The grader's rules</strong>.</p>
  {_rules_html()}
</div>

<div class="instructions">
  <h2>What the labels mean</h2>
  <p style="color:var(--muted)">Each page asks for one verdict on each of these scales.
  The meanings are the grader's own. Where a meaning says "the criterion", it means the
  grader's rules above.</p>
  {label_defs}
</div>
</section>

<script>
var SCHEMES = {schemes_json};
var ALL_TIDS = {all_tids_json};
var VERDICTS = {verdicts_json};
var KIT_VERSION = {_script_json(version["version"])};
var STORE_PREFIX = KIT_VERSION;
{_ANNOTATOR_NAME_JS}
{_ANSWER_SHEET_JS}

function showName() {{
  document.getElementById('annotator-name').textContent = annotatorName();
}}

// A new name goes on every row of the next export, including the answers
// already given, so it is only changed after the annotator confirms.
function changeName() {{
  if (countAnswers() && !confirm('Your answers so far will be exported under the new name. Continue?')) return;
  withAnnotatorName(showName, true);
}}

// Same key layout as the sample pages: "<version>:<sample>:<scheme>".
function verdictKey(tid, scheme) {{ return STORE_PREFIX + ':' + tid + ':' + scheme; }}
function commentKey(tid) {{ return STORE_PREFIX + ':' + tid + ':comment'; }}
function skipKey(tid) {{ return STORE_PREFIX + ':' + tid + ':skipped'; }}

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
  var last = localStorage.getItem(LAST_SAVE_KEY);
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
}}

// Always downloads the sheet, then says whether it is a backup or the
// finished sheet to send back, so a half-done sheet is not sent by mistake.
function exportCSV() {{
  var blob = new Blob([buildAnswerCSV()], {{type: 'text/csv'}});
  var a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = exportFileName();
  a.click();
  recordBackup();
  updateSaveNote();
  var p = countProgress();
  var summary = document.getElementById('finish-summary');
  var counts = '<p><span class="stat stat-done">' + p.done + ' done</span>'
    + (p.skipped ? ', <span class="stat stat-skip">' + p.skipped + ' skipped</span>' : '')
    + (p.remaining ? ', <span class="stat stat-remain">' + p.remaining + ' left</span>' : '')
    + '</p>';
  if (p.remaining) {{
    summary.innerHTML = '<p style="font-weight:700">Saved as a backup: '
      + p.remaining + ' sample' + (p.remaining === 1 ? '' : 's') + ' left.</p>' + counts
      + '<p>Keep <code>' + exportFileName() + '</code> in case your browser loses your answers, '
      + 'and keep going. Send the file back only when all samples are done.</p>';
  }} else {{
    summary.innerHTML = '<p style="color:#16a34a;font-weight:700">All done!</p>' + counts
      + '<p>Your file <code>' + exportFileName() + '</code> has been downloaded. '
      + 'Please send it back to the study coordinator.</p>';
  }}
  summary.className = 'finish-summary visible';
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
    var rows = parseCSV(String(reader.result).replace(/^\\uFEFF/, '')).filter(function(r) {{
      return r.some(function(c) {{ return c.trim(); }});
    }});
    if (!rows.length) {{ alert('That file is empty.'); return; }}
    var header = rows[0].map(function(h) {{ return h.trim(); }});
    var tidCol = header.indexOf('sample_id');
    var annCol = header.indexOf('annotator');
    var versionCol = header.indexOf('kit_version');
    if (tidCol < 0) {{ alert('That file is not an answer sheet from this kit (no sample_id column).'); return; }}
    var known = {{}};
    ALL_TIDS.forEach(function(t) {{ known[t] = true; }});
    var updates = [], added = 0, changed = 0, same = 0, rejected = 0;
    for (var i = 1; i < rows.length; i++) {{
      // The comment is kept as written, and the other cells are trimmed.
      var raw = rows[i];
      var cells = raw.map(function(c) {{ return c.trim(); }});
      var tid = cells[tidCol];
      if (annCol >= 0 && cells[annCol] && cells[annCol] !== annotatorName()) {{
        alert('That file belongs to ' + cells[annCol] + ', not to ' + annotatorName() + '. Nothing was imported.');
        return;
      }}
      // An answer sheet from another version may number its samples
      // differently, so its answers would land on the wrong samples.
      if (versionCol >= 0 && cells[versionCol] && cells[versionCol] !== KIT_VERSION) {{
        alert('That file is from kit version ' + cells[versionCol] + ', not ' + KIT_VERSION + '. Nothing was imported.');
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
      if (commentCol >= 0 && raw[commentCol]) {{
        updates.push([commentKey(tid), raw[commentCol]]);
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

// The page opens on "Start here" the first time, and on the last tab used
// after that. A link such as index.html#samples opens that tab.
var TAB_KEY = STORE_PREFIX + ':tab';
function showTab(name) {{
  if (!document.getElementById('tab-' + name)) name = 'start';
  document.querySelectorAll('.tab').forEach(function(t) {{
    t.classList.toggle('active', t.dataset.tab === name);
    t.setAttribute('aria-selected', t.dataset.tab === name ? 'true' : 'false');
  }});
  document.querySelectorAll('.tab-panel').forEach(function(p) {{
    p.classList.toggle('active', p.id === 'tab-' + name);
  }});
  localStorage.setItem(TAB_KEY, name);
  history.replaceState(null, '', '#' + name);
}}
showTab(location.hash.slice(1) || localStorage.getItem(TAB_KEY) || 'start');

updateProgress();
updateSaveNote();
withAnnotatorName(showName);
</script>
</body></html>"""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Build the annotation kit.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=EXPERIMENT_DIR / "kits",
        help="Output directory.",
    )
    args = parser.parse_args()

    drafts_path = DRAFTS_DIR / "drafts.json"
    pages = _plan_pages(drafts_path)
    if not pages:
        print(f"No approved drafts in {drafts_path}")
        sys.exit(1)
    print(f"Planned {len(pages)} pages from the approved drafts")

    # Render each page's judged choice. A choice that can't be found stops
    # the build, because a page showing some other choice would be graded as
    # if it were the broken one.
    grids = _conversation_grids(pages)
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
        # Not part of the content hash: the evidence text, which is hashed,
        # already lists each tool with its description.
        entry["_tool_descriptions"] = target_obs.get("tool_descriptions")
        entry["_chosen_tools"] = target_obs.get("chosen_tools")
        rendered.add(entry["sample_id"])

    print(f"Processed {len(rendered)}/{len(pages)} samples")

    # The key records what each sample shows, as a hash, so that kits are
    # added to a version only when their samples look exactly the same.
    key_samples = [
        {
            "sample_id": e["sample_id"],
            "session_id": e["session_id"],
            "perturbation_type": e["perturbation_type"],
            "observation_id": e["observation_id"],
            "file": e["file"],
            "content_hash": _content_hash(
                e["_single"],
                e["_cumulative"],
                e.get("_offered_tools"),
                e.get("_chosen_tools"),
                e["group"],
                e["choice"],
            ),
        }
        for e in pages
    ]
    rules_hash = _content_hash(GRADER_SUMMARY, GRADER_RULES, VERDICT_DEFINITIONS)

    # Add to the latest version while its samples and rules are unchanged.
    # Otherwise start a new version, so earlier kits are never overwritten.
    latest = latest_version_dir(args.out_dir)
    key = (
        json.loads((latest / "key.json").read_text(encoding="utf-8"))
        if latest
        else None
    )
    if (
        key is not None
        and latest is not None
        and key.get("samples") == key_samples
        and key.get("rules_hash") == rules_hash
    ):
        version_dir = latest
        print(f"Samples unchanged: adding kits to {key['version']}")
    else:
        if key is not None:
            print(
                f"Samples or rules differ from {key['version']}: starting a new version"
            )
        version_dir = _start_version(args.out_dir)
        name = version_dir.name
        key = {
            "version": name,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "rules_hash": rules_hash,
            "scale_order": SCALE_ORDER,
            "kits": [],
            "samples": key_samples,
        }

    commit, uncommitted = _git_state()
    built_at = datetime.now(UTC).isoformat(timespec="seconds")
    key_path = version_dir / "key.json"
    total = len([e for e in pages if e["sample_id"] in rendered])

    # One kit goes to everyone, named after its version. Rebuilding the same
    # samples, for example after a fix to the pages, replaces the zip, and the
    # key keeps the commit of every build.
    kit_label = "Annotation kit"
    kit_version = {
        "version": key["version"],
        "git_commit": commit,
        "uncommitted_changes": uncommitted,
    }

    # The zip and the folder inside it carry the version, so a kit in
    # someone's downloads still says which version it is.
    kit_folder = key["version"]
    zip_path = version_dir / f"{kit_folder}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        # Index page
        renderable = [e for e in pages if e["sample_id"] in rendered]
        zf.writestr(
            f"{kit_folder}/index.html",
            _build_index_html(kit_label, renderable, kit_version),
        )

        # Sample pages
        sorted_entries = sorted(
            (e for e in pages if e["sample_id"] in rendered),
            key=lambda e: e["sample_id"],
        )
        for idx, entry in enumerate(sorted_entries):
            tid = entry["sample_id"]
            html = _render_sample_html(
                kit_label,
                tid,
                idx,
                total,
                entry["_single"],
                entry["_cumulative"],
                SCALE_ORDER,
                entry.get("_offered_tools"),
                entry.get("_chosen_tools"),
                entry["group"],
                entry["choice"],
                _grid_html(
                    grids[
                        entry["session_id"].removesuffix(
                            f"_{entry['perturbation_type']}"
                        )
                    ],
                    tid,
                ),
                kit_version,
                entry.get("_tool_descriptions"),
            )
            zf.writestr(f"{kit_folder}/samples/{tid}.html", html)

    key["kits"].append(
        {
            "file": zip_path.name,
            "git_commit": commit,
            "uncommitted_changes": uncommitted,
            "built_at": built_at,
        }
    )
    key_path.write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nDone. Built {zip_path.name} with {total} samples, "
        f"build {len(key['kits'])} of {key['version']}: {version_dir}/"
    )
    if len(key["kits"]) > 1:
        print(
            "This replaced the earlier zip of this version. Its samples are "
            "unchanged, so answers already saved still count."
        )
    print("Send this one zip to every annotator.")


if __name__ == "__main__":
    main()
