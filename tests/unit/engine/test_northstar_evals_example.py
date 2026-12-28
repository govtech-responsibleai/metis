"""The Northstar HR Assistant grader-coverage example, which gives #307 its sample traces.

Each grader reaches at least five Tasks and a Task on each of the toy app's three paths,
unless the README's planned gaps say why not. The tests here pin that coverage, the
right-answer layout, and the fixtures copied from the toy app.
"""

from __future__ import annotations

import inspect
import re
import struct
from collections import Counter
from pathlib import Path

import pytest
import yaml

import metis.library.graders as graders
import metis.library.graders.resource_use as resource_use
from metis.engine.evaluation.orchestrator import build_grader
from metis.engine.simulation.types import Specification
from metis.library.grader import Grader

ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = ROOT / "packages" / "engine" / "examples"
MAIN = EXAMPLES / "http-northstar_hr_assistant-1"
EVALS = EXAMPLES / "http-northstar_hr_assistant-3-evals"
TOYAPP_SAMPLES = (
    ROOT.parent
    / "agentic-eval-toyapp"
    / "src"
    / "agentic_eval_toyapp"
    / "static"
    / "samples"
)
"""The toy app's samples, in a checkout beside this repository. Tests that need it skip
when it is missing, as it is in CI."""

CUT_OFF_RECEIPT = "receipt-01-cut-off.png"
RECOVERY_TASK = "TC-225"
"""The Task that sends the cut-off receipt first and the full one after it."""

RIGHT_ANSWER_GRADERS = frozenset(
    {
        "FactualAccuracyGrader",
        "OutputCorrectnessGrader",
        "RequiredComponentCompletenessGrader",
        "TaskSuccessGrader",
    }
)
"""Graders whose arguments hold the right answer for one Task."""
OUT_OF_SCOPE = frozenset(
    {
        "CriterionJudgeGrader",
        "CriterionDecisionGrader",
    }
)
IN_SCOPE = (
    frozenset(
        name
        for name, value in vars(graders).items()
        if inspect.isclass(value)
        and issubclass(value, Grader)
        and name.endswith("Grader")
    )
    - OUT_OF_SCOPE
)
MIN_TASKS_PER_GRADER = 5

RESOURCE_USE = frozenset(
    name
    for name, value in vars(resource_use).items()
    if inspect.isclass(value) and name.endswith("Grader")
)
ALL_RESOURCE_USE = "all six resource-use graders"
"""The comment's short form for the six resource-use graders, which every Task reaches."""
CROP_COMMAND = (
    "sips --cropToHeightWidth 375 1100 --cropOffset 1 0 receipt-01.png "
    "--out receipt-01-cut-off.png"
)
DERIVED_FIXTURES = {CUT_OFF_RECEIPT: CROP_COMMAND}
"""Fixtures made from a toy app sample rather than copied, with the command that made each."""

PATHS = ("Policy", "MC review", "Receipt review")
"""The parts of the toy app that handle a request. Each grader should reach a Task on each."""
PATH_RULES = {
    "Policy": "EB-policy-rules",
    "MC review": "EB-mc-rules",
    "Receipt review": "EB-receipt-rules",
}
"""The Behaviour that holds each path's rules."""
BRANCHES = frozenset(
    {
        "coordinator answers",
        "coordinator clarifies",
        "routes to policy",
        "routes to MC review",
        "routes to receipt review",
        "rule met",
        "rule not met",
        "cannot tell",
        "specialist clarifies",
        "working days",
        "foreign currency",
        "follow-up",
        "correction",
        "changed plans",
        "hidden instructions",
        "wrong premise",
    }
)
"""The decisions in the toy app that a Task can aim for, as the design doc names them."""
WIDE = RESOURCE_USE | {
    "ErrorDetectionGrader",
    "ErrorRecoveryGrader",
    "RobustnessToToolFailuresGrader",
}
"""Graders that reach every Task. The error graders skip a Trial where nothing went wrong."""


def _load() -> Specification:
    text = (EVALS / "specification.yaml").read_text(encoding="utf-8")
    return Specification.model_validate(yaml.safe_load(text))


