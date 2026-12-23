import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

import {
  bracketGaps,
  bracketHolders,
  bracketSegments,
  choiceLabel,
  displayTime,
  earlierTurnState,
  explorerStates,
  partTags,
  rowStates,
  turnRows,
} from './model.js';

const data = JSON.parse(
  readFileSync(new URL('../../data/judge-session.json', import.meta.url), 'utf8'),
);
const example = data.example;
const sections = example.sections;
const byName = (name) => example.observations.filter((o) => o.name === name).map((o) => o.id);
const rowOf = (id) => sections.findIndex((section) => section.owner === id);
const covers = (segments, row) => segments.some(([first, last]) => first <= row && row <= last);

const [selectRoute] = byName('select-route');
const [inspectInput] = byName('inspect-input');
const [delegateRag] = byName('delegate-rag');
const [returnResponse] = byName('return-response');

test("a bracket breaks around a row that ran beside its observation, such as the parent's span that ends at the same moment", () => {
  const segments = bracketSegments(sections, delegateRag);
  assert.equal(segments.length, 2);
  assert.equal(covers(segments, rowOf(returnResponse)), false);
});

test('only observations with another section inside them get a bracket, outermost first', () => {
  const holders = bracketHolders(sections);
  assert.equal(holders[0], example.dialogueObservation);
  assert.ok(holders.includes(selectRoute));
  assert.ok(holders.includes(delegateRag));
  assert.equal(holders.includes(inspectInput), false);
});

test('the two halves of one observation are tagged part 1 and part 2 of 2', () => {
  const tags = partTags(sections);
  const user = sections.findIndex((section) => section.title === 'User message');
  const reply = sections.findIndex((section) => section.title === 'Assistant reply');
  assert.deepEqual(tags[user], {part: 1, parts: 2});
  assert.deepEqual(tags[reply], {part: 2, parts: 2});
  sections.forEach((section, index) => {
    if (section.title === 'Observation') assert.equal(tags[index], null);
  });
});

test('under the cumulative window, a row printed after the graded observation starts is not shown, unless it ran inside it', () => {
  const states = rowStates(example, delegateRag, 'cumulative');
  assert.equal(states[rowOf(delegateRag)], 'graded');
  assert.equal(states[rowOf(selectRoute)], 'evidence');
  assert.equal(states[rowOf(returnResponse)], 'not_shown');
  assert.equal(states[0], 'evidence');
});

test('the earlier turn goes into the evidence under the cumulative window, and part of the scope item at the session scope', () => {
  assert.equal(earlierTurnState('cumulative'), 'evidence');
  assert.equal(earlierTurnState('single'), 'not_shown');
  assert.equal(earlierTurnState('full'), 'graded');
});

test('under the single window, only the graded observation is not dimmed', () => {
  const states = rowStates(example, inspectInput, 'single');
  assert.equal(states.filter((state) => state === 'graded').length, 1);
  assert.equal(states.filter((state) => state === 'not_shown').length, sections.length - 1);
});

test('times count seconds from the start of the turn, and a Return uses its end', () => {
  const byId = Object.fromEntries(example.observations.map((o) => [o.id, o]));
  const start = Math.min(...example.observations.map((o) => Date.parse(o.startTime)));
  assert.equal(displayTime(sections[0], byId, start), '0.0 s');
  const handoff = sections.find((section) => section.title === 'Hand-off');
  const returned = sections.find((section) => section.title === 'Return');
  assert.notEqual(displayTime(handoff, byId, start), displayTime(returned, byId, start));
});

test('each graded observation has its own label, even when two share a name', () => {
  const labels = Object.keys(example.graded).map((id) => choiceLabel(example.observations.find((o) => o.id === id)));
  assert.equal(new Set(labels).size, labels.length);
  assert.ok(labels.some((label) => label.startsWith('select-action (SPAN)')));
});

test('at the trace and session scopes, each turn is one row, placed by the graded turn and the window', () => {
  const states = (turn, window) => turnRows(example, window, turn).map((row) => row.state);
  assert.deepEqual(states(2, 'cumulative'), ['evidence', 'graded']);
  assert.deepEqual(states(2, 'single'), ['not_shown', 'graded']);
  // A turn after the graded one is never shown.
  assert.deepEqual(states(1, 'cumulative'), ['graded', 'not_shown']);
  // At the session scope, the one scope item holds every turn.
  assert.deepEqual(states(null, 'full'), ['graded', 'graded']);
  const rows = turnRows(example, 'cumulative', 2);
  assert.equal(rows[1].sections.length, sections.length);
  assert.ok(rows[1].userMessage.startsWith('How much notice'));
});

test('grading an observation of turn 1 shows none of turn 2, and grading one of turn 2 shows all of turn 1', () => {
  const [turn1] = example.earlierTurns;
  const [turn1Model] = turn1.observations.filter((o) => o.name === 'coordinator-action').map((o) => o.id);
  const early = explorerStates(example, turn1Model, 'cumulative');
  assert.ok(early[2].every((state) => state === 'not_shown'));
  assert.ok(early[1].includes('graded'));
  assert.equal(early[1][0], 'evidence');

  const late = explorerStates(example, delegateRag, 'cumulative');
  assert.ok(late[1].every((state) => state === 'evidence'));
  assert.deepEqual(late[2], rowStates(example, delegateRag, 'cumulative'));
  assert.ok(explorerStates(example, delegateRag, 'single')[1].every((state) => state === 'not_shown'));
});

test("a dotted gap joins the two runs of a bracket, across the row that ran beside it", () => {
  const gaps = bracketGaps(sections, delegateRag);
  assert.deepEqual(gaps, [[rowOf(returnResponse) - 1, rowOf(returnResponse) + 1]]);
  assert.deepEqual(bracketGaps(sections, example.dialogueObservation), []);
});
