import test from "node:test";
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { attachPoolErrorHandler } from "./dbGuard.js";

test("pool error event does not crash when a listener is attached", () => {
  const pool = new EventEmitter();
  attachPoolErrorHandler(pool);
  assert.doesNotThrow(() => {
    pool.emit("error", new Error("Connection terminated unexpectedly"));
  });
});

test("pool error event crashes an emitter with no listener", () => {
  const pool = new EventEmitter();
  assert.throws(
    () => pool.emit("error", new Error("Connection terminated unexpectedly")),
    /Connection terminated unexpectedly/
  );
});