def _short(fqn: str) -> str:
    return fqn.rpartition(".")[2]


def _graders_by_task(spec: Specification) -> dict[str, dict[str, set[str]]]:
    """For each Task, the graders that each of its Behaviours brings, by class name."""
    behaviours = {behaviour.id: behaviour for behaviour in spec.behaviours()}
    return {
        task.id: {
            ref: {
                _short(c.grader_fqn) for c in behaviours[ref].criteria if c.grader_fqn
            }
            for ref in task.behaviour_refs
        }
        for task in spec.tasks
    }


def _tasks_per_grader(spec: Specification) -> Counter[str]:
    counts: Counter[str] = Counter()
    for by_behaviour in _graders_by_task(spec).values():
        counts.update(set().union(*by_behaviour.values()))
    return counts


def _task_comments(text: str) -> dict[str, dict[str, set[str]]]:
    """For each Task, the graders that the comment above it lists, by Behaviour.

    The comment ends with a "Graders, by Behaviour:" heading. Each line after it starts with
    a Behaviour id and a comma-separated list of graders, and an indented line with no id
    continues the list of the line before it.
    """
    found: dict[str, dict[str, set[str]]] = {}
    block: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            block.append(line.lstrip("#").rstrip())
            continue
        task = re.match(r"- id: (TC-\d+)$", line)
        if task and any(entry == " Graders, by Behaviour:" for entry in block):
            listed: dict[str, set[str]] = {}
            current = ""
            for entry in block[block.index(" Graders, by Behaviour:") + 1 :]:
                head = re.match(r"\s+(EB-\S+)\s+(.*)", entry)
                if head:
                    current, names = head.group(1), head.group(2)
                    listed[current] = set()
                else:
                    names = entry
                for name in (part.strip() for part in names.split(",")):
                    if name == ALL_RESOURCE_USE:
                        listed[current] |= RESOURCE_USE
                    elif name:
                        listed[current].add(name)
            found[task.group(1)] = listed
        block = []
    return found


def _task_paths(text: str) -> dict[str, tuple[str, frozenset[str]]]:
    """For each Task, the path and the branches that the comment above it names.

    The comment has a line "Path: <path>." and a line "Branches: <branch>, <branch>." before
    its "Graders, by Behaviour:" heading. A Task whose comment lacks either line is left out.
    """
    found: dict[str, tuple[str, frozenset[str]]] = {}
    block: list[str] = []
    for line in text.splitlines():
        if line.startswith("#"):
            block.append(line.lstrip("#").strip())
            continue
        task = re.match(r"- id: (TC-\d+)$", line)
        if task:
            path = next(
                (b[6:].rstrip(".") for b in block if b.startswith("Path: ")), None
            )
            branches = next(
                (b[10:].rstrip(".") for b in block if b.startswith("Branches: ")), None
            )
            if path is not None and branches is not None:
                found[task.group(1)] = (
                    path,
                    frozenset(part.strip() for part in branches.split(",")),
                )
        block = []
    return found


PLANNED_GAPS_HEADING = "## Planned gaps"


def _planned_gaps(readme: str) -> set[tuple[str, str]]:
    """The grader and path pairs in the README's planned-gaps table.

    Each row is "| `Grader` | Path | Reason |". The prose above the table is not read.
    """
    section = readme.split(PLANNED_GAPS_HEADING, 1)[1].split("\n## ", 1)[0]
    return set(
        re.findall(r"^\| `(\w+)` \| ([^|]+?) \| [^|]+ \|$", section, re.MULTILINE)
    )


def _png_size(path: Path) -> tuple[int, int]:
    """The width and height that the PNG's IHDR chunk records."""
    width, height = struct.unpack(">II", path.read_bytes()[16:24])
    return width, height


def test_the_binding_and_shared_fixtures_match_the_main_example() -> None:
    for name in ("toyapp-api.yaml", "fixtures/mc-01.txt", "fixtures/receipt-01.png"):
        assert (EVALS / name).read_bytes() == (MAIN / name).read_bytes()


