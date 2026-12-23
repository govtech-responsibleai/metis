// Small helpers that lay out judge-session.json for the page. They hold no rule of the
// renderer: which sections the evidence shows comes from the data file, which
// generate_judge_docs.py builds from the renderer's real output.

// Titles that print an observation's output, so they happen at its end time.
const AT_THE_END = new Set(['Return', 'Assistant reply']);

/** Seconds from the start of the turn to the moment a section happens, such as "2.3 s". */
export function displayTime(section, observationsById, turnStart) {
  const observation = observationsById[section.owner];
  const at = AT_THE_END.has(section.title) ? observation.endTime : observation.startTime;
  return `${((Date.parse(at) - turnStart) / 1000).toFixed(1)} s`;
}

/** For each section, its part number when its observation prints as several sections. */
export function partTags(sections) {
  const counts = {};
  for (const section of sections) counts[section.owner] = (counts[section.owner] ?? 0) + 1;
  const seen = {};
  return sections.map((section) => {
    if (counts[section.owner] < 2) return null;
    seen[section.owner] = (seen[section.owner] ?? 0) + 1;
    return {part: seen[section.owner], parts: counts[section.owner]};
  });
}

/** The observations that hold another observation's section, outermost first. */
export function bracketHolders(sections) {
  const depth = new Map();
  for (const section of sections) {
    section.ancestors.forEach((id, index) => depth.set(id, index));
  }
  // Array.from, not a spread: the site's Babel build turns a spread of an iterator into a list
  // that holds the iterator itself.
  return Array.from(depth.keys()).sort((a, b) => depth.get(a) - depth.get(b));
}

/**
 * The runs of consecutive rows that belong to one observation: its own sections and those of
 * the observations inside it. A row that only happened in between, such as a sibling that
 * started at the same moment, breaks the run.
 */
export function bracketSegments(sections, holderId) {
  const segments = [];
  sections.forEach((section, index) => {
    const inside = section.owner === holderId || section.ancestors.includes(holderId);
    if (!inside) return;
    const last = segments[segments.length - 1];
    if (last && last[1] === index - 1) last[1] = index;
    else segments.push([index, index]);
  });
  return segments;
}

/**
 * Where an observation's bracket breaks: for each pair of runs that follow one another, the
 * last row of the first run and the first row of the next. The rows in between ran beside the
 * observation, not inside it.
 */
export function bracketGaps(sections, holderId) {
  const segments = bracketSegments(sections, holderId);
  return segments.slice(1).map(([first], index) => [segments[index][1], first]);
}

/**
 * Where each section of the graded observation's own turn ends up when it is graded under one
 * evidence window: "graded" in <scope_item>, "evidence" in <evidence>, or "not_shown".
 */
export function rowStates(turn, gradedId, window) {
  const {shown} = turn.graded[gradedId];
  return turn.sections.map((section, index) => {
    if (section.owner === gradedId) return 'graded';
    if (window === 'cumulative' && shown[index]) return 'evidence';
    return 'not_shown';
  });
}

/**
 * Where the turns before the graded one end up under one evidence window. The cumulative
 * window puts them in <evidence>. At the session scope, under the full window, they are part
 * of the session, which is the scope item.
 */
export function earlierTurnState(window) {
  if (window === 'full') return 'graded';
  if (window === 'cumulative') return 'evidence';
  return 'not_shown';
}

/**
 * One row for each turn of the session, for the trace and session scopes. At the trace scope,
 * `gradedTurn` is the turn that is the scope item: a turn before it is placed by the evidence
 * window, and a turn after it is never shown. At the session scope, `gradedTurn` is null,
 * because the one scope item holds every turn.
 */
export function turnRows(example, window, gradedTurn) {
  return allTurns(example).map((turn) => {
    let state = 'graded';
    if (gradedTurn !== null && turn.number < gradedTurn) state = earlierTurnState(window);
    if (gradedTurn !== null && turn.number > gradedTurn) state = 'not_shown';
    return {...turn, state};
  });
}

/** Every turn of the example, the earlier ones first and the graded turn last. */
export function allTurns(example) {
  return [...example.earlierTurns, example];
}

/**
 * In the explorer, where each section of each turn ends up when one observation is graded,
 * keyed by turn number. A turn before the graded observation's turn is shown in full under the
 * cumulative window, and a turn after it is never shown.
 */
export function explorerStates(example, gradedId, window) {
  const turns = allTurns(example);
  const gradedTurn = turns.find((turn) => turn.graded[gradedId]).number;
  return Object.fromEntries(
    turns.map((turn) => {
      if (turn.number === gradedTurn) return [turn.number, rowStates(turn, gradedId, window)];
      const state = turn.number < gradedTurn ? earlierTurnState(window) : 'not_shown';
      return [turn.number, turn.sections.map(() => state)];
    }),
  );
}

/**
 * The label of an observation's choice in the explorer. Two observations can share a name and
 * a type, so the label ends with the start of the id, as the timeline shows it.
 */
export function choiceLabel(observation) {
  return `${observation.name} (${observation.type}) ${observation.id.slice(0, 6)}`;
}
