// Pure latency-waterfall and rolling-percentile helpers for the va/1 web inspector.
// Zero DOM dependencies so it runs under `node --test` alongside protocol.test.mjs.

/**
 * Linear-interpolated percentile (matches Python `vak.eval.bench._pct`).
 * @param {number[]} values
 * @param {number} p 0..100
 * @returns {number|null}
 */
export function percentile(values, p = 50) {
  const nums = values.filter((v) => typeof v === "number" && Number.isFinite(v)).sort((a, b) => a - b);
  if (nums.length === 0) return null;
  if (nums.length === 1) return Math.round(nums[0]);
  const k = ((nums.length - 1) * p) / 100;
  const lo = Math.floor(k);
  const hi = Math.min(lo + 1, nums.length - 1);
  return Math.round(nums[lo] + (nums[hi] - nums[lo]) * (k - lo));
}

/**
 * Convert a `trace.turn` frame into positioned waterfall rows & milestones (relative to T0 = 0 ms).
 * @param {Record<string, any>} trace
 */
export function buildWaterfall(trace) {
  const lat = (trace && trace.latency) || {};
  const seg = lat.seg || {};
  const pipeline = trace?.pipeline || "cascade";
  const rows = [];

  const vadMs = num(seg.vad_ms);
  const reqOffset = vadMs != null && vadMs > 0 ? vadMs : 0;

  if (vadMs != null) {
    rows.push({
      id: "vad",
      label: "VAD / Commit",
      startMs: 0,
      durationMs: Math.max(1, vadMs),
      rawMs: vadMs,
      tone: "slate",
    });
  }

  const llmMs = num(seg.llm_ms);
  if (llmMs != null) {
    rows.push({
      id: "llm",
      label: pipeline === "s2s" ? "S2S First Audio" : "LLM First Token",
      startMs: reqOffset,
      durationMs: Math.max(1, llmMs),
      rawMs: llmMs,
      tone: "blue",
    });
  }

  const firstSegMs = num(seg.first_segment_ms);
  if (firstSegMs != null && llmMs != null) {
    rows.push({
      id: "segment",
      label: "Sentence Split",
      startMs: reqOffset + llmMs,
      durationMs: Math.max(1, firstSegMs),
      rawMs: firstSegMs,
      tone: "cyan",
    });
  }

  const ttsStartMs = num(seg.tts_start_ms);
  if (ttsStartMs != null && llmMs != null) {
    const splitDur = firstSegMs != null ? firstSegMs : 0;
    const ttsDur = Math.max(0, ttsStartMs - splitDur);
    rows.push({
      id: "tts",
      label: "TTS First Chunk",
      startMs: reqOffset + llmMs + splitDur,
      durationMs: Math.max(1, ttsDur),
      rawMs: ttsDur,
      tone: "indigo",
    });
  }

  const preTool = num(lat.pre_tool_ms);
  const toolDone = num(lat.tool_done_at_ms);
  const calls = Array.isArray(trace?.tool_calls) ? trace.tool_calls : [];
  if (calls.length > 0) {
    const firstCall = calls[0];
    const start = preTool != null ? Math.max(0, preTool) : reqOffset + (llmMs ?? 0);
    const end = toolDone != null ? Math.max(start, toolDone) : start;
    const dur = Math.max(0, end - start);
    const route = firstCall.tool_route || "?";
    const closedBy = firstCall.closed_by || "open";
    rows.push({
      id: "tool",
      label: `Tool ${firstCall.tool_name || ""}`,
      badge: `${route} · ${closedBy}`,
      startMs: start,
      durationMs: Math.max(1, dur),
      rawMs: dur,
      tone: "purple",
    });
  }

  const queueWait = num(lat.queue_wait_ms);
  if (queueWait != null && queueWait > 0) {
    const readyAt = num(lat.content_first_ready_at_ms) ?? 0;
    rows.push({
      id: "queue",
      label: "Arbiter Floor Wait",
      startMs: Math.max(0, readyAt),
      durationMs: queueWait,
      rawMs: queueWait,
      tone: "amber",
    });
  }

  const soundFirst = num(lat.sound_first_at_ms);
  const contentFirst = num(lat.content_first_at_ms);
  const milestones = [];
  if (soundFirst != null) {
    milestones.push({ id: "sound_first", label: "Sound-First", atMs: Math.max(0, soundFirst), tone: "amber" });
  }
  if (contentFirst != null) {
    milestones.push({ id: "content_first", label: "Content-First", atMs: Math.max(0, contentFirst), tone: "emerald" });
  }

  let maxMs = 50;
  for (const r of rows) maxMs = Math.max(maxMs, r.startMs + r.durationMs);
  for (const m of milestones) maxMs = Math.max(maxMs, m.atMs);
  const scaleMs = Math.ceil(maxMs * 1.12);

  const ctx = trace?.context || {};
  const generatedText = ctx.generated_text || "";
  const presentedText = ctx.presented_text || "";
  const truncated = Boolean(trace?.interrupted && (generatedText !== presentedText || presentedText));

  return {
    turnId: trace?.turn_id || "?",
    pipeline,
    provider: trace?.provider || "",
    turnKind: trace?.turn_kind || "chat",
    terminal: trace?.turn_terminal || "unknown",
    closedBy: trace?.turn_closed_by || "",
    generation: trace?.generation ?? null,
    heardMs: num(trace?.heard_ms),
    interrupted: Boolean(trace?.interrupted),
    interruptSource: trace?.interrupt_source || null,
    flushMsMax: num(trace?.flush_ms_max),
    soundFirstMs: soundFirst,
    contentFirstMs: contentFirst,
    scaleMs,
    rows: rows.map((r) => ({
      ...r,
      leftPct: clampPct((r.startMs / scaleMs) * 100),
      widthPct: Math.max(1.5, clampPct((r.durationMs / scaleMs) * 100)),
    })),
    milestones: milestones.map((m) => ({
      ...m,
      leftPct: clampPct((m.atMs / scaleMs) * 100),
    })),
    contextDiff: {
      userText: ctx.user_text || "",
      generatedText,
      presentedText,
      truncated,
    },
  };
}

/**
 * Aggregate rolling P50s & safety counters across all recorded turns in the session.
 * @param {Record<string, any>[]} traces
 */
export function computeSessionSummary(traces) {
  const list = Array.isArray(traces) ? traces : [];
  const soundFirsts = [];
  const contentFirsts = [];
  const llmMs = [];
  let bargeIns = 0;
  let flushMaxMs = 0;

  for (const t of list) {
    const lat = t?.latency || {};
    const seg = lat.seg || {};
    if (num(lat.sound_first_at_ms) != null) soundFirsts.push(lat.sound_first_at_ms);
    if (num(lat.content_first_at_ms) != null) contentFirsts.push(lat.content_first_at_ms);
    if (num(seg.llm_ms) != null) llmMs.push(seg.llm_ms);
    if (t?.interrupted) bargeIns++;
    if (num(t?.flush_ms_max) != null && t.flush_ms_max > flushMaxMs) flushMaxMs = t.flush_ms_max;
  }

  return {
    turns: list.length,
    soundFirstP50: percentile(soundFirsts, 50),
    contentFirstP50: percentile(contentFirsts, 50),
    llmP50: percentile(llmMs, 50),
    bargeIns,
    flushMaxMs,
  };
}

function num(v) {
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}

function clampPct(v) {
  return Math.max(0, Math.min(100, Number(v.toFixed(2))));
}