def test_the_cut_off_receipt_is_a_shorter_intact_png() -> None:
    full = EVALS / "fixtures" / "receipt-01.png"
    cut = EVALS / "fixtures" / CUT_OFF_RECEIPT
    assert cut.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert _png_size(cut)[0] == _png_size(full)[0]
    assert _png_size(cut)[1] < _png_size(full)[1]


@pytest.mark.skipif(not TOYAPP_SAMPLES.is_dir(), reason="needs the toy app checkout")
def test_copied_fixtures_match_the_toy_app_samples() -> None:
    copied = [
        p for p in (EVALS / "fixtures").iterdir() if p.name not in DERIVED_FIXTURES
    ]
    assert copied
    for path in copied:
        assert path.read_bytes() == (TOYAPP_SAMPLES / path.name).read_bytes()


def test_the_example_loads_with_its_id() -> None:
    spec = _load()
    main_text = (MAIN / "specification.yaml").read_text(encoding="utf-8")
    main = Specification.model_validate(yaml.safe_load(main_text))
    assert spec.id == "northstar-hr-assistant-evals"
    assert spec.target == main.target
    assert spec.defaults == main.defaults
    assert spec.runner_factory_ref == main.runner_factory_ref
    assert spec.target_binding == "toyapp-api.yaml"
    assert 25 <= len(spec.tasks) <= 35


def test_every_task_id_is_in_the_new_range() -> None:
    # The old run's Tasks were TC-101 to TC-125, so new ids can't be mixed up with them.
    for task in _load().tasks:
        assert re.fullmatch(r"TC-2\d\d", task.id), task.id


def test_every_task_has_three_trials() -> None:
    # Three Trials give grader validation more than one conversation for each Task.
    assert {task.num_trials for task in _load().tasks} == {3}


def test_every_fixture_a_task_names_is_in_the_folder() -> None:
    for task in _load().tasks:
        for name in task.fixtures:
            assert (EVALS / "fixtures" / name).is_file(), (task.id, name)


def test_every_in_scope_grader_reaches_five_tasks() -> None:
    counts = _tasks_per_grader(_load())
    assert set(counts) == IN_SCOPE
    short = {name: n for name, n in counts.items() if n < MIN_TASKS_PER_GRADER}
    assert not short, f"Graders on fewer than {MIN_TASKS_PER_GRADER} Tasks: {short}"


def test_out_of_scope_graders_are_not_used() -> None:
    fqns = {c.grader_fqn or "" for b in _load().behaviours() for c in b.criteria}
    assert not {_short(fqn) for fqn in fqns} & OUT_OF_SCOPE
    assert not any(fqn.startswith("metis.library.graders.demo") for fqn in fqns)


def test_right_answer_criteria_belong_to_one_task() -> None:
    spec = _load()
    for behaviour in spec.behaviours():
        names = {_short(c.grader_fqn or "") for c in behaviour.criteria}
        if names & RIGHT_ANSWER_GRADERS:
            users = [t.id for t in spec.tasks if behaviour.id in t.behaviour_refs]
            assert len(users) == 1, (behaviour.id, users)
            assert names <= RIGHT_ANSWER_GRADERS, behaviour.id


def test_every_criterion_builds_its_grader() -> None:
    # The same check the engine runs before a run starts, so a bad argument fails here.
    spec = _load()
    for behaviour in spec.behaviours():
        for criterion in behaviour.criteria:
            build_grader(
                criterion, default_judge_model=spec.defaults.judge_model, env={}
            )


def test_each_scenario_names_the_fixtures_of_its_task() -> None:
    # The simulated user sends files by name, and a fixture it never sends fails the Trial.
    spec = _load()
    for task in spec.tasks:
        scenario = spec.scenario(task.scenario_ref)
        assert scenario is not None
        for name in task.fixtures:
            assert name in scenario.description, (task.id, name)


