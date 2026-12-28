import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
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

const src = (file) => readFileSync(new URL(file, import.meta.url), "utf8");
const found = (text, pattern) => Array.from(text.matchAll(pattern), ([, one]) => one);

function shown() {
  const from = (files) => globSync(files, { cwd: import.meta.dirname }).map(src);
  const shared = src("../../backend/handlers/scenarios.py").match(/^MAX_SHARED = (\d+)/m)[1];
  return new Set([
    ...Object.values(CHECKLIST),
    ...from("*.svelte*").flatMap((text) => found(text, /\bt\("([^"]+)"/g)),
    ...found(src("api.js"), /message = "([^"]+)"/g),
    ...from("../../backend/data/*.json").map((text) => JSON.parse(text).title),
    ...from("../../backend/{handlers,views}/*.py").flatMap((text) => found(text, /HTTPException\(\d+, f?"([^"]+)"/g)).map((text) => text.replace("{MAX_SHARED}", shared)),
  ]);
}

const marks = (text) => (text.match(/\{\w+\}|[[\]]/g) ?? []).sort();

for (const code of Object.keys(LANGUAGES).filter((code) => code !== "en-IN")) {
  test(`translates everything into ${code}`, () => {
    const words = JSON.parse(src(`locales/${code}.json`));
    assert.deepEqual(Object.keys(words).sort(), [...shown()].sort());
    for (const [text, translation] of Object.entries(words)) {
      assert.ok(translation.trim(), text);
      assert.deepEqual(marks(translation), marks(text), text);
    }
  });
}
