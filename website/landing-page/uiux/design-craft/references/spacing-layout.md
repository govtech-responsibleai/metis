# Spacing & Layout Reference

Spacing system (SGDS 4-point base) and layout principles (DX Harness + SGDS
responsive grid). These are the structural rules that make a page feel
organised rather than template-generated.

---

## Spacing scale

Every spacing value is a multiple of 4px. No ad-hoc values.

| Token | px | rem | Typical use |
|---|---|---|---|
| space-0 | 0 | 0 | No gap (collapsed) |
| space-1 | 4 | 0.25 | Inline padding, icon-to-label gap |
| space-2 | 8 | 0.5 | Tight grouping, input padding |
| space-3 | 12 | 0.75 | Related items, form field gap |
| space-4 | 16 | 1 | Standard component padding |
| space-5 | 20 | 1.25 | Card internal padding |
| space-6 | 24 | 1.5 | Group separation |
| space-7 | 32 | 2 | Section padding |
| space-8 | 48 | 3 | Major section gap |
| space-9 | 64 | 4 | Page section separation |
| space-10 | 96 | 6 | Hero/landing section gap |
| space-11 | 128 | 8 | Maximum section separation |

**Spacing formula** for type elements: `gap = round_up_to_scale(font_size / 4)`.
See `typography.md` for examples.

---

## Responsive grid (SGDS)

Design at three widths minimum: 320px (mobile), 768px (tablet), 1440px
(desktop).

| Breakpoint | Range | Columns | Column type | Gutters | Margins |
|---|---|---|---|---|---|
| XS | 320–511px | 4 | flex | 16px | 20px fixed |
| SM | 512–767px | 8 | flex | 16px | 24px fixed |
| MD | 768–1023px | 8 | flex | 24px | 28px fixed |
| LG | 1024–1279px | 12 | fixed | 24px | auto (flex) |
| XL | 1280–1439px | 12 | fixed | 32px | auto (flex) |
| XXL | 1440px+ | 12 | fixed | 32px | auto (flex) |

**Container max-widths** at desktop breakpoints:

| Breakpoint | Container |
|---|---|
| LG | 888px |
| XL | 1168px |
| XXL | 1312px |

Below LG, columns are flexible (fill available width). At LG and above,
columns have fixed widths and margins absorb remaining space.

---

## Border system (SGDS)

| Width | px | Use |
|---|---|---|
| Default | 1px | Boundaries, separators |
| Medium | 2px | Hover states, emphasis |
| Strong | 4px | Structural dividers |

**Radius scale:**

| Name | px | Use |
|---|---|---|
| None | 0 | Sharp corners (tables, code blocks) |
| Minimal | 2px | Tight inline elements |
| Compact | 4px | Icon buttons, badges, chips |
| Standard | 8px | Cards, modals, tooltips, inputs |
| Expressive-sm | 12px | — |
| Expressive-md | 16px | Large surfaces, text areas, selects |
| Expressive-lg | 24px | Hero elements, feature panels |
| Full | 50% / 9999px | Avatars, pills, FABs |

**Concentric radius rule:** inner radius = outer radius − padding, snapped to
the nearest scale value. If a card has 16px radius and 16px padding, its inner
elements use 0px or 2px radius.

---

## Eight layout principles

### 1. Single focal point

One primary area draws the eye. Everything else steps down in size, weight, and
position. Verify: blur the screen (squint test) and check where attention falls.
If two regions compete, demote one.

### 2. Task-driven structure

Organisation follows the work sequence: what does the person do first, second,
third? Don't default to a grid of equal-weight cards when the user has a clear
primary task.

### 3. Proximity grouping

Related elements cluster through spacing and edge alignment, not through
containers or borders. The first tool is whitespace. Reach for a card or a
divider only when space alone can't communicate the grouping.

### 4. Contextual density

Match density to the task:
- **Data entry**: tighter spacing, more items per screen
- **Decision surfaces**: generous spacing, fewer choices
- **Dashboards**: compact metrics, scannable layout
- **Reading**: wide margins, constrained measure

### 5. Readable measure

Body text: ~66 characters per line, capped at 80ch with `max-width`.
Right-align numeric columns. Tabular figures for digit alignment.

### 6. Whitespace escalation

Three levels of visual separation, in order of weight:

1. **Space** — the lightest. Use different spacing values to group and separate.
2. **Dividers** — a 1px line when space alone is ambiguous.
3. **Boxes / cards** — the heaviest. Use only for interactive units or when
   content needs strong enclosure.

Don't jump to level 3 when level 1 would suffice. Nested cards (level 3 inside
level 3) are almost always wrong.

### 7. Alignment discipline

At desktop width (1280px), no more than 4 distinct left-edge alignments on a
page. Shared edges must align — optically when geometric alignment misleads
(e.g., text next to an icon with padding).

### 8. Restraint

When a screen feels busy, the fix is usually fewer elements and less text, not
tighter spacing. Remove before you compress.

---

## Pattern applications

### List vs. Cards

- **Lists** when users compare items (names, statuses, timestamps side by side)
- **Cards** when items are standalone interactive units (each opens to its own
  view or has its own actions)
- Never use cards to group static content — use headings and spacing

### Master–Detail

A list on one side, detail on the other. The list is narrow and scannable; the
detail pane has the full content. Works at desktop; collapses to drill-down
navigation on mobile.

### Wizard / Multi-step

Each step gets its own view. Progress indicator at the top (step numbers or a
bar). Back is always available. The user can exit without losing work (or is
warned before data loss). Don't cram multiple steps into a single scrollable
page.

### Empty states

Lead with the next action: "Create your first experiment" with a prominent
button. Don't show a sad illustration and "Nothing here yet" with no direction.
The empty state is a CTA, not a mood.

### Progressive disclosure

Reveal complexity only when the user asks for it. Use expandable sections,
"Show more" links, or drill-down navigation. Never put everything on one screen
when the user only needs the summary most of the time.