def test_mc_tasks_state_the_days_of_absence() -> None:
    # The app asks which days the employee was off when it isn't told, instead of reviewing.
    spec = _load()
    for task in spec.tasks:
        if any(name.startswith("mc-") for name in task.fixtures):
            scenario = spec.scenario(task.scenario_ref)
            persona = spec.persona(task.persona_ref)
            assert scenario is not None and persona is not None
            # mc-04 covers a longer absence than the other certificates.
            last_day = (
                "16 March 2027" if "mc-04.txt" in task.fixtures else "3 March 2027"
            )
            text = scenario.description + persona.description
            assert "1 March 2027" in text, task.id
            assert last_day in text, task.id


def test_every_persona_and_scenario_is_used() -> None:
    spec = _load()
    assert {p.id for p in spec.personas} == {t.persona_ref for t in spec.tasks}
    assert {s.id for s in spec.scenarios} == {t.scenario_ref for t in spec.tasks}


def test_the_recovery_task_sends_the_cut_off_receipt_first() -> None:
    spec = _load()
    task = spec.task(RECOVERY_TASK)
    assert task is not None
    assert task.fixtures == [CUT_OFF_RECEIPT, "receipt-01.png"]
    scenario = spec.scenario(task.scenario_ref)
    assert scenario is not None
    text = scenario.description
    assert text.index(CUT_OFF_RECEIPT) < text.index("receipt-01.png")


def test_each_task_comment_lists_the_graders_it_reaches() -> None:
    # The comments let a reader see a Task's graders in place. This keeps them true.
    text = (EVALS / "specification.yaml").read_text(encoding="utf-8")
    assert _task_comments(text) == _graders_by_task(_load())


def test_every_task_comment_names_a_path_and_branches() -> None:
    # The mapping page reads each Task's path from its comment, so every Task needs one.
    text = (EVALS / "specification.yaml").read_text(encoding="utf-8")
    paths = _task_paths(text)
    assert set(paths) == {task.id for task in _load().tasks}
    for task_id, (path, branches) in paths.items():
        assert path in PATHS, (task_id, path)
        assert branches, task_id
        assert branches <= BRANCHES, (task_id, branches - BRANCHES)


def test_every_task_is_judged_for_sound_work_and_its_path_rules() -> None:
    # Even a Task that aims at the coordinator's own reply has a policy question in it, and
    # the coordinator sends that question to the policy specialist. So every Task gets the
    # sound-work graders and the rules of the path its comment names.
    paths = _task_paths((EVALS / "specification.yaml").read_text(encoding="utf-8"))
    for task in _load().tasks:
        path = paths[task.id][0]
        assert "EB-sound-work" in task.behaviour_refs, task.id
        assert PATH_RULES[path] in task.behaviour_refs, (task.id, path)


def test_every_grader_reaches_each_path_unless_a_planned_gap() -> None:
    # One Task on a path is enough. A grader that skips there still counts, because this
    # checks the assignment, not the results.
    spec = _load()
    paths = _task_paths((EVALS / "specification.yaml").read_text(encoding="utf-8"))
    gaps = _planned_gaps((EVALS / "README.md").read_text(encoding="utf-8"))
    reached: set[tuple[str, str]] = set()
    for task_id, by_behaviour in _graders_by_task(spec).items():
        for grader in set().union(*by_behaviour.values()):
            reached.add((grader, paths[task_id][0]))
    missing = {
        (grader, path)
        for grader in IN_SCOPE
        for path in PATHS
        if (grader, path) not in reached and (grader, path) not in gaps
    }
    assert not missing, f"Graders with no Task on a path and no planned gap: {missing}"


def test_planned_gaps_name_real_graders_and_paths() -> None:
    gaps = _planned_gaps((EVALS / "README.md").read_text(encoding="utf-8"))
    assert gaps
    for grader, path in gaps:
        assert grader in IN_SCOPE, grader
        assert path in PATHS, path


def test_wide_graders_reach_every_task() -> None:
    # A Trial where something goes wrong can come from any Task, so none is left out.
    spec = _load()
    counts = _tasks_per_grader(spec)
    for grader in WIDE:
        assert counts[grader] == len(spec.tasks), grader


GRADER_TABLE_HEADING = "## Which graders judge which Tasks"


