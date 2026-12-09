"use strict";

const $ = (id) => document.getElementById(id);
let tabs = [];
let current = 0;
let position = 0;
let draft = {};

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

const annotator = () => $("annotator").value.trim();
const answered = (step, answers) => step.questions.every((question) => question.id in answers);
const labelled = (tab, item) => tab.check.steps.every((step) => answered(step, tab.answers[item.id] ?? {}));

function shownSteps(check, answers) {
  const open = check.steps.findIndex((step) => !answered(step, answers));
  return check.steps.slice(0, open < 0 ? check.steps.length : open + 1);
}

function show(value) {
  if (value === null || typeof value !== "object") return node("p", String(value ?? ""));
  if (Array.isArray(value)) {
    const list = node("ul");
    for (const entry of value) list.appendChild(node("li")).append(show(entry));
    return list;
  }
  const list = node("dl");
  for (const [key, entry] of Object.entries(value)) {
    list.append(node("dt", key));
    list.appendChild(node("dd")).append(show(entry));
  }
  return list;
}

function renderTabs() {
  const list = $("tab-list");
  list.replaceChildren();
  tabs.forEach((tab, index) => {
    const button = node("button", undefined, "case-button");
    button.setAttribute("role", "tab");
    button.setAttribute("aria-selected", String(index === current));
    button.setAttribute("aria-controls", "tab-panel");
    button.append(node("strong", tab.check.title), node("span", tab.id, "queue-name"));
    button.append(node("span", `${tab.items.filter((item) => labelled(tab, item)).length} of ${tab.items.length}`));
    button.addEventListener("click", () => selectTab(index));
    list.append(button);
  });
}

function renderItem() {
  const tab = tabs[current];
  const item = tab.items[position];
  const steps = shownSteps(tab.check, tab.answers[item.id] ?? {});
  $("check-title").textContent = tab.check.title;
  $("position").textContent = `${position + 1} of ${tab.items.length}`;
  $("previous").disabled = position === 0;
  $("next").disabled = position === tab.items.length - 1;
  const parts = $("parts");
  const questions = $("questions");
  parts.replaceChildren();
  questions.replaceChildren();
  steps.forEach((step, index) => {
    for (const part of step.parts) {
      const pane = parts.appendChild(node("section", undefined, "pane"));
      pane.appendChild(node("header", undefined, "pane-heading")).append(node("h3", part.heading));
      pane.appendChild(node("div", undefined, "document scroll-region")).append(show(item.content[part.key]));
    }
    for (const question of step.questions) {
      const row = questions.appendChild(node("div", undefined, "question"));
      row.append(node("p", question.text));
      const answers = row.appendChild(node("div", undefined, "answers"));
      for (const [text, value] of [["Yes", true], ["No", false]]) {
        const button = answers.appendChild(node("button", text));
        button.setAttribute("aria-pressed", String(draft[question.id] === value));
        button.disabled = !annotator() || index < steps.length - 1;
        button.addEventListener("click", () => answer(steps, question.id, value));
      }
    }
  });
  if (!annotator()) $("save-status").textContent = "Enter your name to start.";
}

function answer(steps, id, value) {
  draft[id] = value;
  if (steps.every((step) => answered(step, draft))) save();
  else renderItem();
}

async function save() {
  const tab = tabs[current];
  const item = tab.items[position];
  const answers = { ...draft };
  $("save-status").textContent = "Saving";
  try {
    const response = await fetch("/labels", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tab: tab.id, item_id: item.id, annotator: annotator(), answers }),
    });
    if (!response.ok) throw new Error((await response.json()).error);
    tab.answers[item.id] = answers;
    $("save-status").textContent = "Saved";
  } catch (error) {
    $("save-status").textContent = `Not saved. ${error.message}`;
  }
  renderTabs();
  renderItem();
  if (labelled(tab, item) && !$("next").disabled) $("next").focus();
}

function selectItem(index) {
  const tab = tabs[current];
  position = index;
  draft = { ...(tab.answers[tab.items[index].id] ?? {}) };
  $("save-status").textContent = "";
  renderItem();
}

function selectTab(index) {
  current = index;
  const tab = tabs[index];
  const first = tab.items.findIndex((item) => !labelled(tab, item));
  renderTabs();
  selectItem(Math.max(first, 0));
}

async function load() {
  const response = await fetch(`/tabs?annotator=${encodeURIComponent(annotator())}`);
  const body = await response.json();
  tabs = response.ok ? body : [];
  $("message").textContent = response.ok ? (tabs.length ? "" : "The folder has no annotation queue.") : body.error;
  $("tab-panel").hidden = !tabs.length;
  if (tabs.length) selectTab(Math.min(current, tabs.length - 1));
  else renderTabs();
}

$("annotator").value = localStorage.getItem("metis-annotator") ?? "";
$("annotator").addEventListener("change", () => {
  localStorage.setItem("metis-annotator", annotator());
  load();
});
$("previous").addEventListener("click", () => selectItem(position - 1));
$("next").addEventListener("click", () => selectItem(position + 1));
load();
