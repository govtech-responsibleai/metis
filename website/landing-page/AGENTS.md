# figma-make-app

React + Vite + Tailwind CSS project running inside Figma Make.

## Development Server

A Vite development server is **already running** on `$PORT` (default 8443). You don't need to start it manually.

- Preview URL: The user can access the running app through the preview panel
- Hot reload: Changes to source files are reflected immediately

## Project Structure

This is the canonical project structure. Start with task-relevant files below. Only follow imports or inspect other files when required, when a documented path is missing, or when the repository contradicts this guide.

- `src/main.tsx` - React entrypoint; imports `src/index.css` and mounts `src/App.tsx` into the `#root` element
- `src/App.tsx` - Primary application component and the usual starting point for UI work
- `src/index.css` - Global CSS entrypoint and Tailwind CSS v4 import
- `index.html` - Vite HTML shell containing the `#root` element and loading `src/main.tsx`
- `package.json` - Project dependencies and the Vite build, development, preview, and formatting scripts
- `vite.config.ts` - Vite configuration with React, Tailwind CSS v4, and Figma Make plugins plus the `@` alias for `src`
- `.mise.toml` - Toolchain versions for Node.js and pnpm

## Dependencies

- Runtime: React 19 and React DOM 19
- Styling: Tailwind CSS v4 with the `@tailwindcss/vite` plugin
- Build tooling: Vite 8, TypeScript 5.7, and `@vitejs/plugin-react`
- Formatting: oxfmt

## Styling

This project uses **Tailwind CSS v4** through the `@tailwindcss/vite` plugin configured in `vite.config.ts`. `src/index.css` imports Tailwind with `@import 'tailwindcss';`. Use Tailwind utility classes directly in JSX and put global CSS or Tailwind v4 theme customization in `src/index.css`. This scaffold does not need a Tailwind config file or PostCSS config.

`src/main.tsx` imports `src/index.css`, so global font wiring belongs in `src/index.css`. Keep CSS `@import` statements first, then add any `@font-face` rules and font-family defaults there.

Tailwind emits utility classes in `@layer utilities`, and CSS outside any cascade layer overrides every layer regardless of specificity. Put global element styles, such as resets and defaults for `body`, headings, `button`, or `input`, inside `@layer base { ... }` so utility classes on those elements still apply. Tailwind's Preflight already applies `box-sizing: border-box`, removes default margins, and sets `font: inherit` on form controls, so do not repeat those rules.

## Design

The landing page sells the product, so it is the dynamic and colourful METIS surface. It uses the
full brand palette from [the design guide](../../docs/design.md): the navy hero, paper sections, gold
primary buttons, and an Instrument Serif italic accent in the hero. Keep the colours and fonts in
the `:root` block of `src/index.css`.

### UIUX design kit

When making visual, layout, or animation changes to this page, read the design kit in `uiux/`
before writing code:

1. **`uiux/CONTEXT.md`** — the project's palette, typography, motion archetype, and layout rules
2. **`uiux/DESIGN.md`** — universal design principles (colour tokens, spacing, typography, anti-slop)
3. **`uiux/design-craft/SKILL.md`** — visual quality checklist; run it on every screen you touch
4. **`uiux/motion-design/SKILL.md`** — animation principles; follow the 8-step checklist before writing animation code
5. **`uiux/design-craft/references/ship-checklist.md`** — pre-ship verification (runtime assets, dark-mode hues, mobile layout, copy-animation coupling)

The reference files under `uiux/design-craft/references/` and `uiux/motion-design/references/`
contain the full rules, code patterns, and checklists that the skills above draw from. Consult
them when you need detail on a specific topic (GSAP patterns, choreography, spacing, anti-slop).
