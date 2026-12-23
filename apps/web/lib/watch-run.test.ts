import { test } from "vitest";
import assert from "node:assert/strict";
import { isFinalRun, watchRun } from "./watch-run";

test("all final states stop polling", () => {
  for (const status of ["completed", "partial", "failed", "cancelled", "interrupted", "budget_exhausted"]) {
    assert.ok(isFinalRun(status));
  }
  assert.equal(isFinalRun("running"), false);
});

test("a temporary outage preserves progress, backs off and recovers", async () => {
  const original = globalThis.setTimeout;
  const timers: Array<{ callback: () => Promise<void>; ms: number }> = [];
  const snapshots: unknown[] = [];
  const running = { status: "running" };
  const done = { status: "completed" };
  let reads = 0;
  try {
    globalThis.setTimeout = ((callback: () => Promise<void>, ms: number) => {
      timers.push({ callback, ms });
      return 0;
    }) as unknown as typeof setTimeout;
    const stop = watchRun(async () => {
      reads++;
      if (reads === 1) return running;
      if (reads < 4) throw new Error("offline");
      return done;
    }, (run, message) => snapshots.push([run, Boolean(message)]));
    await Promise.resolve();
    for (const delay of [2500, 3000, 6000]) {
      const next = timers.shift();
      assert.ok(next);
      assert.equal(next.ms, delay);
      await next.callback();
    }
    assert.deepEqual(snapshots, [[running, false], [running, true], [running, true], [done, false]]);
    assert.equal(timers.length, 0);
    stop();
  } finally {
    globalThis.setTimeout = original;
  }
});

test("disposing an in-flight request aborts and ignores stale results", async () => {
  const signals: AbortSignal[] = [];
  let updates = 0;
  const stop = watchRun(async signal => {
    signals.push(signal);
    return { status: "completed" };
  }, () => updates++);
  stop();
  await Promise.resolve();
  assert.ok(signals[0].aborted);
  assert.equal(updates, 0);
});

test("access errors clear the snapshot and do not schedule retries", async () => {
  const updates: unknown[] = [];
  const stop = watchRun(async () => {
    throw { response: { status: 403 } };
  }, (run, message) => updates.push([run, message]));
  await Promise.resolve();
  assert.deepEqual(updates, [[null, "Check your sign-in and access to this run."]]);
  stop();
});
