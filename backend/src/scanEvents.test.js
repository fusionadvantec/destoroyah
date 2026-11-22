import test from "node:test";
import assert from "node:assert/strict";
import { publishScanEvent } from "./scanEvents.js";

test("a rejected publish does not fail the caller", async () => {
  const redis = {
    publish: async () => {
      throw new Error("Socket closed unexpectedly");
    },
  };

  await assert.doesNotReject(() =>
    publishScanEvent(redis, "scan-1", "tool_done", { tool: "nmap", target: "10.0.0.5" })
  );
});

test("a synchronous publish throw does not fail the caller", async () => {
  const redis = {
    publish() {
      throw new Error("The client is closed");
    },
  };

  await assert.doesNotReject(() =>
    publishScanEvent(redis, "scan-1", "status", { status: "done" })
  );
});

test("a successful publish sends the scan channel and event payload", async () => {
  let args;
  const redis = {
    publish: async (channel, payload) => {
      args = [channel, payload];
      return 1;
    },
  };

  await publishScanEvent(redis, "scan-1", "status", { status: "done" });

  assert.deepEqual(args, [
    "scan:scan-1",
    JSON.stringify({ event: "status", status: "done" }),
  ]);
});
