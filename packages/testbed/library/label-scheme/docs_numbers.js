// Fills the counts on the documentation pages from the pipeline's data.
//
// A placeholder is an element such as <span data-number="sanity.correct"></span>,
// whose attribute is a dotted path into the JSON from /api/docs/numbers. The
// counts are read when the page loads, so the text never quotes a stale number.
// Anything that can't be read shows "not available yet" rather than a zero,
// because a zero would claim something the data doesn't say.

(function () {
  var MISSING = "not available yet";

  function lookup(data, path) {
    return path.split(".").reduce(function (value, part) {
      return value === null || value === undefined ? undefined : value[part];
    }, data);
  }

  function fill(data) {
    document.querySelectorAll("[data-number]").forEach(function (el) {
      var value = data ? lookup(data, el.getAttribute("data-number")) : undefined;
      var missing = value === null || value === undefined;
      el.textContent = missing ? MISSING : String(value);
      el.classList.toggle("number-missing", missing);
      el.classList.toggle("number", !missing);
    });
  }

  function load() {
    fetch("/api/docs/numbers")
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.json();
      })
      .then(fill)
      .catch(function () {
        fill(null);
      });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", load);
  } else {
    load();
  }
})();
