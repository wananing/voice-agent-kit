"""Xiaozhi ESP32 (`78/xiaozhi-esp32`) WebSocket protocol bridge -> `va/1` Session.

Why this bridge exists:
The open-source `xiaozhi-esp32` firmware runs on tens of thousands of ESP32-S3 /
C3 / P4 boards using a lightweight WebSocket JSON + 60 ms Opus protocol that
has **no `turn_id`**, **no playback progress receipts**, and—in reference
third-party servers—writes the entire unplayed LLM output into history on
barge-in (`handbook/04-projects/devices/xiaozhi-esp32.md`).

`XiaozhiBridgeSession` terminates the authentic Xiaozhi v1/v2/v3 wire protocol
on the edge and translates it into a `va/1` `LoopbackTransport` attached to a
standard `vak` `Session`. Hardware boards immediately gain:
1. Per-turn `TurnId` isolation and `OutputArbiter` generation fencing.
2. Exact downlink 60 ms pacing (preventing ESP32's 20-packet decode queue drop).
3. Playback-clock tracking that synthesizes `playback.interrupted(played_ms)` on
   `abort` / barge-in so `ContextStore` truncates assistant history to what the
   speaker actually played.
4. Six-state `ToolLayer` closure and JSONL turn latency traces (`trace_dir`).
5. Built-in `/xiaozhi/ota/` HTTP discovery endpoint so boards configured with
   an OTA URL connect without modifying firmware C++ code.
"""

from __future__ import annotations

import asyncio
import json
import logging
import struct
import time
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Protocol

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.datastructures import Headers
from websockets.http11 import Response

from vak.audio.codec import AudioCodec, frame_bytes, make_codec, opus_available
from vak.core.clock import Clock, MonotonicClock
from vak.core.ids import IdGen
from vak.core.session import Session, SessionParts
from vak.core.types import Mode, TurnId
from vak.transport.base import LoopbackTransport
from vak.transport.framing import U32, UplinkHeader, pack_uplink, unpack_downlink

log = logging.getLogger(__name__)

_V2_HDR = struct.Struct(">HHIII")  # version(2), type(2), reserved(4), timestamp(4), payload_size(4)
_V3_HDR = struct.Struct(">BBH")    # type(1), reserved(1), payload_size(2)


class RawWebSocket(Protocol):
    """Minimal WebSocket interface so unit tests can pass an in-memory fake."""

    async def send(self, message: str | bytes) -> None: ...

    async def recv(self) -> str | bytes: ...

    async def close(self, code: int = 1000, reason: str = "") -> None: ...


def unpack_xiaozhi_binary(data: bytes, version: int = 1) -> bytes:
    """Extract raw codec payload from Xiaozhi v1, v2 (16B header), or v3 (4B header) binary frame."""
    if version == 2:
        if len(data) < _V2_HDR.size:
            return b""
        _ver, pkt_type, _res, _ts, size = _V2_HDR.unpack_from(data, 0)
        if pkt_type != 0:
            return b""
        return data[_V2_HDR.size : _V2_HDR.size + size]
    if version == 3:
        if len(data) < _V3_HDR.size:
            return b""
        pkt_type, _res, size = _V3_HDR.unpack_from(data, 0)
        if pkt_type != 0:
            return b""
        return data[_V3_HDR.size : _V3_HDR.size + size]
    return data


def pack_xiaozhi_binary(payload: bytes, version: int = 1, timestamp_ms: int = 0) -> bytes:
    """Wrap encoded audio frame into Xiaozhi v1, v2, or v3 binary wire format."""
    if version == 2:
        return _V2_HDR.pack(2, 0, 0, timestamp_ms % U32, len(payload)) + payload
    if version == 3:
        return _V3_HDR.pack(0, 0, len(payload)) + payload
    return payload


@dataclass(slots=True)
class _ActiveSentence:
    turn_id: str
    sentence_id: int
    text: str
    started_at_ms: int
    delivered_ms: int = 0
    pcm_buf: bytearray | None = None


