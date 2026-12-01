# Universal Design Principles

A project-agnostic reference for building interfaces that are useful, clear, and
free of AI-generated visual noise. Every rule here is specific and verifiable.

**How to use this kit.** This file and everything in `design-craft/` and
`motion-design/` are frozen — they define universal rules. Project-specific
choices (palette, fonts, motion archetype, tone) live in `CONTEXT.md`. If
`CONTEXT.md` is empty, run the `context-builder/` skill to populate it. The
generic rules defer to `CONTEXT.md` wherever they say "the project's" anything.

Sources: Singapore Government Design System (SGDS), DX Harness control catalogue,
impeccable.style, Lottiefiles motion-design-skill, GSAP, MOE Xperience.

---

## 1. Essence

**Kind Utility** — useful first, kind at the surface.

- Clean over clever. If removing an element changes nothing, remove it.
- One focal point per viewport. The eye lands on the primary task first;
  everything else steps down in size, weight, or position.
- Task-driven structure. Organisation follows the work sequence, not a template
  default. When in doubt, ask: what does the person do next?
- Decoration without semantic purpose carries cost, not value.

When no specific rule below applies, fall back to: Purpose, Familiarity,
Simplicity, Craft.

---

## 2. Typography

Do not prescribe a specific typeface here — `CONTEXT.md` section 3 names the
project's fonts. These rules govern how any typeface is used.

| Rule | Value |
|---|---|
| Scale ratio | Minor Third (1.200) |
| Base size | 16px (1rem) |
| Minimum text size | 12px — including chips, labels, chart text |
| Body line height | 1.5x font size (Perfect Fifth) |
| Heading line height | 1.2x font size (Minor Third) |
| Body line length | 45–75 characters, target ~66ch |
| Max line length | Cap with `max-width` in `ch` units |

**Weight pairing.** Never pair weights one grade apart (Semi Bold 600 + Bold 700
reads as a mistake). Pair with at least two grades of separation: Regular 400 +
Bold 700, or Light 300 + Semi Bold 600.

**Weight roles.** Bold (700) for headings. Semi Bold (600) for labels and
buttons. Regular (400) for body. Light (300) for large display text only — never
for body, where it becomes hard to read.

**Sentence case everywhere.** No Title Case headings, no ALL-CAPS labels. Size
and weight create emphasis, not capitalisation. All-caps is one of the clearest
AI-generated tells.

**Spacing formula.** The gap between a type element and its neighbour: font size
divided by 4, rounded to the nearest spacing-scale increment.

**Tracking.** Tighter for larger and bolder text, looser for smaller text. Never
crush letter-spacing below -0.02em on body.

**Implementation polish:**

- `text-wrap: balance` on headings (prevents stub last lines)
- `text-wrap: pretty` on body (prevents orphaned last words)
- `-webkit-font-smoothing: antialiased` and `font-synthesis: none`
- `font-variant-numeric: tabular-nums` on number columns and live-updating values
- Hierarchy must be visible: a step ratio of at least 1.10x between adjacent
  sizes in the scale

---

## 3. Colour

**Three-tier token architecture.** Never use raw hex values in components.

1. **Primitive** — the full palette (`blue-500`, `grey-200`)
2. **Semantic** — purpose tokens that map to primitives (`bg-default`,
   `fg-muted`, `border-emphasis`, `surface-raised`)
3. **Component** — scoped overrides when a component needs a one-off mapping

**Contrast.** WCAG AA minimum: 4.5:1 for body text, 3:1 for large text
(18px+ or 14px bold+). APCA target: Lc ≥ 60 for body. When picking foreground
and background from the same colour scale, skip at least one step between them.

**Functional / status colours.** Use one colour per status, consistently:

| Status | Hue | Use |
|---|---|---|
| Success / pass | Green | Completed, valid, safe |
| Fail / error | Red | Broken, invalid, destructive |
| Warning | Yellow / amber | Needs attention, degraded |
| Neutral / skipped | Grey | Inactive, not applicable |

Always pair a status colour with an icon, a word, or a number. Colour alone is
not accessible.

**Dark mode.** Neutral black and grey surfaces. Never use the brand colour as a
dark-mode background — it fights text contrast and reads as "themed" rather than
functional. The accent in dark mode may shift to a lighter or more saturated
variant of itself to maintain contrast.

**Anti-slop colour rules:**

- No purple/cyan gradients (the default AI palette)
- No gradient text
- No radial-gradient background halos or soft spotlights behind content
- No glowing accents in dark mode

---

## 4. Spacing

