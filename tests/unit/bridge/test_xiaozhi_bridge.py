from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from vak.agent import Agent
from vak.bridge.xiaozhi import (
    XiaozhiBridgeSession,
    XiaozhiGateway,
    pack_xiaozhi_binary,
    unpack_xiaozhi_binary,
)
from vak.upstream.providers.mock import MockReply, tone_pcm

PLAYGROUND_YAML = Path(__file__).resolve().parents[3] / "examples" / "playground" / "agent.yaml"


class FakeXiaozhiSocket:
    """In-memory WebSocket simulating an ESP32 board speaking the Xiaozhi protocol."""

    def __init__(self) -> None:
        self._to_server: asyncio.Queue[str | bytes | None] = asyncio.Queue()
        self.from_server: asyncio.Queue[str | bytes] = asyncio.Queue()
        self.closed_code: int | None = None

    def device_send_json(self, obj: dict[str, Any]) -> None:
        self._to_server.put_nowait(json.dumps(obj, ensure_ascii=False))

    def device_send_bytes(self, data: bytes) -> None:
        self._to_server.put_nowait(data)

    def device_disconnect(self) -> None:
        self._to_server.put_nowait(None)

    async def device_recv_until_tts_stop(self, timeout: float = 5.0) -> tuple[list[dict[str, Any]], list[bytes]]:
        jsons: list[dict[str, Any]] = []
        audio_packets: list[bytes] = []
        while True:
            item = await asyncio.wait_for(self.from_server.get(), timeout=timeout)
            if isinstance(item, bytes):
                audio_packets.append(item)
            else:
                msg = json.loads(item)
                jsons.append(msg)
                if msg.get("type") == "tts" and msg.get("state") == "stop":
                    return jsons, audio_packets

    # RawWebSocket interface used by XiaozhiBridgeSession
    async def send(self, message: str | bytes) -> None:
        self.from_server.put_nowait(message)

    async def recv(self) -> str | bytes:
        item = await self._to_server.get()
        if item is None:
            raise ConnectionError("device disconnected")
        return item

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed_code = code


def test_xiaozhi_binary_framing_v1_v2_v3() -> None:
    payload = b"\x01\x02\x03\x04\x05\x06"
    for ver in (1, 2, 3):
        wire = pack_xiaozhi_binary(payload, version=ver, timestamp_ms=12345)
        assert unpack_xiaozhi_binary(wire, version=ver) == payload


@pytest.mark.asyncio
async def test_xiaozhi_bridge_manual_ptt_turn_and_60ms_framing() -> None:
    agent = Agent.from_yaml(PLAYGROUND_YAML, in_memory_traces=True)
    agent.defaults.turn.T_hold = 20
    agent._mock_script = [MockReply(text="今天天气晴朗。")]
    agent.parts = agent._build_parts()

    sock = FakeXiaozhiSocket()
    bridge = XiaozhiBridgeSession(sock, agent.parts, session_id="S-xz-test", downlink_rate=16000)
    task = asyncio.create_task(bridge.run())

    # 1. Xiaozhi hello handshake (v2 framing + PCM so libopus is not required in CI)
    sock.device_send_json({
        "type": "hello",
        "version": 2,
        "transport": "websocket",
        "features": {"mcp": True},
        "audio_params": {"format": "pcm", "sample_rate": 16000, "channels": 1, "frame_duration": 60},
    })
    raw_hello = await asyncio.wait_for(sock.from_server.get(), timeout=2.0)
    assert isinstance(raw_hello, str)
    srv_hello = json.loads(raw_hello)
    assert srv_hello["type"] == "hello"
    assert srv_hello["session_id"] == "S-xz-test"
    assert srv_hello["audio_params"]["frame_duration"] == 60

    # 2. Press button -> send six 60 ms audio frames (360 ms >= short_press_ms=250) -> release button
    sock.device_send_json({"type": "listen", "state": "start", "mode": "manual"})
    pcm_60ms = tone_pcm(60, 16000)
    for step_idx in range(6):
        sock.device_send_bytes(pack_xiaozhi_binary(pcm_60ms, version=2, timestamp_ms=(step_idx + 1) * 60))
    sock.device_send_json({"type": "listen", "state": "stop"})

    jsons, audio_packets = await sock.device_recv_until_tts_stop(timeout=8.0)
    types_states = [(m.get("type"), m.get("state")) for m in jsons]
    assert ("stt", None) in types_states
    assert ("tts", "start") in types_states
    assert ("tts", "sentence_start") in types_states
    assert ("tts", "sentence_end") in types_states
    assert ("tts", "stop") in types_states
    assert len(audio_packets) >= 1

    # Each v2 downlink packet unpacks to exactly 60 ms of 16 kHz PCM16 (1920 bytes)
    first_pcm = unpack_xiaozhi_binary(audio_packets[0], version=2)
    assert len(first_pcm) == 16000 * 60 // 1000 * 2

    sock.device_disconnect()
    await asyncio.wait_for(task, timeout=2.0)


