# GSAP Patterns

GreenSock Animation Platform best practices, ScrollTrigger recipes, and
performance rules. Use this when implementing animations with GSAP (instead of
or alongside CSS transitions).

---

## Core API

### Tween types

```js
// Animate TO target values (most common)
gsap.to(".element", { x: 100, opacity: 1, duration: 0.5 });

// Animate FROM values (element starts displaced, animates to natural state)
gsap.from(".element", { y: 50, opacity: 0, duration: 0.5 });

// Explicit start AND end (safest for animations that replay)
gsap.fromTo(".element",
  { y: 50, opacity: 0 },
  { y: 0, opacity: 1, duration: 0.5 }
);
```

**Prefer `fromTo()` over `from()`** when animations restart or reverse. `from()`
records the current state at creation time, which causes bugs when the element
has already been animated.

### Transform shorthands

Always use GSAP's transform shorthands instead of CSS transform syntax:

| GSAP property | CSS equivalent |
|---|---|
| `x`, `y` | `translateX`, `translateY` |
| `rotation` | `rotate` |
| `scale`, `scaleX`, `scaleY` | `scale` |
| `xPercent`, `yPercent` | `translate` with `%` |
| `skewX`, `skewY` | `skew` |

Use `xPercent` / `yPercent` instead of string values like `x: "-50%"`.

### Stagger

Offset start times across multiple targets:

```js
gsap.to(".card", {
  y: 0,
  opacity: 1,
  stagger: 0.08,  // 80ms between each
  duration: 0.4,
  ease: "power2.out"
});
```

**Stagger budget:** Total stagger duration (count × interval) should stay under
500ms. For 6 cards at 80ms each = 480ms (acceptable). For 10 items, reduce to
40ms each.

### Relative values

```js
gsap.to(".el", { x: "+=20" });   // 20px right from current
gsap.to(".el", { x: "-=20" });   // 20px left from current
gsap.to(".el", { rotation: "+=90" });  // rotate 90° from current
```

### Utility: toArray

Always use `gsap.utils.toArray()` when working with multiple elements:

```js
const cards = gsap.utils.toArray(".card");
cards.forEach(card => {
  // Per-element event listeners or animations
});
```

---

## Timeline

Timelines sequence multiple animations with precise control.

```js
const tl = gsap.timeline({
  defaults: { duration: 0.4, ease: "power2.out" }
});

tl.to(".hero", { opacity: 1 })
  .to(".subtitle", { y: 0, opacity: 1 }, "-=0.2")  // overlap by 200ms
  .to(".cta", { scale: 1 }, "+=0.1");                // 100ms gap
```

### Position parameters

| Syntax | Meaning |
|---|---|
| `3` | Absolute: at 3 seconds |
| `"+=1"` | 1 second after the previous tween ends |
| `"-=0.2"` | 0.2 seconds before the previous tween ends (overlap) |
| `"myLabel"` | At the named label |
| `"myLabel+=0.5"` | 0.5s after the label |
| `"<"` | At the same start time as the previous tween |
| `">"` | At the end of the previous tween (default) |

### Labels

Use labels for semantic organisation instead of hardcoded times:

```js
tl.addLabel("enter")
  .to(".bg", { opacity: 1 }, "enter")
  .to(".text", { y: 0 }, "enter+=0.1")
  .addLabel("reveal")
  .to(".cta", { scale: 1 }, "reveal");
```

### Nesting

Modularise complex animations into functions, then combine:

```js
function heroEntrance() {
  return gsap.timeline()
    .from(".hero-title", { y: 40, opacity: 0, duration: 0.6 })
    .from(".hero-subtitle", { y: 20, opacity: 0, duration: 0.4 }, "-=0.3");
}

function ctaEntrance() {
  return gsap.timeline()
    .from(".cta-button", { scale: 0.9, opacity: 0, duration: 0.3 });
}

// Master timeline
const master = gsap.timeline();
master.add(heroEntrance())
      .add(ctaEntrance(), "-=0.2");
```

### Control

```js
tl.pause();
tl.play();
tl.reverse();
tl.seek(1.5);       // Jump to 1.5 seconds
tl.progress(0.5);   // Jump to 50%
tl.timeScale(2);    // Double speed
```

**Pre-create animations** and store them. Never recreate inside event handlers —
it causes memory leaks and timing inconsistencies.

