# Motion Design

Animation and motion principles for interfaces that feel alive without being
noisy. Use this skill whenever adding animation, transitions, scroll effects,
or interactive feedback to any UI.

Read `../CONTEXT.md` section 4 for the project's motion personality archetype.
Read `../DESIGN.md` section 8 (Motion) for the structural summary. This skill
has the full rules. If `CONTEXT.md` is empty, run `../context-builder/` first.

Sources: Lottiefiles motion-design-skill (3-pillar framework), GSAP best
practices, DX Harness motion catalogue.

---

## Three Pillars

Every animation decision flows from these three questions, in order:

### 1. Emotional Intent

What should the viewer *feel*? This drives easing, timing, and amplitude.

| Emotion | Easing | Duration | Amplitude |
|---|---|---|---|
| Joy | ease-out-back (bouncy) | 200–400ms | High — arcs, overshoot |
| Calm | sine ease-in-out | 500–1000ms | Low — gentle, flowing |
| Urgency | ease-out (sharp) | 100–200ms | Medium — direct, fast |
| Elegance | cubic-bezier(0.4,0,0.2,1) | 350–600ms | Minimal — restrained |

### 2. Visual Narrative

What is the micro-story? Every animation is a tiny narrative:

| Act | % of duration | Purpose |
|---|---|---|
| Setup | 20–30% | Anticipation, gathering, dimming |
| Action | 30–40% | The main communicative motion |
| Resolution | 30–40% | Settling, breathing room |

Tension hold: a ~50ms pause after the setup before the action begins adds
perceived weight.

### 3. Motion Craft

How do we make it *believable*? Physics, secondary motion, arcs. Flat animation
(a single property changing at a constant rate) feels mechanical. Add:

- **Secondary motion** (a shadow shifting, an icon adjusting) at 30–50% of
  primary amplitude
- **Follow-through** (child elements offset 50–150ms behind parent)
- **Arcs** in movement paths (10–20px perpendicular offset at midpoint)

---

## 8-Step Animation Checklist

Before writing any animation code:

1. **Emotional target?** Joy, calm, urgency, or elegance?
2. **Motion personality?** Which archetype does this project use? (see below)
3. **Primary property?** Position, scale, rotation, or opacity?
4. **Duration?** Look up in the duration table.
5. **Easing family?** Entrance = decelerate, exit = accelerate.
6. **Hero element?** Apply staging — the hero moves first and furthest.
7. **Secondary + ambient layers?** Add at least one supporting motion.
8. **1/3 rules?** Distance < 1/3 screen, elements < 1/3 in motion.

---

## Motion Personality Archetypes

Choose **one** per project and use it for 80% of animations. Consistency is
the difference between a system and a collection of effects.

| Archetype | Duration | Easing | Overshoot | Use for |
|---|---|---|---|---|
| **Playful** | 150–300ms | ease-out-back | 10–20% | Consumer apps, games, fun products |
| **Premium** | 350–600ms | cubic-bezier(0.4,0,0.2,1) | 0% | Luxury, editorial, design tools |
| **Corporate** | 200–400ms | cubic-bezier(0.2,0,0,1) | 0–3% | Business apps, government, enterprise |
| **Energetic** | 100–250ms | ease-out-expo | 15–30% | Dashboards, real-time, creative tools |

**Brand Motion Identity** = three constants applied everywhere:

1. **Signature easing** — one curve used for 80% of animations
2. **Duration palette** — quick (tooltips), standard (dialogs), slow (page transitions)
3. **Entrance pattern** — the default way elements appear (fade-up, scale-in, slide-right)

---

## Quick Duration Table

| Element | Duration |
|---|---|
| Tooltip, micro-feedback | 80–120ms |
| Button press, toggle | 120–180ms |
| Icon transition | 150–250ms |
| Card enter / exit | 200–350ms |
| Modal / dialog | 300–400ms |
| Page transition | 400–600ms |
| Dramatic reveal | 600–1200ms |
| Ambient / background | 2000–20000ms |

**Distance scales duration:** 50px = 0.8×, 100px = 1.0× (base), 200px = 1.3×,
400px = 1.6×, full screen = 1.8–2.0×.

**Enter > Exit:** Entrances take 30–50% longer than exits. Users want to see
things arrive but want things to get out of the way quickly.

**Interactive feedback:** Hover < 100ms, press < 150ms, release 200–300ms,
error shake 300–400ms.

---

## Easing Selection

| Context | Easing | CSS / GSAP |
|---|---|---|
| Entrance (appear) | Decelerate (ease-out) | `ease-out` / `power2.out` |
| Exit (dismiss) | Accelerate (ease-in) | `ease-in` / `power2.in` |
| On-screen change | Both ends (ease-in-out) | `ease-in-out` / `power2.inOut` |
| Looping / ambient | Sine | `cubic-bezier(0.37,0,0.63,1)` / `sine.inOut` |
| Spinners, progress | Linear | `linear` / `none` |

**Never use linear for spatial movement.** It looks robotic. Linear is only
valid for spinners, progress bars, and timers.

Full easing curves and industry standards in `references/timing-easing.md`.

---

## Three Motion Layers

Flat animation = missing layers. Always consider all three:

| Layer | Amplitude | What it does |
|---|---|---|
| **Primary** | 100% | The main action — the thing the user sees |
| **Secondary** | 30–50% | Supporting richness — shadows adjusting, icons shifting |
| **Ambient** | 10–20% | Background life — gradients, subtle pulses |

A button press (primary: scale down) should shift its shadow (secondary) and
the ambient layer continues underneath. The layers don't all need to be
complex, but their absence makes motion feel flat.

---

## Performance Budget

| Tier | Properties | Max elements |
|---|---|---|
| Optimal (GPU) | `transform`, `opacity` | Unlimited |
| Good | + `color`, `clip-path` | 10–15 |
| Acceptable | + `width`, `height`, `margin` | 5–8 |
| Avoid | `box-shadow`, `border-radius`, `filter` | 1–3 |

Target: 60fps (16.67ms per frame). Animation logic should take < 10ms.
Maximum 20 animated elements per viewport. 30fps is acceptable for ambient
motion only.

---

## Accessibility

**`prefers-reduced-motion` is mandatory.** When active:

- Replace slides and position changes with opacity fades
- Remove bounce, spring, and elastic effects
- Reduce all durations by 50% or more
- Never auto-play loops
- Keep opacity transitions (they're the gentlest motion)

**Vestibular triggers to avoid** (can cause motion sickness):

- Large zoom animations (> 200% scale change)
- Spinning > 100px radius
- Parallax with > 2 layers
- Rapid screen-shake effects

**Consistency:** Same interaction = same animation, every time. Users learn
the motion language; changing it mid-session creates confusion.

**Pause controls:** Animations longer than 5 seconds must have a pause button.

**Information:** Motion must never be the sole carrier of meaning. Pair every
motion-based state change with a visible label, icon, or text change.

---

## Reference files

| File | What it covers |
|---|---|
| `references/timing-easing.md` | Full duration tables, industry cubic beziers, platform scaling |
| `references/gsap-patterns.md` | GSAP API, ScrollTrigger, timeline, performance, common mistakes |
| `references/choreography.md` | Multi-element coordination, 1/3 rules, stagger, Disney principles |
| `references/quality-checklist.md` | Critical rules, 10-point diagnostic, accessibility verification |
