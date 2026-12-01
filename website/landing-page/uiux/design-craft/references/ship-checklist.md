# Pre-Ship Checklist

Cross-cutting verification rules for marketing pages and landing pages. These
catch failures that visual and motion checklists miss because they span the
boundary between design, content, and build infrastructure.

Run this checklist after the page is functionally complete and before the merge.

---

## 1. Runtime asset verification

Components that fetch assets at runtime — 3D models (.glb), Lottie animations,
fonts loaded via `fetch()`, images with dynamic `src` — fail silently when the
file is missing. The component renders empty or the React error boundary fires,
but CI reports nothing because the import graph is clean.

**Rules:**

- Every runtime-fetched asset must be committed in the same PR as the component
  that loads it. A path that resolved in development but was never committed
  ships a broken page
- Search the PR's new components for `fetch`, `useLoader`, `useGLTF`, dynamic
  `src`, and `new URL()`. Verify each path resolves in the production build
  output
- Wrap async asset loaders in an error boundary or try/catch with a visible
  fallback so a missing file degrades gracefully instead of blanking the page

**Test:** Open the production build with DevTools Network tab filtered to the
asset types the page uses (.glb, .json, .woff2, .lottie). Every request returns
200. Any 404 is a shipping blocker.

---

## 2. Dark-mode hue verification

When the palette includes module-specific or section-specific hues (e.g., teal
for one section, amber for another), test every hue against both light and dark
backgrounds before merging. Hues designed on a white surface often develop muddy
undertones on dark backgrounds — warm pastels shift towards olive, and pale tints
lose their identity and read as dirty grey.

**Rules:**

- For each module/section hue, produce three swatches: the full-saturation
  value, a tint (10–20% opacity on white), and a wash (5–10% opacity on white).
  Repeat on the dark surface
- If a tint or wash loses its hue identity on a dark background, re-derive it
  from a cooler or more saturated starting point. Do not add more opacity — that
  fights the dark surface's neutrality
- Verify contrast for any text rendered on a hue-tinted surface (kickers,
  section labels, headings). The hue tint shifts the effective background, which
  may push a passing contrast ratio below 4.5:1

**Test:** Render all section backgrounds and foreground elements in both themes
side by side. If you can't name the hue at a glance on the dark surface, it
needs adjustment.

---

## 3. Mobile as a separate design

A marketing page with scroll-driven animations, 3D elements, or pinned scroll
sections needs a dedicated mobile layout designed up front — not responsive
overrides added after the desktop version is built.

Expect these replacements at mobile widths:

| Desktop | Mobile |
|---|---|
| 3D scene (WebGL, .glb viewer) | Static image or simplified 2D fallback |
| Horizontal snap-scroll | Vertical stacked list or swipeable carousel |
| Scroll-pinned animation sequence | Compact auto-cycling preview or static grid |
| Multi-column walkthrough | Single-column with collapsed sections |
| Hover-triggered interactions | Tap or scroll-triggered alternatives |

**Rules:**

- Identify every section that uses scroll-driven animation, 3D, snap-scroll,
  or multi-axis layout. Design the mobile version for each before writing
  desktop animation code
- Navigation on mobile is not "the same nav but smaller." A page with 6+
  sections needs a hamburger or drawer with section links — design it as its
  own component
- Commit mobile and desktop layouts in the same PR. A desktop-only page
  that ships "mobile will come later" ships a broken page for half the
  audience

---

## 4. Copy-animation coupling

Finalise copy before wiring word-by-word reveals, animated underlines, or
scroll-driven text effects. Each copy change forces retiming of reveal groups,
underline targets, and scroll distances.

**Rules:**

- Treat section copy as a dependency. Lock it in a review pass before wiring
  animation to specific words or phrases
- If copy must change after animation is wired, budget an explicit retiming
  pass. Word-count changes shift reveal group boundaries; emphasis changes
  move underline or bold targets; line-break changes alter scroll trigger
  positions
- When copy is still in review, animate with placeholder timing and document
  which values are copy-dependent (a comment listing the values is acceptable
  here)

**Test:** After any copy change to an animated section, replay the full
animation and verify: the reveal groups match the new word boundaries, any
underline or bold target lands on the correct phrase, and the scroll distance
still allows the full animation to complete before the section unpins.
