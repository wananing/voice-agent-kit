// Zero-backend in-browser simulation of the va/1 turn protocol, OutputArbiter
// generation fencing, and ContextStore playback-receipt truncation.
// Keeps zero DOM dependencies so it is deterministically testable under `node --test`.

const SCENARIOS = {
  time: {
    userText: "现在几点了",
    turnKind: "tool",
    pipeline: "cascade",
    cueText: "好，我看一下时间。",
    tool: { tool_name: "get_time", tool_route: "A1_verbatim", closed_by: "result", durMs: 45 },
    sentences: [
      { text: "现在是下午三点二十五分。", durMs: 1150 },
    ],
    seg: { vad_ms: 180, llm_ms: 290, first_segment_ms: 40, tts_start_ms: 210 },
  },
  note: {
    userText: "帮我记一下明天买咖啡",
    turnKind: "tool",
    pipeline: "cascade",
    cueText: "好，我记一下。",
    tool: { tool_name: "add_note", tool_route: "A2_ack_then_verbatim", closed_by: "result", durMs: 120 },
    sentences: [
      { text: "好，明天买咖啡已经帮你记下了。", durMs: 1350 },
    ],
    seg: { vad_ms: 210, llm_ms: 320, first_segment_ms: 55, tts_start_ms: 225 },
  },
  longChat: {
    userText: "给我讲讲今天上海的天气和出行建议",
    turnKind: "chat",
    pipeline: "cascade",
    cueText: null,
    tool: null,
    sentences: [
      { text: "今天上海多云转晴，最高气温二十二度。", durMs: 1300 },
      { text: "下午东南风两级，体感非常舒适，很适合出门散步或者骑行。", durMs: 1800 },
      { text: "晚上降温到十四度左右，如果晚归记得带一件薄外套。", durMs: 1600 },
    ],
    seg: { vad_ms: 240, llm_ms: 310, first_segment_ms: 85, tts_start_ms: 245 },
  },
};

function pickScenario(prompt = "") {
  if (/几点|时间/.test(prompt)) return { ...SCENARIOS.time, userText: prompt || SCENARIOS.time.userText };
  if (/记|咖啡|备忘/.test(prompt)) return { ...SCENARIOS.note, userText: prompt || SCENARIOS.note.userText };
  return {
    ...SCENARIOS.longChat,
    userText: prompt || SCENARIOS.longChat.userText,
  };
}

function sliceByRatio(text, playedMs, totalMs) {
  if (!text || playedMs <= 0) return "";
  if (playedMs >= totalMs) return text;
  const chars = Math.max(1, Math.round(text.length * (playedMs / Math.max(1, totalMs))));
  return text.slice(0, chars);
}

export class DemoSession {
  /**
   * @param {{ profile?: string, mode?: string }} opts
   * @param {(event: string, payload: any) => void} emit
   * @param {{ now?: () => number, setTimer?: typeof setTimeout, clearTimer?: typeof clearTimeout, timeScale?: number }} [clock]
   */
  constructor(opts = {}, emit = () => {}, clock = {}) {
    this.profile = opts.profile || "B";
    this.mode = opts.mode || "ptt";
    this.emit = emit;
    this._now = clock.now || (() => Date.now());
    this._setTimer = clock.setTimer || ((fn, ms) => setTimeout(fn, ms));
    this._clearTimer = clock.clearTimer || ((id) => clearTimeout(id));
    this._scale = typeof clock.timeScale === "number" ? clock.timeScale : 1;

    this._timers = new Set();
    this._connected = false;
    this._turnSeq = 0;
    this._gen = 0;
    this._state = "idle";
    this._activeTurn = null;
    this._pressStartedAt = null;
    this._txFrames = 0;
    this._rxFrames = 0;
    this._droppedGen = 0;
    this._lastClosed = null;
  }

  _later(fn, delayMs) {
    const scaled = Math.max(0, Math.round(delayMs * this._scale));
    const id = this._setTimer(() => {
      this._timers.delete(id);
      if (this._connected) fn();
    }, scaled);
    this._timers.add(id);
    return id;
  }

  _cancelTimers() {
    for (const id of this._timers) this._clearTimer(id);
    this._timers.clear();
  }

  async connect({ seedHistory = true } = {}) {
    this._connected = true;
    this._gen = 1;
    this.emit("tx", { type: "hello", proto: "va/1", mode: this.mode, profile: this.profile, client: { telemetry: true, demo: true } });
    this.emit("rx", { type: "welcome", session_id: "S-demo", mode: this.mode, lead_ms: 60 });
    this.emit("connection", {
      connected: true,
      sessionId: "S-demo (in-browser simulation)",
      mode: this.mode,
      up: "pcm16@16000",
      down: { codec: "pcm16", rate: 24000 },
      leadMs: 60,
    });
    this._setState("idle", null);
    this._emitArbiter("idle", null);

    if (seedHistory) {
      this._seedSampleTraces();
    }
  }

