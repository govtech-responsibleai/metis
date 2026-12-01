# AI Slop Detection — 68 Rules

Rules sourced from impeccable.style and the DX Harness control catalogue.
Each rule identifies a specific visual or structural pattern that marks an
interface as AI-generated. Organised by category.

---

## Design system compliance (4 rules)

| # | Rule | What to do instead |
|---|---|---|
| 1 | Font not in DESIGN.md | Use only declared font families |
| 2 | Colour not in DESIGN.md | Use semantic tokens, not raw hex |
| 3 | Border radius not in DESIGN.md | Use the project's radius tiers |
| 4 | Font size not in DESIGN.md | Use the type scale |

---

## Visual details (9 rules)

| # | Rule | What to do instead |
|---|---|---|
| 5 | Decorative grid-line background | Remove or replace with solid/subtle gradient |
| 6 | Hard offset shadow (pushed 4+ px) | Use layered, low-alpha, close shadows |
| 7 | Border accent on a rounded element | Pick one edge treatment — not both |
| 8 | Glassmorphism used as default surface | Reserve for a single hero element, if at all |
| 9 | Side-tab accent border (thick coloured stripe) | Remove unless it signals active warning status |
| 10 | Hairline border combined with wide shadow | Choose one edge definition, not both |
| 11 | Repeating-gradient stripe pattern | Remove decorative stripes |
| 12 | Extreme border-radius on rectangular cards | Use moderate, consistent radii from the scale |
| 13 | Rough/sketchy SVG illustration style | Use clean vector artwork or photography |

---

## Typography (13 rules)

| # | Rule | What to do instead |
|---|---|---|
| 14 | Label text above a heading | Remove the redundant label — the heading is the label |
| 15 | Tiny interface text (below 12px) | Minimum 12px for all text |
| 16 | One word alone on the last line of a paragraph | Add `text-wrap: pretty` |
| 17 | Heading with a stub last line (1–2 words) | Add `text-wrap: balance` |
| 18 | Flat type hierarchy (adjacent sizes look similar) | Ensure ≥ 1.10x ratio between adjacent scale steps |
| 19 | Icon tile stacked above a heading | Place icon inline with heading or remove it |
| 20 | Italic serif display headline (overused editorial style) | Use the project's declared display treatment |
| 21 | Badge or eyebrow text above the main headline | Remove or integrate into the heading itself |
| 22 | Oversized hero headline (wider than readable measure) | Cap hero text at ~20 words, 2–3 lines max |
| 23 | Crushed letter spacing (below -0.02em on body) | Loosen tracking; tighter is for large display only |
| 24 | Overused AI-default font (Inter, Geist) | Choose a distinctive typeface for the project |
| 25 | Single font family for everything | Use at least two roles: a text face and a monospace |
| 26 | ALL-CAPS body text or labels | Sentence case. Size and weight provide emphasis |

---

## Colour and contrast (7 rules)

| # | Rule | What to do instead |
|---|---|---|
| 27 | Radial-gradient background halo | Use a solid or flat gradient background |
| 28 | Soft spotlight behind content (vignette glow) | Remove — let content stand on its own |
| 29 | AI colour palette (purple/cyan on dark) | Use the project's declared palette |
| 30 | Dark mode with glowing accents | Muted, non-luminous accents in dark mode |
| 31 | Gradient text (background-clip: text) | Solid colour text on all surfaces |
| 32 | Grey text on a coloured background | Ensure ≥ 4.5:1 contrast; use the surface's fg token |
| 33 | Cream/beige palette as the default AI warm scheme | Use intentional colour from the brand, not a generic warm tone |

---

## Layout and space (12 rules)

