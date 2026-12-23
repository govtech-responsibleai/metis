"use strict";

const SVG = "http://www.w3.org/2000/svg";
const ICONS = {
  "book-open": [["path", { d: "M12 7v14" }], ["path", { d: "M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z" }]],
  "arrow-right": [["path", { d: "M5 12h14" }], ["path", { d: "m12 5 7 7-7 7" }]],
  user: [["path", { d: "M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2" }], ["circle", { cx: 12, cy: 7, r: 4 }]],
  bot: [["path", { d: "M12 8V4H8" }], ["rect", { width: 16, height: 12, x: 4, y: 8, rx: 2 }], ["path", { d: "M2 14h2" }], ["path", { d: "M20 14h2" }], ["path", { d: "M15 13v2" }], ["path", { d: "M9 13v2" }]],
  check: [["path", { d: "M20 6 9 17l-5-5" }]],
  "chevron-down": [["path", { d: "m6 9 6 6 6-6" }]],
  "chevron-left": [["path", { d: "m15 18-6-6 6-6" }]],
  "chevron-right": [["path", { d: "m9 18 6-6-6-6" }]],
  "circle-alert": [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M12 8v4" }], ["path", { d: "M12 16h.01" }]],
  "circle-help": [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" }], ["path", { d: "M12 17h.01" }]],
  "circle-check": [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "m9 12 2 2 4-4" }]],
  "flask-conical": [["path", { d: "M10 2v7.527a2 2 0 0 1-.211.896L4.72 20.55a1 1 0 0 0 .9 1.45h12.76a1 1 0 0 0 .9-1.45l-5.069-10.127A2 2 0 0 1 14 9.527V2" }], ["path", { d: "M8.5 2h7" }], ["path", { d: "M7 16h10" }]],
  info: [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M12 16v-4" }], ["path", { d: "M12 8h.01" }]],
  "layout-grid": [["rect", { width: 7, height: 7, x: 3, y: 3, rx: 1 }], ["rect", { width: 7, height: 7, x: 14, y: 3, rx: 1 }], ["rect", { width: 7, height: 7, x: 14, y: 14, rx: 1 }], ["rect", { width: 7, height: 7, x: 3, y: 14, rx: 1 }]],
  "list-checks": [["path", { d: "m3 17 2 2 4-4" }], ["path", { d: "m3 7 2 2 4-4" }], ["path", { d: "M13 6h8" }], ["path", { d: "M13 12h8" }], ["path", { d: "M13 18h8" }]],
  "loader-circle": [["path", { d: "M21 12a9 9 0 1 1-6.219-8.56" }]],
  "skip-forward": [["path", { d: "M5 4l10 8-10 8z" }], ["path", { d: "M19 5v14" }]],
  target: [["circle", { cx: 12, cy: 12, r: 10 }], ["circle", { cx: 12, cy: 12, r: 6 }], ["circle", { cx: 12, cy: 12, r: 2 }]],
  x: [["path", { d: "M18 6 6 18" }], ["path", { d: "m6 6 12 12" }]],
};
const ANSWERS = [
  { text: "Yes", value: true, icon: "check", key: "Y" },
  { text: "No", value: false, icon: "x", key: "N" },
];
const SAVE_STATES = {
  idle: { text: "" },
  open: { text: "Answer every question to save the label." },
  saving: { text: "Saving", icon: "loader-circle" },
  saved: { text: "Saved", icon: "circle-check" },
  failed: { text: "Not saved.", icon: "circle-alert" },
};

const state = {
  // Without a name the page shows only the start form, so no label is without its annotator.
  annotator: (localStorage.getItem("metis-annotator") ?? "").trim(),
  tabs: [],
  tab: 0,
  position: 0,
  draft: {},
  notes: {},
  otherIssues: "",
  save: { status: "idle", error: "" },
  mapOpen: false,
  help: null,
};

const $ = (id) => document.getElementById(id);

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function icon(name) {
  const shapes = ICONS[name];
  if (!shapes) return "";
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", `icon icon-${name}`);
  for (const [tag, attributes] of shapes) {
    const shape = svg.appendChild(document.createElementNS(SVG, tag));
    for (const [key, value] of Object.entries(attributes)) shape.setAttribute(key, value);
  }
  return svg;
}

const annotator = () => state.annotator;
const answered = (step, answers) => step.questions.every((question) => question.id in answers);
const labelled = (tab, item) => tab.check.steps.every((step) => answered(step, tab.answers[item.id] ?? {}));
const collapsedKey = (check) => `metis-annotation-instructions-collapsed.${check.id}`;

function shownSteps(check, answers) {
  const open = check.steps.findIndex((step) => !answered(step, answers));
  return check.steps.slice(0, open < 0 ? check.steps.length : open + 1);
}

function nextUnlabelled(done, position) {
  for (let offset = 1; offset < done.length; offset += 1) {
    const index = (position + offset) % done.length;
    if (!done[index]) return index;
  }
  return -1;
}

// Everything that the page shows comes from `state` through this function.
function view() {
  const tab = state.tabs[state.tab];
  if (!tab) return null;
  const item = tab.items[state.position];
  const saved = tab.answers[item.id] ?? {};
  const steps = shownSteps(tab.check, saved);
  const openStep = steps.at(-1);
  const done = tab.items.map((entry) => labelled(tab, entry));
  const waiting = state.save.status === "idle" && Object.keys(state.draft).length > Object.keys(saved).length;
  return {
    tab,
    item,
    steps,
    openStep,
    done,
    count: done.filter(Boolean).length,
    nextUnlabelled: nextUnlabelled(done, state.position),
    nextQuestion: openStep.questions.find((question) => !(question.id in state.draft)),
    saveStatus: waiting ? "open" : state.save.status,
  };
}

const INLINE = /`([^`\n]+)`|\*\*(?!\s)([^\n]+?)(?<!\s)\*\*|\*(?!\s)([^*\n]+?)(?<!\s)\*/g;

function inline(parent, text) {
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    const [whole, code, strong, emphasis] = match;
    parent.append(text.slice(last, match.index));
    if (code !== undefined) parent.append(node("code", code));
    else if (strong !== undefined) inline(parent.appendChild(node("strong")), strong);
    else inline(parent.appendChild(node("em")), emphasis);
    last = match.index + whole.length;
  }
  parent.append(text.slice(last));
  return parent;
}

function markdown(text) {
  const root = node("div", undefined, "prose");
  const lines = text.split("\n");
  let paragraph = [];
  let list = null;
  const flush = () => {
    if (paragraph.length) root.append(inline(node("p"), paragraph.join("\n")));
    paragraph = [];
    list = null;
  };
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    const heading = line.match(/^(#{1,6})\s+(.*)$/);
    const entry = line.match(/^\s*(?:[-*]|(\d+)\.)\s+(.*)$/);
    if (/^\s*```/.test(line)) {
      flush();
      const close = lines.findIndex((other, at) => at > index && /^\s*```\s*$/.test(other));
      const end = close < 0 ? lines.length : close;
      root.appendChild(node("pre")).append(node("code", lines.slice(index + 1, end).join("\n")));
      index = end;
    } else if (heading) {
      flush();
      root.append(inline(node(heading[1].length === 1 ? "h5" : "h6"), heading[2]));
    } else if (entry) {
      const tag = entry[1] ? "ol" : "ul";
      if (list?.localName !== tag) {
        flush();
        list = root.appendChild(node(tag));
        if (entry[1]) list.start = Number(entry[1]);
      }
      inline(list.appendChild(node("li")), entry[2]);
    } else if (line.trim()) {
      if (list) flush();
      paragraph.push(line);
    } else {
      flush();
    }
  }
  flush();
  return root;
}

const isMapping = (value) => value !== null && typeof value === "object" && !Array.isArray(value);

function show(value) {
  if (typeof value === "string") return markdown(value);
  if (Array.isArray(value)) {
    const list = node("ul", undefined, value.every(isMapping) ? "cards" : undefined);
    for (const entry of value) list.appendChild(node("li")).append(show(entry));
    return list;
  }
  if (!isMapping(value)) return node("p", String(value ?? ""));
  const fields = node("div", undefined, "fields");
  for (const [key, entry] of Object.entries(value)) {
    const group = isMapping(entry);
    const field = fields.appendChild(node(group ? "section" : "div", undefined, group ? "group" : "field"));
    field.append(node(group ? "h4" : "div", key, "field-key"), show(entry));
  }
  return fields;
}

function renderTabs() {
  const list = $("tab-list");
  list.replaceChildren();
  state.tabs.forEach((tab, index) => {
    const button = list.appendChild(node("button", undefined, "tab"));
    button.type = "button";
    button.dataset.key = `tab.${tab.id}`;
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", String(index === state.tab));
    button.setAttribute("aria-controls", "tab-panel");
    const count = tab.items.filter((item) => labelled(tab, item)).length;
    button.title = tab.id;
    button.append(
      icon("list-checks"),
      node("strong", tab.check.title),
      node("span", `${count} of ${tab.items.length}`, "tab-count"),
    );
    button.addEventListener("click", () => selectTab(index));
  });
}

function renderInstructions({ tab }) {
  const collapsed = localStorage.getItem(collapsedKey(tab.check)) === "true";
  $("purpose").textContent = tab.check.purpose;
  $("notes").replaceChildren(...tab.check.notes.map((note) => node("li", note)));
  $("instructions-body").hidden = collapsed;
  $("instructions-toggle").setAttribute("aria-expanded", String(!collapsed));
  $("instructions-toggle-text").textContent = collapsed ? "Show instructions" : "Hide instructions";
}

function renderNavigation({ tab, done, count, nextUnlabelled: next }) {
  const total = tab.items.length;
  $("progress-fill").style.width = `${(100 * count) / total}%`;
  $("progress-bar").setAttribute("aria-valuemax", total);
  $("progress-bar").setAttribute("aria-valuenow", count);
  $("progress-text").textContent = `${count} of ${total} labelled`;
  $("position").textContent = `Item ${state.position + 1}`;
  $("previous").disabled = state.position === 0;
  $("next").disabled = state.position === total - 1;
  $("next-unlabelled").disabled = next < 0;
  $("map-toggle").setAttribute("aria-expanded", String(state.mapOpen));
  $("item-map").hidden = !state.mapOpen;
  if (!state.mapOpen) return;
  $("map-cells").replaceChildren(
    ...done.map((isDone, index) => {
      const cell = node("button", String(index + 1), "cell");
      cell.type = "button";
      cell.dataset.key = `cell.${index}`;
      if (isDone) cell.dataset.state = "labelled";
      if (index === state.position) cell.setAttribute("aria-current", "true");
      cell.setAttribute("aria-label", `Item ${index + 1}, ${isDone ? "labelled" : "not labelled"}`);
      cell.addEventListener("click", () => {
        state.mapOpen = false;
        selectItem(index);
      });
      return cell;
    }),
  );
}

function renderContent({ tab, item, steps }) {
  const content = $("content");
  // An answer must not rebuild the content, or the person loses the scroll position.
  const shown = JSON.stringify([tab.id, item.id, steps.length]);
  if (content.dataset.shown === shown) return;
  content.dataset.shown = shown;
  content.replaceChildren();
  for (const part of steps.flatMap((step) => step.parts)) {
    const card = content.appendChild(node("section", undefined, "part"));
    card.tabIndex = 0;
    card.setAttribute("aria-label", part.heading);
    const heading = card.appendChild(node("h3"));
    heading.append(icon(part.icon), part.heading);
    card.append(show(item.content[part.key]));
  }
  content.scrollTop = 0;
}

function renderDock({ tab, item, steps, openStep, nextQuestion, saveStatus }) {
  const questions = $("questions");
  questions.replaceChildren();
  for (const step of steps) {
    for (const question of step.questions) {
      const group = questions.appendChild(node("div", undefined, "question"));
      const header = group.appendChild(node("div", undefined, "question-text"));
      const text = header.appendChild(node("p", question.text));
      text.id = `question.${question.id}`;
      group.setAttribute("role", "group");
      group.setAttribute("aria-labelledby", text.id);
      group.dataset.next = String(question === nextQuestion);
      if (question.detail) {
        const help = header.appendChild(node("button", undefined, "help"));
        help.type = "button";
        help.dataset.key = `help.${question.id}`;
        help.append(icon("circle-help"));
        help.setAttribute("aria-label", "More about this question");
        help.setAttribute("aria-expanded", String(state.help === question.id));
        help.setAttribute("aria-describedby", `tip.${question.id}`);
        help.addEventListener("click", () => {
          state.help = state.help === question.id ? null : question.id;
          render();
        });
        const tip = header.appendChild(node("div", undefined, "tip"));
        const rows = tip.appendChild(node("dl"));
        for (const choice of ANSWERS) {
          rows.append(node("dt", choice.text), node("dd", question.detail[choice.text.toLowerCase()]));
        }
        if (question.detail.notes.length) {
          tip.appendChild(node("ul")).append(...question.detail.notes.map((text) => node("li", text)));
        }
        tip.id = `tip.${question.id}`;
        tip.setAttribute("role", "tooltip");
      }
      const answers = group.appendChild(node("div", undefined, "answers"));
      for (const choice of ANSWERS) {
        const button = answers.appendChild(node("button"));
        button.type = "button";
        // The item id is in the key, so the focus does not move to the answers of another item.
        button.dataset.key = JSON.stringify([item.id, question.id, choice.value]);
        button.append(icon(choice.icon), choice.text);
        if (question === nextQuestion) button.append(node("kbd", choice.key));
        button.setAttribute("aria-pressed", String(state.draft[question.id] === choice.value));
        button.disabled = step !== openStep;
        button.addEventListener("click", () => answer(question.id, choice.value));
      }
      if (state.draft[question.id] !== false) continue;
      const reason = group.appendChild(node("div", undefined, "reason"));
      const input = reason.appendChild(node("textarea"));
      input.rows = 3;
      input.dataset.key = JSON.stringify([item.id, question.id, "reason"]);
      input.value = state.notes[question.id] ?? "";
      input.placeholder = "Reason (optional)";
      input.setAttribute("aria-label", "Reason for the no (optional)");
      input.disabled = step !== openStep;
      input.addEventListener("input", () => {
        state.notes[question.id] = input.value;
      });
      input.addEventListener("change", () => note(question.id, input.value));
    }
  }
  questions.append(renderOtherIssues(tab, item));
  renderStatus(saveStatus);
}

function renderOtherIssues(tab, item) {
  const field = node("div", undefined, "other-issues");
  const label = field.appendChild(node("label", "Other issues with this item (optional)"));
  const input = field.appendChild(node("textarea"));
  input.id = "other-issues";
  label.htmlFor = input.id;
  input.rows = 3;
  input.dataset.key = JSON.stringify([item.id, "other-issues"]);
  input.value = state.otherIssues;
  input.placeholder = "A problem that no question covers";
  input.addEventListener("input", () => {
    state.otherIssues = input.value;
  });
  input.addEventListener("change", () => otherIssues(tab, item, input.value));
  return field;
}

function otherIssues(tab, item, text) {
  state.otherIssues = text;
  // Like a reason, the text is saved with the answers. Before the last answer it waits for them.
  const show = () => {
    const current = view();
    if (current) renderStatus(current.saveStatus);
  };
  if (view().steps.every((step) => answered(step, state.draft))) save(tab, item, show);
}

function renderStatus(saveStatus) {
  const status = SAVE_STATES[saveStatus];
  $("save-status").dataset.status = saveStatus;
  $("save-status").replaceChildren(icon(status.icon), [status.text, state.save.error].filter(Boolean).join(" "));
}

function render() {
  const current = view();
  // A render replaces the buttons, so the focus goes back to the button with the same key.
  const focused = document.activeElement?.dataset?.key;
  $("start").hidden = Boolean(state.annotator);
  $("app").hidden = !state.annotator;
  $("annotator-name").textContent = state.annotator;
  renderTabs();
  $("tab-panel").hidden = !current;
  if (current) {
    renderInstructions(current);
    renderNavigation(current);
    renderContent(current);
    renderDock(current);
  }
  if (focused) document.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
}

function answer(id, value) {
  const { tab, item, steps } = view();
  state.draft[id] = value;
  if (value) delete state.notes[id];
  state.save = { status: "idle", error: "" };
  if (steps.every((step) => answered(step, state.draft))) save(tab, item, render);
  else render();
}

function note(id, text) {
  const { tab, item, steps } = view();
  state.notes[id] = text;
  // A reason changes only the save status. A new dock would take away the button that the person is about to click.
  const show = () => {
    const current = view();
    if (current) renderStatus(current.saveStatus);
  };
  if (steps.every((step) => answered(step, state.draft))) save(tab, item, show);
}

async function save(tab, item, show) {
  const answers = { ...state.draft };
  const notes = { ...state.notes };
  const otherIssues = state.otherIssues.trim();
  state.save = { status: "saving", error: "" };
  show();
  let result = { status: "saved", error: "" };
  try {
    const response = await fetch("/labels", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tab: tab.id, item_id: item.id, annotator: annotator(), answers, notes, other_issues: otherIssues }),
    });
    if (!response.ok) throw new Error((await response.json()).error);
    tab.answers[item.id] = answers;
    tab.notes[item.id] = notes;
    if (otherIssues) tab.other_issues[item.id] = otherIssues;
    else delete tab.other_issues[item.id];
  } catch (error) {
    result = { status: "failed", error: error.message };
  }
  // The person can open another item before the save ends.
  if (view()?.item === item) state.save = result;
  show();
}

function selectItem(index) {
  const tab = state.tabs[state.tab];
  const item = tab?.items[index];
  if (!item) return;
  state.position = index;
  state.draft = { ...(tab.answers[item.id] ?? {}) };
  state.notes = { ...(tab.notes[item.id] ?? {}) };
  state.otherIssues = tab.other_issues[item.id] ?? "";
  state.save = { status: labelled(tab, item) ? "saved" : "idle", error: "" };
  render();
}

function selectTab(index) {
  state.tab = index;
  const tab = state.tabs[index];
  selectItem(Math.max(tab.items.findIndex((item) => !labelled(tab, item)), 0));
}

async function load() {
  const response = await fetch(`/tabs?annotator=${encodeURIComponent(annotator())}`);
  const body = await response.json();
  state.tabs = response.ok ? body : [];
  $("message").textContent = response.ok ? (state.tabs.length ? "" : "The folder has no annotation queue.") : body.error;
  if (state.tabs.length) selectTab(Math.min(state.tab, state.tabs.length - 1));
  else render();
}

const SHORTCUTS = {
  y: (current) => current.nextQuestion && answer(current.nextQuestion.id, true),
  n: (current) => current.nextQuestion && answer(current.nextQuestion.id, false),
  u: (current) => selectItem(current.nextUnlabelled),
  arrowleft: () => selectItem(state.position - 1),
  arrowright: () => selectItem(state.position + 1),
  escape: () => {
    state.mapOpen = false;
    state.help = null;
    render();
  },
};

document.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
  if (event.target.closest("input, textarea, select, [contenteditable]")) return;
  const key = event.key.toLowerCase();
  const current = view();
  if (!current || !(key in SHORTCUTS)) return;
  event.preventDefault();
  // A key that the person holds down must not answer more than one question.
  if (event.repeat && !key.startsWith("arrow")) return;
  SHORTCUTS[key](current);
});

for (const slot of document.querySelectorAll("[data-icon]")) slot.replaceWith(icon(slot.dataset.icon));
$("start").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = $("annotator").value.trim();
  if (!name) return;
  state.annotator = name;
  localStorage.setItem("metis-annotator", name);
  load();
});
$("change-name").addEventListener("click", () => {
  $("annotator").value = state.annotator;
  state.annotator = "";
  state.tabs = [];
  render();
  $("annotator").select();
});
$("previous").addEventListener("click", () => selectItem(state.position - 1));
$("next").addEventListener("click", () => selectItem(state.position + 1));
$("next-unlabelled").addEventListener("click", () => selectItem(view().nextUnlabelled));
$("map-toggle").addEventListener("click", () => {
  state.mapOpen = !state.mapOpen;
  render();
});
$("instructions-toggle").addEventListener("click", () => {
  const key = collapsedKey(view().tab.check);
  localStorage.setItem(key, String(localStorage.getItem(key) !== "true"));
  render();
});
if (state.annotator) load();
else {
  render();
  $("annotator").focus();
}