  _seedSampleTraces() {
    // Seed 1 tool turn + 1 barge-in truncated turn so visitors immediately see both features.
    this._turnSeq = 2;
    this._gen = 3;
    this._txFrames = 96;
    this._rxFrames = 142;
    this._droppedGen = 5;

    this.emit("turn.local", { turn_id: "C1", source: "text", text: "现在几点了" });
    this.emit("sentence.started", { turn_id: "C1", sentence_id: 0, text: "现在是下午三点二十五分。" });
    this.emit("sentence.ended", { turn_id: "C1", sentence_id: 0, played_ms: 1150 });
    this.emit("trace.turn", {
      turn_id: "C1",
      pipeline: "cascade",
      provider: "demo-cascade",
      turn_kind: "tool",
      turn_terminal: "done",
      turn_closed_by: "receipt",
      generation: 1,
      heard_ms: 1150,
      interrupted: false,
      flush_ms_max: 0,
      latency: {
        sound_first_at_ms: 490,
        content_first_at_ms: 785,
        pre_tool_ms: 470,
        tool_done_at_ms: 515,
        seg: { vad_ms: 180, llm_ms: 290, first_segment_ms: 40, tts_start_ms: 210 },
      },
      tool_calls: [
        { tool_name: "get_time", tool_route: "A1_verbatim", closed_by: "result" },
      ],
      context: {
        user_text: "现在几点了",
        generated_text: "现在是下午三点二十五分。",
        presented_text: "现在是下午三点二十五分。",
      },
    });

    const fullGen = "今天上海多云转晴，最高气温二十二度。下午东南风两级，体感非常舒适，很适合出门散步或者骑行。晚上降温到十四度左右，如果晚归记得带一件薄外套。";
    const heardPrefix = "今天上海多云转晴，最高气温二十二度。下午东南风两级，体感非常舒";
    this.emit("turn.local", { turn_id: "C2", source: "text", text: "给我讲讲今天上海的天气和出行建议" });
    this.emit("sentence.started", { turn_id: "C2", sentence_id: 0, text: "今天上海多云转晴，最高气温二十二度。" });
    this.emit("sentence.ended", { turn_id: "C2", sentence_id: 0, played_ms: 1300 });
    this.emit("sentence.started", { turn_id: "C2", sentence_id: 1, text: "下午东南风两级，体感非常舒适，很适合出门散步或者骑行。" });
    this.emit("sentence.interrupted", { turn_id: "C2", sentence_id: 1, played_ms: 760 });
    this._lastClosed = { turn_id: "C2", state: "interrupted", by: "barge_in", heard_ms: 2060 };
    this.emit("rx", { type: "flush", generation: 3, reason: "barge_in" });
    this.emit("log", { level: "warn", text: "demo: fenced 5 late upstream audio frames from old generation #2 (0 stale leaks)" });
    this.emit("trace.turn", {
      turn_id: "C2",
      pipeline: "cascade",
      provider: "demo-cascade",
      turn_kind: "chat",
      turn_terminal: "interrupted",
      turn_closed_by: "barge_in",
      generation: 2,
      heard_ms: 2060,
      interrupted: true,
      interrupt_source: "barge_in",
      flush_ms_max: 24,
      latency: {
        sound_first_at_ms: 880,
        content_first_at_ms: 880,
        seg: { vad_ms: 240, llm_ms: 310, first_segment_ms: 85, tts_start_ms: 245 },
      },
      tool_calls: [],
      context: {
        user_text: "给我讲讲今天上海的天气和出行建议",
        generated_text: fullGen,
        presented_text: heardPrefix,
      },
    });
    this._emitArbiter("idle", null);
  }

  async disconnect() {
    this._cancelTimers();
    this._connected = false;
    this._activeTurn = null;
    this._setState("idle", null);
    this.emit("connection", { connected: false });
  }

  pressStart() {
    if (!this._connected) return;
    if (this._activeTurn && this._activeTurn.phase === "speaking") {
      this._interruptActive("ptt_barge_in");
    }
    this._pressStartedAt = this._now();
    const tid = `C${++this._turnSeq}`;
    this._activeTurn = { id: tid, phase: "listening", userText: "" };
    this._setState("listening", tid);
    this.emit("tx", { type: "turn.start", turn_id: tid });
    this._later(() => {
      if (this._activeTurn?.id === tid && this._activeTurn.phase === "listening") {
        this._txFrames += 15;
        this.emit("stt", { turn_id: tid, text: "给我讲讲今天上海的天气…", final: false });
      }
    }, 220);
  }

