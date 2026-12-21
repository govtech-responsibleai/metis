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
  return [...depth.keys()].sort((a, b) => depth.get(a) - depth.get(b));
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
 * Where each section ends up when one observation is graded under one evidence window:
 * "graded" in <scope_item>, "evidence" in <evidence>, or "not_shown".
 */
export function rowStates(example, gradedId, window) {
  const {shown} = example.graded[gradedId];
  return example.sections.map((section, index) => {
    if (section.owner === gradedId) return 'graded';
    if (window === 'cumulative' && shown[index]) return 'evidence';
    return 'not_shown';
  });
}

/**
 * The label of an observation's choice in the explorer. Two observations can share a name and
 * a type, so the label ends with the start of the id, as the timeline shows it.
 */
export function choiceLabel(observation) {
  return `${observation.name} (${observation.type}) ${observation.id.slice(0, 6)}`;
}
