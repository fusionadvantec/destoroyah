import test from "node:test";
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { attachRedisErrorHandler, markAbandonedScans, ABANDONED_SCAN_SQL } from "./runtimeGuards.js";

test("redis error event does not crash when a listener is attached", () => {
  const client = new EventEmitter();
  attachRedisErrorHandler(client, "main");
  assert.doesNotThrow(() => {
    client.emit("error", new Error("Socket closed unexpectedly"));
  });
});

test("redis error event crashes an emitter with no listener", () => {
  const client = new EventEmitter();
  assert.throws(
    () => client.emit("error", new Error("Socket closed unexpectedly")),
    /Socket closed unexpectedly/
  );
});

test("abandoned scans are only queued or running rows", async () => {
  let seen = "";
  const db = {
    query: async (sql) => {
      seen = sql;
      return { rowCount: 2 };
    },
  };
  const count = await markAbandonedScans(db);
  assert.equal(count, 2);
  assert.equal(seen, ABANDONED_SCAN_SQL);
  assert.match(seen, /WHERE status IN \('queued', 'running'\)/);
  assert.doesNotMatch(seen, /'done'/);
  assert.doesNotMatch(seen, /'analyzing'/);
});
