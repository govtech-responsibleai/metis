// Builds the answer sheet that the index page exports as a CSV file.
//
// Answers are kept in localStorage as the annotator clicks. The page that
// includes this script defines KIT_NAME, KIT_VERSION, STORE_PREFIX, SCHEMES
// and ALL_TIDS.

var LAST_SAVE_KEY = STORE_PREFIX + ':last-export';

function storedValue(tid, field) {
  return localStorage.getItem(STORE_PREFIX + ':' + tid + ':' + field);
}

function countAnswers() {
  var n = 0;
  ALL_TIDS.forEach(function(tid) {
    SCHEMES.forEach(function(s) { if (storedValue(tid, s)) n++; });
  });
  return n;
}

function escapeCSVField(val) {
  if (!val) return '';
  if (val.indexOf(',') >= 0 || val.indexOf('"') >= 0 || val.indexOf('\n') >= 0)
    return '"' + val.replace(/"/g, '""') + '"';
  return val;
}

// The whole answer sheet, one row per sample. Import CSV reads the same
// layout, and so does analyse.py.
function buildAnswerCSV() {
  var header = ['sample_id', 'annotator', 'kit_version']
    .concat(SCHEMES.map(function(s) { return 'verdict_' + s; }))
    .concat(['skipped', 'comment']);
  var rows = [header.join(',')];
  ALL_TIDS.forEach(function(tid) {
    var row = [tid, KIT_NAME, KIT_VERSION];
    SCHEMES.forEach(function(s) { row.push(storedValue(tid, s) || ''); });
    row.push(storedValue(tid, 'skipped') ? 'true' : '');
    row.push(escapeCSVField(storedValue(tid, 'comment') || ''));
    rows.push(row.join(','));
  });
  return rows.join('\n') + '\n';
}

function recordBackup() {
  localStorage.setItem(LAST_SAVE_KEY, JSON.stringify({at: Date.now(), answers: countAnswers()}));
}
