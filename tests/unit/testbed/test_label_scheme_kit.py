"""What the annotation kit shows about the tools an agent was offered."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_LABEL_SCHEME_DIR = (
    Path(__file__).resolve().parents[3] / "packages/testbed/library/label-scheme"
)
sys.path.insert(0, str(_LABEL_SCHEME_DIR))

import build_annotation_kit  # noqa: E402
from _shared import load_trace, process_session_for_annotation  # noqa: E402

# TC-203 Trial 2, whose coordinator is offered answer, clarify and route_rag.
_TRACE = (
    _LABEL_SCHEME_DIR / "traces/originals/fab7a01b-8cd5-44ca-b805-4c8fc25870f8.json"
)


def test_each_offered_tool_keeps_its_description() -> None:
    if not _TRACE.exists():
        pytest.skip("No original traces in this checkout.")
    session = process_session_for_annotation(load_trace(_TRACE))
    choice = next(o for o in session["observations"] if o["id"] == "8be76297405ac511")
    assert set(choice["tool_descriptions"]) == set(choice["offered_tools"])
    assert "policy" in choice["tool_descriptions"]["route_rag"]


def test_tool_chips_show_the_description_on_hover() -> None:
    scheme = next(iter(build_annotation_kit.VERDICT_DEFINITIONS))
    html = build_annotation_kit._render_sample_html(
        "annotator-1",
        "sample-001",
        0,
        1,
        "- User: Hello",
        "- User: Hello",
        [scheme],
        offered_tools=["answer", "route_rag"],
        chosen_tools=["route_rag"],
        tool_descriptions={
            "answer": "Reply directly.",
            "route_rag": "Ask the <policy> agent.",
        },
    )
    assert 'class="tool-chip" data-desc="Reply directly."' in html
    # The chosen tool's chip shows it too, and the text is escaped.
    assert (
        'class="tool-chip tool-selected" data-desc="Ask the &lt;policy&gt; agent."'
        in html
    )
    # The page draws the tooltip itself. A title attribute would also make
    # the browser show its own slow tooltip on top of it.
    assert 'class="tool-chip" title=' not in html


def test_a_deleted_version_number_is_never_used_again(tmp_path: Path) -> None:
    # Saved answers in the browser are keyed by the version name, so a
    # reused number could attach old answers to different samples.
    first = build_annotation_kit._start_version(tmp_path)
    second = build_annotation_kit._start_version(tmp_path)
    assert [first.name, second.name] == [
        f"{build_annotation_kit.KIT_VERSION_PREFIX}_v1",
        f"{build_annotation_kit.KIT_VERSION_PREFIX}_v2",
    ]
    first.rmdir()
    second.rmdir()
    third = build_annotation_kit._start_version(tmp_path)
    assert third.name == f"{build_annotation_kit.KIT_VERSION_PREFIX}_v3"


def test_versions_count_on_from_folders_made_before_the_record(
    tmp_path: Path,
) -> None:
    (tmp_path / f"{build_annotation_kit.KIT_VERSION_PREFIX}_v7").mkdir()
    started = build_annotation_kit._start_version(tmp_path)
    assert started.name == f"{build_annotation_kit.KIT_VERSION_PREFIX}_v8"


def test_an_answered_scale_shows_the_answer_without_a_tick() -> None:
    # A green tick reads as "correct", and nothing checks the answer, so the
    # page only repeats which label was chosen, in plain grey text.
    scheme = next(iter(build_annotation_kit.VERDICT_DEFINITIONS))
    html = build_annotation_kit._render_sample_html(
        "annotator-1",
        "sample-001",
        0,
        1,
        "- User: Hello",
        "- User: Hello",
        [scheme],
    )
    assert "'Your answer: ' + (LABEL_NAMES[val] || val)" in html
    assert "'\\u2713 ' + (LABEL_NAMES[val] || val)" not in html
    assert "getElementById('check-' + s).style.color" not in html


def _sample_page() -> str:
    scheme = next(iter(build_annotation_kit.VERDICT_DEFINITIONS))
    return build_annotation_kit._render_sample_html(
        "annotator-1",
        "sample-001",
        0,
        1,
        "- User: Hello",
        "- User: Hello",
        [scheme],
        offered_tools=["answer"],
        chosen_tools=["answer"],
    )


def test_every_tour_stop_points_at_a_part_of_the_sample_page() -> None:
    html = _sample_page()
    assert len(build_annotation_kit.TOUR_STEPS) == 8
    for step in build_annotation_kit.TOUR_STEPS:
        assert f'data-tour="{step["target"]}"' in html, step["target"]


def test_the_tour_starts_once_and_replays_from_a_button() -> None:
    html = _sample_page()
    assert 'id="tour-btn"' in html
    assert 'onclick="startTour()"' in html
    # The tour is remembered as seen with the kit's own answers, so a new
    # kit version shows it again.
    assert "STORE_PREFIX + ':tour-seen'" in html
    assert "if (!localStorage.getItem(tourSeenKey())) startTour();" in html


def test_the_tour_exists_before_the_script_starts_it() -> None:
    # The script starts the tour as the page loads, so the tour's elements
    # have to come earlier in the page than the script.
    html = _sample_page()
    assert html.index('id="tour"') < html.index("startTour();")


def test_trace_text_cannot_end_the_page_script() -> None:
    # Trace text comes from users and models, and it is written into an
    # inline script, where a literal "</script>" would end the script early.
    scheme = next(iter(build_annotation_kit.VERDICT_DEFINITIONS))
    text = "- User: </script><b>injected</b>"
    html = build_annotation_kit._render_sample_html(
        "annotator-1", "sample-001", 0, 1, text, text, [scheme]
    )
    assert "</script><b>injected" not in html
    assert "<\\/script><b>injected" in html


def _run_node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed.")
    result = subprocess.run(
        [node, "-e", script], check=True, capture_output=True, text=True
    )
    return result.stdout


def test_import_reads_back_every_comment_that_export_writes() -> None:
    # A backup is only useful if Import CSV restores what Export CSV wrote,
    # including comments with commas, quotes and line breaks.
    comments = ["plain", "unclear, maybe ok", 'she said "no"', "line1\nfoo,bar", ""]
    sheet = (_LABEL_SCHEME_DIR / "answer_sheet.js").read_text(encoding="utf-8")
    script = (
        "var STORE_PREFIX = 'v:k';\n"
        + sheet
        + "\nvar comments = "
        + json.dumps(comments)
        + ";\nvar text = 'sample_id,comment\\r\\n' + comments.map(function(c, i) {"
        " return 's' + i + ',' + escapeCSVField(c); }).join('\\r\\n') + '\\r\\n';\n"
        "console.log(JSON.stringify(parseCSV(text)));"
    )
    rows = json.loads(_run_node(script))
    assert rows[0] == ["sample_id", "comment"]
    assert [row[1] for row in rows[1:]] == comments
    assert [row[0] for row in rows[1:]] == [f"s{i}" for i in range(len(comments))]


def test_every_page_shows_the_scales_in_one_fixed_order() -> None:
    text = "- User: hello"
    html = build_annotation_kit._render_sample_html(
        "Annotation kit", "sample-001", 0, 1, text, text
    )
    positions = [
        html.index(f'id="scheme-{s}"') for s in build_annotation_kit.SCALE_ORDER
    ]
    assert build_annotation_kit.SCALE_ORDER == [
        "binary",
        "ternary",
        "graduated",
        "ordinal",
    ]
    assert positions == sorted(positions)


def _name_script(body: str) -> str:
    """A Node script with a stand-in for the browser's storage, the
    annotator-name helpers and the answer sheet loaded, then ``body``."""
    names = (_LABEL_SCHEME_DIR / "annotator_name.js").read_text(encoding="utf-8")
    sheet = (_LABEL_SCHEME_DIR / "answer_sheet.js").read_text(encoding="utf-8")
    return (
        "var store = {};\n"
        "var localStorage = {getItem: function(k) { return k in store ? store[k] : null; },"
        " setItem: function(k, v) { store[k] = String(v); }};\n"
        "var KIT_VERSION = 'tool_choice_appropriateness_v7';\n"
        "var STORE_PREFIX = KIT_VERSION;\n"
        "var SCHEMES = ['binary']; var ALL_TIDS = ['sample-001'];\n"
        + names
        + "\n"
        + sheet
        + "\n"
        + body
    )


def test_the_answer_sheet_carries_the_name_the_annotator_gave() -> None:
    out = _run_node(
        _name_script(
            "setAnnotatorName('  Tan, Alex ');\n"
            "console.log(JSON.stringify(parseCSV(buildAnswerCSV())));"
        )
    )
    header, row = json.loads(out)
    assert row[header.index("annotator")] == "Tan, Alex"


def test_the_export_file_is_named_after_the_annotator() -> None:
    out = _run_node(
        _name_script("setAnnotatorName('Alex Tan'); console.log(exportFileName());")
    )
    assert out.strip() == "tool_choice_appropriateness_v7-alex-tan-answers.csv"


def test_pages_ask_for_the_name_before_the_tour_starts() -> None:
    html = _sample_page()
    assert html.index('id="name-prompt"') < html.index("<script>")
    assert "withAnnotatorName(function" in html
    assert "\nif (!localStorage.getItem(tourSeenKey())) startTour();" not in html


def test_the_kit_says_what_the_grader_checks_before_its_rules() -> None:
    summary = "It judges which tool was chosen, not what was passed to it."
    sample = _sample_page()
    version = {"version": "v1", "git_commit": "abc", "uncommitted_changes": False}
    page = {
        "sample_id": "sample-001",
        "session_id": "s1",
        "perturbation_type": "NONE",
        "group": "TC-203, Trial 1",
        "choice": "Turn 1",
    }
    index = build_annotation_kit._build_index_html("Annotation kit", [page], version)
    for html in (sample, index):
        assert "What the grader checks" in html
        assert summary in html
        assert html.index(summary) < html.index("Score 1")
    assert summary in build_annotation_kit.GRADER_SUMMARY


def test_the_kit_explains_the_validation_without_giving_the_answers() -> None:
    version = {"version": "v1", "git_commit": "abc", "uncommitted_changes": False}
    page = {
        "sample_id": "sample-001",
        "session_id": "s1_TOOL_SWAP",
        "perturbation_type": "TOOL_SWAP",
        "group": "TC-203, Trial 1",
        "choice": "Turn 1",
    }
    index = build_annotation_kit._build_index_html("Annotation kit", [page], version)
    about = index[index.index('id="tab-about"') : index.index('id="tab-rules"')]
    assert "How this validation works</button>" in index
    assert "About the samples" not in index
    for heading in (
        "Why we need your labels",
        "How it is set up for this grader",
        "What you are judging",
        "How the samples were made",
    ):
        assert f"<h2>{heading}</h2>" in about
    # Saying what a change should cause would tell annotators the expected answer.
    for giveaway in (
        "should fail",
        "should make",
        "expected verdict",
        "is wrong",
        "were right",
        "only right",
        "one right choice",
        "doesn't fit",
        "doesn't suit",
        "weaker",
        "outdated",
        "that it needed",
    ):
        assert giveaway not in about.lower()
