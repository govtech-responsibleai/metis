import {useState} from 'react';
import data from '@site/src/data/judge-session.json';
import {
  allTurns,
  bracketGaps,
  bracketHolders,
  bracketSegments,
  choiceLabel,
  displayTime,
  explorerStates,
  partTags,
  turnRows,
} from './model';
import styles from './styles.module.css';

// The page "How the judge reads a session". Every text here comes from judge-session.json,
// which generate_judge_docs.py writes from the renderers' real output.

const example = data.example;
const SECTIONS = example.sections;
const OBSERVATIONS = Object.fromEntries(example.observations.map((o) => [o.id, o]));
const PARTS = partTags(SECTIONS);
const ROW_HEIGHT = 46;
const BRACKET_STEP = 16;

const KIND = {
  'User message': 'dialogue',
  'Assistant reply': 'dialogue',
  'Hand-off': 'handoff',
  Return: 'return',
  Observation: 'observation',
};
// The tags name the part of the prompt that a row is sent in.
const STATE_LABEL = {graded: '<scope_item>', evidence: '<evidence>', not_shown: 'not sent'};

// What happens to a whole earlier turn, said on its own row so that it can't be missed.
const EARLIER_WHERE = {
  evidence: (n) => `All ${n} sections go into <evidence>, before the graded turn.`,
  not_shown: () => 'Left out: the judge does not see it.',
  graded: (n) => `All ${n} sections are part of <scope_item>.`,
};
const WINDOW_HELP = {
  single:
    'The judge sees only the graded observation. The evidence is one line saying that the rest of the session is not shown.',
  cumulative:
    'The judge also sees every earlier turn, then this turn up to the graded observation, then the observations that ran inside it, such as an agent’s model calls and tool calls. Nothing else after the graded observation starts is shown.',
};