---

## ScrollTrigger

### Basic setup

```js
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
gsap.registerPlugin(ScrollTrigger);
```

Always register the plugin — without this, tree-shaking may remove it.

### Progressive reveal (the most common pattern)

```js
gsap.utils.toArray(".reveal").forEach(el => {
  gsap.from(el, {
    y: 40,
    opacity: 0,
    duration: 0.6,
    ease: "power2.out",
    scrollTrigger: {
      trigger: el,
      start: "top 85%",    // trigger when top of element hits 85% of viewport
      toggleActions: "play none none none"
    }
  });
});
```

### Scrub (scroll-linked animation)

```js
gsap.to(".parallax-bg", {
  y: 200,
  ease: "none",
  scrollTrigger: {
    trigger: ".hero",
    start: "top top",
    end: "bottom top",
    scrub: 1  // 1-second smoothing catch-up
  }
});
```

| `scrub` value | Behaviour |
|---|---|
| `true` | Direct link to scroll position (can feel jerky) |
| `1` | 1-second smooth catch-up (recommended) |
| `0.5` | Faster catch-up, more responsive |
| `2` | Slower, floatier |

### Pinning

```js
gsap.to(".pinned-content", {
  x: "-300%",  // horizontal scroll through panels
  ease: "none",
  scrollTrigger: {
    trigger: ".pinned-section",
    pin: true,
    start: "top top",
    end: "+=3000",  // pin for 3000px of scroll
    scrub: 1
  }
});
```

**Critical rule:** Never animate the pinned element itself — animate its
children. GSAP wraps pinned elements in a container, and animating the wrapper
creates conflicts.

### Start / End syntax

```
"[trigger-position] [scroller-position]"
```

| Value | Meaning |
|---|---|
| `"top top"` | Trigger's top hits viewport top |
| `"top center"` | Trigger's top hits viewport center |
| `"top 85%"` | Trigger's top hits 85% from viewport top |
| `"bottom top"` | Trigger's bottom hits viewport top |
| `"+=300"` | 300px past the start position |

### Snap

```js
scrollTrigger: {
  snap: {
    snapTo: 1 / 4,         // snap to quarter-points
    duration: { min: 0.2, max: 0.5 },
    ease: "power2.inOut"
  }
}
```

### toggleActions

Four states: `onEnter`, `onLeave`, `onEnterBack`, `onLeaveBack`.
Four actions: `play`, `pause`, `resume`, `reverse`, `restart`, `reset`,
`complete`, `none`.

```js
toggleActions: "play reverse play reverse"  // plays forward/backward on scroll
toggleActions: "play none none none"        // play once only
```

---

## Performance rules

1. **GPU-friendly properties only.** `transform` and `opacity` don't trigger
   layout. Avoid `width`, `height`, `margin`, `padding`, `filter`,
   `box-shadow` in animations.

2. **Never mix CSS transitions with GSAP.** CSS transitions fight GSAP on every
   frame. Remove all CSS `transition` properties from GSAP-animated elements.

3. **Always initialise transforms with GSAP**, not CSS. Browsers report
   computed transform values inaccurately; GSAP tracks its own state.

4. **Pre-create, don't recreate.** Build timelines once, store them, and
   control playback with `.play()` / `.reverse()` / `.restart()`. Creating new
   tweens inside event handlers leaks memory.

5. **Use `invalidateOnRefresh: true`** in ScrollTrigger for layouts that change
   size (responsive, dynamic content).

6. **Create ScrollTriggers in document order** (top to bottom). Out-of-order
   creation causes calculation errors with pinning.

7. **Avoid `content-visibility: auto`** on sections with ScrollTriggers. It
   breaks height calculations.

---

## Common mistakes

| Mistake | Fix |
|---|---|
| `from()` bugs on replay | Use `fromTo()` for animations that restart |
| Initial state set in CSS | Set initial transforms with `gsap.set()` |
| Recreating tweens in handlers | Pre-create; use `.play()` / `.reverse()` |
| CSS transitions on GSAP elements | Remove all `transition:` from those elements |
| `x: "-50%"` string syntax | Use `xPercent: -50` instead |
| Adding tweens to finished timelines | Use control methods, not `.to()` on a completed TL |
| Missing `gsap.registerPlugin()` | Always register — tree-shaking removes it otherwise |
