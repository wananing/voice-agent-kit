// UI glue for the va/1 reference client & live telemetry inspector.
// All protocol behaviour is in session.js; waterfall math is in waterfall.js.

import { Session } from "./session.js";
import { DemoSession } from "./demo.js";
import { buildWaterfall, computeSessionSummary } from "./waterfall.js";

const $ = (id) => document.getElementById(id);
const el = {
  url: $("url"), profile: $("profile"), mode: $("mode"), pcm16: $("pcm16"),
  connect: $("connect"), demoBtn: $("demo-btn"), disconnect: $("disconnect"),
  lamp: $("lamp"), state: $("state"), turn: $("turn"), conn: $("conn"),
  genBadge: $("gen-badge"), arbGen: $("arb-gen"), arbHolder: $("arb-holder"),
  gateBadge: $("gate-badge"), gateLeaks: $("gate-leaks"),
  talk: $("talk"), text: $("text"), send: $("send"), bargeBtn: $("barge-btn"),
  listenOpen: $("listen-open"), listenClose: $("listen-close"),
  transcript: $("transcript"), sentences: $("sentences"), truthDiff: $("truth-diff"),
  turnTabs: $("turn-tabs"), waterfall: $("waterfall"),
  mSf: $("m-sf"), mCf: $("m-cf"), mLlm: $("m-llm"), mFlush: $("m-flush"), mBarge: $("m-barge"),
  stats: $("stats"), log: $("log"),
};
const quickChips = Array.from(document.querySelectorAll(".quick-prompt"));

// Default gateway URL: same host when served by the gateway, else localhost:8765.
el.url.value = location.protocol.startsWith("http")
  ? `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`
  : "ws://localhost:8765/ws";

let session = null;
let lastGen = 0;
let genTimer = null;
const transcripts = new Map(); // turn_id -> element
const sentenceEls = new Map(); // "turn/sentence" -> element
const turnTraces = []; // chronological list of trace.turn payloads
let selectedTurnId = null;
const LOG_MAX = 300;

function log(cls, text) {
  const line = document.createElement("div");
  line.className = cls;
  line.textContent = `${new Date().toISOString().slice(11, 23)} ${text}`;
  el.log.appendChild(line);
  while (el.log.childElementCount > LOG_MAX) el.log.removeChild(el.log.firstChild);
  el.log.scrollTop = el.log.scrollHeight;
}

function short(m) {
  const { type, ...rest } = m;
  if (type === "trace.turn") {
    return `trace.turn {"turn_id":${JSON.stringify(m.turn_id)},"terminal":${JSON.stringify(m.turn_terminal)},"gen":${m.generation}}`;
  }
  return `${type} ${JSON.stringify(rest)}`;
}

function setControls(connected) {
  el.connect.disabled = connected;
  if (el.demoBtn) el.demoBtn.disabled = connected;
  el.disconnect.disabled = !connected;
  el.talk.disabled = !connected;
  el.text.disabled = !connected;
  el.send.disabled = !connected;
  if (el.bargeBtn) el.bargeBtn.disabled = !connected;
  for (const chip of quickChips) chip.disabled = !connected;
  const openMic = el.mode.value === "open_mic";
  el.listenOpen.disabled = !connected || !openMic;
  el.listenClose.disabled = !connected || !openMic;
  for (const c of [el.url, el.profile, el.mode, el.pcm16]) c.disabled = connected;
}

function clearEmptyHint(container) {
  const hint = container.querySelector(".empty-hint");
  if (hint) hint.remove();
}

