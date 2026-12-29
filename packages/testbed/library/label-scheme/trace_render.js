// Displays the evidence windows of the label scheme pipeline: the Markdown that
// metis.core.trace_processing prints for the judge. The pipeline UI, the annotation
// server and every annotation kit use this one file, so they always lay the text out
// the same way.
//
// The text is a list of turns. Each "## Turn N" turn holds sections, and each section
// becomes one block: "### User message", "### Assistant reply", and one "####" section
// for every observation. The judged observation comes last, under its own
// "## Turn N: TYPE name (agent)" heading. It is shown inside the card of its turn, as
// the last block, so markJudgedBlock can find it.

var TRACE_LONG_ITEM_CHARS = 400;

function traceEscape(text) {
  var d = document.createElement('div');
  d.textContent = text;
  return d.innerHTML;
}

// A field such as type: "TOOL" from a section heading's list of fields.
function traceHeadingField(heading, field) {
  var match = heading.match(new RegExp(field + ': "([^"]*)"'));
  return match ? match[1] : '';
}

// The innermost agent in a heading's ancestors, such as "delegate-mc-review" from
// 'ancestors: root › AGENT "delegate-mc-review" › SPAN "select-review"'.
function traceHeadingAgent(heading) {
  var agents = heading.match(/AGENT "[^"]*"/g);
  return agents ? agents[agents.length - 1].slice(7, -1) : '';
}