class XiaozhiBridgeSession:
    """Bridges one Xiaozhi ESP32 WebSocket connection to one `vak` `Session`."""

    def __init__(
        self,
        ws: RawWebSocket,
        parts: SessionParts,
        *,
        clock: Clock | None = None,
        session_id: str = "S-xz1",
        downlink_rate: int = 16000,
    ) -> None:
        self.ws = ws
        self.parts = parts
        self.clock = clock or MonotonicClock()
        self.session_id = session_id
        self.downlink_rate = downlink_rate if downlink_rate in (16000, 24000) else 16000

        self.proto_version = 1
        self.wire_format = "opus"  # "opus" or "pcm"
        self.up_rate = 16000
        self.up_frame_ms = 60
        self.down_frame_ms = 60
        self._codec_up: AudioCodec | None = None
        self._codec_down: AudioCodec | None = None

        self._client_turn_seq = 0
        self._active_turn_id: TurnId | None = None
        self._listen_mode = "manual"
        self._up_seq = 0
        self._up_ts_samples = 0
        self._up_pcm_carry = bytearray()

        self._speaking = False
        self._active_sentence: _ActiveSentence | None = None
        self._closed = False

        self.loopback: LoopbackTransport | None = None
        self.session: Session | None = None
        self.device_mcp_messages: list[dict[str, Any]] = []

    async def run(self) -> None:
        """Complete Xiaozhi `hello`, boot `vak` `Session`, and pump both directions."""
        hello = await self._await_device_hello()
        if hello is None:
            return

        self.proto_version = int(hello.get("version") or 1)
        features = hello.get("features") or {}
        has_aec = bool(isinstance(features, dict) and features.get("aec"))
        ap = hello.get("audio_params") or {}
        req_fmt = str(ap.get("format") or "opus").lower()
        self.wire_format = "pcm" if req_fmt in ("pcm", "pcm16") else "opus"
        self.up_rate = int(ap.get("sample_rate") or 16000)
        if self.up_rate not in (16000, 24000):
            self.up_rate = 16000
        self.up_frame_ms = int(ap.get("frame_duration") or 60)
        self.down_frame_ms = self.up_frame_ms if self.up_frame_ms in (20, 40, 60) else 60

        codec_name = "pcm16" if self.wire_format == "pcm" else "opus"
        if codec_name == "opus" and not opus_available():
            log.error("Xiaozhi device requested Opus but `opuslib` / `libopus` is not installed")
            await self.ws.close(1011, "opus codec unavailable on server")
            return

        self._codec_up = make_codec(codec_name, self.up_rate, frame_ms=self.up_frame_ms)
        self._codec_down = make_codec(codec_name, self.downlink_rate, frame_ms=self.down_frame_ms)

        # Boot internal va/1 LoopbackTransport + Session (always PCM16 20ms internally)
        self.loopback = LoopbackTransport(
            clock=self.clock,
            timers=self.parts.defaults.turn,
            ids=IdGen(),
            session_id=self.session_id,
            mode=self.parts.mode,
        )
        self.loopback.client_send({
            "type": "hello",
            "proto": "va/1",
            "profile": self.parts.profile.value,
            "client": {"name": "xiaozhi-esp32-bridge", "proto_version": self.proto_version},
            "caps": {
                "transport": "ws",
                "aec": "device" if has_aec else "none",
                "modes": ["ptt", "open_mic"] if has_aec else ["ptt"],
                "sources": ["button", "vad", "text"],
                "receipts": ["playback.started", "playback.ended", "playback.interrupted"],
                "audio_up": {"codec": "pcm16", "rate": self.up_rate, "channels": 1, "frame_ms": 20},
                "audio_down": {"codecs": ["pcm16"], "rates": [self.downlink_rate]},
                "play_buffer_max_ms": 1200,
            },
        })
        await self.loopback.handshake()
        _welcome = await self.loopback.client_recv()  # consume va/1 server hello

        self.session = Session(parts=self.parts, clock=self.clock, session_id=self.session_id)
        await self.session.attach(self.loopback)

        # Answer Xiaozhi server hello
        await self._ws_send_json({
            "type": "hello",
            "transport": "websocket",
            "session_id": self.session_id,
            "audio_params": {
                "format": "pcm" if self.wire_format == "pcm" else "opus",
                "sample_rate": self.downlink_rate,
                "channels": 1,
                "frame_duration": self.down_frame_ms,
            },
        })

        session_task = asyncio.create_task(self.session.run(self.loopback))
        down_task = asyncio.create_task(self._pump_downlink())
        up_task = asyncio.create_task(self._pump_uplink())
        try:
            await up_task
        finally:
            self._closed = True
            if self.loopback is not None:
                self.loopback.client_close()
            down_task.cancel()
            try:
                await session_task
            except Exception:  # noqa: BLE001
                log.debug("xiaozhi session task exited", exc_info=True)
            if self.session is not None:
                await self.session.close("xiaozhi_disconnect")

    async def _await_device_hello(self) -> dict[str, Any] | None:
        while True:
            try:
                raw = await self.ws.recv()
            except Exception:  # noqa: BLE001
                return None
            if isinstance(raw, bytes):
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if isinstance(msg, dict) and msg.get("type") == "hello":
                return msg

    # --------------------------------------------------------- uplink (ESP32 -> va/1)

    async def _pump_uplink(self) -> None:
        assert self.loopback is not None
        while not self._closed:
            try:
                raw = await self.ws.recv()
            except Exception:  # noqa: BLE001
                break
            if raw is None:
                break
            if isinstance(raw, bytes):
                await self._on_device_binary(raw)
            elif isinstance(raw, str):
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(msg, dict):
                    await self._on_device_json(msg)

    async def _on_device_json(self, msg: dict[str, Any]) -> None:
        assert self.loopback is not None
        mtype = msg.get("type")
        if mtype == "listen":
            state = msg.get("state")
            if state == "start":
                self._listen_mode = str(msg.get("mode") or "manual")
                if self._speaking:
                    await self._handle_device_abort(reason="barge_in")
                self._up_pcm_carry.clear()
                if self._listen_mode in ("auto", "realtime") and self.loopback.mode is Mode.OPEN_MIC:
                    self._active_turn_id = None
                    self.loopback.client_send({"type": "listen.open", "mode": "open_mic"})
                else:
                    tid = self._next_client_turn()
                    self._active_turn_id = tid
                    self.loopback.client_send({
                        "type": "turn.start",
                        "turn_id": str(tid),
                        "source": "button",
                        "ts_samples": self._up_ts_samples,
                    })
            elif state == "stop":
                self._flush_uplink_carry()
                if self._active_turn_id is not None:
                    self.loopback.client_send({
                        "type": "turn.end",
                        "turn_id": str(self._active_turn_id),
                        "source": "button",
                        "ts_samples": self._up_ts_samples,
                    })
                    self._active_turn_id = None
                elif self.loopback.mode is Mode.OPEN_MIC:
                    self.loopback.client_send({"type": "listen.close"})
            elif state == "detect":
                text = str(msg.get("text") or "").strip()
                if text:
                    if self._speaking:
                        await self._handle_device_abort(reason="wake_word_detected")
                    tid = self._next_client_turn()
                    self.loopback.client_send({
                        "type": "turn.start",
                        "turn_id": str(tid),
                        "source": "text",
                        "text": text,
                    })
        elif mtype == "abort":
            reason = str(msg.get("reason") or "user_abort")
            await self._handle_device_abort(reason=reason)
        elif mtype == "mcp":
            payload = msg.get("payload")
            if isinstance(payload, dict):
                self.device_mcp_messages.append(payload)

    async def _on_device_binary(self, raw: bytes) -> None:
        assert self.loopback is not None and self._codec_up is not None
        if self._active_turn_id is None and self.loopback.mode is not Mode.OPEN_MIC:
            return  # ignore stray frames outside Listening
        payload = unpack_xiaozhi_binary(raw, self.proto_version)
        if not payload:
            return
        try:
            pcm = self._codec_up.decode(payload)
        except Exception:  # noqa: BLE001
            log.debug("xiaozhi uplink decode error", exc_info=True)
            return
        self._up_pcm_carry.extend(pcm)
        step = frame_bytes(self.up_rate, 20)
        while len(self._up_pcm_carry) >= step:
            chunk = bytes(self._up_pcm_carry[:step])
            del self._up_pcm_carry[:step]
            self._emit_va_uplink_frame(chunk)

    def _flush_uplink_carry(self) -> None:
        if not self._up_pcm_carry:
            return
        step = frame_bytes(self.up_rate, 20)
        padded = bytes(self._up_pcm_carry) + b"\x00" * (step - len(self._up_pcm_carry))
        self._up_pcm_carry.clear()
        self._emit_va_uplink_frame(padded)

    def _emit_va_uplink_frame(self, pcm20: bytes) -> None:
        assert self.loopback is not None
        self._up_seq = (self._up_seq + 1) % U32
        samples = len(pcm20) // 2
        hdr = UplinkHeader(
            seq=self._up_seq,
            ts_samples=self._up_ts_samples,
            turn_id=self._active_turn_id,
            key_down=(self._active_turn_id is not None),
        )
        self._up_ts_samples = (self._up_ts_samples + samples) % U32
        self.loopback.client_send(pack_uplink(hdr, pcm20))

    async def _handle_device_abort(self, reason: str) -> None:
        """Synthesize `playback.interrupted(played_ms)` + `abort` so `ContextStore` truncates cleanly."""
        assert self.loopback is not None
        now = self.clock.now_ms()
        cur = self._active_sentence
        abort_tid: str | None = None
        if cur is not None:
            abort_tid = cur.turn_id
            wall_elapsed = max(0, now - cur.started_at_ms)
            played_ms = min(cur.delivered_ms, wall_elapsed) if wall_elapsed > 0 else cur.delivered_ms
            self.loopback.client_send({
                "type": "playback.interrupted",
                "turn_id": cur.turn_id,
                "sentence_id": cur.sentence_id,
                "played_ms": played_ms,
                "ts_ms": now,
            })
            self._active_sentence = None
        elif self._active_turn_id is not None:
            abort_tid = str(self._active_turn_id)

        if abort_tid is not None:
            self.loopback.client_send({
                "type": "abort",
                "turn_id": abort_tid,
                "reason": reason,
            })
        if self._speaking:
            self._speaking = False
            await self._ws_send_json({"type": "tts", "state": "stop", "session_id": self.session_id})

    def _next_client_turn(self) -> TurnId:
        self._client_turn_seq += 1
        return TurnId(side="c", n=self._client_turn_seq)

    # --------------------------------------------------------- downlink (va/1 -> ESP32)

    async def _pump_downlink(self) -> None:
        assert self.loopback is not None
        while not self._closed:
            item = await self.loopback.client_recv()
            if isinstance(item, dict):
                await self._on_va_json(item)
            elif isinstance(item, bytes):
                await self._on_va_binary(item)

    async def _on_va_json(self, msg: dict[str, Any]) -> None:
        assert self.loopback is not None
        mtype = msg.get("type")
        if mtype == "stt":
            if msg.get("final") and msg.get("text"):
                await self._ws_send_json({
                    "type": "stt",
                    "text": msg["text"],
                    "session_id": self.session_id,
                })
        elif mtype == "tts.start":
            if not self._speaking:
                self._speaking = True
                await self._ws_send_json({"type": "tts", "state": "start", "session_id": self.session_id})
        elif mtype == "tts.sentence_start":
            await self._finish_active_sentence()
            if not self._speaking:
                self._speaking = True
                await self._ws_send_json({"type": "tts", "state": "start", "session_id": self.session_id})
            tid = str(msg["turn_id"])
            sid = int(msg["sentence_id"])
            text = str(msg.get("text") or "")
            now = self.clock.now_ms()
            self._active_sentence = _ActiveSentence(
                turn_id=tid,
                sentence_id=sid,
                text=text,
                started_at_ms=now,
                delivered_ms=0,
                pcm_buf=bytearray(),
            )
            self.loopback.client_send({
                "type": "playback.started",
                "turn_id": tid,
                "sentence_id": sid,
                "played_ms": 0,
                "ts_ms": now,
            })
            if text:
                await self._ws_send_json({
                    "type": "tts",
                    "state": "sentence_start",
                    "text": text,
                    "session_id": self.session_id,
                })
        elif mtype == "tts.stop":
            reason = str(msg.get("reason") or "done")
            if reason in ("done", "complete"):
                await self._finish_active_sentence()
            else:
                self._active_sentence = None
            if self._speaking:
                self._speaking = False
                await self._ws_send_json({"type": "tts", "state": "stop", "session_id": self.session_id})
        elif mtype == "flush.start":
            self._active_sentence = None
            if self._speaking:
                self._speaking = False
                await self._ws_send_json({"type": "tts", "state": "stop", "session_id": self.session_id})
        elif mtype == "ping":
            self.loopback.client_send({
                "type": "ping",
                "client_mono_ms": self.clock.now_ms(),
            })

    async def _on_va_binary(self, frame: bytes) -> None:
        assert self._codec_down is not None
        cur = self._active_sentence
        if cur is None or not self._speaking or cur.pcm_buf is None:
            return
        hdr, payload = unpack_downlink(frame)
        if hdr.turn_id is None or str(hdr.turn_id) != cur.turn_id or hdr.sentence_id != cur.sentence_id:
            return
        cur.pcm_buf.extend(payload)
        target = frame_bytes(self.downlink_rate, self.down_frame_ms)
        while len(cur.pcm_buf) >= target:
            chunk = bytes(cur.pcm_buf[:target])
            del cur.pcm_buf[:target]
            encoded = self._codec_down.encode(chunk)
            await self._ws_send_bytes(pack_xiaozhi_binary(encoded, self.proto_version, self.clock.now_ms()))
            cur.delivered_ms += self.down_frame_ms

    async def _finish_active_sentence(self) -> None:
        assert self.loopback is not None and self._codec_down is not None
        cur = self._active_sentence
        if cur is None:
            return
        self._active_sentence = None
        if cur.pcm_buf:
            rem_bytes = len(cur.pcm_buf)
            rem_ms = max(1, rem_bytes * 1000 // (self.downlink_rate * 2))
            target = frame_bytes(self.downlink_rate, self.down_frame_ms)
            padded = bytes(cur.pcm_buf) + b"\x00" * (target - rem_bytes)
            cur.pcm_buf.clear()
            encoded = self._codec_down.encode(padded)
            await self._ws_send_bytes(pack_xiaozhi_binary(encoded, self.proto_version, self.clock.now_ms()))
            cur.delivered_ms += rem_ms
        if cur.text:
            await self._ws_send_json({
                "type": "tts",
                "state": "sentence_end",
                "text": cur.text,
                "session_id": self.session_id,
            })
        self.loopback.client_send({
            "type": "playback.ended",
            "turn_id": cur.turn_id,
            "sentence_id": cur.sentence_id,
            "played_ms": cur.delivered_ms,
            "ts_ms": self.clock.now_ms(),
        })

    async def _ws_send_json(self, obj: dict[str, Any]) -> None:
        if not self._closed:
            await self.ws.send(json.dumps(obj, ensure_ascii=False))

    async def _ws_send_bytes(self, data: bytes) -> None:
        if not self._closed:
            await self.ws.send(data)


class XiaozhiGateway:
    """WebSocket + OTA HTTP server accepting `xiaozhi-esp32` boards on port 8000."""

    def __init__(
        self,
        parts: SessionParts,
        *,
        host: str = "0.0.0.0",
        port: int = 8000,
        ws_path: str = "/xiaozhi/v1/",
        downlink_rate: int = 16000,
        clock: Clock | None = None,
    ) -> None:
        self.parts = parts
        self.host = host
        self.port = port
        self.ws_path = ws_path
        self.downlink_rate = downlink_rate
        self.clock = clock or MonotonicClock()
        self._ids = IdGen()
        self._server: Server | None = None

    async def serve(self) -> None:
        async with serve(
            self._handle_ws,
            self.host,
            self.port,
            process_request=self._process_request,
            max_size=2**20,
        ) as server:
            self._server = server
            log.info(
                "Xiaozhi ESP32 bridge listening on ws://%s:%d%s (OTA discovery: http://%s:%d/xiaozhi/ota/)",
                self.host,
                self.port,
                self.ws_path,
                self.host,
                self.port,
            )
            await asyncio.Future()

    def _process_request(self, connection: ServerConnection, request: Any) -> Response | None:
        path = request.path.split("?", 1)[0]
        # Upgrade WebSocket requests on `/`, `/xiaozhi/v1`, `/xiaozhi/v1/`
        upgrade = ""
        if hasattr(request, "headers"):
            upgrade = str(request.headers.get("Upgrade", "")).lower()
        if upgrade == "websocket":
            return None

        if path.rstrip("/") in ("/xiaozhi/ota", "/ota"):
            host_hdr = (
                request.headers.get("Host")
                if hasattr(request, "headers") and request.headers.get("Host")
                else f"127.0.0.1:{self.port}"
            )
            payload = {
                "server_time": {"timestamp": int(time.time() * 1000), "timezone_offset": 480},
                "firmware": {"version": "1.0.0", "url": ""},
                "websocket": {"url": f"ws://{host_hdr}{self.ws_path}", "version": 1},
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers = Headers([("Content-Type", "application/json; charset=utf-8")])
            return Response(HTTPStatus.OK, "OK", headers, body)

        info = (
            f"voice-agent-kit Xiaozhi ESP32 bridge active.\n"
            f"WebSocket URL: ws://<host>:{self.port}{self.ws_path}\n"
            f"OTA URL:       http://<host>:{self.port}/xiaozhi/ota/\n"
        ).encode()
        headers = Headers([("Content-Type", "text/plain; charset=utf-8")])
        return Response(HTTPStatus.OK, "OK", headers, info)

    async def _handle_ws(self, ws: ServerConnection) -> None:
        sid = self._ids.new("S-xz")
        device_id = ws.request.headers.get("Device-Id", "-") if ws.request else "-"
        log.info("Xiaozhi device connected: session=%s device_id=%s", sid, device_id)
        bridge = XiaozhiBridgeSession(
            ws,
            self.parts,
            clock=self.clock,
            session_id=sid,
            downlink_rate=self.downlink_rate,
        )
        try:
            await bridge.run()
        except Exception:  # noqa: BLE001
            log.exception("Xiaozhi session %s failed", sid)

    async def close(self) -> None:
        if self._server is not None:
            self._server.close()