**4-point base system** (SGDS). Every spacing value is a multiple of 4px.

| Token | px |
|---|---|
| space-0 | 0 |
| space-1 | 4 |
| space-2 | 8 |
| space-3 | 12 |
| space-4 | 16 |
| space-5 | 20 |
| space-6 | 24 |
| space-7 | 32 |
| space-8 | 48 |
| space-9 | 64 |
| space-10 | 96 |
| space-11 | 128 |

**Spacing formula.** The gap below a type element: font size / 4, rounded to the
nearest scale value above. Example: 16px body / 4 = 4px, so use `space-1` (4px)
for tight grouping or `space-2` (8px) for standard.

**Section proximity.** A heading must be closer to its own content than to the
previous section. If the gap above and below a heading are equal, the heading
floats in no-man's-land.

**Monotony check.** If every gap on the screen is the same size, the layout has
no rhythm. Use at least two distinct spacing values to create grouping.

---

## 5. Layout

**Responsive grid** (SGDS). Design at minimum three widths: mobile (320px),
tablet (768px), desktop (1440px).

| Breakpoint | Range | Columns | Gutters | Margins |
|---|---|---|---|---|
| XS | 320–511px | 4 flex | 16px | 20px fixed |
| SM | 512–767px | 8 flex | 16px | 24px fixed |
| MD | 768–1023px | 8 flex | 24px | 28px fixed |
| LG | 1024–1279px | 12 fixed | 24px | auto flex |
| XL | 1280–1439px | 12 fixed | 32px | auto flex |
| XXL | 1440px+ | 12 fixed | 32px | auto flex |

**Eight layout principles:**

1. **Single focal point.** The eye lands on the primary task first. Everything
   else steps down. Verify with a squint test: blur the screen and check where
   attention falls.
2. **Task-driven structure.** Organisation follows the work sequence, not a
   template grid. Put the thing the person needs first.
3. **Proximity grouping.** Related elements cluster through spacing and edge
   alignment, not through containers or borders. Use whitespace before you reach
   for a card or a divider.
4. **Contextual density.** Data-entry screens compress; decision surfaces
   breathe. Match the density to the task.
5. **Readable measure.** Body text at ~66 characters per line, capped at 80ch.
   Right-align numerals in tables.
6. **Whitespace escalation.** Space first, then dividers, then boxes. Each step
   is heavier; don't jump to boxes when space would suffice.
7. **Alignment discipline.** No more than 4 distinct left-edge alignments at
   desktop width (1280px). Shared edges align — optically where geometry
   misleads.
8. **Restraint.** When a screen feels busy, remove elements and reduce text
   before tightening spacing.

**Anti-slop layout rules:**

- No identical-card grids as the default layout (icon + heading + text x3)
- Nested cards (cards inside cards) are almost always wrong — flatten with
  space, type, and dividers
- Cards are for interactive units; group static content with space and dividers
- Body text must never touch the page edge
- Content must never overflow its container

---

## 6. Elevation & Depth

**Borders before shadows.** Separate panels and cards with a hairline border.
Reserve shadows for elements that genuinely float: modals, popovers, dropdowns.

**Shadow craft** (when shadows are warranted):

- 2–3 layered, low-alpha shadows for realistic depth
- Consistent light direction across the page
- Neutral tints (never pure black `rgba(0,0,0,...)` — use a slight warm or cool
  cast that matches the surface)

**Z-index scale:**

| Layer | Z-index | Use |
|---|---|---|
| Base | 0 | Page content |
| Raised | 100 | Sticky headers, toolbars |
| Floating | 400 | Dropdowns, tooltips |
| Overlay | 800 | Drawers, side panels |
| Modal | 1600 | Dialogs, full overlays |

**What to avoid:**

- Coloured left-border accents on cards (side-tab pattern)
- Blurred gradient or glow "aura" behind elements
- Too-heavy drop shadows on static cards
- Glassmorphism used indiscriminately

---

## 7. Components

**Use an established component library** (shadcn/Radix, SGDS Web Components,
Headless UI, etc.) before building custom. Override its defaults to match this
guide — most libraries ship with shadows and radii that need adjusting.

**Border radius.** Pick 2–3 radius tiers for the project and use them
consistently. Example: 4px compact controls, 8px standard, 12–16px large
surfaces. A screen where everything shares one radius reads as a template.

**Hit targets.** Minimum 24px on desktop, 44px on mobile. Expand with padding,
not by inflating the glyph or icon size.

**States.** Every transaction must handle loading, success, and error. Use
skeleton screens or optimistic updates over bare spinners. Respond within 400ms
or show progress.