| # | Rule | What to do instead |
|---|---|---|
| 34 | Tiny numbered section labels (circled "01", "02") | Use semantic headings with proper hierarchy |
| 35 | Cards flush against scroller edge (no gutter) | Add container margins per the grid spec |
| 36 | Text covered or clipped by another element | Fix z-index and overflow; content is never hidden |
| 37 | Unbalanced opening columns (one full, one sparse) | Rebalance content or use a single-column layout |
| 38 | Heading closer to previous section than its own | Increase space above heading, decrease below |
| 39 | Hero metric layout (huge numbers, tiny labels) | Integrate metrics into the narrative at normal scale |
| 40 | Identical card grid (icon + heading + text × 3) | Vary card content, use a list, or remove repetition |
| 41 | Monotonous spacing (every gap the same size) | Use at least 2 distinct spacing values to create rhythm |
| 42 | Nested cards (cards inside cards) | Flatten with spacing, type hierarchy, and dividers |
| 43 | Line length exceeds 80 characters | Cap with `max-width` in `ch` |
| 44 | Content overflowing its container | Fix overflow: hidden/auto/scroll as appropriate |
| 45 | Clipped menus and popovers at viewport edge | Use portal rendering and collision detection |

---

## Motion (4 rules)

| # | Rule | What to do instead |
|---|---|---|
| 46 | Pulsing status dot (pulsing with no state change) | Static indicator; animate only on actual change |
| 47 | Decorative blinking cursor on static text | Remove cursor blink from non-editable content |
| 48 | Auto-scrolling marquee | Static content, or user-controlled scroll |
| 49 | Bounce or elastic easing on routine dialogs | Standard ease-out for entrances, ease-in for exits |

---

## Copy (5 rules)

| # | Rule | What to do instead |
|---|---|---|
| 50 | Same text repeated inside one container | Remove duplicates; say it once |
| 51 | Em-dash overuse (3+ per paragraph) | Rewrite with commas, full stops, or parentheses |
| 52 | Generic marketing claims ("supercharge", "leverage", "seamlessly") | Describe what the product actually does in plain words |
| 53 | Forced contrast / repetitive slogan-like lines | Write naturally; vary sentence structure |
| 54 | Calling things "theater" or other theatrical metaphors | Use plain descriptive language |

---

## Imagery (4 rules)

| # | Rule | What to do instead |
|---|---|---|
| 55 | Placeholder-style illustrations (generic blob people) | Use real screenshots, photos, or purpose-made artwork |
| 56 | Jagged or rough image masks | Clean, geometric masks or no mask |
| 57 | Images hidden under dark overlays | Show the image clearly; adjust brightness at source |
| 58 | Broken or placeholder image src | Verify all image paths load; add error fallbacks |

---

## General quality (10 rules)

| # | Rule | What to do instead |
|---|---|---|
| 59 | JavaScript errors on page load | Fix all console errors before shipping |
| 60 | Content stuck waiting to appear (layout shift) | Show skeleton or static fallback immediately |
| 61 | Cramped padding (content touching its border) | Add padding per the spacing scale |
| 62 | Body text touching the page edge | Container margins per the grid spec |
| 63 | Justified text | Left-align body text (right-align numbers in tables) |
| 64 | Low-contrast text (< 4.5:1 for body, < 3:1 for large) | Increase contrast to meet WCAG AA |
| 65 | Skipped heading level (h1 → h3, missing h2) | Use sequential heading levels |
| 66 | Tight line height (< 1.4× font size on body) | Body: 1.5×; headings: 1.2× |
| 67 | Tiny body text (< 14px for primary reading) | 16px base for body text |
| 68 | Wide letter spacing on body text (> 0.05em) | Normal or slightly tight tracking for body |

---

## Audit scoring

When reviewing a page, score each area 0–4 (20 points total):

| Area | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| Accessibility | Multiple AA failures | Some AA failures | AA compliant | AA + keyboard | AAA partial |
| Performance | Errors, CLS | Slow LCP | Standard | Fast | Optimised |
| Theming | Raw values | Partial tokens | Full tokens | Dark mode | Responsive tokens |
| Responsive | Broken < 768px | Functional | Good | Excellent | Fluid at all widths |
| Implementation | Multiple bugs | Minor issues | Clean | Polished | Craft-level |

**Priority triage:** P0 (blocks ship) → P1 (fix before release) → P2 (next
iteration) → P3 (polish pass)
