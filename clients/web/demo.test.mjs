import test from "node:test";
import assert from "node:assert/strict";
import { DemoSession } from "./demo.js";
import { buildWaterfall } from "./waterfall.js";

test("DemoSession seeds initial tool & barge-in waterfall traces on connect", async () => {
  const traces = [];
  const demo = new DemoSession({}, (name, payload) => {
    if (name === "trace.turn") traces.push(payload);
  }, { timeScale: 0 });

  await demo.connect({ seedHistory: true });
  assert.equal(traces.length, 2);
  assert.equal(traces[0].turn_kind, "tool");
  assert.equal(traces[1].interrupted, true);

  const wf = buildWaterfall(traces[1]);
  assert.equal(wf.contextDiff.truncated, true);
  assert.ok(wf.contextDiff.presentedText.length < wf.contextDiff.generatedText.length);
  await demo.disconnect();
});

test("DemoSession live turn can be interrupted mid-speech and fences old generation", async () => {
  const events = [];
  let fakeNow = 1000;
  const queue = [];
  const demo = new DemoSession(
    {},
    (name, payload) => events.push([name, payload]),
    {
      now: () => fakeNow,
      setTimer: (fn, ms) => {
        const item = { fn, at: fakeNow + ms, cancelled: false };
        queue.push(item);
        return item;
      },
      clearTimer: (item) => {
        if (item) item.cancelled = true;
      },
      timeScale: 1,
    }
  );

  await demo.connect({ seedHistory: false });
  demo.sendText("给我讲讲今天上海的天气和出行建议");

  // Advance past commitDelay (160ms) so sentence #0 starts playing
  fakeNow = 1200;
  for (const item of [...queue]) {
    if (!item.cancelled && item.at <= fakeNow) item.fn();
  }

  // Simulate user interrupting 500ms into sentence #0
  fakeNow = 1700;
  const didInterrupt = demo.interruptNow();
  assert.equal(didInterrupt, true);

  const snap = demo.snapshot();
  assert.equal(snap.afterClosed, 0);
  assert.equal(snap.afterFlushEnd, 0);
  assert.ok(snap.droppedGen >= 4);

  const traceEv = events.find(([name, p]) => name === "trace.turn" && p.turn_id === "C1");
  assert.ok(traceEv);
  assert.equal(traceEv[1].turn_terminal, "interrupted");
  assert.ok(traceEv[1].context.presented_text.length > 0);
  assert.ok(traceEv[1].context.presented_text.length < traceEv[1].context.generated_text.length);
});
