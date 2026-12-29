// Keeps an annotator's answers in a CSV file on their computer, so the file
// is up to date after every answer and can be sent at any time.
//
// A page opened from disk can write to a file only after the person picks
// it, so the kit asks once and keeps the file's handle in IndexedDB, where
// every page of the kit can find it. Chrome asks again for permission at the
// start of each sitting. The answers also stay in localStorage, so nothing
// is lost while saving is paused.
//
// The page that includes this script defines KIT_NAME, KIT_VERSION,
// STORE_PREFIX, SCHEMES, ALL_TIDS and EXPORT_NAME, and has an element with
// the id "answer-file-status".

var ANSWER_DB_NAME = 'metis-annotation-kit';
var ANSWER_STORE = 'answer-files';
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

// The whole answer sheet, one row per sample. Export CSV and the save file
// use the same sheet, so either one can be imported or analysed.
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

function openAnswerDB() {
  return new Promise(function(resolve, reject) {
    var req = indexedDB.open(ANSWER_DB_NAME, 1);
    req.onupgradeneeded = function() { req.result.createObjectStore(ANSWER_STORE); };
    req.onsuccess = function() { resolve(req.result); };
    req.onerror = function() { reject(req.error); };
  });
}

function answerFileHandle(handle) {
  return openAnswerDB().then(function(db) {
    return new Promise(function(resolve, reject) {
      var tx = db.transaction(ANSWER_STORE, handle ? 'readwrite' : 'readonly');
      var store = tx.objectStore(ANSWER_STORE);
      var req = handle ? store.put(handle, STORE_PREFIX) : store.get(STORE_PREFIX);
      req.onsuccess = function() { resolve(handle || req.result || null); };
      req.onerror = function() { reject(req.error); };
    });
  });
}

function showAnswerFileStatus(state, detail) {
  var el = document.getElementById('answer-file-status');
  if (!el) return;
  var button = function(label) {
    return ' <button class="answer-file-btn" onclick="chooseOrAllowAnswerFile()">' + label + '</button>';
  };
  el.className = 'answer-file-status ' + state;
  if (state === 'saved') {
    el.textContent = 'Saved to ' + detail + ' at ' + new Date().toLocaleTimeString() + '.';
  } else if (state === 'none') {
    el.innerHTML = 'Your answers are not being saved to a file yet.' + button('Choose a save file');
  } else if (state === 'paused') {
    el.innerHTML = 'Saving to your file is paused until you allow it.' + button('Allow saving');
  } else if (state === 'unsupported') {
    el.textContent = 'This browser cannot save to a file. Use Google Chrome, or click '
      + 'Export CSV on the index page at the end of every sitting.';
  } else {
    el.innerHTML = 'Saving to your file failed: ' + detail + '.' + button('Choose a save file');
  }
}

// Writes the sheet to the chosen file. Chrome shows its permission prompt
// only in response to a click, so a call that is not from a click shows the
// "Allow saving" button instead of asking.
function writeAnswerFile(fromClick) {
  if (!window.showSaveFilePicker) { showAnswerFileStatus('unsupported'); return Promise.resolve(); }
  return answerFileHandle().then(function(handle) {
    if (!handle) { showAnswerFileStatus('none'); return; }
    return handle.queryPermission({mode: 'readwrite'}).then(function(perm) {
      if (perm === 'granted' || !fromClick) return perm;
      return handle.requestPermission({mode: 'readwrite'});
    }).then(function(perm) {
      if (perm !== 'granted') { showAnswerFileStatus('paused'); return; }
      return handle.createWritable().then(function(w) {
        return w.write(buildAnswerCSV()).then(function() { return w.close(); });
      }).then(function() {
        recordBackup();
        showAnswerFileStatus('saved', handle.name);
        if (typeof updateSaveNote === 'function') updateSaveNote();
      });
    });
  });
}

// One write at a time, in the order of the answers, so a slow write never
// overwrites a newer sheet.
var answerFileQueue = Promise.resolve();
function saveAnswerFile(fromClick) {
  answerFileQueue = answerFileQueue
    .then(function() { return writeAnswerFile(fromClick); })
    .catch(function(err) { showAnswerFileStatus('error', err && err.message ? err.message : String(err)); });
}

function chooseOrAllowAnswerFile() {
  answerFileHandle().then(function(handle) {
    if (handle) { saveAnswerFile(true); return; }
    return window.showSaveFilePicker({
      suggestedName: EXPORT_NAME,
      types: [{description: 'CSV file', accept: {'text/csv': ['.csv']}}],
    }).then(function(picked) {
      return answerFileHandle(picked);
    }).then(function() { saveAnswerFile(true); });
  }).catch(function(err) {
    // Closing the file picker without choosing is not an error.
    if (err && err.name === 'AbortError') return;
    showAnswerFileStatus('error', err && err.message ? err.message : String(err));
  });
}

// Show where answers go as soon as the page opens.
saveAnswerFile(false);
