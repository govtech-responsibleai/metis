import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";

import { FormFields } from "./Conversation";
import { LevelChip } from "./level";
import { text } from "./markup.test-helper";
import type { FormRequest } from "./transport/api";

const help = "How much it matters that the target does this correctly.";
const field = { value: "", placeholder: "", required: true, multiline: false };
const choices = [
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
];

test("a level field is a radio group that checks its value and keeps its help off the page", () => {
  const fields: FormRequest["fields"] = [
    {
      ...field,
      id: "importance",
      label: "Importance",
      input_type: "level",
      choices,
      help,
    },
    {
      ...field,
      id: "complexity",
      label: "Complexity",
      input_type: "level",
      choices,
      help,
    },
  ];
  const markup = renderToStaticMarkup(
    <FormFields
      fields={fields}
      values={{ importance: "high", complexity: "low" }}
      disabled={false}
      onChange={() => {}}
    />,
  );

  const groups = [
    ...markup.matchAll(/<div role="radiogroup" aria-label="([^"]+)"/g),
  ].map(([, label]) => label);
  assert.deepEqual(groups, ["Importance", "Complexity"]);
  const checked = [
    ...markup.matchAll(/<button[^>]*aria-checked="true"[^>]*>(.*?)<\/button>/g),
  ].map(([, inner]) => text(inner ?? ""));
  assert.deepEqual(checked, ["High", "Low"]);
  assert.ok(!text(markup).includes(help));
});

test("a level chip shows its label and its value", () => {
  const markup = renderToStaticMarkup(
    <LevelChip
      component={{
        type: "level",
        label: "Complexity",
        levels: ["Low", "Medium", "High"],
        value: "Medium",
        help,
      }}
    />,
  );

  assert.equal(text(markup), "ComplexityMedium");
});