  pressEnd() {
    if (!this._connected) return;
    if (!this._activeTurn || this._activeTurn.phase !== "listening") return;
    const tid = this._activeTurn.id;
    const heldMs = this._pressStartedAt ? this._now() - this._pressStartedAt : 400;
    this._pressStartedAt = null;
    this._txFrames += Math.max(8, Math.round(heldMs / 20));
    this.emit("tx", { type: "turn.end", turn_id: tid });
    const prompt = SCENARIOS.longChat.userText;
    this.emit("stt", { turn_id: tid, text: prompt, final: true });
    this._runTurnResponse(tid, pickScenario(prompt));
  }

  sendText(text) {
    if (!this._connected || !text) return;
    if (this._activeTurn && this._activeTurn.phase === "speaking") {
      this._interruptActive("barge_in");
    } else {
      this._cancelTimers();
    }
    const tid = `C${++this._turnSeq}`;
    this.emit("tx", { type: "turn.text", turn_id: tid, text });
    this.emit("turn.local", { turn_id: tid, source: "text", text });
    this._runTurnResponse(tid, pickScenario(text));
  }

  interruptNow() {
    if (!this._connected) return false;
    if (this._activeTurn && this._activeTurn.phase === "speaking") {
      this._interruptActive("barge_in");
      return true;
    }
    return false;
  }

  listenOpen() {
    if (!this._connected) return;
    this.emit("tx", { type: "listen.open" });
    this.emit("log", { level: "rx", text: "open_mic window opened (simulation)" });
  }

  listenClose() {
    if (!this._connected) return;
    this.emit("tx", { type: "listen.close" });
  }

  _runTurnResponse(turnId, sc) {
    const gen = ++this._gen;
    const turn = {
      id: turnId,
      gen,
      scenario: sc,
      phase: "committed",
      completedText: "",
      currentSentenceIdx: -1,
      currentSentenceStartAt: 0,
      heardMs: 0,
    };
    this._activeTurn = turn;
    this._setState("committed", turnId);
    this._emitArbiter("queued", null, 1);

    const commitDelay = 160;
    this._later(() => {
      if (this._activeTurn !== turn) return;
      turn.phase = "speaking";
      this._setState("responding", turnId);
      this._emitArbiter("speaking", { kind: sc.turnKind === "tool" ? "LOCAL" : "UPSTREAM_STREAM", origin: sc.pipeline, turn_id: turnId });
      this.emit("rx", { type: "tts.start", turn_id: turnId, generation: gen });
      this._playSentence(turn, 0);
    }, commitDelay);
  }

  _playSentence(turn, idx) {
    if (this._activeTurn !== turn || turn.phase !== "speaking") return;
    const sentences = turn.scenario.sentences;
    if (idx >= sentences.length) {
      this._finishTurnClean(turn);
      return;
    }
    const sent = sentences[idx];
    turn.currentSentenceIdx = idx;
    turn.currentSentenceStartAt = this._now();
    this._rxFrames += Math.round(sent.durMs / 20);
    this.emit("sentence.started", { turn_id: turn.id, sentence_id: idx, text: sent.text });

    this._later(() => {
      if (this._activeTurn !== turn || turn.phase !== "speaking") return;
      turn.heardMs += sent.durMs;
      turn.completedText += sent.text;
      this.emit("tx", { type: "playback.ended", turn_id: turn.id, sentence_id: idx, played_ms: sent.durMs });
      this.emit("sentence.ended", { turn_id: turn.id, sentence_id: idx, played_ms: sent.durMs });
      this._playSentence(turn, idx + 1);
    }, sent.durMs);
  }

  _finishTurnClean(turn) {
    const sc = turn.scenario;
    const fullText = sc.sentences.map((s) => s.text).join("");
    this._activeTurn = null;
    this._lastClosed = { turn_id: turn.id, state: "done", by: "receipt", heard_ms: turn.heardMs };
    this._setState("idle", null);
    this._emitArbiter("idle", null);
    this.emit("turn.closed", { turn_id: turn.id, state: "done", by: "receipt" });
    this.emit("trace.turn", this._buildTrace(turn, {
      terminal: "done",
      closedBy: "receipt",
      interrupted: false,
      flushMax: 0,
      generatedText: fullText,
      presentedText: fullText,
    }));
  }

