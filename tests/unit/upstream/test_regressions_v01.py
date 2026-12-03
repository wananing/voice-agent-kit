"""Regression tests for real-provider protocol alignment, arbiter sound-first /
context settlement, odd-byte TTS streaming, Opus tail padding, and bench/telemetry."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import httpx
import pytest
from websockets.asyncio.client import connect

from tests.integration.harness import cleanup, new_project
from tests.unit.providers.fakes import FakeWS
from vak.agent import Agent
from vak.core.clock import FakeClock
from vak.core.context import ContextStore, StateBlockStore, StateSchema
from vak.core.defaults import DEFAULTS
from vak.core.ids import IdGen
from vak.core.types import (
    ContentRole,
    ContentType,
    ContextPolicy,
    HistoryFormat,
    HistoryItem,
    InterruptSource,
    Kind,
    Origin,
    OutputContent,
    OutputRequest,
    Persona,
    PlaybackReceipt,
    Profile,
    TurnId,
    TurnSource,
)
from vak.eval.bench import bench_stt
from vak.upstream.base import AudioMeta, ConfigPatch, SessionInit, ToolDef
from vak.upstream.pipelines.full_duplex import FullDuplexUpstream
from vak.upstream.pipelines.s2s import S2SUpstream
from vak.upstream.providers import capabilities_for
from vak.upstream.providers.base import ChatMessage, Transcript
from vak.upstream.providers.dashscope_realtime import DashScopeRealtime
from vak.upstream.providers.llm.openai_compat import OpenAICompatLLM, ToolCallAssembler
from vak.upstream.providers.openai_realtime import OpenAIRealtime
from vak.upstream.providers.tts.cosyvoice import CosyVoiceTTS
from vak.upstream.providers.tts.openai_tts import OpenAITTS

# ---------------------------------------------------------------------------
# 1. OpenAI GA & DashScope Realtime wire protocol + S2SUpstream integration
# ---------------------------------------------------------------------------


async def test_openai_ga_coerces_dual_modalities_and_max_output_tokens() -> None:
    rt = OpenAIRealtime({"api_key": "k"}, clock=FakeClock())
    rt._ws = FakeWS()
    await rt.update_session(
        {
            "modalities": ["audio", "text"],
            "max_response_output_tokens": 512,
            "temperature": 0.7,
            "voice": "marin",
        }
    )
    s = rt._ws.sent_json[-1]["session"]
    assert s["output_modalities"] == ["audio"]
    assert s["max_output_tokens"] == 512
    assert "temperature" not in s  # removed in OpenAI Realtime GA
    await rt.create_response({"modalities": ["audio", "text"]})
    resp = rt._ws.sent_json[-1]["response"]
    assert resp["output_modalities"] == ["audio"]


async def test_dashscope_nested_tools_and_minimal_mid_session_update() -> None:
    rt = DashScopeRealtime({"api_key": "k"}, clock=FakeClock())
    rt._ws = FakeWS()
    assert rt.default_model == "qwen3.5-omni-flash-realtime"
    # S2SUpstream passes asdict(ToolDef), which uses `params` without `"function"` wrapper
    await rt.update_session({"tools": [{"name": "get_time", "description": "clock", "params": {"type": "object"}}], "voice": "Cherry"})
    first = rt._ws.sent_json[-1]["session"]
    assert first["tools"] == [
        {"type": "function", "function": {"name": "get_time", "description": "clock", "parameters": {"type": "object"}}}
    ]
    assert first["voice"] == "Cherry" and first["input_audio_format"] == "pcm"
    # Once configured, mid-session session.update strips immutable audio/voice fields
    rt._configured = True
    await rt.update_session({"instructions": "new prompt", "voice": "Cherry"})
    second = rt._ws.sent_json[-1]["session"]
    assert second == {"instructions": "new prompt"}


async def test_s2s_upstream_with_real_openai_provider_history_tool_update_and_truncate(monkeypatch) -> None:
    clock = FakeClock()
    rt = OpenAIRealtime({"api_key": "k"}, clock=clock)
    ws = FakeWS()

    async def fake_connect(url, headers):
        ws.feed(json.dumps({"type": "session.created", "session": {"id": "sess_ga"}}))
        return ws

    monkeypatch.setattr(rt, "_ws_connect", fake_connect)

    async def responder():
        seen = 0
        while True:
            while seen < len(ws.sent_json):
                m = ws.sent_json[seen]
                seen += 1
                t = m["type"]
                if t == "session.update":
                    ws.feed(json.dumps({"type": "session.updated", "session": {"id": "sess_ga"}}))
                elif t == "conversation.item.create":
                    item = m["item"]
                    echo = {"id": item.get("id") or "srv_fco_1", "type": item["type"]}
                    if "call_id" in item:
                        echo["call_id"] = item["call_id"]
                    ws.feed(json.dumps({"type": "conversation.item.created", "item": echo}))
                elif t == "response.create":
                    meta = (m.get("response") or {}).get("metadata") or {}
                    ws.feed(json.dumps({"type": "response.created", "response": {"id": "r_2", "metadata": meta}}))
                elif t == "conversation.item.truncate":
                    ws.feed(json.dumps({"type": "conversation.item.truncated", "item_id": m["item_id"]}))
            await asyncio.sleep(0)

    bg = asyncio.create_task(responder())
    up = S2SUpstream(rt, capabilities_for("openai_realtime"), clock=clock)
    try:
        init = SessionInit(
            user_session_id="u1",
            session_seq=1,
            instructions="sys",
            state_block_version="1.0",
            tools=[ToolDef(name="get_time", description="clock", params={"type": "object"})],
            history=[HistoryItem(role="user", text="你好", local_entry_id="e1")],
            history_format=HistoryFormat.PAIRS,
            voice="default",  # placeholder must NOT overwrite provider voice with "default"
        )
        ack = await up.open(init)
        assert ack.ok, ack
        first_update = ws.sent_json[0]["session"]
        assert "voice" not in first_update.get("audio", {}).get("output", {})
        assert first_update["tools"][0]["type"] == "function"
        assert first_update["tools"][0]["parameters"] == {"type": "object"}
        seeded = ws.sent_json[1]["item"]
        assert seeded["type"] == "message" and seeded["content"] == [{"type": "input_text", "text": "你好"}]

        # Inject a model tool call, then verify A0 send_tool_result resolves echo + starts continuation
        ws.feed(json.dumps({"type": "response.created", "response": {"id": "r_1"}}))
        ws.feed(
            json.dumps(
                {
                    "type": "response.function_call_arguments.done",
                    "response_id": "r_1",
                    "item_id": "fc_1",
                    "call_id": "call_99",
                    "name": "get_time",
                    "arguments": "{}",
                }
            )
        )
        ws.feed(json.dumps({"type": "response.done", "response": {"id": "r_1", "status": "completed", "output": []}}))
        for _ in range(5):
            await asyncio.sleep(0)

        tool_ack = await up.send_tool_result("call_99", {"hour": 14}, reply_required=True)
        assert tool_ack.ok and tool_ack.data["response_id"] == "r_2"

        # Mid-session live config update resolves immediately via session.updated echo
        upd_ack = await up.update_config(ConfigPatch(instructions="updated", state_block_version="2.0"), "live")
        assert upd_ack.ok

        # Truncate resolves immediately via conversation.item.truncated echo
        trunc_ack = await up.truncate("item_audio_1", 420)
        assert trunc_ack.ok
    finally:
        bg.cancel()
        await up.close("done")


# ---------------------------------------------------------------------------
# 2. Odd-byte TTS alignment, LLM multi-chunk tool names, FullDuplex resample
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("cls_kind", ["cosyvoice", "openai_tts"])
async def test_tts_odd_byte_http_chunks_stay_pcm16_aligned(cls_kind: str) -> None:
    raw_pcm = bytes(range(200)) * 10  # 2000 bytes even total
    # Slice into deliberately odd-sized HTTP chunks: 501 + 703 + 796 = 2000
    parts = [raw_pcm[:501], raw_pcm[501:1204], raw_pcm[1204:]]

    class OddStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            for p in parts:
                yield p

    transport = httpx.MockTransport(lambda _req: httpx.Response(200, stream=OddStream()))
    client = httpx.AsyncClient(transport=transport)
    tts = (
        CosyVoiceTTS({"url": "http://tts:50000"}, client=client)
        if cls_kind == "cosyvoice"
        else OpenAITTS({"api_key": "k"}, client=client)
    )
    chunks = [c async for c in tts.synthesize("你好", "r1")]
    assert all(len(c.pcm16) % 2 == 0 for c in chunks)
    assert b"".join(c.pcm16 for c in chunks) == raw_pcm
    assert chunks[-1].is_last is True


def test_tool_call_assembler_concatenates_name_and_waits_for_non_empty_args() -> None:
    asm = ToolCallAssembler()
    asm.add([{"index": 0, "id": "c0", "function": {"name": "get_", "arguments": ""}}])
    asm.add([{"index": 0, "function": {"name": "weather", "arguments": ""}}])
    # Even if index 1 appears before index 0's arguments arrive, empty "" must not pop as {} mid-stream
    asm.add([{"index": 1, "id": "c1", "function": {"name": "noop", "arguments": ""}}])
    assert asm.pop_complete(except_index=1) == []
    asm.add([{"index": 0, "function": {"arguments": '{"city":"SH"}'}}])
    assert asm.pop_complete(except_index=1) == [{"id": "c0", "name": "get_weather", "arguments": {"city": "SH"}}]
    assert asm.pop_complete(final=True) == [{"id": "c1", "name": "noop", "arguments": {}}]


async def test_openai_compat_concurrent_streams_isolated_on_cancel() -> None:
    gate = asyncio.Event()

    class SlowStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'data: {"choices":[{"index":0,"delta":{"content":"A"}}]}\n\n'
            await gate.wait()
            yield b'data: {"choices":[{"index":0,"delta":{"content":"B"},"finish_reason":"stop"}]}\n\n'
            yield b"data: [DONE]\n\n"

    llm = OpenAICompatLLM(
        {"model": "m", "base_url": "http://llm/v1", "api_key": "k"},
        client=httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(200, stream=SlowStream()))),
    )
    g1 = llm.stream([ChatMessage(role="user", content="1")])
    d1 = await g1.__anext__()
    assert d1.text == "A"
    # Starting a second stream must not overwrite or break cancelling the first
    g2 = llm.stream([ChatMessage(role="user", content="2")])
    d2 = await g2.__anext__()
    assert d2.text == "A"
    await llm.cancel()
    gate.set()
    assert [x async for x in g1] == []
    assert [x async for x in g2] == []


async def test_full_duplex_resamples_16k_uplink_to_24k_model() -> None:
    sent: list[bytes] = []

    class FakeMoshi:
        sample_rate_in = 24000
        sample_rate_out = 24000

        async def connect(self, cfg):
            pass

        async def disconnect(self):
            pass

        async def send(self, pcm16: bytes) -> None:
            sent.append(pcm16)

        async def receive(self):
            if False:
                yield None

    up = FullDuplexUpstream(FakeMoshi(), clock=FakeClock())
    await up.open(
        SessionInit(
            user_session_id="u",
            session_seq=1,
            instructions="",
            state_block_version="0",
            tools=[],
            history=[],
            history_format=HistoryFormat.PAIRS,
        )
    )
    await up.send_audio(bytes(640), AudioMeta(TurnId("c", 1), 1, 320, 0, "vad", sample_rate=16000))  # 20 ms @ 16k
    assert len(sent) == 1 and len(sent[0]) == 960  # 20 ms @ 24k
    await up.close("done")


# ---------------------------------------------------------------------------
# 3. ContextStore multi-sentence & post-cue settlement + bench empty-STT guard
# ---------------------------------------------------------------------------


async def test_arbiter_settles_local_speech_after_cue_and_multi_sentence_upstream() -> None:
    from tests.unit.arbiter.fakes import FakeTrace, FakeTransport, FakeTTS, FakeUpstream, tone
    from vak.core.arbiter import Arbiter
    from vak.core.bus import Bus
    from vak.cue import CueLibrary

    clock = FakeClock()
    bus = Bus()
    trace = FakeTrace(clock)
    ids = IdGen()
    store = ContextStore(
        user_session_id="u1",
        profile=Profile.B,
        params=DEFAULTS.context,
        clock=clock,
        ids=ids,
        persona=Persona(version="1.0", role="assistant", register="spoken", hard_rules=[], banned_words=[], boundaries=""),
        state=StateBlockStore(StateSchema("1.0", []), DEFAULTS.context),
        trace=trace,
        tools_version="1",
    )
    transport = FakeTransport(clock)
    cues = CueLibrary.with_synth_defaults()
    arb = Arbiter(
        profile=Profile.B,
        params=DEFAULTS.arbiter,
        clock=clock,
        bus=bus,
        transport=transport,
        context=store,
        trace=trace,
        ids=ids,
        upstream=FakeUpstream(),
        tts=FakeTTS(clock),
        cues=cues,
        client_receipts={"started", "ended", "interrupted"},
    )
    sound_events: list[dict] = []

    async def on_sf(p: dict) -> None:
        sound_events.append(p)

    bus.on("turn.sound_first", on_sf)

    t1 = TurnId("c", 1)
    gen = await arb.on_turn_start(t1, TurnSource.BUTTON)
    arb.set_user_speaking(False)
    store.record_user(t1, "几点了", 0, 100)

    # Cue takes wire sentence_id=0, local A1 speech takes wire sentence_id=1
    await arb.submit(
        OutputRequest(
            request_id="cue-1",
            origin=Origin.CUE,
            kind=Kind.CUE,
            content=OutputContent(type=ContentType.PRERECORDED, text="thinking_short"),
            generation=gen,
            turn_id=t1,
            content_role=ContentRole.FILLER,
        )
    )
    await arb.submit(
        OutputRequest(
            request_id="sp-1",
            origin=Origin.TOOL_RESULT,
            kind=Kind.SPEECH,
            content=OutputContent(type=ContentType.TEXT_TTS, text="现在是十四点整。"),
            generation=gen,
            turn_id=t1,
            content_role=ContentRole.ANSWER,
            context_policy=ContextPolicy.AFTER_PLAYED,
        )
    )
    await clock.advance(200)
    # Settle cue (sentence 0), then let sp-1 (sentence 1) grant & synthesize, then settle sp-1
    await arb.on_receipt(PlaybackReceipt("started", t1, 0, 0, clock.now_ms()))
    await arb.on_receipt(PlaybackReceipt("ended", t1, 0, 200, clock.now_ms()))
    await clock.advance(500)
    await arb.on_receipt(PlaybackReceipt("started", t1, 1, 0, clock.now_ms()))
    await arb.on_receipt(PlaybackReceipt("ended", t1, 1, 700, clock.now_ms()))
    await clock.advance(100)

    assert [e["kind"] for e in sound_events] == [Kind.CUE, Kind.SPEECH]
    assert store.presented_text(t1) == "现在是十四点整。"

    # Turn 2: multi-sentence UPSTREAM_STREAM interrupted mid-second-sentence
    t2 = TurnId("c", 2)
    gen2 = await arb.on_turn_start(t2, TurnSource.BUTTON)
    arb.set_user_speaking(False)
    store.record_user(t2, "介绍一下", 600, 700)
    store.record_assistant_pending(t2, "up-1", 0, "第一句播完。", "model")
    store.record_assistant_pending(t2, "up-1", 1, "第二句被打断了。", "model")
    store.record_assistant_pending(t2, "up-1", 2, "第三句没播。", "model")
    await arb.submit(
        OutputRequest(
            request_id="up-1",
            origin=Origin.MODEL,
            kind=Kind.SPEECH,
            content=OutputContent(type=ContentType.UPSTREAM_STREAM, response_id="r-up", item_id="0"),
            generation=gen2,
            turn_id=t2,
            content_role=ContentRole.ANSWER,
        )
    )
    await arb.feed_upstream_audio("up-1", tone(400), 16000, "r-up", "0", gen2)
    await arb.feed_upstream_audio("up-1", tone(800), 16000, "r-up", "1", gen2)
    await arb.feed_upstream_audio("up-1", tone(400), 16000, "r-up", "2", gen2)
    await arb.end_upstream_stream("up-1")
    await clock.advance(100)

    await arb.on_receipt(PlaybackReceipt("started", t2, 0, 0, clock.now_ms()))
    await arb.on_receipt(PlaybackReceipt("ended", t2, 0, 400, clock.now_ms()))
    await arb.on_receipt(PlaybackReceipt("started", t2, 1, 0, clock.now_ms()))
    await arb.on_barge_in(t2, InterruptSource.BUTTON)
    await arb.on_receipt(PlaybackReceipt("interrupted", t2, 1, 400, clock.now_ms(), reason="button"))
    await clock.advance(100)

    from vak.core.context.projection import INTERRUPT_MARKER

    presented2 = store.presented_text(t2)
    assert presented2 == f"第一句播完。第二句被{INTERRUPT_MARKER}"
    assert "第三句" not in presented2
    await arb.close()


async def test_bench_stt_rejects_empty_transcript_and_surfaces_last_error() -> None:
    class AuthFailedSTT:
        sample_rate = 16000
        last_error = "volcengine: server error 45000010: invalid access key"

        async def start(self) -> None:
            pass

        async def feed(self, pcm16: bytes) -> None:
            pass

        async def finish(self) -> None:
            pass

        async def cancel(self) -> None:
            pass

        async def results(self):
            yield Transcript(text="", final=True)

    res = await bench_stt("bad_volc", AuthFailedSTT, bytes(640 * 3), runs=2, warmup=0, realtime=False)
    assert res.samples == []
    assert len(res.errors) == 2
    assert "invalid access key" in res.errors[0]


# ---------------------------------------------------------------------------
# 4. Gateway telemetry (`arbiter.state` & `trace.turn`) over real WebSocket
# ---------------------------------------------------------------------------


async def test_gateway_emits_telemetry_frames_when_requested(tmp_path: Path) -> None:
    import socket

    cfg = new_project(tmp_path, "gw_tel", pipeline="cascade")
    agent = Agent.from_yaml(cfg, in_memory_traces=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    gw = agent.gateway(host="127.0.0.1", port=port)
    serve_task = asyncio.create_task(gw.serve())
    try:
        await asyncio.sleep(0.3)
        hello = {
            "type": "hello",
            "proto": "va/1",
            "profile": "B",
            "client": {"model": "web", "fw": "0.1", "telemetry": True},
            "caps": {
                "transport": "ws",
                "aec": "os",
                "modes": ["ptt"],
                "sources": ["button", "text"],
                "receipts": ["started", "ended", "interrupted"],
                "audio_up": {"codec": "pcm16", "rate": 16000, "channels": 1, "frame_ms": 20},
                "audio_down": {"codecs": ["pcm16"], "rates": [16000]},
                "play_buffer_max_ms": 1200,
                "preroll_ms": 0,
                "uninterruptible": True,
                "events": [],
                "commands": [],
            },
            "resume": None,
        }
        async with connect(f"ws://127.0.0.1:{port}/ws", proxy=None) as ws:
            await ws.send(json.dumps(hello))
            await ws.send(json.dumps({"type": "turn.start", "turn_id": "c1", "source": "text", "text": "现在几点", "input": "typed"}))
            seen_types: set[str] = set()
            trace_msg: dict | None = None
            deadline = asyncio.get_running_loop().time() + 8.0
            while asyncio.get_running_loop().time() < deadline:
                raw = await asyncio.wait_for(ws.recv(), timeout=deadline - asyncio.get_running_loop().time())
                if isinstance(raw, bytes):
                    continue
                m = json.loads(raw)
                seen_types.add(m["type"])
                if m["type"] == "tts.sentence_start":
                    sid = m["sentence_id"]
                    await ws.send(json.dumps({"type": "playback.started", "turn_id": "c1", "sentence_id": sid, "played_ms": 0, "ts_ms": 1}))
                    await ws.send(json.dumps({"type": "playback.ended", "turn_id": "c1", "sentence_id": sid, "played_ms": 300, "ts_ms": 301}))
                elif m["type"] == "trace.turn":
                    trace_msg = m
                    break
            assert "arbiter.state" in seen_types
            assert trace_msg is not None
            assert trace_msg["turn_id"] == "c1"
            assert trace_msg["turn_terminal"] == "completed"
            assert trace_msg["latency"]["sound_first_at_ms"] is not None
    finally:
        await gw.close()
        serve_task.cancel()
        try:
            await serve_task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
        cleanup(cfg.parent)
