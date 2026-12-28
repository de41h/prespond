import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { api, every, grade } from "./api.js";

const real = globalThis.fetch;
afterEach(() => { globalThis.fetch = real; });

function answers(...replies) {
  const asked = [];
  globalThis.fetch = async (url, { method, body, headers }) => {
    asked.push(`${method} ${url}`);
    if (body) asked.push([body, headers["Content-Type"]]);
    const reply = replies.length > 1 ? replies.shift() : replies[0];
    if (reply instanceof Error) throw reply;
    return reply.clone();
  };
  return asked;
}
const json = (status, body) => new Response(JSON.stringify(body), { status });

test("returns the body", async () => {
  const asked = answers(json(200, { id: 1 }));
  assert.deepEqual(await api("/auth/me"), { id: 1 });
  assert.deepEqual(asked, ["GET /api/auth/me"]);
});

test("handles an empty reply", async () => {
  answers(new Response(null, { status: 204 }));
  assert.equal(await api("/auth/logout", "POST"), null);
});

test("passes on the backend's message and status", async () => {
  answers(json(429, { detail: "No minutes left" }));
  await assert.rejects(api("/attempts", "POST"), { message: "No minutes left", status: 429 });
});

test("explains replies it can't read", async () => {
  for (const reply of [new TypeError("offline"), new Response("<html>", { status: 500 }), json(500, { detail: [{}] })]) {
    answers(reply);
    await assert.rejects(api("/x"), /can't be reached/);
  }
});

test("sends a body as JSON", async () => {
  const asked = answers(json(201, { slug: "a" }));
  assert.deepEqual(await api("/scenarios", "POST", { title: "आग" }), { slug: "a" });
  assert.deepEqual(asked, ["POST /api/scenarios", ['{"title":"आग"}', "application/json"]]);
});

test("says when what you entered was refused", async () => {
  answers(json(422, { detail: [{}] }));
  await assert.rejects(api("/scenarios", "POST", {}), { message: /couldn't accept/, status: 422 });
});

test("collects every page", async () => {
  const asked = answers(json(200, { items: [1, 2], pages: 2 }), json(200, { items: [3], pages: 2 }));
  assert.deepEqual(await every("/scenarios"), [1, 2, 3]);
  assert.deepEqual(asked, [1, 2].map((page) => `GET /api/scenarios?size=100&page=${page}`));
});

test("collects nothing from an empty list", async () => {
  const asked = answers(json(200, { items: [], pages: 0 }));
  assert.deepEqual(await every("/scenarios"), []);
  assert.equal(asked.length, 1);
});

test("doesn't pass off some pages as all of them", async () => {
  answers(json(200, { items: [1], pages: 2 }), json(500, {}));
  await assert.rejects(every("/scenarios"), { status: 500 });
});

test("waits while the call is still being graded", async () => {
  const asked = answers(json(503, { detail: "soon" }), json(503, { detail: "soon" }), json(200, { grade: 1 }));
  assert.deepEqual(await grade("a", 0), { grade: 1 });
  assert.deepEqual(asked, Array(3).fill("POST /api/attempts/a/grade"));
});

test("gives up waiting in the end", async () => {
  const asked = answers(json(503, { detail: "soon" }));
  await assert.rejects(grade("a", 0, 3), { status: 503 });
  assert.equal(asked.length, 3);
});

test("doesn't retry real failures", async () => {
  for (const status of [401, 404, 409, 410, 502]) {
    const asked = answers(json(status, { detail: "no" }));
    await assert.rejects(grade("a", 0), { status });
    assert.equal(asked.length, 1);
  }
});