const HIDDEN_LEGEND = {
  single: 'everything else',
  cumulative: 'a later turn, or a row printed after the graded observation starts that did not run inside it',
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

// Each turn is drawn as its own block, with its own brackets, times and part tags.
const TURNS = allTurns(example).map((turn) => {
  const observations = Object.fromEntries(turn.observations.map((o) => [o.id, o]));
  return {
    ...turn,
    byId: observations,
    start: Math.min(...turn.observations.map((o) => Date.parse(o.startTime))),
    parts: partTags(turn.sections),
    holders: bracketHolders(turn.sections),
  };
});
const LAST_TURN = TURNS[TURNS.length - 1];
const GUTTER = Math.max(...TURNS.map((turn) => turn.holders.length)) * BRACKET_STEP + 8;
const TAG_HEADING = 'Sent to the judge in';

function Brackets({turn}) {
  return (
    <svg className={styles.brackets} width={GUTTER} height={turn.sections.length * ROW_HEIGHT} aria-hidden="true">
      {turn.holders.flatMap((id, column) => {
        const x = 4 + column * BRACKET_STEP;
        const middle = (row) => row * ROW_HEIGHT + ROW_HEIGHT / 2;
        const pair = pairKindIn(turn, id);
        const line = `${styles.bracket} ${pair ? styles[`${pair}Line`] : ''}`;
        const label = `${turn.byId[id].type} ${turn.byId[id].name}`;
        const runs = bracketSegments(turn.sections, id).map(([first, last]) => (
          <path key={`${id}-${first}`} d={`M ${x + 8} ${middle(first)} H ${x} V ${middle(last)} H ${x + 8}`} className={line}>
            <title>{`Inside ${label}`}</title>
          </path>
        ));
        // A dotted line joins the runs of one bracket across the rows that ran beside it.
        const gaps = bracketGaps(turn.sections, id).map(([last, first]) => (
          <path key={`${id}-gap-${last}`} d={`M ${x} ${middle(last)} V ${middle(first)}`} className={`${line} ${styles.gap}`}>
            <title>{`Still ${label}: the rows beside this line ran outside it`}</title>
          </path>
        ));
        return [...runs, ...gaps];
      })}
    </svg>
  );
}

// The pair colour of an observation within one turn, as pairKind gives it for turn 2.
function pairKindIn(turn, id) {
  if (id === turn.dialogueObservation) return 'dialogue';
  return turn.sections.some((s) => s.owner === id && s.title === 'Hand-off') ? 'handoff' : null;
}

/**
 * One row for a whole turn. With `onToggle`, its first cell opens or folds the turn's sections,
 * unless `locked`, which keeps open the turn that holds the graded observation. With `onPick`,
 * its first cell picks the turn as the graded one.
 */
function TurnRow({turn, state, open, onToggle, locked, picked, onPick}) {
  const count = turn.sections.length;
  let where = `${count} sections, not drawn here.`;
  if (open) where = `The ${count} sections below make up turn ${turn.number}.`;
  else if (state) where = EARLIER_WHERE[state](count);
  return (
    <div className={`${styles.row} ${styles.turnRow} ${state && !open ? styles[state] : ''}`}>
      {(onToggle || onPick) && (
        <span className={styles.pickCell}>
          {onToggle && (
            <button
              type="button"
              className={styles.fold}
              aria-expanded={open}
              aria-label={`${open ? 'Fold' : 'Open'} turn ${turn.number}`}
              title={
                locked
                  ? `Turn ${turn.number} holds the graded observation, so it stays open`
                  : `${open ? 'Fold' : 'Open'} turn ${turn.number}`
              }
              disabled={locked}
              onClick={onToggle}
            >
              {open ? '▾' : '▸'}
            </button>
          )}
          {onPick && (
            <button
              type="button"
              className={styles.pick}
              aria-pressed={picked}
              aria-label={`Grade turn ${turn.number}`}
              title={`Grade turn ${turn.number}`}
              onClick={onPick}
            />
          )}
        </span>
      )}
      <span className={styles.time}>Turn {turn.number}</span>
      <span className={styles.what}>
        <span className={`${styles.kind} ${styles.earlier}`}>Whole turn</span>
        <span className={styles.earlierText}>
          <span className={styles.earlierWhere}>{where}</span>
          <span className={styles.preview} title={turn.userMessage}>
            User: {turn.userMessage}
          </span>
        </span>
      </span>
      {state && !open && <span className={styles.tag}>{STATE_LABEL[state]}</span>}
    </div>
  );
}

/**
 * The session as one row for each turn. At the trace and session scopes a scope item is a
 * whole turn or the whole session, so the timeline shows turns, not sections. With `onPick`,
 * each turn can be picked as the graded one.
 */
function TurnTimeline({window, gradedTurn, onPick}) {
  return (
    <div className={styles.timelineScroll}>
      <div
        className={`${styles.timeline} ${onPick ? styles.pickable : ''}`}
        style={{'--gutter': '0px', '--row': `${ROW_HEIGHT}px`}}
      >
        <div className={`${styles.row} ${styles.header}`} aria-hidden="true">
          {onPick && <span className={styles.pickCell}>Graded</span>}
          <span className={styles.time}>Turn</span>
          <span className={styles.what}>What</span>
          <span className={styles.tagHeading}>{TAG_HEADING}</span>
        </div>
        {turnRows(example, window, gradedTurn).map((turn) => (
          <TurnRow
            key={turn.number}
            turn={turn}
            state={turn.state}
            picked={turn.number === gradedTurn}
            onPick={onPick && (() => onPick(turn.number))}
          />
        ))}
      </div>
    </div>
  );
}

/** One turn's sections as rows in clock order, with brackets for what they ran inside. */
function TurnSections({turn, states, graded, onPick}) {
  return (
    <div className={styles.block}>
      <Brackets turn={turn} />
      {turn.sections.map((section, index) => {
        const o = turn.byId[section.owner];
        const state = states?.[index];
        const part = turn.parts[index];
        return (
          <div key={index} className={`${styles.row} ${state ? styles[state] : ''}`}>
            {onPick && (
              <span className={styles.pickCell}>
                <button
                  type="button"
                  className={styles.pick}
                  aria-pressed={o.id === graded}
                  aria-label={`Grade ${choiceLabel(o)} in turn ${turn.number}`}
                  title={`Grade ${choiceLabel(o)} in turn ${turn.number}`}
                  onClick={() => onPick(o.id)}
                />
              </span>
            )}
            <span className={styles.time}>{displayTime(section, turn.byId, turn.start)}</span>
            <span className={styles.what} style={{paddingLeft: `${depthOf(o.id, turn.byId) * 12}px`}}>
              <Kind title={section.title} />
              <span className={styles.type}>{o.type}</span>
              <span className={styles.name}>{o.name}</span>
              <code className={styles.id} title={o.id}>
                {shortId(o.id)}
              </code>
              {part && (
                <span className={styles.part}>
                  part {part.part} of {part.parts}
                </span>
              )}
              <span className={styles.preview}>{section.preview}</span>
            </span>
            {state && <span className={styles.tag}>{STATE_LABEL[state]}</span>}
          </div>
        );
      })}
    </div>
  );
}

/**
 * The turns of the session in order. A turn in `open` shows its sections as rows in clock
 * order, and any other turn is one folded row. By default only the last turn is open.
 */
// `states` holds each turn's section states, keyed by turn number. With `onPick`, the timeline
// gets a Graded column: each section row has a toggle that picks its observation. With
// `onToggle`, each turn's row has a button that opens or folds it, except that the turn holding
// the graded observation can't be folded. Both sections of a pair share one observation, so
// picking either marks both.
export function SectionTimeline({states, graded, onPick, open = [LAST_TURN.number], onToggle}) {
  return (
    <div className={styles.timelineScroll}>
      <div
        className={`${styles.timeline} ${onPick ? styles.pickable : ''}`}
        style={{'--gutter': `${GUTTER}px`, '--row': `${ROW_HEIGHT}px`}}
      >
        <div className={`${styles.row} ${styles.header}`} aria-hidden="true">
          {onPick && <span className={styles.pickCell}>Graded</span>}
          <span className={styles.time}>Time</span>
          <span className={styles.what}>Section</span>
          {states && <span className={styles.tagHeading}>{TAG_HEADING}</span>}
        </div>
        {TURNS.map((turn) => {
          const isOpen = open.includes(turn.number);
          const turnStates = states?.[turn.number];
          return (
            <div key={turn.number} className={`${styles.turnGroup} ${isOpen ? styles.turnGroupOpen : ''}`}>
              <TurnRow
                turn={turn}
                state={turnStates?.[0]}
                open={isOpen}
                onToggle={onToggle && (() => onToggle(turn.number))}
                locked={Boolean(turn.graded[graded])}
              />
              {isOpen && <TurnSections turn={turn} states={turnStates} graded={graded} onPick={onPick} />}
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

// The explorer starts on the Hand-off of the last turn, which shows the most at once.
const DEFAULT_GRADED =
  LAST_TURN.sections.find((s) => s.title === 'Hand-off' && LAST_TURN.graded[s.owner])?.owner ??
  Object.keys(LAST_TURN.graded)[0];
const turnHolding = (id) => TURNS.find((turn) => turn.graded[id]);

/** Pick the graded observation and the evidence window, and see what the judge receives. */
export function JudgeExplorer() {
  const [graded, setGraded] = useState(DEFAULT_GRADED);
  const [window, setWindow] = useState('cumulative');
  const [open, setOpen] = useState([LAST_TURN.number]);
  const view = turnHolding(graded).graded[graded];
  const evidence = window === 'single' ? example.singleEvidence : view.evidence;
  const toggle = (number) =>
    setOpen(open.includes(number) ? open.filter((n) => n !== number) : [...open, number]);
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
        <span className={`${styles.tag} ${styles.legendGraded}`}>{STATE_LABEL.graded}</span> the graded observation
        <span className={`${styles.tag} ${styles.legendEvidence}`}>{STATE_LABEL.evidence}</span> the context the judge reads
        <span className={`${styles.tag} ${styles.legendHidden}`}>{STATE_LABEL.not_shown}</span> {HIDDEN_LEGEND[window]}
      </p>
      <p className={styles.help}>
        Pick the graded observation in the Graded column. An observation printed as two sections
        has a toggle on both rows. Turn 1 starts folded: open it with ▸ to grade one of its
        observations. Any turn can be folded with ▾, except the one that holds the graded
        observation.
      </p>
      <SectionTimeline
        states={explorerStates(example, graded, window)}
        graded={graded}
        onPick={setGraded}
        open={open}
        onToggle={toggle}
      />
      <Panes scopeItem={view.scopeItem} evidence={evidence} evidenceKey={`${graded}-${window}`} />
    </div>
  );
}

function Panes({scopeItem, evidence, evidenceKey}) {
  return (
    <div className={styles.panes}>
      <div className={styles.pane}>
        <h4>
          What the judge grades <code>&lt;scope_item&gt;</code>
        </h4>
        <Prompt text={scopeItem} />
      </div>
      <div className={styles.pane} key={`evidence-${evidenceKey}`}>
        <h4>
          What the judge reads as context <code>&lt;evidence&gt;</code>
        </h4>
        <Prompt text={evidence} />
      </div>
    </div>
  );
}

const SCOPE_WINDOW_HELP = {
  single: 'The evidence is one line saying that the rest of the session is not shown.',
  cumulative:
    'The evidence is every turn before the graded one, in full. A turn after it is never shown.',
  full: 'The scope item is the whole session, both turns, so the evidence is one line saying so.',
};

/**
 * What the judge receives at the trace scope, for the turn picked in the Graded column, or at
 * the session scope, for its one scope item.
 */
export function ScopeExample({scope}) {
  const {items} = data.scopes[scope];
  const [turn, setTurn] = useState(items[items.length - 1].turn);
  const item = items.find((i) => i.turn === turn);
  const windows = Object.keys(item.evidence);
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
      {items.length > 1 && <p className={styles.help}>Pick the graded turn in the Graded column.</p>}
      <TurnTimeline window={window} gradedTurn={turn} onPick={items.length > 1 ? setTurn : undefined} />
      <Panes scopeItem={item.scopeItem} evidence={item.evidence[window]} evidenceKey={`${scope}-${turn}-${window}`} />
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