@pytest.mark.asyncio
async def test_xiaozhi_bridge_abort_truncates_assistant_context() -> None:
    agent = Agent.from_yaml(PLAYGROUND_YAML, in_memory_traces=True)
    long_reply = "第一句简短播报。第二句是一段比较长的出行建议，我们会在它播放中途发送打断指令。第三句完全不应该进入历史记录。"
    agent._mock_script = [MockReply(text=long_reply)]
    agent.parts = agent._build_parts()

    sock = FakeXiaozhiSocket()
    bridge = XiaozhiBridgeSession(sock, agent.parts, session_id="S-xz-barge", downlink_rate=16000)
    task = asyncio.create_task(bridge.run())

    sock.device_send_json({
        "type": "hello",
        "version": 1,
        "transport": "websocket",
        "audio_params": {"format": "pcm", "sample_rate": 16000, "channels": 1, "frame_duration": 60},
    })
    await asyncio.wait_for(sock.from_server.get(), timeout=2.0)

    # Trigger wake-word / text detect turn
    sock.device_send_json({"type": "listen", "state": "detect", "text": "播报出行建议"})

    # Wait until at least 1 audio packet of sentence #0 arrives, then abort immediately!
    got_audio = False
    while not got_audio:
        item = await asyncio.wait_for(sock.from_server.get(), timeout=4.0)
        if isinstance(item, bytes):
            got_audio = True

    sock.device_send_json({"type": "abort", "reason": "wake_word_detected"})

    # Drain until tts stop arrives
    while True:
        item = await asyncio.wait_for(sock.from_server.get(), timeout=3.0)
        if isinstance(item, str):
            msg = json.loads(item)
            if msg.get("type") == "tts" and msg.get("state") == "stop":
                break

    assert bridge.session is not None
    # Give session loop a tick to process playback.interrupted & abort
    await asyncio.sleep(0.05)
    from vak.core.types import TurnId

    presented = bridge.session.context.presented_text(TurnId(side="c", n=1))
    assert len(presented) < len(long_reply)
    assert "第三句" not in presented

    sock.device_disconnect()
    await asyncio.wait_for(task, timeout=2.0)


def test_xiaozhi_ota_http_discovery_endpoint() -> None:
    agent = Agent.from_yaml(PLAYGROUND_YAML, in_memory_traces=True)
    gw = XiaozhiGateway(agent.parts, port=8000)

    @dataclass
    class FakeReq:
        path: str = "/xiaozhi/ota/"
        headers: dict[str, str] = field(default_factory=lambda: {"Host": "192.168.1.88:8000"})

    resp = gw._process_request(None, FakeReq())  # type: ignore[arg-type]
    assert resp is not None
    assert resp.status_code == 200
    data = json.loads(resp.body.decode("utf-8"))
    assert data["websocket"]["url"] == "ws://192.168.1.88:8000/xiaozhi/v1/"