  _interruptActive(reason) {
    const turn = this._activeTurn;
    if (!turn) return;
    this._cancelTimers();
    const sc = turn.scenario;
    const idx = Math.max(0, turn.currentSentenceIdx);
    const sent = sc.sentences[idx] || { text: "", durMs: 1000 };
    const rawElapsed = Math.max(180, this._now() - (turn.currentSentenceStartAt || this._now()));
    const partialMs = Math.min(sent.durMs - 60, rawElapsed);
    const partialText = sliceByRatio(sent.text, partialMs, sent.durMs);
    const totalHeard = turn.heardMs + partialMs;
    const fullGenerated = sc.sentences.map((s) => s.text).join("");
    const presented = turn.completedText + partialText;

    const oldGen = turn.gen;
    this._gen += 1;
    this._droppedGen += 4;
    this._activeTurn = null;

    this.emit("tx", { type: "playback.interrupted", turn_id: turn.id, sentence_id: idx, played_ms: partialMs });
    this.emit("tx", { type: "abort", turn_id: turn.id, reason });
    this.emit("rx", { type: "flush", generation: this._gen, reason: "barge_in" });
    this.emit("sentence.interrupted", { turn_id: turn.id, sentence_id: idx, played_ms: partialMs });
    this.emit("log", {
      level: "warn",
      text: `barge-in: Arbiter bumped gen #${oldGen} -> #${this._gen}, fenced 4 late frames, truncated history to ${totalHeard} ms heard`,
    });

    this._lastClosed = { turn_id: turn.id, state: "interrupted", by: "barge_in", heard_ms: totalHeard };
    this._setState("idle", null);
    this._emitArbiter("idle", null);
    this.emit("turn.closed", { turn_id: turn.id, state: "interrupted", by: "barge_in" });
    this.emit("trace.turn", this._buildTrace({ ...turn, heardMs: totalHeard }, {
      terminal: "interrupted",
      closedBy: "barge_in",
      interrupted: true,
      flushMax: 19,
      generatedText: fullGenerated,
      presentedText: presented,
    }));
  }

  _buildTrace(turn, outcome) {
    const sc = turn.scenario;
    const seg = sc.seg;
    const contentFirst = seg.vad_ms + seg.llm_ms + seg.first_segment_ms + (seg.tts_start_ms - seg.first_segment_ms);
    const soundFirst = sc.cueText ? seg.vad_ms + seg.llm_ms + 30 : contentFirst;
    return {
      turn_id: turn.id,
      pipeline: sc.pipeline,
      provider: "demo-cascade",
      turn_kind: sc.turnKind,
      turn_terminal: outcome.terminal,
      turn_closed_by: outcome.closedBy,
      generation: turn.gen,
      heard_ms: turn.heardMs,
      interrupted: outcome.interrupted,
      interrupt_source: outcome.interrupted ? "barge_in" : null,
      flush_ms_max: outcome.flushMax,
      latency: {
        sound_first_at_ms: soundFirst,
        content_first_at_ms: contentFirst,
        pre_tool_ms: sc.tool ? seg.vad_ms + seg.llm_ms : null,
        tool_done_at_ms: sc.tool ? seg.vad_ms + seg.llm_ms + sc.tool.durMs : null,
        seg,
      },
      tool_calls: sc.tool ? [sc.tool] : [],
      context: {
        user_text: sc.userText,
        generated_text: outcome.generatedText,
        presented_text: outcome.presentedText,
      },
    };
  }

  _setState(state, turnId) {
    this._state = state;
    this.emit("state", { state, turn_id: turnId });
  }

  _emitArbiter(arbiterState, holder, queueLen = 0) {
    this.emit("arbiter.state", {
      generation: this._gen,
      arbiter_state: arbiterState,
      holder,
      window_open: false,
      queue_len: queueLen,
    });
  }

  snapshot() {
    return {
      state: this._state,
      turn: this._activeTurn ? this._activeTurn.id : null,
      up: "pcm16@16000 (sim)",
      down: { codec: "pcm16", rate: 24000 },
      ctxRate: 24000,
      rtt: 4,
      bufferMs: this._state === "responding" ? 60 : 0,
      leadMs: 60,
      playGen: this._gen,
      txFrames: this._txFrames,
      rxFrames: this._rxFrames,
      txSeq: this._txFrames,
      rxSeq: this._rxFrames,
      droppedGen: this._droppedGen,
      gated: 0,
      droppedCap: 0,
      afterClosed: 0,
      afterFlushEnd: 0,
      underruns: 0,
      reconnects: 0,
      lastClosed: this._lastClosed,
    };
  }
}
