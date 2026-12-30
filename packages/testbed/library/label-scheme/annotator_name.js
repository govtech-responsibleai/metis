// The annotator's name, which every page of the kit uses.
//
// Everyone gets the same kit, so the kit asks each person for their name the
// first time they open it. The name goes on every row of the answer sheet,
// which is how the analysis tells people apart. The page that includes this
// script defines KIT_VERSION.

function annotatorNameKey() { return KIT_VERSION + ':annotator'; }

function annotatorName() { return localStorage.getItem(annotatorNameKey()) || ''; }

function setAnnotatorName(name) {
  localStorage.setItem(annotatorNameKey(), String(name).trim());
}

// The suggested file name of the answer sheet, such as
// "tool_choice_appropriateness_v7-alex-tan-answers.csv".
function exportFileName() {
  var slug = annotatorName().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
  return KIT_VERSION + '-' + (slug || 'annotator') + '-answers.csv';
}

// Runs onReady once the annotator has a name, asking for it first if needed.
// Pass ask = true to let them change a name already given.
function withAnnotatorName(onReady, ask) {
  if (annotatorName() && !ask) { onReady(); return; }
  var prompt = document.getElementById('name-prompt');
  var input = document.getElementById('name-input');
  input.value = annotatorName();
  prompt.style.display = 'flex';
  input.focus();
  document.getElementById('name-form').onsubmit = function(e) {
    e.preventDefault();
    if (!input.value.trim()) { input.focus(); return; }
    setAnnotatorName(input.value);
    prompt.style.display = 'none';
    onReady();
  };
}
