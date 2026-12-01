# Motion Quality Checklist

Critical rules, a 10-point diagnostic for debugging animation problems, and
accessibility verification. Use this as the final review pass before shipping
any animation.

---

## Critical rules — never break these

1. **Never linear for spatial movement.** Linear is only for spinners, progress
   bars, and timers. All position, scale, and rotation animations must use
   eased curves.

2. **Never opacity-only for important state changes.** If something appears or
   disappears, pair the opacity change with a position or scale shift. Opacity
   alone is invisible at speed and fails to communicate direction.

3. **Never exceed 1/3 of the screen without a keyframe change.** Long-distance
   motion needs a midpoint where the easing or property changes. Otherwise the
   eye loses track.

4. **Always three motion layers.** Primary (the main action), secondary
   (supporting detail at 30–50%), ambient (background at 10–20%). Missing
   layers make animation feel flat and mechanical.

5. **Stagger total under 500ms.** The time from the first element starting to
   the last element starting must not exceed 500ms (600ms max for dramatic
   hero sequences).

6. **No layout-triggering properties in animations.** Don't animate `width`,
   `height`, `margin`, `padding`, `top`, `left`. Use `transform` (translate,
   scale) and `opacity` for the primary motion.

7. **No bounce or elastic on routine UI.** Dialogs, dropdowns, and panels use
   standard ease-out. Bounce and elastic are reserved for Playful archetype
   products, and even then only on hero moments.

8. **Same interaction = same animation.** A button click plays the same
   transition every time. Don't randomise or vary animations for the same
   action.

---

## 10-Point Troubleshooting Diagnostic

When an animation feels wrong, check these in order:

| # | Check | Common fix |
|---|---|---|
| 1 | Is the easing linear? | Switch to ease-out (entrance) or ease-in (exit) |
| 2 | Does the duration match the element type? | Consult the duration table |
| 3 | Are primary + secondary layers both present? | Add a secondary motion (shadow, icon shift) |
| 4 | Is the personality archetype consistent? | Check that easing/duration match the chosen archetype |
| 5 | Is the directional easing correct? | ease-out for entering, ease-in for leaving |
| 6 | Is the 1/3 screen distance rule respected? | Add an intermediate keyframe for long motion |
| 7 | Is the 1/3 element rule respected? | Reduce simultaneous animations |
| 8 | Is there follow-through? | Offset child elements 50–150ms behind parent |
| 9 | Does every motion have a purpose? | Remove decorative animation that communicates nothing |
| 10 | Is it tolerable on the 100th viewing? | If it annoys you after 5 replays, simplify it |
| 11 | Were all animation layers tested together after the last change? | Replay the full scroll top-to-bottom; a change to one layer can silently break another |

**The "100th viewing" test.** An animation is seen hundreds of times by regular
users. What feels delightful on first view becomes irritating by the tenth if it
is too long, too bouncy, or too attention-grabbing. When in doubt, make it
shorter and simpler.

---

## Accessibility verification

### prefers-reduced-motion (mandatory)

Every animation must check and respect this media query:

```css
@media (prefers-reduced-motion: reduce) {
  *,
  *::before,
  *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important;
    scroll-behavior: auto !important;
  }
}
```

Or, more selectively:

```css
@media (prefers-reduced-motion: reduce) {
  .animated-element {
    /* Replace slide with fade */
    transform: none !important;
    /* Keep opacity but make it instant */
    transition: opacity 100ms ease-out;
  }
}
```

**What to do when reduced motion is active:**

| Original | Reduced-motion replacement |
|---|---|
| Slide in from offscreen | Fade in (opacity only) |
| Bounce / spring / elastic | Simple ease-out |
| Parallax scrolling | Static positioning |
| Auto-playing loops | Paused, user-triggered only |
| Staggered entrance cascade | All elements appear at once (opacity) |
| Scale + rotate | Opacity-only transition |

**Keep opacity transitions** — they are the gentlest form of motion and
generally acceptable for users who prefer reduced motion.

### Vestibular triggers — avoid

These can cause motion sickness or disorientation:

- Large zoom animations (> 200% scale change)
- Spinning or rotating elements > 100px
- Parallax with more than 2 layers
- Rapid screen-shake effects
- Full-screen flash or strobe
- Continuous background movement while reading

### Consistency

- Same interaction = same animation, every time
- Don't randomise motion or vary it contextually for the same action
- Users learn the motion language; breaking it mid-session confuses

### Pause controls

- Any animation longer than 5 seconds must have a visible pause button
- Auto-playing carousels or slideshows must be pausable
- Background video must be pausable
- The pause state must persist (don't auto-resume after a timeout)

### Information independence

Motion must never be the sole carrier of meaning. Every motion-based state
change must also be communicated through:

- A visible label or text change
- An icon change
- A colour change that meets contrast requirements
- An ARIA attribute update for screen readers

If the animation were removed entirely, the interface should still be fully
usable and all state changes visible.

---

## Performance verification

| Metric | Target | Measurement |
|---|---|---|
| Frame rate | 60fps (16.67ms/frame) | DevTools Performance tab |
| Animation logic | < 10ms per frame | DevTools flame chart |
| Animated elements | ≤ 20 per viewport | Count in DOM |
| Properties animated | transform + opacity only | Inspect computed styles |
| Jank (dropped frames) | 0 during interaction | Performance monitor |

**30fps is acceptable** only for ambient/background animation that is not
interactive and not in the user's focal area.

If performance targets are missed:
1. Reduce the number of animated elements
2. Switch from JS to CSS animations (browser-optimised)
3. Remove secondary/ambient layers
4. Use `will-change: transform` on the specific stuttering element
5. Simplify easing (custom beziers are slightly more expensive than named ones)
