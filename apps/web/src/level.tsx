import { useRef, type KeyboardEvent } from "react";

import type { CardComponent, CardLevel } from "./transport/api";
import { cn, Tooltip } from "./ui";

// A position on an ordered scale as a row of segments: the first `filled` of `count` are solid.
export function LevelBar({
  count,
  filled,
  selected = false,
}: {
  count: number;
  filled: number;
  // Drawn on the selected button of a level input, which has a dark fill.
  selected?: boolean;
}) {
  return (
    <span aria-hidden className="inline-flex gap-0.5">
      {Array.from({ length: count }, (_, i) => (
        <span
          key={i}
          className={cn(
            "h-[5px] w-1.5 rounded-[1px]",
            i < filled
              ? selected
                ? "bg-accent-foreground"
                : "bg-muted-foreground/70"
              : selected
                ? "bg-accent-foreground/30"
                : "bg-border",
          )}
        />
      ))}
    </span>
  );
}

// A read-only level on a card: its label, its bar, and its value. The help shows on hover.
export function LevelChip({ component }: { component: CardLevel }) {
  const filled = component.levels.indexOf(component.value) + 1;
  const chip = (
    <span className="inline-flex items-center gap-2 rounded-md border border-border px-2 py-0.5 text-xs">
      {component.label && (
        <span className="text-muted-foreground">{component.label}</span>
      )}
      <LevelBar count={component.levels.length} filled={filled} />
      <span className="font-medium text-foreground">{component.value}</span>
    </span>
  );
  if (!component.help) return chip;
  return (
    <Tooltip
      label={component.help}
      className="w-fit"
      focusable
      ariaLabel={`${component.label ?? ""} ${component.value}`.trim()}
    >
      {chip}
    </Tooltip>
  );
}

// One choice on an ordered scale, as a compact segmented control. The choices run from the
// lowest to the highest. It is a radio group: Tab moves to it, and the arrow keys change it.
export function LevelInput({
  ariaLabel,
  value,
  choices,
  disabled,
  onChange,
}: {
  ariaLabel: string;
  value: string;
  choices: readonly { value: string; label: string }[];
  disabled?: boolean;
  onChange: (value: string) => void;
}) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const current = choices.findIndex((choice) => choice.value === value);
  const move = (event: KeyboardEvent, index: number) => {
    const step =
      event.key === "ArrowRight" || event.key === "ArrowDown"
        ? 1
        : event.key === "ArrowLeft" || event.key === "ArrowUp"
          ? -1
          : 0;
    if (step === 0) return;
    event.preventDefault();
    const next = (index + step + choices.length) % choices.length;
    onChange(choices[next].value);
    buttons.current[next]?.focus();
  };
  return (
    <div
      role="radiogroup"
      aria-label={ariaLabel}
      className="inline-flex w-fit gap-px rounded-md border border-border p-0.5"
    >
      {choices.map((choice, i) => {
        const selected = i === current;
        return (
          <button
            key={choice.value}
            ref={(element) => {
              buttons.current[i] = element;
            }}
            type="button"
            role="radio"
            aria-checked={selected}
            tabIndex={selected || (current < 0 && i === 0) ? 0 : -1}
            disabled={disabled}
            onClick={() => onChange(choice.value)}
            onKeyDown={(event) => move(event, i)}
            className={cn(
              "inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs",
              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
              "disabled:cursor-not-allowed disabled:opacity-50",
              selected
                ? "bg-accent font-medium text-accent-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground",
            )}
          >
            <LevelBar
              count={choices.length}
              filled={i + 1}
              selected={selected}
            />
            {choice.label}
          </button>
        );
      })}
    </div>
  );
}

// Adjacent items of one kind share a row, such as the two ratings of a Behaviour. Each run of
// matching items becomes one array, and every other item stays as it is.
export function runsOf<T, R extends T>(
  items: readonly T[],
  matches: (item: T) => item is R,
): (T | R[])[] {
  const out: (T | R[])[] = [];
  for (const item of items) {
    const last = out[out.length - 1];
    if (!matches(item)) out.push(item);
    else if (Array.isArray(last)) last.push(item);
    else out.push([item]);
  }
  return out;
}

export function isLevel(component: CardComponent): component is CardLevel {
  return component.type === "level";
}
