<!-- 
  CONTEXT.md — Project-specific design context

  This file is the only part of the uiux/ kit that changes per project.
  Everything else (DESIGN.md, design-craft/, motion-design/) is frozen.

  Do not fill this in manually. Run the context-builder skill, which will:
  1. Read your repo to understand what you're building
  2. Walk you through 7 steps to define your project's design identity
  3. Write the answers here

  To re-run the setup, delete everything below this comment block and
  invoke the context-builder skill again.
-->

## 1. Product identity

- **Name:** METIS
- **Description:** Spec-driven evaluation suite for agentic AI systems — turns product requirements into graded safety and alignment diagnostics.
- **Audience:** Government and enterprise teams building and evaluating AI agents (GovTech Singapore).
- **Essence:** Calm competence — a tool that earns trust through clarity.

## 2. Colour palette

The landing page is light-first. The primary is indigo, evolved from the METIS seal's
periwinkle (`#3C468B`). Amber is the warm accent, used for highlights and special moments.
The page is predominantly white with light indigo washes for surface tinting.

| Role | Light | Dark | Notes |
|---|---|---|---|
| Primary | `#4338CA` | — | Indigo; buttons, links, active states |
| Primary hover | `#4F46E5` | — | Lighter indigo on interaction |
| Primary subtle | `#EEF2FF` | — | Very light indigo fill for surfaces |
| Accent | `#D97706` | — | Amber; highlights, special CTAs |
| Accent text | `#B45309` | — | Darker amber, text-safe (5.5:1 on white) |
| Background | `#FFFFFF` | — | White |
| Surface | `#F8FAFC` | — | Light grey for cards, panels |
| Text | `#0F172A` | — | Slate-900 |
| Muted text | `#64748B` | — | Slate-500 |
| Border | `#E2E8F0` | — | Slate-200 |
| Success | `#16A34A` | — | Green-600 |
| Error | `#DC2626` | — | Red-600 |
| Warning | `#D97706` | — | Amber-600 |
| Neutral | `#64748B` | — | Slate-500 |

### Module hues

Each METIS module has its own colour, used for section tinting, kickers, and the
rotating cube. These are independent of the primary palette.

| Module | Hue | Tint | Wash | Use |
|---|---|---|---|---|
| Wizard | `#185962` | `#D9EAEA` | `#EEF4F2` | Teal; spec generation |
| Engine | `#354F8D` | `#DDE4F3` | `#EEF0F7` | Blue; evaluation runtime |
| Evaluate | `#835521` | `#F0E2CC` | `#F8F1E4` | Amber; grading and results |
| Insights | `#6B447E` | `#E6DAEE` | `#F3EEF5` | Purple; reports and analysis |

Dark mode: no

## 3. Typography

| Role | Family | Weight range | Notes |
|---|---|---|---|
| Text | Inter | 300–600 | Body, labels, buttons, headings |
| Display | Inter | 600 | Same family, heavier weight for headlines |
| Mono | JetBrains Mono | 400–500 | Code, data, CLI commands, metrics |

## 4. Motion personality

**Archetype:** Corporate

Signature easing: `cubic-bezier(0.2, 0, 0, 1)`
Duration palette:
- Quick: 200ms (button hover, tooltip, badge)
- Standard: 300–400ms (card entrance, panel reveal)
- Slow: 450ms (page transition, section reveal)

Entrance pattern: fade-up (`translateY(10px) → 0` with opacity)

### Scroll-driven interactions

The rotating cube (`.cube`) uses `transform-style: preserve-3d` with `perspective: 2000px`
and scroll-driven rotation to reveal each module face. This is the one place where motion
is prominent — it demonstrates the product's four-part pipeline. On smaller screens, the
cube degrades to a flat grid.

## 5. Layout & surface

**Max width:** 1320px
**Gutters:** `clamp(20px, 4vw, 40px)`
**Section spacing:** 120px between major sections, 96px between sub-sections

**Radius tiers:**
- Small: 12–16px — buttons, badges, chips, inputs
- Standard: 20–24px — cards, panes, screens
- Large: 28–32px — major panels, closing CTA, cube faces

**Density:** spacious (generous whitespace; this is a marketing page, not a dashboard)
**Surface separation:** subtle borders (`1px solid var(--border)`) with light box-shadows on floating elements
**Dark mode:** no

### Signature layout: the cube

A 3D rotating block showing four faces — one per METIS module (Wizard, Engine,
Evaluate, Insights). Each face is tinted with its module hue and contains a mini
preview of that module's interface. The cube rotates as the user scrolls, with
staggered entrance animations for the mini-screen content inside each face. On
viewports below the scroll-pinning threshold, it falls back to a 2-column grid
of illustrated cards.

## 6. Voice & tone

**Register:** conversational (leaning formal)
**Prefer:** "evaluation" not "test", "specification" not "config", "grader" not "metric", "trace" not "log", "agent" not "bot"
**Avoid:** "AI magic", "leverage", "synergy", "cutting-edge", "revolutionary"

## 7. Guardrails

Project-specific rules (max 10):
1. The page is light-first — no dark hero sections. Visual interest comes from subtle gradients, module-hue washes, and the cube, not from dark colour blocks.
2. Amber accent (`#D97706`) is decorative on white (3.9:1) — use `#B45309` for any text that must meet WCAG AA.
3. Indigo primary stays out of the red/amber/green status-colour range so it never collides with pass/fail/warning states.
4. Each module's hue is used only within that module's section and cube face — do not mix module hues across sections.
5. The cube is the signature interactive element. It degrades gracefully: 3D scroll-driven on wide screens, flat grid on narrow screens, static cards with no JS.
6. Section kickers use `font-weight: 600`, `0.9375rem`, module hue colour, not the primary.
7. All landing page colour tokens live in the `:root` block of `src/index.css`.
8. Radii are generous (20–32px for major elements) — do not use sharp corners (< 12px) on any visible container.

## 8. Overrides

Generic rules this project intentionally breaks:

| Rule | File | Reason |
|---|---|---|
| Restraint on 3D transforms and scroll-driven animation | motion-design | The cube is a signature interaction that demonstrates the four-part pipeline — the motion is the content, not decoration |
| Conservative radius values | DESIGN.md | The design uses 20–32px radii for a soft, modern feel that matches the spacious layout and aligns with the reference prototype |

### Design reference

The file `uiux/enxi-proposed.html` is the approved reference prototype for spacing,
layout rhythm, the cube interaction, and module-hue usage. Consult it for proportions
and interaction patterns.
