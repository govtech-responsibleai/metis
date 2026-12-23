import {useState} from 'react';
import data from '@site/src/data/judge-session.json';
import {bracketHolders, bracketSegments, choiceLabel, displayTime, partTags, rowStates} from './model';
import styles from './styles.module.css';

// The page "How the judge reads a session". Every text here comes from judge-session.json,
// which generate_judge_docs.py writes from the renderers' real output.

const example = data.example;
const SECTIONS = example.sections;
const OBSERVATIONS = Object.fromEntries(example.observations.map((o) => [o.id, o]));
const TURN_START = Math.min(...example.observations.map((o) => Date.parse(o.startTime)));
const PARTS = partTags(SECTIONS);
const HOLDERS = bracketHolders(SECTIONS);
const ROW_HEIGHT = 46;
const BRACKET_STEP = 16;

const KIND = {
  'User message': 'dialogue',
  'Assistant reply': 'dialogue',
  'Hand-off': 'handoff',
  Return: 'return',
  Observation: 'observation',
};
const STATE_LABEL = {graded: 'graded', evidence: 'background', not_shown: 'not shown'};
const WINDOW_HELP = {
  single:
    'The judge sees only the graded observation. The evidence is one line saying that the rest of the session is not shown.',
  cumulative:
    'The judge also sees everything that happened before the graded observation, and the observations that ran inside it, such as an agent’s model calls and tool calls. Nothing else after it starts is shown.',
};

const shortId = (id) => id.slice(0, 6);
const depthOf = (id, observations) => {
  let depth = 0;
  for (let parent = observations[id]?.parentObservationId; observations[parent]; depth++) {
    parent = observations[parent].parentObservationId;
  }
  return depth;
};
// An observation that prints as two sections gets a colour of its own, so its two links read
// as one observation.
const pairKind = (id) =>
  id === example.dialogueObservation ? 'dialogue' : SECTIONS.some((s) => s.owner === id && s.title === 'Hand-off') ? 'handoff' : null;

function Kind({title}) {
  return <span className={`${styles.kind} ${styles[KIND[title]]}`}>{title}</span>;
}