// The block that a section heading starts, or null when the line is not a heading.
// The CSS class says what the block holds. The chip is the observation's type, or
// what the section is, and the name and agent follow it in the label.
function traceSectionBlock(line) {
  if (/^### User message\b/.test(line)) {
    return { type: 'user', chip: 'USER', name: 'User message', agent: '' };
  }
  if (/^### Assistant reply\b/.test(line)) {
    return { type: 'assistant', chip: 'REPLY', name: 'Assistant reply', agent: '' };
  }
  var match = line.match(/^#### (Observation|Hand-off|Return) \(/);
  if (!match) return null;
  var kind = traceHeadingField(line, 'type'), name = traceHeadingField(line, 'name');
  if (match[1] === 'Hand-off') return { type: 'handoff', chip: 'HAND-OFF', name: 'to ' + name, agent: '' };
  if (match[1] === 'Return') return { type: 'handoff', chip: 'RETURN', name: 'from ' + name, agent: '' };
  var css = kind === 'GENERATION' ? 'model' : kind === 'TOOL' ? 'tool-call' : 'handoff';
  return { type: css, chip: kind, name: name, agent: traceHeadingAgent(line) };
}

// The label of a block: a chip, the name, and the agent the observation ran in.
function traceBlockLabel(block) {
  if (!block.chip) return traceEscape(block.label);
  return '<span class="trace-chip trace-chip-' + block.chip.toLowerCase() + '">'
    + traceEscape(block.chip) + '</span> <span class="trace-obs-name">' + traceEscape(block.name)
    + '</span>' + (block.agent ? ' <span class="trace-obs-agent">in ' + traceEscape(block.agent) + '</span>' : '');
}

// Starts a new item: a "- " list line, a field of the judged observation, or a
// bracketed marker. Other lines continue the item above them, such as the indented
// lines of a value that runs over several lines.
function traceStartsItem(line) {
  return /^- /.test(line) || /^(Tools offered|Input:|Output:)/.test(line) || /^\[/.test(line);
}

// Long plain text starts folded after TRACE_LONG_ITEM_CHARS characters.
function traceFoldText(text) {
  if (text.length <= TRACE_LONG_ITEM_CHARS) return traceEscape(text);
  var cut = text.lastIndexOf(' ', TRACE_LONG_ITEM_CHARS);
  var breakAt = cut > TRACE_LONG_ITEM_CHARS / 2 ? cut : TRACE_LONG_ITEM_CHARS;
  return traceEscape(text.substring(0, breakAt))
    + '<details><summary> &#9656; expand</summary><span class="collapsed-content">'
    + traceEscape(text.substring(breakAt)) + '</span></details>';
}

// A string that holds JSON, such as a tool call's arguments, parsed; otherwise null.
function traceParseJsonText(text) {
  if (typeof text !== 'string' || !/^\s*[\[{]/.test(text)) return null;
  try {
    var value = JSON.parse(text);
    return value !== null && typeof value === 'object' ? value : null;
  } catch (e) {
    return null;
  }
}

// A JSON value as indented, coloured HTML. Strings that hold JSON are unpacked, and
// line breaks inside a string are shown as real line breaks, so a system prompt or
// a status message reads as text. This changes only the display: the judge receives
// the compact text.
function traceJsonHtml(value, indent) {
  var pad = new Array(indent + 1).join('  ');
  var inner = pad + '  ';
  if (value === null || typeof value === 'boolean') {
    return '<span class="tj-literal">' + String(value) + '</span>';
  }
  if (typeof value === 'number') return '<span class="tj-number">' + value + '</span>';
  if (typeof value === 'string') {
    var nested = traceParseJsonText(value);
    if (nested) return traceJsonHtml(nested, indent);
    var text = traceEscape(JSON.stringify(value).slice(1, -1)).replace(/\\n/g, '\n' + inner);
    return '<span class="tj-string">"' + text + '"</span>';
  }
  if (Array.isArray(value)) {
    if (!value.length) return '[]';
    return '[\n' + value.map(function(item) {
      return inner + traceJsonHtml(item, indent + 1);
    }).join(',\n') + '\n' + pad + ']';
  }
  var keys = Object.keys(value);
  if (!keys.length) return '{}';
  return '{\n' + keys.map(function(key) {
    return inner + '<span class="tj-key">' + traceEscape(JSON.stringify(key)) + '</span>: '
      + traceJsonHtml(value[key], indent + 1);
  }).join(',\n') + '\n' + pad + '}';
}

// Splits an item into its label and its value, such as "Input" and the JSON after it,
// or "Model (agent-turn) called route_rag" and the call's arguments. Returns null
// when the item has no label, such as a bracketed marker.
function traceSplitItem(text) {
  var match = text.match(/^(?:- )?([A-Za-z][\w .,()'-]{0,80}?): ?([\s\S]*)$/);
  if (!match) return null;
  return { label: match[1], value: match[2] };
}

function traceRenderValue(value) {
  var json = traceParseJsonText(value.trim());
  if (json) return '<pre class="trace-json">' + traceJsonHtml(json, 0) + '</pre>';
  // The tools under "Tools offered" are indented "- name: description" lines.
  return traceFoldText(value).replace(/^(\s*- )([\w-]+):/gm, '$1<strong>$2</strong>:');
}

function traceRenderItem(text) {
  if (/^\[/.test(text)) return '<div class="trace-marker">' + traceEscape(text) + '</div>';
  var parts = traceSplitItem(text);
  if (!parts) return '<div class="trace-item">' + traceFoldText(text) + '</div>';
  return '<div class="trace-item"><div class="trace-item-label">' + traceEscape(parts.label)
    + '</div><div class="trace-item-value">' + traceRenderValue(parts.value) + '</div></div>';
}

function traceRenderBlock(block) {
  traceAddStyles();
  var items = [];
  block.lines.forEach(function(line) {
    if (!items.length || traceStartsItem(line)) items.push(line);
    else items[items.length - 1] += '\n' + line;
  });
  var kept = items.filter(function(item) { return item.trim(); });
  // An observation with nothing to show only says so, so it starts folded away.
  var empty = kept.length === 1 && /^\[This observation has nothing to show here\./.test(kept[0]);
  return '<div class="obs-block obs-block-' + block.type + (empty ? ' collapsed' : '') + '"'
    + (block.domId ? ' id="' + block.domId + '"' : '') + '>'
    + '<span class="obs-block-label" onclick="this.parentElement.classList.toggle(\'collapsed\')">'
    + traceBlockLabel(block) + '</span>'
    + '<div class="obs-block-content">' + kept.map(traceRenderItem).join('') + '</div></div>';
}

// The layout styles of the items, the JSON and the section headers. They live here,
// not in each page, so every screen and kit gets them. The colours are mid-tones
// and tints, so they read on the light pages and on the dark annotation server.
var TRACE_STYLES = [
  '.trace-render .turn-card { margin-bottom: 1.25rem; }',
  '.trace-render .turn-heading { font-size: 0.9375rem; padding: 0.375rem 0.625rem; margin-bottom: 0.625rem;'
    + ' background: rgba(127,127,127,0.18); border-radius: 6px; cursor: pointer; user-select: none; }',
  '.trace-render .turn-heading::before { content: "\\25BE  "; font-size: 0.75rem; }',
  '.trace-render .turn-folded .turn-heading::before { content: "\\25B8  "; }',
  '.trace-render .turn-folded .turn-heading { margin-bottom: 0; }',
  '.trace-render .turn-folded > .obs-block { display: none; }',
  '.trace-render .turn-summary { font-weight: 400; font-size: 0.75rem; opacity: 0.75; margin-left: 0.625rem; }',
  '.trace-render .trace-chip { display: inline-block; padding: 0.05rem 0.375rem; border-radius: 4px;'
    + ' font-size: 0.625rem; letter-spacing: 0.06em; border: 1px solid currentColor; }',
  '.trace-render .trace-chip-generation { color: #8b5cf6; }',
  '.trace-render .trace-chip-tool { color: #d97706; }',
  '.trace-render .trace-chip-span, .trace-render .trace-chip-event { color: #6b7280; }',
  '.trace-render .trace-chip-agent, .trace-render .trace-chip-hand-off,'
    + ' .trace-render .trace-chip-return { color: #0891b2; }',
  '.trace-render .trace-chip-user, .trace-render .trace-chip-reply { color: #2563eb; }',
  '.trace-render .trace-obs-name { text-transform: none; letter-spacing: normal; }',
  '.trace-render .trace-obs-agent { text-transform: none; letter-spacing: normal; font-weight: 400; opacity: 0.7; }',
  '.trace-render .obs-block { margin-bottom: 0.75rem; white-space: normal; overflow: hidden; }',
  '.trace-render .obs-block-label { display: block; opacity: 1; margin: -0.625rem -0.75rem 0.5rem;'
    + ' padding: 0.375rem 0.75rem; background: rgba(127,127,127,0.14);'
    + ' border-bottom: 1px solid rgba(127,127,127,0.2); }',
  '.trace-render .obs-block.collapsed .obs-block-label { margin-bottom: -0.625rem; border-bottom: none; }',
  '.trace-render .trace-item { margin: 0.5rem 0; white-space: pre-wrap; }',
  '.trace-render .trace-item:first-child { margin-top: 0; }',
  '.trace-render .trace-item-label { font-weight: 700; font-size: 0.75rem; margin-bottom: 0.125rem; }',
  '.trace-render .trace-marker { margin: 0.375rem 0; font-style: italic; opacity: 0.75; white-space: pre-wrap; }',
  '.trace-render .trace-json { margin: 0.25rem 0 0; padding: 0.5rem 0.625rem; max-height: 22rem; overflow: auto;'
    + ' white-space: pre-wrap; word-break: break-word; font-size: 0.75rem; line-height: 1.5;'
    + ' font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-weight: 400;'
    + ' background: rgba(127,127,127,0.08); border: 1px solid rgba(127,127,127,0.2); border-radius: 6px; }',
  '.trace-render .tj-key { color: #8b5cf6; font-weight: 600; }',
  '.trace-render .tj-string { color: #16a34a; }',
  '.trace-render .tj-number { color: #d97706; }',
  '.trace-render .tj-literal { color: #3b82f6; }',
  // The outline sits beside the evidence and stays in view while it scrolls.
  '.trace-render .trace-layout { display: flex; gap: 0.75rem; align-items: flex-start; }',
  '.trace-render .trace-main { flex: 1; min-width: 0; }',
  '.trace-render .trace-outline { flex: 0 0 13rem; position: sticky; top: 0; max-height: 85vh; overflow: auto;'
    + ' white-space: normal; font-size: 0.6875rem; line-height: 1.35; padding: 0.375rem;'
    + ' background: rgba(127,127,127,0.08); border: 1px solid rgba(127,127,127,0.2); border-radius: 6px; }',
  '.trace-render .trace-outline.outline-folded { flex-basis: auto; }',
  '.trace-render .outline-folded .outline-body { display: none; }',
  '.trace-render .outline-header { font-weight: 700; cursor: pointer; user-select: none; margin-bottom: 0.25rem; }',
  '.trace-render .outline-header::before { content: "\\25BE  "; }',
  '.trace-render .outline-folded .outline-header::before { content: "\\25B8  "; }',
  '.trace-render .outline-turn { font-weight: 700; margin-top: 0.375rem; cursor: pointer; }',
  '.trace-render .outline-entry { padding: 0.125rem 0 0.125rem 0.5rem; cursor: pointer;'
    + ' white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }',
  '.trace-render .outline-turn:hover, .trace-render .outline-entry:hover { background: rgba(127,127,127,0.18); }',
  '.trace-render .outline-entry .trace-chip { font-size: 0.5625rem; padding: 0 0.25rem; }',
  '.trace-render .outline-judged { color: #ea580c; font-weight: 700; }',
  '.trace-render .trace-flash { outline: 2px solid #ea580c; outline-offset: 2px; }'
].join('\n');

function traceAddStyles() {
  if (document.getElementById('trace-render-styles')) return;
  var style = document.createElement('style');
  style.id = 'trace-render-styles';
  style.textContent = TRACE_STYLES;
  // Added last, so these rules win over the page's own trace styles.
  document.head.appendChild(style);
}

// The blocks of one turn, in order. "### Observations" only groups the sections
// under it, so it starts no block of its own.
function traceTurnBlocks(lines) {
  var blocks = [], current = null;
  lines.forEach(function(line) {
    if (/^### Observations\s*$/.test(line)) return;
    var section = traceSectionBlock(line);
    if (section) {
      current = { type: section.type, chip: section.chip, name: section.name,
        agent: section.agent, lines: [] };
      blocks.push(current);
    } else if (current) {
      current.lines.push(line);
    } else if (line.trim()) {
      current = { type: 'default', label: 'Note', lines: [line] };
      blocks.push(current);
    }
  });
  return blocks;
}

function renderTraceText(text) {
  if (!text) return '';
  var groups = [], current = { heading: null, lines: [] };
  text.split('\n').forEach(function(line) {
    if (/^## Turn \d+/.test(line)) {
      if (current.heading || current.lines.length) groups.push(current);
      current = { heading: line, lines: [] };
    } else {
      current.lines.push(line);
    }
  });
  groups.push(current);

  // The judged observation's "## Turn N: …" heading names the same turn as the
  // "## Turn N" before it in a cumulative window. Its block joins that turn's card,
  // so each turn appears once.
  var cards = [];
  groups.forEach(function(group) {
    var judged = group.heading && group.heading.match(/^## (Turn \d+): (.*)$/);
    var blocks;
    if (judged) {
      var parts = judged[2].match(/^(\S+) (\S+)(?: \((.*)\))?$/);
      blocks = [parts
        ? { type: 'judged', chip: parts[1], name: parts[2], agent: parts[3] || '', lines: group.lines }
        : { type: 'judged', label: judged[2], lines: group.lines }];
    } else {
      blocks = traceTurnBlocks(group.lines);
    }
    var title = !group.heading ? null : judged ? judged[1] : group.heading.replace(/^## /, '');
    var userLine = group.lines.filter(function(line) { return /^- User: /.test(line); })[0];
    var last = cards[cards.length - 1];
    if (judged && last && last.title === title) {
      last.blocks = last.blocks.concat(blocks);
    } else {
      cards.push({ title: title, blocks: blocks, user: userLine ? userLine.slice(8) : '' });
    }
  });
  // Every card and block gets an id that is unique on the page, so the
  // outline can jump to it. Ids only need to differ, so a counter is enough.
  cards.forEach(function(card) {
    card.domId = 'trace-n' + (++traceIdCounter);
    card.blocks.forEach(function(block) { block.domId = 'trace-n' + (++traceIdCounter); });
  });
  var main = cards.map(function(card) {
    var html = card.blocks.map(traceRenderBlock).join('');
    if (!card.title) return html;
    var count = card.blocks.filter(function(block) {
      return block.type !== 'user' && block.type !== 'assistant' && block.type !== 'default';
    }).length;
    var summary = count + (count === 1 ? ' observation' : ' observations');
    // A bracketed marker, such as "[unreadable: …]", is not worth a preview.
    if (card.user && !/^\[/.test(card.user)) {
      var preview = card.user.length > 90 ? card.user.slice(0, 90).replace(/\s+\S*$/, '') + '…' : card.user;
      summary += ' · User: ' + preview;
    }
    // Clicking the heading folds the turn down to this one line.
    return '<div class="turn-card" id="' + card.domId + '"><span class="turn-heading" title="Click to fold or unfold this turn"'
      + ' onclick="this.parentElement.classList.toggle(\'turn-folded\')">'
      + traceEscape(card.title) + '<span class="turn-summary">' + traceEscape(summary) + '</span>'
      + '</span>' + html + '</div>';
  }).join('');
  var blockCount = cards.reduce(function(n, card) { return n + card.blocks.length; }, 0);
  // A short window is easy to read whole, so only longer ones get an outline.
  if (blockCount < TRACE_OUTLINE_MIN_BLOCKS) return main;
  return '<div class="trace-layout">' + traceOutlineHtml(cards)
    + '<div class="trace-main">' + main + '</div></div>';
}

var traceIdCounter = 0;
var TRACE_OUTLINE_MIN_BLOCKS = 4;

// The outline beside the evidence, like a minimap. It lists every turn and
// its observations, and clicking an entry jumps to that place. Its entries
// must not use the obs-block class, because markJudgedBlock looks for the
// last element with that class.
function traceOutlineHtml(cards) {
  var rows = cards.map(function(card) {
    var html = '';
    if (card.title) {
      html += '<div class="outline-turn" onclick="traceGoTo(\'' + card.domId + '\')">'
        + traceEscape(card.title) + '</div>';
    }
    card.blocks.forEach(function(block) {
      var judged = block.type === 'judged';
      var name = block.chip ? block.name : (block.label || '');
      var chip = block.chip
        ? '<span class="trace-chip trace-chip-' + block.chip.toLowerCase() + '">' + traceEscape(block.chip) + '</span> '
        : '';
      html += '<div class="outline-entry' + (judged ? ' outline-judged' : '') + '"'
        + ' title="' + traceEscape(name + (block.agent ? ' in ' + block.agent : '')) + '"'
        + ' onclick="traceGoTo(\'' + block.domId + '\')">'
        + (judged ? '\u2605 ' : '') + chip + traceEscape(name) + '</div>';
    });
    return html;
  }).join('');
  return '<nav class="trace-outline">'
    + '<div class="outline-header" title="Click to fold or unfold the outline"'
    + ' onclick="this.parentElement.classList.toggle(\'outline-folded\')">Outline</div>'
    + '<div class="outline-body">' + rows + '</div></nav>';
}

// Jumps to a turn or an observation. It unfolds the turn and the observation
// first, because a folded target would scroll to a place that shows nothing.
function traceGoTo(id) {
  var el = document.getElementById(id);
  if (!el) return;
  var card = el.closest('.turn-card');
  if (card) card.classList.remove('turn-folded');
  el.classList.remove('collapsed');
  el.scrollIntoView({ block: 'start', behavior: 'smooth' });
  el.classList.add('trace-flash');
  setTimeout(function() { el.classList.remove('trace-flash'); }, 1200);
}

// Folds or unfolds every turn on the page.
function toggleAllTurns(fold) {
  document.querySelectorAll('.trace-render .turn-card').forEach(function(el) {
    if (fold) el.classList.add('turn-folded');
    else el.classList.remove('turn-folded');
  });
}

// Marks the last block in the container as the observation being judged, and scrolls
// to it. The evidence window ends with the judged observation, so the last block is
// always the right one.
function markJudgedBlock(container) {
  var blocks = container.querySelectorAll('.obs-block');
  if (!blocks.length) return;
  var target = blocks[blocks.length - 1];
  target.classList.remove('collapsed');
  target.style.borderLeft = '4px solid #ea580c';
  target.style.background = '#fff7ed';
  target.style.boxShadow = 'inset 0 0 0 1px rgba(234, 88, 12, 0.3)';
  target.style.borderRadius = '8px';
  var tag = document.createElement('span');
  tag.textContent = '\u2b50 YOU ARE JUDGING THIS OBSERVATION \u2b50';
  tag.style.cssText = 'font-size:0.75rem;font-weight:700;color:#ea580c;background:#ffedd5;'
    + 'padding:0.25rem 0.5rem;border-radius:4px;margin-left:0.5rem;border:1px solid #ea580c';
  var label = target.querySelector('.obs-block-label');
  if (label) label.appendChild(tag);
  target.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

// Expands or collapses every block. Expanding also unfolds every turn, so nothing
// stays hidden.
function toggleAllBlocks(expand) {
  if (expand) toggleAllTurns(false);
  document.querySelectorAll('.trace-render .obs-block').forEach(function(el) {
    if (expand) el.classList.remove('collapsed');
    else el.classList.add('collapsed');
  });
}