**Destructive actions.** Show the consequence ("This deletes 3 experiments") and
require confirmation or offer undo. Never execute a destructive action on a
single unguarded click.

**Non-destructive exit.** At every step of a multi-step flow, the user can leave
without losing work, or the system explicitly warns that leaving will discard it.

**Empty states.** Lead with the next action ("Create your first experiment"),
not with the absence ("No experiments found"). Give direction, not mood.

**Press feedback.** `transform: scale(0.96)` on press, never below 0.95. No
bounce. Respect `prefers-reduced-motion`.

---

## 8. Motion

This section gives the structural rules. For full duration tables, easing
curves, choreography, and GSAP patterns, see `motion-design/SKILL.md` and its
reference files.

**Duration.** 100–600ms for interface motion. Never exceed 1200ms except for
ambient or dramatic reveals. If the user is waiting, the animation is too long.

**Easing selection:**

| Context | Easing | Why |
|---|---|---|
| Entrance | ease-out (decelerate) | Fast start, gentle landing — arrives |
| Exit | ease-in (accelerate) | Gentle start, fast departure — leaves |
| On-screen change | ease-in-out | Smooth both ends |
| Looping / ambient | sine ease-in-out | Seamless, no jarring inflection |
| Progress bars, spinners | linear | Only valid use of linear |

**Never use linear easing for spatial movement.** It looks mechanical and
lifeless. Linear is only for uniform-rate indicators.

**Performance.** Primary motion properties: `transform` and `opacity` only (GPU
accelerated, no layout reflow). Adding `color`, `clip-path` is acceptable for
up to 10–15 elements. Avoid animating `box-shadow`, `border-radius`, `filter`,
`width`, `height`, `margin`, `padding`.

**Accessibility.** `prefers-reduced-motion` support is mandatory. When reduced
motion is active: replace slides with opacity fades, remove bounce/spring
effects, reduce duration by 50%+, never auto-play loops. Motion must never be
the sole carrier of information.

**Anti-slop motion rules:**

- No bounce or elastic easing on routine interface elements
- No pulsing dots, blinking cursors on static text, or auto-scrolling marquees
- No decorative entrance animations on critical paths
- One movement per user action — if two things animate for the same click, cut one

---

## 9. Voice & Tone

**25-word sentence ceiling.** One idea per sentence. If a sentence needs a
semicolon, it needs to be two sentences.

**Front-load the point.** The first few words of any sentence should carry the
meaning. Don't bury the action after a subordinate clause.

**Active voice, second person.** "You can export results" not "Results can be
exported by the user." Address the person directly.

**Sentence case for all headings.** Not Title Case. Not ALL-CAPS. Size and
weight provide emphasis.

**Labels: 1–3 words.** A label that needs a full sentence is trying to be help
text. If a well-labelled field still needs an explanation, the field should be
redesigned, not annotated.

**Empty states lead with direction.** "Create your first project" not "No
projects yet." An error says what happened and what to do — no vague apologies.

**Words to avoid** (generic marketing that could describe any product):

- "Supercharge", "leverage", "seamlessly", "unlock", "empower"
- "Cutting-edge", "next-generation", "best-in-class", "world-class"
- "Revolutionize", "transform", "reimagine"

**No em-dash overuse.** One per page is fine. Three in a paragraph is a tell.

---

## 10. Guardrails — Anti-Slop Top 20

The 20 most critical rules, distilled from impeccable.style (68 checks) and the
DX Harness control catalogue. For the full 68-rule reference, see
`design-craft/references/anti-slop.md`.

1. No purple/cyan gradient palette (the default AI colour scheme)
2. No gradient text
3. No identical three-card grid layouts (icon + heading + paragraph x3)
4. No side-tab accent borders on cards
5. No nested cards (cards inside cards)
6. No ALL-CAPS headings or body text
7. No bounce or elastic easing on routine UI elements
8. No decorative grid-line backgrounds
9. No pulsing status dots or blinking cursors on static text
10. No label above a heading (redundant hierarchy)
11. No icon tile stacked above a heading (AI layout pattern)
12. No badge/eyebrow above the main headline
13. No radial-gradient background halos or soft spotlights
14. No glassmorphism used as a default surface treatment
15. No generic marketing copy ("supercharge", "leverage", "seamlessly")
16. No flat type hierarchy (all sizes look similar)
17. No monotonous spacing (every gap the same)
18. No body text wider than 80 characters per line
19. Minimum 4.5:1 contrast ratio for body text (WCAG AA)
20. No `transition: all` — scope transitions to specific properties
