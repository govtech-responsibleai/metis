# Choreography

Multi-element animation coordination rules. How to move multiple things on
screen without creating chaos. Sourced from Lottiefiles motion-design-skill
and Disney's 12 principles adapted for UI.

---

## The 1/3 Rules

### 1/3 Rule — Distance

No motion should travel more than 1/3 of the screen without an intermediate
keyframe. A card sliding from offscreen to its final position needs a midpoint
where the easing or property changes — otherwise the motion is too long and
too linear for the eye to track.

For full-screen transitions, use two-phase motion: fast entry into the viewport,
then deceleration to the final position.

### 1/3 Rule — Elements

No more than 1/3 of visible elements should be in active motion at any moment.
If 9 cards are on screen, maximum 3 animate simultaneously. The rest are static
or have already completed their animation.

This prevents the "everything moves at once" chaos that marks AI-generated
animation.

---

## Stagger budgets

Stagger = the delay between each element starting its animation. The total
stagger time (count × interval) must stay under 500ms.

| Pattern | Interval | Total budget | Use |
|---|---|---|---|
| Micro cascade | 20–40ms | < 200ms | Buttons in a toolbar, inline items |
| Standard | 50–100ms | < 400ms | Cards in a grid, list items |
| Dramatic | 100–200ms | < 600ms (exception) | Hero sequence, landing page reveal |
| Wave | 30–60ms | < 500ms | Table rows, data points |

**Example calculation:** 8 cards × 60ms stagger = 480ms total. The last card
starts 480ms after the first. Each card's own animation runs 300ms. Total
sequence: 480 + 300 = 780ms. If this exceeds 1000ms, reduce the stagger
interval or animate fewer elements.

---

## 4-Act Narrative Structure

Every multi-element animation tells a micro-story in four acts:

### 1. Anticipation (10–20% of total duration)

The wind-up before the main action. Communicates that something is about to
happen.

- A button scales down slightly before bouncing up
- Background dims before a modal enters
- Elements gather or compress before expanding
- Include a ~50ms tension hold at peak anticipation

### 2. Action (30–50%)

The primary communicative motion. This is the main event — the thing the user
watches.

- The modal slides in
- The card flips
- The page transitions
- Use the strongest easing here

### 3. Reaction (10–20%)

Supporting elements respond to the primary action.

- Shadows adjust 50–100ms after the primary motion
- Siblings shift to make room 50–150ms after
- Background elements respond at 20–30% of primary amplitude

### 4. Resolution (20–30%)

The animation settles into its final state.

- Overshoot settles (if the personality archetype allows overshoot)
- 100–200ms of stillness before the next motion can begin
- This breathing room is what makes the animation feel composed

---

## Disney's 12 Principles — UI-Adapted

### 1. Squash & Stretch

Scale roughly `[1.2, 0.8]` on impact, preserving perceived volume (if X
stretches, Y compresses). Use sparingly: appropriate for Playful archetype,
skip entirely for Premium and Corporate.

### 2. Anticipation

A small motion opposite to the main direction, 100–200ms, at 10–20% of the
main magnitude. A button that will bounce up dips down first. A drawer that
will slide right shifts left 2–3px first.

### 3. Staging

Direct the eye to the hero element. Dim non-hero elements to 40–60% opacity.
The hero enters 100–200ms after supporting elements are in place, so it has
the audience's attention.

### 4. Follow-through & Overlapping Action

Child elements are offset 50–150ms behind their parent. A card's title lags
behind the card body. A button's icon follows the button's motion. Trailing
elements offset 100–200ms. This prevents the "everything locked together"
feel of rigid animation.

### 5. Slow In & Slow Out

This is easing: ease-out for entrances, ease-in for exits, sine for ambient.
Never linear for spatial movement.

### 6. Arcs

Movement paths should curve, not travel in straight lines. Add a 10–20px
perpendicular offset at the midpoint of any position animation. Subtle for
Corporate, more pronounced for Playful.

### 7. Secondary Action

A supporting motion at 30–50% of the primary amplitude, offset 50–100ms. A
different easing than the primary. The secondary action enriches without
competing: a shadow that shifts when a card moves, an icon that rotates when
a panel opens.

### 8. Timing

Heavier / larger elements: 400–800ms. Lighter / smaller elements: 100–250ms.
Entrances 30–50% longer than exits.

### 9. Exaggeration

The amount of overshoot and amplification:

| Archetype | Exaggeration |
|---|---|
| Playful | 15–25% |
| Energetic | 10–20% |
| Corporate | 0–5% |
| Premium | 0% |

### 10. Appeal

Smooth curves over sharp angles. Consistent personality across all animations.
No jerky or abrupt motion. If something feels wrong on the 100th viewing, it
was always wrong.

### 11. Solid Drawing (3D Consistency)

Maintain consistent perspective. If elements have shadows, shadows move
consistently with the light source. Scale implies depth: closer = larger.

### 12. Straight Ahead vs. Pose to Pose

For UI animation, always "pose to pose" — define the start and end states
explicitly, let easing handle the in-between. Never procedurally generate
animation frames at runtime for UI motion.

---

## Hero-first staging

When multiple elements enter the screen:

1. **Background / ambient settles first** (0ms)
2. **Supporting elements appear** (staggered, 50–150ms after background)
3. **Hero element enters last** (100–200ms after supporting elements)

The hero gets the audience's attention because everything else is already still.
This is the opposite of the common mistake of animating the hero first while
the rest of the page pops in.

---

## Spatial origin consistency

All elements in a group should enter from the **same direction**. If cards
come from the bottom, all cards come from the bottom. Mixed directions (some
from left, some from right, some from bottom) create visual chaos.

Exception: a deliberate counter-motion effect where the hero moves one
direction and the background shifts the opposite way at 20–30% of the hero's
speed. This is intentional contrast, not inconsistency.

---

## Stillness

After a motion sequence resolves, hold still for 100–200ms before the next
motion can begin. This breathing room:

- Lets the eye confirm the new state
- Creates rhythm (motion → stillness → motion)
- Prevents the "constant fidgeting" feel of continuous animation

If two animations need to happen in rapid succession, the second should feel
like a continuation (overlapping resolution/setup) rather than a separate event.

---

## Layer interaction testing

When a page uses multiple independent animation systems — scroll-triggered
reveals, word-by-word text effects, horizontal snap-scroll, counter animations —
test the layers together after every change. Adding or modifying one layer can
silently break another: a scroll-reveal refactor can remove a beat-caption
animation that was defined in the same ScrollTrigger callback, or two layers can
fight for the same scroll range or z-index when combined.

Layers that work perfectly in isolation may conflict when composed. The most
common failures:

| Failure | Cause |
|---|---|
| A layer stops firing after a code change | The refactored layer's ScrollTrigger replaced or removed a shared callback |
| Two animations stutter at the same scroll position | Overlapping scroll ranges with competing `scrub` values |
| Elements appear above or below the wrong layer | z-index conflicts between pinned and unpinned sections |
| Mobile animations break while desktop works | A layer assumed viewport dimensions that change at mobile widths |

**Pre-merge check:** after any animation change, replay the full scroll from
top to bottom on both desktop and mobile. Verify that every layer fires, in
order, without stalling or skipping.
