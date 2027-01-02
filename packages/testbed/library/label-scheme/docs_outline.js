// Turns a documentation page's contents list into a floating outline.
//
// The outline stays in view while the reader scrolls, and marks the section
// being read. A button in the header hides it and gives the space back to the
// text. The choice is remembered across pages, and on a narrow window the
// outline starts hidden so that it never covers the text.

(function () {
  var STORAGE_KEY = "docs-outline-hidden";
  var NARROW = 900;

  function setUp() {
    var outline = document.querySelector("nav.toc");
    var header = document.querySelector(".header");
    if (!outline || !header) return;
    document.body.classList.add("has-outline");

    var saved = localStorage.getItem(STORAGE_KEY);
    var hidden = saved === null ? window.innerWidth < NARROW : saved === "true";

    var button = document.createElement("button");
    button.className = "outline-toggle";
    button.type = "button";
    header.insertBefore(button, header.querySelector(".back"));

    function apply() {
      document.body.classList.toggle("outline-hidden", hidden);
      button.textContent = hidden ? "Show outline" : "Hide outline";
      button.setAttribute("aria-expanded", String(!hidden));
    }
    button.addEventListener("click", function () {
      hidden = !hidden;
      localStorage.setItem(STORAGE_KEY, String(hidden));
      apply();
    });
    apply();

    // Mark the section whose heading most recently scrolled past the top.
    var links = {};
    outline.querySelectorAll('a[href^="#"]').forEach(function (a) {
      links[a.getAttribute("href").slice(1)] = a;
    });
    var headings = Array.prototype.filter.call(
      document.querySelectorAll("h2[id]"),
      function (h) { return links[h.id]; }
    );
    function markCurrent() {
      var current = headings[0];
      headings.forEach(function (h) {
        if (h.getBoundingClientRect().top < 120) current = h;
      });
      Object.keys(links).forEach(function (id) {
        links[id].classList.toggle("current", current && id === current.id);
      });
    }
    window.addEventListener("scroll", markCurrent, { passive: true });
    markCurrent();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setUp);
  } else {
    setUp();
  }
})();
