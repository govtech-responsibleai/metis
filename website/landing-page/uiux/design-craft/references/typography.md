# Typography Reference

Rules for type systems that are readable, hierarchical, and consistent. Sourced
from SGDS and DX Harness.

---

## Type scale

**Ratio:** Minor Third (1.200). Each step is 1.2× the previous.

Starting from a 16px base:

| Step | Size | Typical role |
|---|---|---|
| -2 | 11px | Below minimum — do not use |
| -1 | 13px | Captions, fine print (use sparingly) |
| 0 | 16px (1rem) | **Body text** (the base) |
| 1 | 19px | Large body, card headings |
| 2 | 23px | Section headings (h3) |
| 3 | 28px | Page headings (h2) |
| 4 | 33px | Hero sub-headings |
| 5 | 40px | Hero headings (h1) |
| 6 | 48px | Display text |
| 7 | 57px | Large display |

Round to whole pixels in implementation. The important thing is the *ratio*
between steps, not hitting exact fractional values.

**Hierarchy rule.** Adjacent sizes in the scale must differ by at least 1.10×.
If two text sizes on the same screen look similar at a glance, the hierarchy
is too flat.

---

## Font weights

| Weight | Value | Role | Notes |
|---|---|---|---|
| Light | 300 | Display text only | Never for body — legibility drops |
| Regular | 400 | Body text | The default for all reading |
| Medium | 500 | Emphasis in body | Subtle stress within a paragraph |
| Semi Bold | 600 | Labels, buttons | UI controls and interactive text |
| Bold | 700 | Headings | Structural hierarchy |

**Pairing rule.** Never pair weights one grade apart on the same surface. 600
next to 700 reads as a rendering mistake, not intentional hierarchy. Pair with
at least two grades of separation:

- Regular (400) + Bold (700)
- Light (300) + Semi Bold (600)
- Regular (400) + Semi Bold (600)

---

## Line height

| Context | Line height | SGDS name |
|---|---|---|
| Display / heading / subtitle | 1.2× font size | Minor Third |
| Body / label / caption | 1.5× font size | Perfect Fifth |
| Tight (single-line UI) | 1.0× – 1.2× | — |

For body text, 1.5× is the floor. Going below 1.4× on running text makes it
feel cramped and hurts readability. Headings use the tighter value because they
are short and large.

---

## Line length

| Context | Characters | Implementation |
|---|---|---|
| Body text | 45–75, target ~66ch | `max-width: 66ch` on the text container |
| Short form text | 20–40 | Constrain the container width |
| Max allowed | 80ch | Never let text run wider |

**Tables.** Right-align numeric columns. Use `font-variant-numeric: tabular-nums`
so digits stack vertically.

---

## Tracking (letter spacing)

| Context | Tracking |
|---|---|
| Large display (40px+) | -0.02em to -0.01em (tighter) |
| Headings (20–40px) | -0.01em to 0 |
| Body (14–18px) | 0 (normal) |
| Small text (12–13px) | 0 to +0.01em (slightly loose) |

**Never** crush letter spacing below -0.02em on any text. Never apply wide
spacing (> 0.05em) to body text — it reads as AI-generated filler.

---

## Spacing formula

The vertical gap between a type element and its neighbour:

```
gap = round_to_scale(font_size / 4)
```

Where `round_to_scale` rounds up to the nearest value in the 4-point spacing
scale (4, 8, 12, 16, 20, 24, 32, 48, 64, 96, 128).

Examples:
- 16px body / 4 = 4px → `space-1` (4px) for tight, `space-2` (8px) standard
- 28px heading / 4 = 7px → round up to `space-2` (8px)
- 40px display / 4 = 10px → round up to `space-3` (12px)

---

## Implementation checklist

- [ ] `text-wrap: balance` on all headings
- [ ] `text-wrap: pretty` on all body text
- [ ] `-webkit-font-smoothing: antialiased` on `body`
- [ ] `font-synthesis: none` on `body` (prevents browser-faked bold/italic)
- [ ] `font-variant-numeric: tabular-nums` on number columns
- [ ] No text below 12px anywhere
- [ ] All heading levels sequential (no skipping h2 to go from h1 to h3)
- [ ] Sentence case on all headings and labels
- [ ] Body containers capped at `max-width: 66ch` or equivalent
