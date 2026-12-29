import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { afterEach, beforeEach, test } from "node:test";
import { compileModule } from "svelte/compiler";

registerHooks({
  load(url, context, next) {
    if (!url.endsWith(".svelte.js")) return next(url, context);
    return { format: "module", shortCircuit: true, source: compileModule(readFileSync(new URL(url), "utf8"), { generate: "server", filename: url }).js.code };
  },
});
const { kept, refresh, setAdded } = await import("./kept.svelte.js");

const real = globalThis.fetch;
let asked;

beforeEach(() => {
  asked = [];
  globalThis.fetch = (url, { method }) => new Promise((done) => {
    asked.push({ what: `${method} ${url}`, answer: (body, status = 200) => done(new Response(JSON.stringify(body), { status })) });
  });
  Object.assign(kept, { scenarios: [{ slug: "a", added: false }], calls: { items: [1], pages: 1 } });
});
afterEach(() => { globalThis.fetch = real; });

const list = (added, slug = "a") => ({ items: [{ slug, added }], pages: 1 });
const added = () => kept.scenarios.map((one) => one.added);

test("keeps showing the last list until the new one is here", async () => {
  const done = refresh("scenarios");
  assert.deepEqual(added(), [false]);
  asked[0].answer(list(true));
  await done;
  assert.deepEqual(added(), [true]);
  assert.equal(asked[0].what, "GET /api/scenarios?size=100&page=1");
});

test("keeps the first page of calls and how many there are", async () => {
  const done = refresh("calls");
  asked[0].answer({ items: [2, 1], pages: 3 });
  await done;
  assert.deepEqual(kept.calls, { items: [2, 1], pages: 3 });
  assert.equal(asked[0].what, "GET /api/attempts?size=24&page=1");
});

test("doesn't let an older answer replace a newer one", async () => {
  const [older, newer] = [refresh("calls"), refresh("calls")];
  asked[1].answer({ items: [3, 2, 1] });
  await newer;
  asked[0].answer({ items: [2, 1] });
  await older;
  assert.deepEqual(kept.calls.items, [3, 2, 1]);
});

test("shows answers that arrive in order as they come", async () => {
  const [older, newer] = [refresh("calls"), refresh("calls")];
  asked[0].answer({ items: [2, 1] });
  await older;
  assert.deepEqual(kept.calls.items, [2, 1]);
  asked[1].answer({ items: [3, 2, 1] });
  await newer;
  assert.deepEqual(kept.calls.items, [3, 2, 1]);
});

test("keeps the last list when a new one fails, and says so", async () => {
  const done = refresh("scenarios");
  asked[0].answer({ detail: "no" }, 500);
  await assert.rejects(done, { status: 500 });
  assert.deepEqual(added(), [false]);
});

test("adds and removes a scenario", async () => {
  for (const [wanted, method] of [[true, "PUT"], [false, "DELETE"]]) {
    const done = setAdded("a", wanted);
    assert.deepEqual(added(), [!wanted]);
    asked.at(-1).answer(null);
    await done;
    assert.equal(asked.at(-1).what, `${method} /api/scenarios/a/batch`);
    assert.deepEqual(added(), [wanted]);
  }
});

test("doesn't let a list read before an add undo it", async () => {
  const before = refresh("scenarios");
  const adding = setAdded("a", true);
  const during = refresh("scenarios");
  asked[1].answer(null);
  await adding;
  for (const one of [asked[0], asked[2]]) one.answer(list(false));
  await Promise.all([before, during]);
  assert.deepEqual(added(), [true]);

  const after = refresh("scenarios");
  asked[3].answer(list(false));
  await after;
  assert.deepEqual(added(), [false]);
});

test("marks the newest list when it arrives before the add finishes", async () => {
  const adding = setAdded("a", true);
  const during = refresh("scenarios");
  asked[1].answer(list(false));
  await during;
  asked[0].answer(null);
  await adding;
  assert.deepEqual(added(), [true]);
});

test("changes nothing when an add fails", async () => {
  const before = refresh("scenarios");
  const adding = setAdded("a", true);
  asked[1].answer({ detail: "no" }, 404);
  await assert.rejects(adding, { status: 404 });
  assert.deepEqual(added(), [false]);
  asked[0].answer(list(false, "b"));
  await before;
  assert.equal(kept.scenarios[0].slug, "b");
});

test("copes when the scenario is gone by the time it is added", async () => {
  const adding = setAdded("gone", true);
  asked[0].answer(null);
  await adding;
  assert.deepEqual(added(), [false]);
});

test("adding a scenario doesn't drop a list of calls", async () => {
  const calls = refresh("calls");
  const adding = setAdded("a", true);
  asked[1].answer(null);
  await adding;
  asked[0].answer({ items: [2, 1] });
  await calls;
  assert.deepEqual(kept.calls.items, [2, 1]);
});