function onEvent(name, d) {
  switch (name) {
    case "log":
      log(d.level, d.text);
      break;
    case "tx":
      log("tx", `→ ${short(d)}`);
      break;
    case "rx":
      if (d.type !== "arbiter.state") log("rx", `← ${short(d)}`);
      break;
    case "state":
      el.lamp.className = `lamp ${d.state}`;
      el.state.textContent = d.state;
      el.turn.textContent = d.turn_id ? `(${d.turn_id})` : "";
      break;
    case "connection":
      el.conn.textContent = d.connected
        ? `${d.sessionId} · ${d.mode} · ↑${d.up} ↓${d.down ? `${d.down.codec}@${d.down.rate}` : "-"} · lead ${d.leadMs}ms`
        : "disconnected";
      if (d.connected && d.mode && d.mode !== el.mode.value) log("warn", `gateway mode is ${d.mode}, UI selected ${el.mode.value}`);
      break;
    case "arbiter.state":
      renderArbiterRibbon(d);
      break;
    case "trace.turn":
      onTraceTurn(d);
      break;
    case "turn.local":
      if (d.source === "text") transcriptLine(d.turn_id, d.text, true);
      break;
    case "stt":
      transcriptLine(d.turn_id, d.text, d.final);
      break;
    case "sentence.started": {
      clearEmptyHint(el.sentences);
      const key = `${d.turn_id}/${d.sentence_id}`;
      let s = sentenceEls.get(key);
      if (!s) {
        s = document.createElement("div");
        s.className = "sentence playing";
        s.innerHTML = `<span class="turn"></span><span class="t"></span><small></small>`;
        s.querySelector(".turn").textContent = `${d.turn_id}#${d.sentence_id}`;
        s.querySelector(".t").textContent = d.text || "(audio cue / non-verbal)";
        el.sentences.appendChild(s);
        sentenceEls.set(key, s);
      }
      break;
    }
    case "sentence.ended":
    case "sentence.interrupted": {
      const s = sentenceEls.get(`${d.turn_id}/${d.sentence_id}`);
      if (!s) break;
      s.className = `sentence ${name === "sentence.ended" ? "" : "interrupted"}`;
      s.querySelector("small").textContent = `${name.slice(9)} ${d.played_ms} ms`;
      break;
    }
    case "turn.closed":
      log(d.local ? "warn" : "rx", `turn ${d.turn_id} closed: ${d.state}${d.by ? ` by ${d.by}` : ""}${d.local ? " (local)" : ""}`);
      break;
  }
}

function renderArbiterRibbon(d) {
  const gen = d.generation ?? 0;
  el.arbGen.textContent = String(gen);
  if (gen > lastGen && lastGen > 0) {
    el.genBadge.classList.add("gen-bump");
    clearTimeout(genTimer);
    genTimer = setTimeout(() => el.genBadge.classList.remove("gen-bump"), 900);
  }
  lastGen = gen;
  if (d.holder) {
    const h = d.holder;
    el.arbHolder.textContent = `${h.kind}/${h.origin}${h.turn_id ? `@${h.turn_id}` : ""}${h.uninterruptible ? " [lock]" : ""}`;
  } else {
    el.arbHolder.textContent = `${d.arbiter_state || "idle"}${d.window_open ? " · window open" : ""}${d.queue_len ? ` · q=${d.queue_len}` : ""}`;
  }
}

function onTraceTurn(trace) {
  const idx = turnTraces.findIndex((t) => t.turn_id === trace.turn_id);
  if (idx >= 0) turnTraces[idx] = trace;
  else turnTraces.push(trace);
  selectedTurnId = trace.turn_id;
  renderTelemetry();
}

