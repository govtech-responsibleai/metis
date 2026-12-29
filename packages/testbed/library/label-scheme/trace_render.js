// Displays the evidence windows of the label scheme pipeline: the Markdown that
// metis.core.trace_processing prints for the judge. The pipeline UI, the annotation
// server and every annotation kit use this one file, so they always lay the text out
// the same way.
//
// The text is a list of turns. Each "## Turn N" turn holds sections, and each section
// becomes one block: "### User message", "### Assistant reply", and one "####" section
// for every observation. The judged observation comes last, under its own
// "## Turn N: TYPE name (agent)" heading, so markJudgedBlock can find it as the last
// block.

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

// The block that a section heading starts, or null when the line is not a heading.
// The CSS classes are the ones the pages already define, keyed by what the block holds.
function traceSectionBlock(line) {
  if (/^### User message\b/.test(line)) return { type: 'user', label: 'User message' };
  if (/^### Assistant reply\b/.test(line)) return { type: 'assistant', label: 'Assistant reply' };
  var match = line.match(/^#### (Observation|Hand-off|Return) \(/);
  if (!match) return null;
  var kind = traceHeadingField(line, 'type'), name = traceHeadingField(line, 'name');
  if (match[1] === 'Hand-off') return { type: 'handoff', label: 'Hand-off to ' + name };
  if (match[1] === 'Return') return { type: 'handoff', label: 'Return from ' + name };
  var css = kind === 'GENERATION' ? 'model' : kind === 'TOOL' ? 'tool-call' : 'handoff';
  return { type: css, label: (kind + ' ' + name).trim() };
}

// Starts a new item: a "- " list line, a field of the judged observation, or a
// bracketed marker. Other lines continue the item above them, such as the indented
// lines of a value that runs over several lines.
function traceStartsItem(line) {
  return /^- /.test(line) || /^(Tools offered|Input:|Output:)/.test(line) || /^\[/.test(line);
}

function traceRenderItem(text) {
  if (text.length <= TRACE_LONG_ITEM_CHARS) return traceEscape(text);
  var cut = text.lastIndexOf(' ', TRACE_LONG_ITEM_CHARS);
  var breakAt = cut > TRACE_LONG_ITEM_CHARS / 2 ? cut : TRACE_LONG_ITEM_CHARS;
  return traceEscape(text.substring(0, breakAt))
    + '<details><summary> &#9656; expand</summary><span class="collapsed-content">'
    + traceEscape(text.substring(breakAt)) + '</span></details>';
}

function traceRenderBlock(block) {
  var items = [];
  block.lines.forEach(function(line) {
    if (!items.length || traceStartsItem(line)) items.push(line);
    else items[items.length - 1] += '\n' + line;
  });
  var body = items.filter(function(item) { return item.trim(); }).map(traceRenderItem).join('\n');
  // An observation with nothing to show only says so, so it starts folded away.
  var empty = /^\[This observation has nothing to show here\./.test(body);
  return '<div class="obs-block obs-block-' + block.type + (empty ? ' collapsed' : '') + '">'
    + '<span class="obs-block-label" onclick="this.parentElement.classList.toggle(\'collapsed\')">'
    + traceEscape(block.label) + '</span>'
    + '<div class="obs-block-content">' + body + '</div></div>';
}

// The blocks of one turn, in order. "### Observations" only groups the sections
// under it, so it starts no block of its own.
function traceTurnBlocks(lines) {
  var blocks = [], current = null;
  lines.forEach(function(line) {
    if (/^### Observations\s*$/.test(line)) return;
    var section = traceSectionBlock(line);
    if (section) {
      current = { type: section.type, label: section.label, lines: [] };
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

  return groups.map(function(group) {
    // "## Turn N: TYPE name (agent)" is the judged observation, which is one block.
    var judged = group.heading && group.heading.match(/^## (Turn \d+): (.*)$/);
    var blocks = judged
      ? [{ type: 'judged', label: judged[2], lines: group.lines }]
      : traceTurnBlocks(group.lines);
    var html = blocks.map(traceRenderBlock).join('');
    if (!group.heading) return html;
    var title = judged ? judged[1] : group.heading.replace(/^## /, '');
    return '<div class="turn-card"><span class="turn-heading">' + traceEscape(title)
      + '</span>' + html + '</div>';
  }).join('');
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

function toggleAllBlocks(expand) {
  document.querySelectorAll('.trace-render .obs-block').forEach(function(el) {
    if (expand) el.classList.remove('collapsed');
    else el.classList.add('collapsed');
  });
}
