import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { CHECKLIST } from "./checklist.js";
import { LANGUAGES } from "./languages.js";

function keys(file, pattern) {
  const text = readFileSync(new URL(`../../backend/${file}`, import.meta.url), "utf8");
  return Array.from(text.matchAll(pattern), ([, key]) => key).sort();
}

test("shows every checklist item the backend grades", () => {
  assert.deepEqual(Object.keys(CHECKLIST).sort(), keys("data/checklist.yaml", /^(\w+):/gm));
});

test("offers every language the caller speaks", () => {
  assert.deepEqual(Object.keys(LANGUAGES).sort(), keys("pipe/languages.py", /^\s*"([\w-]+)":/gm));
});
