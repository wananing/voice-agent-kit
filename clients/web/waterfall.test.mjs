// Run: node --test clients/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { buildWaterfall, computeSessionSummary, percentile } from "./waterfall.js";

test("percentile interpolates sorted values and handles empty input", () => {
  assert.equal(percentile([]), null);
  assert.equal(percentile([120]), 120);
  assert.equal(percentile([300, 100, 200], 50), 200);
  assert.equal(percentile([100, 200, 300, 400], 50), 250);
});

test("buildWaterfall positions cascade + tool stages and milestones from T0", () => {
  const trace = {
    turn_id: "c1",
    pipeline: "cascade",
    provider: "mock+mock+mock",
    turn_kind: "tool_verbatim",
    turn_terminal: "completed",
    turn_closed_by: "playback_ended",
    generation: 1,
    heard_ms: 920,
    interrupted: false,
    latency: {
      sound_first_at_ms: 15,
      content_first_at_ms: 240,
      pre_tool_ms: 190,
      tool_done_at_ms: 205,
      seg: { vad_ms: 5, llm_ms: 60, first_segment_ms: 120, tts_start_ms: 165 },
    },
    tool_calls: [{ call_id: "call-1", tool_name: "get_time", tool_route: "A1", closed_by: "result" }],
    context: {
      user_text: "现在几点了",
      generated_text: "现在是14点30分。",
      presented_text: "现在是14点30分。",
    },
  };
  const wf = buildWaterfall(trace);
  assert.equal(wf.turnId, "c1");
  assert.deepEqual(wf.rows.map((r) => r.id), ["vad", "llm", "segment", "tts", "tool"]);
  const ttsRow = wf.rows.find((r) => r.id === "tts");
  assert.equal(ttsRow.rawMs, 45); // 165 - 120
  assert.equal(ttsRow.startMs, 5 + 60 + 120);
  const toolRow = wf.rows.find((r) => r.id === "tool");
  assert.equal(toolRow.badge, "A1 · result");
  assert.equal(wf.milestones.length, 2);
  assert.equal(wf.contextDiff.truncated, false);
});

test("buildWaterfall flags truncated context diff on barge-in", () => {
  const wf = buildWaterfall({
    turn_id: "c2",
    pipeline: "s2s",
    turn_terminal: "interrupted",
    interrupted: true,
    interrupt_source: "button",
    latency: { sound_first_at_ms: 180, content_first_at_ms: 180, seg: { llm_ms: 175 } },
    context: {
      user_text: "讲个故事",
      generated_text: "从前有座山，山里有座庙，庙里有个老和尚。",
      presented_text: "从前有座山（说到这里被用户打断）",
    },
  });
  assert.equal(wf.rows[0].label, "S2S First Audio");
  assert.equal(wf.contextDiff.truncated, true);
  assert.match(wf.contextDiff.presentedText, /用户打断/);
});

test("computeSessionSummary aggregates P50s, barge-ins, and flush max", () => {
  const sum = computeSessionSummary([
    { interrupted: false, flush_ms_max: 0, latency: { sound_first_at_ms: 100, content_first_at_ms: 300, seg: { llm_ms: 80 } } },
    { interrupted: true, flush_ms_max: 4, latency: { sound_first_at_ms: 140, content_first_at_ms: 360, seg: { llm_ms: 100 } } },
    { interrupted: false, flush_ms_max: 2, latency: { sound_first_at_ms: 120, content_first_at_ms: 320, seg: { llm_ms: 90 } } },
  ]);
  assert.equal(sum.turns, 3);
  assert.equal(sum.soundFirstP50, 120);
  assert.equal(sum.contentFirstP50, 320);
  assert.equal(sum.llmP50, 90);
  assert.equal(sum.bargeIns, 1);
  assert.equal(sum.flushMaxMs, 4);
});