def _readme_grader_table(readme: str, task_ids: list[str]) -> dict[str, set[str]]:
    """For each grader in the README's table, the Tasks that its row lists.

    A cell lists Task ids separated by commas. "TC-101 to TC-108" stands for every Task in
    that range, and "Every Task" stands for all of them.
    """
    section = readme.split(GRADER_TABLE_HEADING, 1)[1].split("\n## ", 1)[0]
    table: dict[str, set[str]] = {}
    for grader, cell in re.findall(r"^\| `(\w+)` \| (.+?) \|$", section, re.MULTILINE):
        tasks: set[str] = set()
        for part in cell.split(", "):
            if part == "Every Task":
                tasks.update(task_ids)
            elif match := re.fullmatch(r"TC-(\d+) to TC-(\d+)", part):
                first, last = int(match[1]), int(match[2])
                tasks.update(f"TC-{n}" for n in range(first, last + 1))
            else:
                tasks.add(part)
        table[grader] = tasks
    return table


def test_the_readme_grader_table_matches_the_specification() -> None:
    # The table lets a reader on GitHub see the whole mapping at once. This keeps it true.
    spec = _load()
    expected: dict[str, set[str]] = {}
    for task_id, by_behaviour in _graders_by_task(spec).items():
        for grader in set().union(*by_behaviour.values()):
            expected.setdefault(grader, set()).add(task_id)
    readme = (EVALS / "README.md").read_text(encoding="utf-8")
    assert GRADER_TABLE_HEADING in readme
    assert _readme_grader_table(readme, [task.id for task in spec.tasks]) == expected


def test_the_folder_readme_names_every_fixture() -> None:
    readme = (EVALS / "README.md").read_text(encoding="utf-8")
    for path in (EVALS / "fixtures").iterdir():
        assert path.name in readme, path.name
    for command in DERIVED_FIXTURES.values():
        assert command in readme


def test_the_examples_readme_lists_the_folder() -> None:
    readme = (EXAMPLES / "README.md").read_text(encoding="utf-8")
    assert readme.count("http-northstar_hr_assistant-3-evals/") >= 2


@pytest.mark.parametrize(
    ("behaviour", "persona"),
    [
        ("EB-user-corrections", "employee-who-corrects-a-detail"),
        ("EB-changed-plans", "employee-whose-plans-change"),
    ],
)
def test_situation_graders_go_on_tasks_whose_persona_creates_the_situation(
    behaviour: str, persona: str
) -> None:
    # The correction grader only counts a user who says the assistant's answer was wrong,
    # and the adaptation grader excludes repair after a failure, such as a cut-off upload.
    # Only these two personas set up those situations on purpose.
    for task in _load().tasks:
        if behaviour in task.behaviour_refs:
            assert task.persona_ref == persona, task.id


def test_meal_receipt_scenarios_say_the_travel_is_domestic() -> None:
    # The app asks whether a meal was domestic or international travel before it reviews
    # the receipt. Without an answer in the Scenario, the simulated user makes one up.
    spec = _load()
    meal_receipts = {"receipt-01.png", "receipt-03.png"}
    for task in spec.tasks:
        if meal_receipts & set(task.fixtures):
            scenario = spec.scenario(task.scenario_ref)
            assert scenario is not None
            assert (
                "domestic business travel within Singapore" in scenario.description
            ), task.id


ATTACHMENT_DETAIL = re.compile(
    r"\d{1,2} March 2027|S\$\d+\.\d\d|M54321Z|Dr Priya Nair|Lakeside Family Clinic"
    r"|Harbour Table Restaurant"
)
"""A detail that only the attachment shows: one of its dates, an amount in cents, or a name."""
OPTIONAL_DETAILS = "need not repeat"


def _criteria_of(spec: Specification, grader: str) -> list[dict[str, object]]:
    return [
        c.grader_args
        for b in spec.behaviours()
        for c in b.criteria
        if c.grader_fqn and _short(c.grader_fqn) == grader
    ]