function renderTelemetry() {
  const sum = computeSessionSummary(turnTraces);
  el.mSf.textContent = sum.soundFirstP50 == null ? "-" : `${sum.soundFirstP50} ms`;
  el.mCf.textContent = sum.contentFirstP50 == null ? "-" : `${sum.contentFirstP50} ms`;
  el.mLlm.textContent = sum.llmP50 == null ? "-" : `${sum.llmP50} ms`;
  el.mFlush.textContent = sum.flushMaxMs ? `${sum.flushMaxMs} ms` : "0 ms";
  el.mBarge.textContent = String(sum.bargeIns);

  el.turnTabs.innerHTML = "";
  for (const t of turnTraces.slice(-10)) {
    const btn = document.createElement("button");
    btn.className = `turn-tab${t.turn_id === selectedTurnId ? " active" : ""}${t.interrupted ? " intr" : ""}`;
    btn.textContent = `${t.turn_id}${t.interrupted ? "⚡" : ""}`;
    btn.onclick = () => {
      selectedTurnId = t.turn_id;
      renderTelemetry();
    };
    el.turnTabs.appendChild(btn);
  }

  const active = turnTraces.find((t) => t.turn_id === selectedTurnId) || turnTraces[turnTraces.length - 1];
  if (!active) return;
  const wf = buildWaterfall(active);

  el.waterfall.innerHTML = "";
  const meta = document.createElement("div");
  meta.className = "wf-meta";
  meta.textContent = [
    `turn ${wf.turnId} (${wf.turnKind})`,
    `pipeline=${wf.pipeline}`,
    `terminal=${wf.terminal}${wf.closedBy ? `/${wf.closedBy}` : ""}`,
    wf.generation != null ? `gen=#${wf.generation}` : null,
    wf.heardMs != null ? `heard=${wf.heardMs}ms` : null,
  ].filter(Boolean).join(" · ");
  el.waterfall.appendChild(meta);

  const stage = document.createElement("div");
  stage.className = "wf-stage";
  if (wf.rows.length === 0) {
    const none = document.createElement("div");
    none.className = "empty-hint";
    none.textContent = "No stage segments recorded for this turn (discarded or failed before upstream output).";
    stage.appendChild(none);
  } else {
    for (const r of wf.rows) {
      const row = document.createElement("div");
      row.className = "wf-row";
      const lbl = document.createElement("div");
      lbl.className = "wf-label";
      lbl.title = r.badge ? `${r.label} [${r.badge}]` : r.label;
      lbl.textContent = r.badge ? `${r.label} [${r.badge}]` : r.label;
      const track = document.createElement("div");
      track.className = "wf-track";
      const bar = document.createElement("div");
      bar.className = `wf-bar ${r.tone}`;
      bar.style.left = `${r.leftPct}%`;
      bar.style.width = `${r.widthPct}%`;
      track.appendChild(bar);
      const val = document.createElement("div");
      val.className = "wf-val";
      val.textContent = `${r.rawMs} ms`;
      row.append(lbl, track, val);
      stage.appendChild(row);
    }
  }
  el.waterfall.appendChild(stage);

  if (wf.milestones.length > 0) {
    const msBar = document.createElement("div");
    msBar.className = "wf-milestones";
    for (const m of wf.milestones) {
      const pill = document.createElement("span");
      pill.className = `ms-pill ${m.tone}`;
      pill.textContent = `${m.label}: ${m.atMs} ms`;
      msBar.appendChild(pill);
    }
    el.waterfall.appendChild(msBar);
  }

  // Render ContextStore Truth Settlement box
  el.truthDiff.innerHTML = "";
  const cd = wf.contextDiff;
  if (cd.generatedText || cd.presentedText) {
    const box = document.createElement("div");
    box.className = `truth-box${cd.truncated ? "" : " clean"}`;
    const gRow = document.createElement("div");
    const gKey = document.createElement("span");
    gKey.className = "k";
    gKey.textContent = "text_generated:";
    gRow.append(gKey, document.createTextNode(" " + (cd.generatedText || "(local tool / cue)")));
    const pRow = document.createElement("div");
    const pKey = document.createElement("span");
    pKey.className = "k";
    pKey.textContent = "text_presented:";
    pRow.append(pKey, document.createTextNode(" " + (cd.presentedText || "(0 ms heard — skipped in history)")));
    box.append(gRow, pRow);
    el.truthDiff.appendChild(box);
  }
}

function transcriptLine(turnId, text, final) {
  clearEmptyHint(el.transcript);
  let line = transcripts.get(turnId);
  if (!line) {
    line = document.createElement("div");
    line.innerHTML = `<span class="turn"></span><span class="t"></span>`;
    line.querySelector(".turn").textContent = turnId;
    el.transcript.appendChild(line);
    transcripts.set(turnId, line);
  }
  line.querySelector(".t").textContent = text;
  line.querySelector(".t").className = final ? "t" : "t partial";
}

function renderStats() {
  if (!session) return;
  const s = session.snapshot();
  const leaks = s.afterClosed + s.afterFlushEnd;
  el.gateLeaks.textContent = String(leaks);
  el.gateBadge.className = `badge ${leaks === 0 ? "ok" : "bad"}`;

  const rows = [
    ["state", `${s.state}${s.turn ? ` (${s.turn})` : ""}`],
    ["codec up / down", `${s.up} / ${s.down ? `${s.down.codec}@${s.down.rate}` : "-"} (ctx ${s.ctxRate} Hz)`],
    ["rtt (pong)", s.rtt == null ? "-" : `${s.rtt} ms`],
    ["play buffer", `${s.bufferMs} ms (lead ${s.leadMs ?? "-"} ms, cap 1200)`],
    ["client play_gen", s.playGen],
    ["frames tx / rx", `${s.txFrames} / ${s.rxFrames}  (seq ${s.txSeq} / ${s.rxSeq})`],
    ["dropped (gen / gate / cap)", `${s.droppedGen} / ${s.gated} / ${s.droppedCap}`],
    ["invariants (after closed / flush)", `${s.afterClosed} / ${s.afterFlushEnd}`],
    ["underruns / reconnects", `${s.underruns} / ${s.reconnects}`],
    ["last turn.closed", s.lastClosed ? `${s.lastClosed.turn_id} ${s.lastClosed.state} by=${s.lastClosed.by} heard=${s.lastClosed.heard_ms}ms` : "-"],
  ];
  el.stats.innerHTML = "";
  for (const [k, v] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = String(v);
    el.stats.append(dt, dd);
  }
}
setInterval(renderStats, 250);

