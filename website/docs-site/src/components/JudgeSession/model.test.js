import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

import {
  bracketHolders,
  bracketSegments,
  choiceLabel,
  displayTime,
  partTags,
  rowStates,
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

test('a bracket breaks around a row that ran beside its observation, not inside it', () => {
  const segments = bracketSegments(sections, selectRoute);
  assert.equal(segments.length, 2);
  assert.equal(covers(segments, rowOf(inspectInput)), false);
});

test("the sub-agent's bracket leaves out its parent's span that ends at the same moment", () => {
  assert.equal(covers(bracketSegments(sections, delegateRag), rowOf(returnResponse)), false);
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

test('under the cumulative window, a sibling that started at the same moment is not shown', () => {
  const states = rowStates(example, selectRoute, 'cumulative');
  assert.equal(states[rowOf(selectRoute)], 'graded');
  assert.equal(states[rowOf(inspectInput)], 'not_shown');
  assert.equal(states[0], 'evidence');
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