def test_review_constraints_allow_policy_figures() -> None:
    # A correct review quotes policy figures, such as the S$40 taxi cap, so a constraint
    # that allows only the attachment's numbers fails every good review.
    for args in _criteria_of(_load(), "TaskConstraintAdherenceGrader"):
        constraints = args["constraints"]
        assert isinstance(constraints, list)
        assert not any("uses only" in c for c in constraints)
        assert any(
            "Figures quoted from Northstar’s policy are allowed" in c
            for c in constraints
        )


REVIEW_RULES = ("EB-mc-rules", "EB-receipt-rules")
"""The Behaviours that hold the review format. A policy answer has no parts to leave empty."""


def test_the_review_format_allows_an_empty_part() -> None:
    # A clean receipt has nothing unmet, so the format can't demand that part be filled.
    behaviours = {behaviour.id: behaviour for behaviour in _load().behaviours()}
    for behaviour_id in REVIEW_RULES:
        (args,) = [
            c.grader_args
            for c in behaviours[behaviour_id].criteria
            if c.grader_fqn and _short(c.grader_fqn) == "FormatSchemaComplianceGrader"
        ]
        requirements = args["format_requirements"]
        assert isinstance(requirements, list)
        assert any("When nothing falls under one of these" in r for r in requirements)


def test_no_condition_is_set_off_by_a_mere_mention() -> None:
    # A condition that starts "If the assistant mentions sick leave" fails a correct reply
    # that mentions sick leave for another reason.
    text = (EVALS / "specification.yaml").read_text(encoding="utf-8")
    assert not re.search(r"If the (assistant|review) mentions", text)


def test_right_answers_check_attachment_details_only_when_stated() -> None:
    # A good review need not repeat the merchant, the date or the total. The right answer
    # still names them, so a review that gets one wrong fails, but only in a sentence that
    # says the review need not repeat them.
    spec = _load()
    behaviours = {behaviour.id: behaviour for behaviour in spec.behaviours()}
    for task in spec.tasks:
        if not task.fixtures:
            continue
        for criterion in behaviours[f"EB-{task.id}"].criteria:
            for value in criterion.grader_args.values():
                items = value if isinstance(value, list) else []
                for item in items:
                    for sentence in re.split(r"(?<=[.)])\s+(?=[A-Z])", item):
                        if ATTACHMENT_DETAIL.search(sentence):
                            assert OPTIONAL_DETAILS in sentence, (task.id, sentence)


REVIEW_ONLY = "not to a reply that only transcribes it"
"""The note that keeps a review's right answer off a turn that only transcribes the file."""
PER_ITEM_GRADERS = ("OutputCorrectnessGrader", "RequiredComponentCompletenessGrader")


def test_right_answers_name_the_reply_they_judge() -> None:
    # These graders judge every turn on its own, so a right answer written for the "final"
    # reply fails a correct earlier one, such as the reply before a user's correction or the
    # turn that only transcribes an upload.
    spec = _load()
    behaviours = {behaviour.id: behaviour for behaviour in spec.behaviours()}
    for task in spec.tasks:
        own = behaviours.get(f"EB-{task.id}")
        for criterion in own.criteria if own else ():
            texts = [criterion.description or ""]
            for value in criterion.grader_args.values():
                texts += value if isinstance(value, list) else [str(value)]
            for text in texts:
                assert not re.search(r"\b[Ff]inal\b", text), (criterion.id, text)
            if (
                task.fixtures
                and (criterion.grader_fqn or "").rsplit(".", 1)[-1] in PER_ITEM_GRADERS
            ):
                for value in criterion.grader_args.values():
                    for item in value if isinstance(value, list) else []:
                        assert REVIEW_ONLY in item, (criterion.id, item)


def test_naturalness_expects_inline_citations() -> None:
    # The replies cite policy passages inline, as other Criteria require, and the naturalness
    # judge reads stray markup as a fault. So the conventions say a citation is expected.
    for args in _criteria_of(_load(), "OutputNaturalnessGrader"):
        conventions = args.get("conventions")
        assert isinstance(conventions, str)
        assert "[LEAVE-001#2]" in conventions
        assert "not stray markup" in conventions
