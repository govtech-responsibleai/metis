# Context Builder

Guided setup for `CONTEXT.md` — the project-specific design identity file.
Run this skill when `CONTEXT.md` is empty or when the project's design
direction needs to change.

---

## When to use

- First time setting up the uiux kit in a project
- After a major rebrand or design direction change
- When `CONTEXT.md` is blank or contains only the comment header

## What this skill does

1. Reads the repo to build a draft context automatically
2. Walks the user through 7 steps, proposing answers and asking for corrections
3. Writes the final answers to `CONTEXT.md`
4. All other uiux files remain frozen — only `CONTEXT.md` changes

---

## Step 0: Read the repo

Before asking the user anything, gather context automatically. Read these files
if they exist (skip any that don't):

- `package.json` — project name, description, dependencies (what framework,
  what UI library)
- `README.md` — what the project is and who it's for
- Any existing design files (`design.md`, `DESIGN.md`, `design-tokens.*`,
  `tailwind.config.*`, `globals.css`, `index.css`, `theme.*`)
- `AGENTS.md` or `CLAUDE.md` — project conventions
- The tech stack from dependencies (React? Vue? Svelte? Tailwind? shadcn?)

From this, draft a proposed context. Present it to the user and say:

> "I read through the repo. Here's what I understand about the project. I'll
> walk you through 7 steps to define the design identity — I'll propose answers
> based on what I found, and you correct anything that's off."

---

## Step 1: Product identity

**Goal:** Establish what this is, who it's for, and what it should feel like.

Ask the user to confirm or correct:

- **Product name** — from package.json or README
- **One-line description** — what does this product do?
- **Audience** — who uses it? (developers, general public, enterprise,
  students, government officers, etc.)
- **Essence** — one sentence capturing the feeling. Examples:
  - "Calm competence — a tool that earns trust through clarity"
  - "Playful discovery — learning should feel like exploring"
  - "Quiet authority — data speaks, the interface listens"

If the user doesn't have an essence, propose one based on the audience and
product type. Government/enterprise products tend toward calm competence.
Consumer products toward warmth. Developer tools toward minimal precision.

**Write to CONTEXT.md:**

```markdown
## 1. Product identity

- **Name:** [name]
- **Description:** [one line]
- **Audience:** [who]
- **Essence:** [one sentence]
```

---

## Step 2: Colour palette

**Goal:** Define the project's colours.

Check for existing colours in CSS files, Tailwind config, or design files.
If colours exist, present them and ask if they should be kept, adjusted, or
replaced.

If no colours exist, propose a palette based on the essence from Step 1:

- Calm/professional → navy, slate, cool greys with a warm accent
- Playful/consumer → bright primary, complementary accent, warm neutrals
- Technical/developer → monochrome with a single saturated accent
- Government/institutional → muted, accessible, light-background-first

For each palette, define:

- **Primary** — the main brand colour (1 colour)
- **Accent** — a secondary colour for highlights and interactive states (1 colour)
- **Neutrals** — background, surface, text, muted text, borders (5–7 values)
- **Status** — success, error, warning, neutral (4 colours)

Verify contrast: primary on white ≥ 4.5:1, accent on white ≥ 4.5:1 (or note
that it's decorative-only).

**Write to CONTEXT.md:**

```markdown
## 2. Colour palette

| Role | Light | Dark | Notes |
|---|---|---|---|
| Primary | #______ | #______ | [use] |
| Accent | #______ | #______ | [use] |
| Background | #______ | #______ | |
| Surface | #______ | #______ | Cards, panels |
| Text | #______ | #______ | |
| Muted text | #______ | #______ | |
| Border | #______ | #______ | |
| Success | #______ | #______ | |
| Error | #______ | #______ | |
| Warning | #______ | #______ | |
| Neutral | #______ | #______ | |

Dark mode: [yes / no / system-only]
```

If the user says "I don't have colours yet," propose a palette and iterate.
If they say "suggest something," make a specific recommendation, not a list of
options.

---

## Step 3: Typography

**Goal:** Choose font families and their roles.

Check for existing font imports in CSS or HTML files.

If fonts exist, present them. If not, propose based on the essence:

- **Corporate/government:** Inter, IBM Plex Sans, or the SGDS default
- **Premium/editorial:** a distinctive sans (Instrument Sans, General Sans) + a serif accent
- **Playful/consumer:** a rounded or humanist sans (Nunito, Figtree, DM Sans)
- **Technical/developer:** a geometric sans (Geist, Space Grotesk) + a monospace

Define roles:

- **Text** — the primary reading face (body, labels, buttons)
- **Display** — headings and hero text (can be the same as Text, or a serif/accent)
- **Mono** — code, data, IDs (JetBrains Mono, Fira Code, etc.)

Note: the generic rules already set the type scale (Minor Third 1.200), line
heights, and line lengths. This step only picks the families.

**Write to CONTEXT.md:**

```markdown
## 3. Typography

| Role | Family | Weight range | Notes |
|---|---|---|---|
| Text | [font] | 400–700 | Body, labels, buttons |
| Display | [font] | 300–700 | Headings, hero text |
| Mono | [font] | 400 | Code, data, metrics |
```

---

## Step 4: Motion personality

**Goal:** Pick one of the four archetypes from the motion-design skill.

Present the options with what each implies:

| Archetype | Duration | Easing | Overshoot | Good for |
|---|---|---|---|---|
| **Playful** | 150–300ms | ease-out-back | 10–20% | Consumer, games, fun |
| **Premium** | 350–600ms | cubic-bezier(0.4,0,0.2,1) | 0% | Luxury, editorial |
| **Corporate** | 200–400ms | cubic-bezier(0.2,0,0,1) | 0–3% | Business, government |
| **Energetic** | 100–250ms | ease-out-expo | 15–30% | Dashboards, creative tools |

The user picks one. This archetype drives 80% of the project's animations
through the motion-design skill's rules.

**Write to CONTEXT.md:**

```markdown
## 4. Motion personality

**Archetype:** [Playful / Premium / Corporate / Energetic]

Signature easing: [the archetype's easing]
Duration palette:
- Quick: [tooltip/button range]ms
- Standard: [card/modal range]ms
- Slow: [page transition range]ms

Entrance pattern: [fade-up / scale-in / slide-right / custom]
```

---

## Step 5: Layout & surface

**Goal:** Define radius tiers, density, and surface treatment.

Propose based on essence and motion archetype:

- **Radius tiers** — 2–3 values. Playful skews rounder (8/16/24), Corporate
  skews tighter (4/8/12), Premium can go sharp (2/8) or soft (8/16).
- **Density** — compact (data-heavy), comfortable (balanced), spacious (reading)
- **Surface treatment** — borders (flat, structured) or shadows (layered, depth)
  or mixed
- **Dark mode** — yes, no, system-only, or "later"

**Write to CONTEXT.md:**

```markdown
## 5. Layout & surface

**Radius tiers:**
- Small: [N]px — buttons, badges, inputs
- Standard: [N]px — cards, modals, tooltips
- Large: [N]px — hero elements, feature panels (optional)

**Density:** [compact / comfortable / spacious]
**Surface separation:** [borders / shadows / mixed]
**Dark mode:** [yes / no / system-only / later]
```

---

## Step 6: Voice & tone

**Goal:** Set the communication register.

Present a spectrum and ask the user to place their project:

```
Formal ←————————→ Conversational ←————————→ Playful
  │                      │                      │
  "Submit request"    "Save changes"      "Let's go!"
  "An error occurred" "Something broke"   "Oops!"
```

Also ask about:
- **Vocabulary to use** — any domain terms to prefer
- **Vocabulary to avoid** — any words that are off-brand

**Write to CONTEXT.md:**

```markdown
## 6. Voice & tone

**Register:** [formal / conversational / playful]
**Prefer:** [terms to use, e.g. "experiment" not "test"]
**Avoid:** [terms to ban, e.g. "synergy", "leverage"]
```

---

## Step 7: Guardrails & overrides

**Goal:** Project-specific rules that add to or override the generic kit.

Ask: "Are there any design rules specific to this project? Things you always
want or never want, beyond what the generic rules cover?"

Examples to prompt thinking:
- "We never use modals — everything is inline"
- "Accent colour is reserved for one specific state"
- "We follow SGDS component specs exactly"
- "We want scroll-triggered animations on the landing page" (overrides
  anti-slop rule #49 about bounce, or generic motion restraint)

**Overrides** are rules from the frozen files that this project intentionally
breaks. Each override must state *which rule* and *why*:

**Write to CONTEXT.md:**

```markdown
## 7. Guardrails

Project-specific rules (max 10):
1. [rule]
2. [rule]
...

## 8. Overrides

Generic rules this project intentionally breaks:

| Rule | File | Reason |
|---|---|---|
| [which rule] | [which file] | [why this project breaks it] |
```

If the user has no overrides, write "None — all generic rules apply."

---

## After setup

Once all 7 steps are complete and written to `CONTEXT.md`:

1. Read back the full `CONTEXT.md` to the user for a final review
2. Ask if anything needs adjustment
3. Confirm that the setup is complete

From this point forward, any design work in the project reads `CONTEXT.md`
alongside the frozen generic files. The generic rules supply the structure;
`CONTEXT.md` supplies the identity.

---

## Updating CONTEXT.md later

The user can re-run this skill at any time. To update a single section, the
user can also edit `CONTEXT.md` directly — it's a plain markdown file. The
skill is a convenience for the initial setup and major changes, not a
gatekeeper.