// ---------------------------------------------------------------- controls

el.connect.onclick = async () => {
  lastGen = 0;
  session = new Session({ profile: el.profile.value, mode: el.mode.value, forcePcm16: el.pcm16.checked }, onEvent);
  setControls(true);
  try {
    await session.connect(el.url.value.trim());
  } catch (e) {
    log("error", `start failed: ${e.message ?? e}`);
    setControls(false);
    session = null;
  }
};

el.disconnect.onclick = async () => {
  if (!session) return;
  await session.disconnect();
  session = null;
  setControls(false);
  el.conn.textContent = "disconnected";
};

async function startDemo() {
  if (session) await session.disconnect();
  lastGen = 0;
  turnTraces.length = 0;
  transcripts.clear();
  sentenceEls.clear();
  el.transcript.innerHTML = '<span class="empty-hint">Connect and speak or click a prompt chip above.</span>';
  el.sentences.innerHTML = '<span class="empty-hint">Sentences appear here only when audio reaches the speaker.</span>';
  el.truthDiff.innerHTML = "";
  session = new DemoSession({ profile: el.profile.value, mode: el.mode.value }, onEvent);
  setControls(true);
  await session.connect({ seedHistory: true });
}

if (el.demoBtn) {
  el.demoBtn.onclick = startDemo;
}
if (el.bargeBtn) {
  el.bargeBtn.onclick = () => {
    if (!session) return;
    if (typeof session.interruptNow === "function") {
      if (!session.interruptNow()) {
        log("warn", "not currently speaking — click 'Multi-sentence (for Barge-in)' first, then click ⚡ Interrupt Now mid-reply");
      }
    } else {
      session.pressStart();
      setTimeout(() => session && session.pressEnd(), 120);
    }
  };
}

// Hold-to-talk: pointer (mouse + touch) and spacebar.
const press = (e) => {
  if (e) e.preventDefault();
  if (!session) return;
  el.talk.classList.add("down");
  session.pressStart();
};
const release = () => {
  if (!session) return;
  el.talk.classList.remove("down");
  session.pressEnd();
};
el.talk.addEventListener("pointerdown", press);
el.talk.addEventListener("pointerup", release);
el.talk.addEventListener("pointercancel", release);
el.talk.addEventListener("pointerleave", (e) => {
  if (e.buttons) release();
});
el.talk.addEventListener("contextmenu", (e) => e.preventDefault());
window.addEventListener("keydown", (e) => {
  if (e.code !== "Space" || e.repeat || e.target === el.text || e.target.tagName === "INPUT") return;
  press(e);
});
window.addEventListener("keyup", (e) => {
  if (e.code !== "Space" || e.target === el.text) return;
  release();
});
window.addEventListener("blur", release);

const sendText = () => {
  const text = el.text.value.trim();
  if (!text || !session) return;
  el.text.value = "";
  session.sendText(text);
};
el.send.onclick = sendText;
el.text.addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendText();
});
for (const chip of quickChips) {
  chip.onclick = () => {
    if (!session) return;
    session.sendText(chip.dataset.prompt);
  };
}

el.listenOpen.onclick = () => session && session.listenOpen();
el.listenClose.onclick = () => session && session.listenClose();
el.mode.onchange = () => setControls(false);

// Auto-launch zero-backend interactive demo on GitHub Pages, file://, or ?demo=1
const params = new URLSearchParams(location.search);
if (params.get("demo") === "1" || location.hostname.endsWith(".github.io") || location.protocol === "file:") {
  startDemo();
}
