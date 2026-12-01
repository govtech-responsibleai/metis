# Design Craft

Visual design quality rules for building interfaces that look intentional, not
generated. Use this skill whenever implementing UI — components, pages, layouts,
forms, tables, dashboards.

Read `../CONTEXT.md` first for the project's palette, fonts, motion archetype,
and tone. Then read `../DESIGN.md` for the structural principles. This skill
supplies the implementation checklist and points to detailed reference files.
If `CONTEXT.md` is empty, run `../context-builder/` to populate it before
doing any design work.

---

## Quick-reference checklist

Run through this on every screen before calling it done.

### Tokens (TOK)

- [ ] **TOK-1** No raw colour hex values — semantic tokens only
- [ ] **TOK-2** All spacing from the 4-point token scale
- [ ] **TOK-3** Corner radii from the project's radius tiers (not ad-hoc values)
- [ ] **TOK-4** Font sizes from the type scale only

### Typography (TYP)

- [ ] **TYP-1** Fonts match the project's declared families and weights
- [ ] **TYP-2** No text smaller than 12px
- [ ] **TYP-3** Body line length 45–75ch; headings use `text-wrap: balance`
- [ ] **TYP-4** No ALL-CAPS headings or labels; sentence case throughout
- [ ] **TYP-5** Tabular figures on number columns (`font-variant-numeric: tabular-nums`)
- [ ] **TYP-6** Type hierarchy visible — at least 1.10x ratio between adjacent scale steps
- [ ] **TYP-7** Weight pairing has ≥2 grades of separation (e.g. 400 + 700, not 600 + 700)

### Colour (COL)

- [ ] **COL-1** Primary actions use the project's brand colour
- [ ] **COL-2** Body text contrast ≥ 4.5:1 (WCAG AA); large text ≥ 3:1
- [ ] **COL-3** No purple/cyan gradients, no gradient text
- [ ] **COL-4** Status colours paired with icon or word, never colour alone
- [ ] **COL-5** Dark mode uses neutral black/grey surfaces, not brand colour

### Components (CMP)

- [ ] **CMP-1** Using established library components where available
- [ ] **CMP-2** Destructive actions show consequences with undo or confirm
- [ ] **CMP-3** Loading, success, and error states for all transactions
- [ ] **CMP-4** Hit targets ≥ 24px desktop, ≥ 44px mobile
- [ ] **CMP-5** Non-destructive exit at every step of multi-step flows
- [ ] **CMP-6** No side-tab accent borders on cards
- [ ] **CMP-7** No nested cards — flatten with space, type, and dividers
- [ ] **CMP-8** Cards only for interactive units; static content uses space and dividers
- [ ] **CMP-9** Press feedback uses `scale(0.96)`, never below 0.95

### Layout (LAY)

- [ ] **LAY-1** Fits the responsive grid (4/8/12 columns per breakpoint)
- [ ] **LAY-2** Single focal point per viewport (squint test passes)
- [ ] **LAY-3** ≤ 4 distinct left-edge alignments at desktop
- [ ] **LAY-4** Proximity grouping through spacing, not nested containers
- [ ] **LAY-5** Heading closer to its own content than to previous section
- [ ] **LAY-6** No identical-card grid as the default layout
- [ ] **LAY-7** No monotonous spacing — at least two distinct gap sizes

### Elevation (ELV)

- [ ] **ELV-1** Borders separate panels; shadows reserved for floating elements
- [ ] **ELV-2** No coloured left-borders, no glow/aura behind elements
- [ ] **ELV-3** Shadow depth: 2–3 layered, low-alpha, neutral tint

### Content (CNT)

- [ ] **CNT-1** Sentence case headings, 1–3 word labels
- [ ] **CNT-2** 25-word sentence ceiling, active voice, second person
- [ ] **CNT-3** No generic marketing claims ("supercharge", "leverage")
- [ ] **CNT-4** Empty states lead with the next action, not with absence
- [ ] **CNT-5** No helper text unless it prevents a real error

---

## Implementation craft

These are the code-level polish details that separate a finished interface from
a rough draft. Full rules in `references/craft-rules.md`.

1. **Tabular figures** — `font-variant-numeric: tabular-nums` on number columns
   and live-updating values so digits don't jump.
2. **Concentric radius** — inner radius = outer radius minus padding, snapped
   to the project's radius scale.
3. **Scoped transitions** — `transition: opacity 200ms ease-out`, never
   `transition: all`. Easing by context: ease-out for entering, ease-in for
   leaving, ease-in-out for on-screen changes.
4. **Press feedback** — `scale(0.96)` on active state, never below 0.95. No
   bounce. Respect `prefers-reduced-motion`.
5. **Hit targets** — 24px minimum desktop, 44px mobile. Expand via padding,
   not by inflating the icon.
6. **Instant feedback** — respond within 400ms. Use skeleton screens or
   optimistic updates, not bare spinners.
7. **Shadow depth** — 2–3 layered, low-alpha shadows with consistent light
   direction. Neutral tints, never pure black.
8. **Type polish** — `text-wrap: balance` on headings, `pretty` on body.
   `-webkit-font-smoothing: antialiased`. `font-synthesis: none`.
9. **Image edges** — 1px low-opacity outline (pure black in light, pure white
   in dark). Never tinted neutrals.
10. **will-change** — only `transform`, `opacity`, or `filter`. Only to fix
    observed stutter. Never pre-emptively.

---

## Reference files

| File | What it covers |
|---|---|
| `references/anti-slop.md` | All 68 AI slop detection rules by category |
| `references/typography.md` | Type scale, weights, line height, line length |
| `references/spacing-layout.md` | 4-point spacing, responsive grid, 8 layout principles |
| `references/craft-rules.md` | Implementation polish (tabular figs, radius, transitions, etc.) |
