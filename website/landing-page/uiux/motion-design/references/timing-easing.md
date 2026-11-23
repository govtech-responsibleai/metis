# Timing & Easing Reference

Full duration tables, easing curves, industry standards, and platform scaling
factors. Sourced from Lottiefiles motion-design-skill and industry documentation.

---

## Duration table (complete)

| Element type | Duration | Notes |
|---|---|---|
| Tooltip / micro-feedback | 80–120ms | Near-instant, barely perceptible |
| Button press / toggle | 120–180ms | Tactile feedback |
| Icon transition | 150–250ms | Morphing, rotating, scaling |
| Dropdown open | 150–250ms | Faster feels more responsive |
| Card enter / exit | 200–350ms | Standard surface motion |
| Drawer slide | 250–400ms | Larger surface, needs more time |
| Modal / dialog | 300–400ms | Dramatic enough to register as an event |
| Page transition | 400–600ms | Full context switch |
| Dramatic reveal | 600–1200ms | Hero moments, first impressions |
| Ambient / background | 2000–20000ms | Slow, continuous, never distracting |

---

## Distance scaling

Longer distances need proportionally longer durations, but not linearly.

| Distance | Duration multiplier |
|---|---|
| 50px | 0.8× base |
| 100px | 1.0× (base) |
| 200px | 1.3× |
| 400px | 1.6× |
| Full screen | 1.8–2.0× |

Example: a card entrance (base 250ms) moving 200px uses 250 × 1.3 = 325ms.

---

## Enter vs. Exit

Entrances take 30–50% longer than exits. The user wants to see things arrive
(where did this come from?) but wants things to get out of the way quickly.

| Animation | Entrance | Exit |
|---|---|---|
| Card | 300ms | 200ms |
| Modal | 400ms | 250ms |
| Dropdown | 200ms | 130ms |
| Page | 500ms | 300ms |

---

## Interactive feedback thresholds

| Interaction | Max delay | Animation |
|---|---|---|
| Hover | < 100ms | Background tint, subtle scale |
| Press (down) | < 150ms | scale(0.96) |
| Release (up) | 200–300ms | Return to normal |
| Error shake | 300–400ms | Horizontal oscillation |
| Success | 200–300ms | Check mark, colour change |
| Loading start | < 400ms | Skeleton or spinner appears |

---

## Easing selection rules

| Context | Type | Why |
|---|---|---|
| Entrance | ease-out (decelerate) | Fast start, gentle landing — "arriving" |
| Exit | ease-in (accelerate) | Gentle start, fast departure — "leaving" |
| On-screen change | ease-in-out | Smooth start and end — "shifting" |
| Looping / ambient | sine ease-in-out | Seamless, no jarring inflection |
| Progress / timer | linear | Only valid use — uniform rate |

**Never linear for spatial movement.** It looks mechanical. The eye expects
objects to accelerate and decelerate naturally.

---

## Industry standard cubic beziers

| Name | Cubic Bezier | Use |
|---|---|---|
| Material Design 3 (standard) | `(0.2, 0, 0, 1)` | Default on-screen movement |
| MD3 Emphasized | `(0.05, 0.7, 0.1, 1)` | Entrances, attention-drawing |
| MD3 Accelerate | `(0.3, 0, 1, 1)` | Exits, dismissals |
| Apple HIG | `(0.25, 0.1, 0.25, 1)` | Standard iOS/macOS feel |
| Snappy UI | `(0.2, 0, 0, 1)` | Fast, decisive interactions |
| Gentle float | `(0.4, 0, 0.2, 1)` | Ambient, background motion |
| Bounce settle | `(0.175, 0.885, 0.32, 1.275)` | Playful overshoot — use sparingly |

**CSS usage:**

```css
/* MD3 standard */
transition: transform 250ms cubic-bezier(0.2, 0, 0, 1);

/* MD3 entrance */
transition: opacity 300ms cubic-bezier(0.05, 0.7, 0.1, 1),
            transform 300ms cubic-bezier(0.05, 0.7, 0.1, 1);

/* Apple feel */
transition: all 250ms cubic-bezier(0.25, 0.1, 0.25, 1);
```

**GSAP equivalents:**

| CSS | GSAP |
|---|---|
| ease-out | `power2.out` |
| ease-in | `power2.in` |
| ease-in-out | `power2.inOut` |
| MD3 standard | `CustomEase.create("md3", "0.2,0,0,1")` |
| Bounce settle | `back.out(1.7)` |

---

## Platform duration modifiers

Different platforms have different user expectations for animation speed.

| Platform | Duration modifier | Complexity |
|---|---|---|
| Desktop | 1.0× (base) | Full — all three layers |
| Tablet | 0.9× | Standard — may reduce ambient |
| Mobile | 0.8× | Reduced — 1–2 properties max |
| Watch | 0.6× | Minimal — opacity only |
| TV / Kiosk | 1.3× | Full — large viewport needs longer motion |

**Mobile-specific rules:**

- Prefer opacity + transform (the two GPU-only properties)
- Touch feedback must be < 100ms
- Reduce stagger intervals by 30%
- Avoid parallax effects (performance and vestibular concerns)
- Test on low-end devices: if it drops below 30fps, simplify

---

## Power series (GSAP easing reference)

GSAP's power eases go from subtle to aggressive:

| Ease | Strength | Feel |
|---|---|---|
| power1 (Linear → Quad) | Gentle | Barely noticeable curve |
| power2 (Cubic) | Standard | The default for most UI |
| power3 (Quart) | Strong | Noticeable acceleration/deceleration |
| power4 (Quint) | Aggressive | Dramatic entries/exits |

Each has `.in`, `.out`, and `.inOut` variants:
- `.out` = fast start, slow end (entrances)
- `.in` = slow start, fast end (exits)
- `.inOut` = slow both ends (on-screen changes)

**Specialty eases:**
- `back` — overshoots target, then settles (anticipatory feel)
- `elastic` — spring-like oscillation (avoid on UI elements)
- `bounce` — collision-like settling (avoid on routine UI)
- `expo` — extreme acceleration (dramatic entrances)
- `sine` — smooth, natural, good for ambient loops
- `steps(n)` — discrete jumps (sprite animation, counting)
