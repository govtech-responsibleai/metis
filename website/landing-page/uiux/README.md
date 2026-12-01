# uiux/ — Portable UI/UX Design Kit

A self-contained set of design rules, anti-slop checks, and animation
principles for Claude Code. Copy this folder into any project to get a
consistent definition of what good UI/UX looks like.

## How it works

Everything except `CONTEXT.md` is frozen — universal rules that don't change
between projects. `CONTEXT.md` is the only file you customise. It holds your
project's palette, fonts, motion archetype, tone, and any overrides. Documenting
these choices before coding prevents the same design decisions from being
re-argued in every commit.

```
uiux/
├── README.md                    ← you are here
├── CONTEXT.md                   ← project-specific (the only file you change)
├── DESIGN.md                    ← universal design principles (frozen)
├── context-builder/
│   └── SKILL.md                 ← guided setup for CONTEXT.md
├── design-craft/
│   ├── SKILL.md                 ← visual quality checklist (frozen)
│   └── references/
│       ├── anti-slop.md         ← 68 AI slop detection rules
│       ├── typography.md        ← type scale, weights, line height
│       ├── spacing-layout.md    ← 4-point spacing, grid, layout principles
│       ├── craft-rules.md       ← implementation polish
│       └── ship-checklist.md    ← pre-ship verification for marketing pages
└── motion-design/
    ├── SKILL.md                 ← animation principles (frozen)
    └── references/
        ├── timing-easing.md     ← duration tables, cubic beziers
        ├── gsap-patterns.md     ← GSAP + ScrollTrigger patterns
        ├── choreography.md      ← multi-element coordination
        └── quality-checklist.md ← motion quality verification
```

## Setup

### Step 1: Copy the folder

Copy the entire `uiux/` directory into your project.

### Step 2: Populate CONTEXT.md

Two ways to run the context-builder:

**Option A — Register as a skill (recommended).** Create a pointer file so
Claude Code discovers it automatically:

```bash
# Create the skill directory (adjust path to your project's convention)
mkdir -p .agents/skills/context-builder

# Write a one-line pointer
cat > .agents/skills/context-builder/SKILL.md << 'EOF'
---
name: context-builder
description: Guided setup for the uiux design kit. Reads the repo, walks the user through 7 steps (identity, palette, typography, motion, layout, voice, guardrails), and writes the answers to CONTEXT.md. Run this when CONTEXT.md is empty or when the design direction changes.
---

Read and follow the full instructions in `uiux/context-builder/SKILL.md`.
The target file is `uiux/CONTEXT.md`.
EOF
```

Then invoke it in Claude Code by saying "run the context-builder skill" or
mentioning that `CONTEXT.md` is empty during any design conversation.

**Option B — Manual invocation.** Tell Claude directly:

> Read `uiux/context-builder/SKILL.md` and follow it to populate
> `uiux/CONTEXT.md`.

This works without any registration but you have to ask each time.

### Step 3: Design

Once `CONTEXT.md` is populated, all design work reads it alongside the frozen
rules. Point Claude to the kit when starting design work:

> Read the uiux/ kit (start with CONTEXT.md, then DESIGN.md) and use it for
> this task.

## Updating

- **Change your project's identity:** Edit `CONTEXT.md` directly, or re-run
  the context-builder to start from scratch.
- **Override a generic rule:** Add it to the Overrides section of `CONTEXT.md`
  with the rule reference and your reasoning.
- **The frozen files** should not be edited per-project. If you find a rule
  that's wrong for everyone, fix it at the source and re-distribute.

## Sources

The rules are synthesised from:

- [SGDS](https://www.designsystem.tech.gov.sg) — Singapore Government Design System
- [impeccable.style](https://impeccable.style) — AI slop detection (68 rules)
- [DX Harness](https://dx-harness.app.tc1.airbase.sg) — Design skill control catalogue
- [GSAP](https://gsap.com) — Animation platform best practices
- [Lottiefiles motion-design-skill](https://github.com/lottiefiles/motion-design-skill) — Motion principles
- [MOE Xperience](https://xperience.moe.gov.sg/2026/) — Education sector UX patterns
