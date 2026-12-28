import assert from "node:assert/strict";
import { test } from "node:test";
import { keyName } from "./keys.js";

test("names keys the way people do", () => {
  const names = { Space: "Space", KeyV: "V", Digit1: "1", ControlLeft: "Control Left", ArrowUp: "Arrow Up", Numpad1: "Numpad 1", F5: "F5", Backquote: "Backquote" };
  for (const [code, name] of Object.entries(names)) assert.equal(keyName(code), name);
});
