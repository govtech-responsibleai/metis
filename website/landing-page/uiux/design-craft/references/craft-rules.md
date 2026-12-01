# Implementation Craft Rules

Code-level polish that separates a finished interface from a rough draft. These
are the small details that make an interface feel intentional. Sourced from the
DX Harness implement-craft catalogue.

---

## 1. Tabular figures

```css
.number-column,
.metric-value,
.timer {
  font-variant-numeric: tabular-nums;
}
```

Use on: table number columns, live-updating counters, timestamps, currency,
percentages, any place where digits stack vertically or update in place. Without
this, proportional figures cause numbers to jump sideways as they change.

---

## 2. Concentric radius

When a container has rounded corners and inner elements also have rounded
corners, the inner radius must be smaller:

```
inner-radius = outer-radius − padding
```

Snap the result to the project's radius scale. If the computed value is
negative or zero, the inner element should have no radius.

Example: a card with 16px radius and 16px padding → inner elements use 0px or
the smallest radius tier (2px or 4px).

This prevents the "pillow inside a pillow" look where inner and outer radii
match and create uneven visual weight at the corners.

---

## 3. Property-scoped transitions

**Never** use `transition: all`. It animates properties you didn't intend
(padding, margin, colour) and creates unpredictable visual noise.

Always name the properties:

```css
/* Entering (appearing, expanding) */
transition: opacity 200ms ease-out, transform 200ms ease-out;

/* Leaving (dismissing, collapsing) */
transition: opacity 150ms ease-in, transform 150ms ease-in;

/* On-screen change (colour, background) */
transition: background-color 150ms ease-in-out;
```

**Easing by context:**

| Context | Easing | Reason |
|---|---|---|
| Enter / appear | ease-out | Decelerates into view — arrives gently |
| Leave / dismiss | ease-in | Accelerates out — departs quickly |
| On-screen change | ease-in-out | Smooth start and end |
| Hover | ease-out | Instant feel — fast start |

**Duration guidance:** Hover/toggle 150ms. Screen transitions 200–300ms.
Entrances are 30–50% longer than exits.

---

## 4. Press feedback

```css
button:active,
[role="button"]:active {
  transform: scale(0.96);
  transition: transform 100ms ease-out;
}

@media (prefers-reduced-motion: reduce) {
  button:active,
  [role="button"]:active {
    transform: none;
  }
}
```

- Scale to 0.96 on press. Never below 0.95 — more compression looks broken.
- No bounce or elastic on release. A simple ease-out return.
- Respect `prefers-reduced-motion` by removing the transform entirely.
- Hover feedback (not press): subtle background change, never scale.

---

## 5. Hit targets

| Platform | Minimum target size |
|---|---|
| Desktop | 24 × 24 px |
| Mobile / touch | 44 × 44 px |

Expand the target area with padding, not by inflating the icon or glyph:

```css
.icon-button {
  /* Icon is 16px, but target is 44px on mobile */
  padding: 14px;
  font-size: 16px;
}
```

For inline text links, ensure at least 24px of vertical clickable area. Don't
rely on the text's natural line-height alone on mobile.

---

## 6. Instant feedback

The interface must respond within 400ms of any user action. If the operation
takes longer:

| Delay | Response |
|---|---|
| 0–400ms | Show the result directly (optimistic update) |
| 400ms–2s | Show a skeleton screen or progress indicator |
| 2s–10s | Show a progress bar with estimated time |
| 10s+ | Show a persistent status with ability to navigate away |

**Skeleton screens** over bare spinners. A skeleton preserves the layout
structure so the page doesn't jump when content arrives. A spinner replaces
the layout with a void.

**Optimistic updates** when safe (the action will almost certainly succeed).
Show the result immediately, then reconcile with the server response. Roll
back and show an error if it fails.

---

## 7. Shadow depth

When shadows are warranted (floating elements: modals, dropdowns, tooltips):

```css
/* Light mode — 2-layer shadow */
box-shadow:
  0 1px 3px rgba(0, 0, 0, 0.08),
  0 4px 12px rgba(0, 0, 0, 0.06);

/* Elevated (modal) — 3-layer shadow */
box-shadow:
  0 1px 2px rgba(0, 0, 0, 0.06),
  0 4px 8px rgba(0, 0, 0, 0.06),
  0 12px 24px rgba(0, 0, 0, 0.08);
```

Rules:
- 2–3 layers, each with low alpha (0.04–0.12)
- Consistent light direction (top-down, slight offset)
- Neutral warm or cool tint to match the surface — never pure `rgba(0,0,0,...)`
  which reads as flat and artificial
- **No shadows on static cards.** Borders separate them. Shadows are for elements
  that float above the page.

---

## 8. Type polish

Apply these to the global `body` or `:root`:

```css
body {
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  font-synthesis: none;
  text-rendering: optimizeLegibility;
}
```

Apply to specific elements:

```css
h1, h2, h3, h4, h5, h6 {
  text-wrap: balance;
}

p, li, dd, blockquote {
  text-wrap: pretty;
}
```

`font-synthesis: none` prevents the browser from faking bold or italic when the
loaded font file doesn't include that weight/style. This avoids blurry,
double-stroked "faux bold" text.

---

## 9. Image edges

Images placed on a surface need a subtle edge definition:

```css
img {
  outline: 1px solid rgba(0, 0, 0, 0.06);
  outline-offset: -1px;
}

/* Dark mode */
[data-theme="dark"] img {
  outline-color: rgba(255, 255, 255, 0.08);
}
```

- Use an outline (not a border, which changes the element's size)
- Pure black in light mode, pure white in dark mode, both at very low opacity
- Never use a tinted neutral — it reads as an unintentional colour accent

---

## 10. will-change

```css
/* Only when you've measured a stutter on this specific element */
.animated-panel {
  will-change: transform;
}
```

Rules:
- Only use `will-change` with `transform`, `opacity`, or `filter`
- Only add it to fix an observed rendering stutter, never pre-emptively
- Remove it when the animation is not active (via class toggling)
- Overuse creates its own performance problems (excess GPU memory)

**Never** add `will-change: auto` or `will-change: all`. They do nothing useful
and signal that the property was added without understanding.