/** The observations on the left, linked to the sections they print as on the right. */
export function ObservationMap() {
  const left = example.observations;
  const rowHeight = 40;
  const boxHeight = 30;
  const top = 30;
  const leftWidth = 360;
  const rightX = 560;
  const rightWidth = 400;
  const height = top + Math.max(left.length, SECTIONS.length) * rowHeight;
  const leftY = {};
  return (
    <div className={styles.scroll}>
      <svg
        className={styles.map}
        viewBox={`0 0 ${rightX + rightWidth + 4} ${height}`}
        role="img"
        aria-label={`${left.length} observations on the left, linked to the ${SECTIONS.length} sections they print as on the right`}
      >
        <text x="4" y="16" className={styles.mapHeading}>
          Observations, as Langfuse records them
        </text>
        <text x={rightX} y="16" className={styles.mapHeading}>
          Sections, as the transcript prints them
        </text>
        {left.map((o, index) => {
          const y = top + index * rowHeight;
          const x = 4 + depthOf(o.id, OBSERVATIONS) * 16;
          const pair = pairKind(o.id);
          leftY[o.id] = y + boxHeight / 2;
          return (
            <g key={o.id}>
              <rect
                x={x}
                y={y}
                width={leftWidth - x}
                height={boxHeight}
                rx="6"
                className={`${styles.box} ${pair ? styles[`${pair}Line`] : ''} ${o.graded ? '' : styles.ungraded}`}
              />
              <text x={x + 10} y={y + 20} className={styles.mapText}>
                {o.type} {o.name}
              </text>
              <text x={leftWidth - 8} y={y + 20} textAnchor="end" className={o.graded ? styles.mapResult : styles.mapNone}>
                {o.graded ? '1 result' : 'no section, no result'}
              </text>
            </g>
          );
        })}
        {SECTIONS.map((section, index) => {
          const y = top + index * rowHeight;
          const pair = pairKind(section.owner);
          const from = leftY[section.owner];
          const to = y + boxHeight / 2;
          const middle = (leftWidth + rightX) / 2;
          const part = PARTS[index] ? `, part ${PARTS[index].part} of ${PARTS[index].parts}` : '';
          return (
            <g key={index}>
              <path
                d={`M ${leftWidth} ${from} C ${middle} ${from}, ${middle} ${to}, ${rightX} ${to}`}
                className={`${styles.link} ${pair ? styles[`${pair}Line`] : ''}`}
              />
              <rect x={rightX} y={y} width={rightWidth} height={boxHeight} rx="6" className={`${styles.box} ${styles.section} ${pair ? styles[`${pair}Line`] : ''}`} />
              <text x={rightX + 10} y={y + 20} className={styles.mapText}>
                {section.title}: {OBSERVATIONS[section.owner].name}
                {part}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function Brackets() {
  return (
    <svg className={styles.brackets} width={HOLDERS.length * BRACKET_STEP + 8} height={SECTIONS.length * ROW_HEIGHT} aria-hidden="true">
      {HOLDERS.flatMap((id, column) =>
        bracketSegments(SECTIONS, id).map(([first, last]) => {
          const x = 4 + column * BRACKET_STEP;
          const y1 = first * ROW_HEIGHT + ROW_HEIGHT / 2;
          const y2 = last * ROW_HEIGHT + ROW_HEIGHT / 2;
          const pair = pairKind(id);
          return (
            <path
              key={`${id}-${first}`}
              d={`M ${x + 8} ${y1} H ${x} V ${y2} H ${x + 8}`}
              className={`${styles.bracket} ${pair ? styles[`${pair}Line`] : ''}`}
            >
              <title>{`Inside ${OBSERVATIONS[id].type} ${OBSERVATIONS[id].name}`}</title>
            </path>
          );
        }),
      )}
    </svg>
  );
}

/** The sections as rows in clock order, with brackets for the observations they ran inside. */
// With `onPick`, the timeline gets a Graded column: each row has a toggle that picks its
// observation. Both sections of a pair share one observation, so picking either marks both.
export function SectionTimeline({states, graded, onPick}) {
  const gutter = HOLDERS.length * BRACKET_STEP + 8;
  return (
    <div className={styles.timelineScroll}>
    <div
      className={`${styles.timeline} ${onPick ? styles.pickable : ''}`}
      style={{'--gutter': `${gutter}px`, '--row': `${ROW_HEIGHT}px`}}
    >
      <div className={`${styles.row} ${styles.header}`} aria-hidden="true">
        {onPick && <span className={styles.pickCell}>Graded</span>}
        <span className={styles.time}>Time</span>
        <span className={styles.what}>Section</span>
        {states && <span className={styles.tagHeading}>Judge sees it as</span>}
      </div>
      <Brackets />
      {SECTIONS.map((section, index) => {
        const o = OBSERVATIONS[section.owner];
        const state = states?.[index];
        return (
          <div key={index} className={`${styles.row} ${state ? styles[state] : ''}`}>
            {onPick && (
              <span className={styles.pickCell}>
                <button
                  type="button"
                  className={styles.pick}
                  aria-pressed={o.id === graded}
                  aria-label={`Grade ${choiceLabel(o)}`}
                  title={`Grade ${choiceLabel(o)}`}
                  onClick={() => onPick(o.id)}
                />
              </span>
            )}
            <span className={styles.time}>{displayTime(section, OBSERVATIONS, TURN_START)}</span>
            <span className={styles.what} style={{paddingLeft: `${depthOf(o.id, OBSERVATIONS) * 12}px`}}>
              <Kind title={section.title} />
              <span className={styles.type}>{o.type}</span>
              <span className={styles.name}>{o.name}</span>
              <code className={styles.id} title={o.id}>
                {shortId(o.id)}
              </code>
              {PARTS[index] && (
                <span className={styles.part}>
                  part {PARTS[index].part} of {PARTS[index].parts}
                </span>
              )}
              <span className={styles.preview}>{section.preview}</span>
            </span>
            {state && <span className={styles.tag}>{STATE_LABEL[state]}</span>}
          </div>
        );
      })}
    </div>
    </div>
  );
}

function Choices({label, options, value, onChange}) {
  return (
    <div className={styles.control}>
      <span className={styles.controlLabel}>{label}</span>
      <div className={styles.choices} role="group" aria-label={label}>
        {options.map(([key, text]) => (
          <button key={key} type="button" aria-pressed={key === value} className={styles.choice} onClick={() => onChange(key)}>
            {text}
          </button>
        ))}
      </div>
    </div>
  );
}

function Prompt({text}) {
  return (
    <pre className={styles.prompt}>
      {text.split('\n').map((line, index) => (
        <span key={index} className={line.startsWith('#') ? styles.heading : line.startsWith('[') ? styles.marker : undefined}>
          {line}
          {'\n'}
        </span>
      ))}
    </pre>
  );
}

/** Pick the graded observation and the evidence window, and see what the judge receives. */
export function JudgeExplorer() {
  const gradedIds = SECTIONS.map((s) => s.owner).filter((id, index, all) => all.indexOf(id) === index && example.graded[id]);
  const [graded, setGraded] = useState(gradedIds.find((id) => pairKind(id) === 'handoff') ?? gradedIds[0]);
  const [window, setWindow] = useState('cumulative');
  const view = example.graded[graded];
  const evidence = window === 'single' ? example.singleEvidence : view.evidence;
  return (
    <div className={styles.explorer}>
      <Choices
        label="Evidence window"
        options={[
          ['single', 'single'],
          ['cumulative', 'cumulative'],
        ]}
        value={window}
        onChange={setWindow}
      />
      <p className={styles.help}>{WINDOW_HELP[window]}</p>
      <p className={styles.legend}>
        <span className={`${styles.tag} ${styles.legendGraded}`}>graded</span> in <code>&lt;scope_item&gt;</code>
        <span className={`${styles.tag} ${styles.legendEvidence}`}>background</span> in <code>&lt;evidence&gt;</code>
        <span className={`${styles.tag} ${styles.legendHidden}`}>not shown</span> after the cut-off
      </p>
      <p className={styles.help}>
        Pick the graded observation in the Graded column. An observation printed as two sections
        has a toggle on both rows.
      </p>
      <SectionTimeline states={rowStates(example, graded, window)} graded={graded} onPick={setGraded} />
      <div className={styles.panes}>
        <div className={styles.pane} key={`scope-${graded}`}>
          <h4>
            What the judge grades <code>&lt;scope_item&gt;</code>
          </h4>
          <Prompt text={view.scopeItem} />
        </div>
        <div className={styles.pane} key={`evidence-${graded}-${window}`}>
          <h4>
            Background the judge reads <code>&lt;evidence&gt;</code>
          </h4>
          <Prompt text={evidence} />
        </div>
      </div>
    </div>
  );
}

const SCOPE_WINDOW_HELP = {
  single: 'The evidence is one line saying that the rest of the session is not shown.',
  cumulative:
    'The evidence is every turn before the graded one. This is the first turn, so it is one line saying so.',
  full: 'The scope item already holds the whole session, so the evidence is one line saying so.',
};

/** What the judge receives at the trace or session scope, for the turn's one scope item. */
export function ScopeExample({scope}) {
  const {scopeItem, evidence} = data.scopes[scope];
  const windows = Object.keys(evidence);
  const [window, setWindow] = useState(windows[windows.length - 1]);
  return (
    <div className={styles.explorer}>
      {windows.length > 1 && (
        <Choices
          label="Evidence window"
          options={windows.map((w) => [w, w])}
          value={window}
          onChange={setWindow}
        />
      )}
      <p className={styles.help}>{SCOPE_WINDOW_HELP[window]}</p>
      <div className={styles.panes}>
        <div className={styles.pane}>
          <h4>
            What the judge grades <code>&lt;scope_item&gt;</code>
          </h4>
          <Prompt text={scopeItem} />
        </div>
        <div className={styles.pane} key={`evidence-${scope}-${window}`}>
          <h4>
            Background the judge reads <code>&lt;evidence&gt;</code>
          </h4>
          <Prompt text={evidence[window]} />
        </div>
      </div>
    </div>
  );
}

/** One result for each observation that is not an EVALUATOR. */
export function ResultsTable() {
  return (
    <table>
      <thead>
        <tr>
          <th>Observation</th>
          <th>Type</th>
          <th>id</th>
          <th>Results</th>
        </tr>
      </thead>
      <tbody>
        {example.observations.map((o) => (
          <tr key={o.id}>
            <td>{o.name}</td>
            <td>
              <code>{o.type}</code>
            </td>
            <td>
              <code title={o.id}>{shortId(o.id)}</code>
            </td>
            <td>{o.graded ? '1' : 'none, because an EVALUATOR records a score about the app'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Tree({title, tree}) {
  const byId = Object.fromEntries(tree.observations.map((o) => [o.id, o]));
  return (
    <div className={styles.tree}>
      <h4>{title}</h4>
      <ul>
        {tree.observations.map((o) => (
          <li
            key={o.id}
            style={{paddingLeft: `${depthOf(o.id, byId) * 16}px`}}
            className={o.id === tree.dialogueObservation ? styles.dialogueRow : undefined}
          >
            <span className={styles.type}>{o.type}</span> <span className={styles.name}>{o.name}</span>
            {o.sections.map((section) => (
              <Kind key={section} title={section} />
            ))}
            {o.id === tree.dialogueObservation && <span className={styles.dialogueTag}>dialogue observation</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** The turn with its agent as the root, and the same turn under an empty web-request span. */
export function DialogueTrees() {
  const titles = {};
  for (const section of SECTIONS) (titles[section.owner] ??= []).push(section.title);
  const own = {
    dialogueObservation: example.dialogueObservation,
    observations: example.observations.map((o) => ({...o, sections: titles[o.id] ?? []})),
  };
  return (
    <div className={styles.trees}>
      <Tree title="The agent as the root" tree={own} />
      <Tree title="Behind FastAPI" tree={data.fastapi} />
    </div>
  );
}
