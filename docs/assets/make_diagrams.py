#!/usr/bin/env python3
"""Regenerate bilingual (zh + en), dual-theme (light + dark) SVG diagrams for voice-agent-kit.

Usage:
    python3 docs/assets/make_diagrams.py docs/assets

Strictly follows voice-agent-handbook assets/STYLE.md:
- Pure SVG, viewBox="0 0 1200 H" (H <= 700), outer margin 32, opaque background rect.
- System sans-serif font stack, sizes 20 / 14 / 12 only (never < 12).
- GitHub light/dark palette, at most 3 accent colors per diagram.
- rx="6", stroke-width="1.5", no shadows, gradients, or animations.
"""

from __future__ import annotations

import sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
FONT = "-apple-system, 'Segoe UI', 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"

PAL = {
    "light": {
        "bg": "#ffffff",
        "fg": "#1f2328",
        "mute": "#656d76",
        "line": "#d0d7de",
        "soft": "#f6f8fa",
        "blue": "#0969da",
        "green": "#1a7f37",
        "orange": "#bc4c00",
        "purple": "#8250df",
        "blue_bg": "#ddf4ff",
        "green_bg": "#dafbe1",
        "orange_bg": "#fff1e5",
        "purple_bg": "#fbefff",
    },
    "dark": {
        "bg": "#0d1117",
        "fg": "#e6edf3",
        "mute": "#8b949e",
        "line": "#30363d",
        "soft": "#161b22",
        "blue": "#58a6ff",
        "green": "#3fb950",
        "orange": "#d29922",
        "purple": "#a371f7",
        "blue_bg": "#122d4d",
        "green_bg": "#12361f",
        "orange_bg": "#3d2306",
        "purple_bg": "#2d1b4e",
    },
}


def est_width(text: str, size: int) -> float:
    w = 0.0
    for ch in text:
        w += size * (1.02 if ord(ch) > 127 else 0.56)
    return w


class Svg:
    def __init__(self, height: int, palette: dict[str, str], markers: tuple[str, ...] = ("mute", "blue", "green", "orange", "purple")):
        assert height <= 700, f"Height {height} exceeds STYLE.md limit 700"
        self.h = height
        self.c = palette
        self.markers = markers
        self.parts: list[str] = []

    def rect(self, x: float, y: float, w: float, h: float, fill: str = "soft", stroke: str = "line", dash: bool = False, rx: int = 6) -> None:
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
            f'fill="{self.c[fill]}" stroke="{self.c[stroke]}" stroke-width="1.5"{d}/>'
        )

    def text(
        self,
        x: float,
        y: float,
        s: str,
        size: int = 14,
        color: str = "fg",
        anchor: str = "start",
        bold: bool = False,
        halo: bool = False,
    ) -> None:
        assert size in (12, 14, 20), f"Disallowed font size {size}"
        if halo:
            tw = est_width(s, size) + 10.0
            th = size + 5.0
            rx = x - 5.0 if anchor == "start" else (x - tw / 2.0 if anchor == "middle" else x - tw + 5.0)
            ry = y - size - 1.0
            self.parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="3" fill="{self.c["bg"]}"/>'
            )
        b = ' font-weight="600"' if bold else ""
        esc = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.parts.append(
            f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{self.c[color]}" text-anchor="{anchor}"{b}>{esc}</text>'
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: str = "mute",
        arrow: bool = True,
        arrow_start: bool = False,
        dash: bool = False,
        width: float = 1.5,
    ) -> None:
        ms = f' marker-start="url(#a-{color})"' if arrow_start else ""
        me = f' marker-end="url(#a-{color})"' if arrow else ""
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{self.c[color]}" stroke-width="{width}"{d}{ms}{me}/>'
        )

    def box_label(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        line1: str,
        line2: str | None = None,
        fill: str = "bg",
        stroke: str = "line",
        dash: bool = False,
        title_color: str = "fg",
        bold_title: bool = False,
    ) -> None:
        self.rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash)
        cx = x + w / 2
        if line2 is None:
            assert est_width(line1, 14) <= w - 8, f"Label overflow: {line1!r} ({est_width(line1, 14):.1f} > {w - 8:.1f})"
            self.text(cx, y + h / 2 + 5, line1, 14, title_color, "middle", bold=bold_title)
        else:
            assert est_width(line1, 14) <= w - 8, f"Line1 overflow: {line1!r} ({est_width(line1, 14):.1f} > {w - 8:.1f})"
            assert est_width(line2, 12) <= w - 8, f"Line2 overflow: {line2!r} ({est_width(line2, 12):.1f} > {w - 8:.1f})"
            mid = y + h / 2
            self.text(cx, mid - 3, line1, 14, title_color, "middle", bold=bold_title)
            self.text(cx, mid + 15, line2, 12, "mute", "middle")

    def render(self) -> str:
        marks = "".join(
            f'<marker id="a-{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{self.c[k]}"/></marker>'
            for k in self.markers
        )
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {self.h}" width="100%" font-family="{FONT}">\n'
            f"<defs>{marks}</defs>\n"
            f'<rect x="0" y="0" width="1200" height="{self.h}" fill="{self.c["bg"]}"/>\n'
            + "\n".join(self.parts)
            + "\n</svg>\n"
        )


def architecture(c: dict[str, str], lang: str) -> str:
    """Accent colors used (2): blue (vak runtime core), green (application layer written by developers)."""
    zh = lang == "zh"
    s = Svg(656, c, markers=("mute", "blue", "green"))
    s.text(
        32,
        52,
        "vak 运行时分层架构" if zh else "Layered Architecture of voice-agent-kit (vak)",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "业务层仅声明四份配置与工具函数；回合协议、打断仲裁、工具收口与四类链路适配由中间运行时统一提供"
        if zh
        else "Application code supplies four declarative files; turn protocol, arbitration, closure, and pipeline adaptation live in the runtime",
        14,
        "mute",
    )

    # Left: Client & Hardware Bridge (x=32..236)
    s.rect(32, 112, 204, 388)
    s.text(134, 140, "终端与设备接入" if zh else "Clients & Firmware", 14, anchor="middle", bold=True)
    client_items = (
        [
            ("浏览器 / 原生客户端", "原生 va/1 协议"),
            ("xiaozhi-esp32 固件", "协议桥接网关接入"),
        ]
        if zh
        else [
            ("Browser / Native", "Native va/1 protocol"),
            ("xiaozhi-esp32 MCU", "Via Xiaozhi bridge"),
        ]
    )
    for idx, (t1, t2) in enumerate(client_items):
        s.box_label(48, 158 + idx * 62, 172, 50, t1, t2)

    s.line(48, 294, 220, 294, "line", arrow=False)
    s.text(134, 318, "通信协议 va/1" if zh else "Wire Protocol va/1", 14, "blue", "middle", bold=True)
    proto_lines = (
        ["WebSocket JSON 控制帧", "16 字节头二进制音频帧", "帧级 turn_id + 序号续传", "客户端播放进度回执"]
        if zh
        else ["WebSocket JSON control", "16-byte audio frame header", "Per-frame turn_id & seq", "Client playback receipts"]
    )
    for idx, pl in enumerate(proto_lines):
        s.text(134, 342 + idx * 20, pl, 12, "mute", "middle")

    s.line(236, 205, 286, 205, "mute", arrow=True)
    s.line(288, 235, 238, 235, "mute", arrow=True)

    # Center: vak runtime (x=288..928)
    s.rect(288, 112, 640, 388, fill="bg", stroke="blue")
    s.text(306, 140, "vak 核心运行时（无厂商硬编码分支）" if zh else "vak Core Runtime (vendor-neutral policy layer)", 14, "blue", bold=True)

    s.rect(306, 156, 604, 52)
    s.text(322, 177, "传输与会话网关 (transport & bridge)" if zh else "Transport & Protocol Gateway", 14, bold=True)
    s.text(
        322,
        196,
        "协议编解码 · 下行实时节拍流控 (pacing) · 断线 30 s 序号续传 · xiaozhi-esp32 桥接"
        if zh
        else "va/1 codec · 1x real-time downlink pacing · 30 s reconnect resume · xiaozhi-esp32 bridge",
        12,
        "mute",
    )

    s.text(
        306,
        234,
        "核心状态机与仲裁层（对应 docs/specs/ 01–06 规范）"
        if zh
        else "Core state machines & invariants (specified in docs/specs/ 01–06)",
        12,
        "mute",
    )
    core_boxes = (
        [
            ("回合状态机", "PTT 与开放麦统一"),
            ("输出仲裁器", "三级代际围栏"),
            ("工具收口层", "A0–A3 与六终态"),
            ("上下文记录", "本地权威状态源"),
            ("Trace 评测", "分段首音与回归"),
        ]
        if zh
        else [
            ("Turn Engine", "PTT & open-mic"),
            ("Arbiter", "3-stage fence"),
            ("Tool Closure", "A0–A3 routes"),
            ("Context", "Local authority"),
            ("Trace & Eval", "Stage timings"),
        ]
    )
    bw, bgap = 111.2, 12.0
    for idx, (a, b) in enumerate(core_boxes):
        bx = 306 + idx * (bw + bgap)
        s.box_label(bx, 246, bw, 58, a, b, fill="blue_bg", stroke="blue", bold_title=True)

    s.line(556, 310, 556, 346, "mute", arrow=True)
    s.line(660, 346, 660, 310, "mute", arrow=True)
    s.text(546, 333, "9 个统一操作原语" if zh else "9 upstream primitives", 12, "mute", "end")
    s.text(670, 333, "标准化上游事件流" if zh else "Normalized events", 12, "mute")

    s.text(
        306,
        372,
        "上游链路适配层（按能力声明文件优雅降级，支持 vak probe 实测回写）"
        if zh
        else "Pipeline adapters (capability-driven degradation; empirical probing via vak probe)",
        12,
        "mute",
    )
    pipes = (
        [
            ("cascade", "STT → LLM → TTS"),
            ("half_cascade", "音频 LLM → TTS"),
            ("s2s", "端到端实时模型"),
            ("full_duplex", "原生全双工模型"),
        ]
        if zh
        else [
            ("cascade", "STT → LLM → TTS"),
            ("half_cascade", "Audio LLM → TTS"),
            ("s2s", "Realtime S2S model"),
            ("full_duplex", "Native duplex model"),
        ]
    )
    pw, pgap = 142.0, 12.0
    for idx, (a, b) in enumerate(pipes):
        px = 306 + idx * (pw + pgap)
        s.box_label(px, 384, pw, 58, a, b, fill="soft", stroke="line", bold_title=True)

    s.text(
        306,
        476,
        "配套 CLI 工具链：vak new · vak run · vak bridge xiaozhi · vak probe · vak trace · vak eval · vak bench"
        if zh
        else "CLI toolchain: vak new · vak run · vak bridge xiaozhi · vak probe · vak trace · vak eval · vak bench",
        12,
        "mute",
    )

    # Right: Developer Application Files (x=968..1168)
    s.rect(968, 112, 200, 388, fill="green_bg", stroke="green")
    s.text(1068, 140, "业务层编写（4 份文件）" if zh else "Application Layer", 14, "green", "middle", bold=True)
    app_files = (
        [
            ("agent.yaml", "链路拓扑与厂商配置"),
            ("persona.yaml", "角色提示词与音色"),
            ("tools.py", "@tool 异步工具与校验"),
            ("state_schema.yaml", "结构化会话状态定义"),
        ]
        if zh
        else [
            ("agent.yaml", "Pipeline & providers"),
            ("persona.yaml", "Instructions & voice"),
            ("tools.py", "@tool & gate rules"),
            ("state_schema.yaml", "Tracked state schema"),
        ]
    )
    for idx, (a, b) in enumerate(app_files):
        fy = 162 + idx * 78
        s.box_label(982, fy, 172, 60, a, b, fill="bg", stroke="green", bold_title=True)
    s.line(968, 306, 930, 306, "green", arrow=True)

    # Bottom: Providers (y=532..626)
    s.line(608, 500, 608, 530, "mute", arrow=True)
    s.rect(32, 532, 1136, 96)
    s.text(48, 558, "已内置适配器" if zh else "Providers", 14, bold=True)
    rows = (
        [
            ("STT", "火山引擎双向流式 · 阿里云 Paraformer · Deepgram · AssemblyAI · OpenAI · 本地 FunASR"),
            ("LLM", "任意 OpenAI 兼容接口 · 火山方舟（默认关闭 thinking）· 阿里云百炼（默认关闭 thinking）"),
            ("TTS", "火山引擎 v3（token 级双向流）· 阿里云 CosyVoice · OpenAI · 自托管 CosyVoice"),
        ]
        if zh
        else [
            ("STT", "Volcengine Bi-Stream · Aliyun Paraformer · Deepgram · AssemblyAI · OpenAI · FunASR"),
            ("LLM", "OpenAI-compatible · Volcengine Ark (thinking off) · Aliyun Bailian (thinking off)"),
            ("TTS", "Volcengine v3 (token-stream) · Aliyun CosyVoice · OpenAI · Self-hosted CosyVoice"),
        ]
    )
    for idx, (k, v) in enumerate(rows):
        s.text(158 if zh else 140, 558 + idx * 23, k, 12, "blue", bold=True)
        s.text(198 if zh else 180, 558 + idx * 23, v, 12, "mute")

    s.text(806, 558, "S2S", 12, "blue", bold=True)
    s.text(856, 558, "OpenAI Realtime · Qwen-Omni Realtime", 12, "mute")
    s.text(806, 581, "Duplex", 12, "blue", bold=True)
    s.text(856, 581, "Moshi 原生全双工" if zh else "Moshi native full-duplex", 12, "mute")
    s.text(806, 604, "Mock", 12, "blue", bold=True)
    s.text(856, 604, "零密钥本地离线仿真组件" if zh else "Offline deterministic simulators", 12, "mute")
    return s.render()


def barge_in(c: dict[str, str], lang: str) -> str:
    """Accent colors used (2): blue (active generation 1 audio stream), orange (barge-in fence & truncation)."""
    zh = lang == "zh"
    s = Svg(684, c, markers=("mute", "blue", "orange"))
    s.text(
        32,
        52,
        "打断与代际冲刷时序（Barge-In & Generation Fencing）"
        if zh
        else "Barge-In Sequence: Generation Fencing and Playback-Receipt Truncation",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "用户在播报中途插话或按键：端侧立即停播并上报实际已播毫秒数，服务端递增代际丢弃在途残余帧并精确截断上下文"
        if zh
        else "Mid-utterance interruption: local stop within one tick, playback-receipt context truncation, and stale-generation rejection",
        14,
        "mute",
    )

    D, V, U = 200.0, 600.0, 1000.0
    headers = (
        [(D, "客户端 / 硬件设备"), (V, "vak 运行时"), (U, "上游模型 / TTS")]
        if zh
        else [(D, "Client / Device"), (V, "vak Runtime"), (U, "Upstream Model / TTS")]
    )
    for x, name in headers:
        s.box_label(x - 96, 102, 192, 36, name, fill="soft", stroke="line", bold_title=True)
        s.line(x, 138, x, 654, "line", arrow=False)

    def msg(y: float, a: float, b: float, label: str, color: str = "mute", dash: bool = False) -> None:
        end = b - 5 if b > a else b + 5
        s.line(a, y, end, y, color, arrow=True, dash=dash)
        mid = (a + b) / 2
        t_col = color if color != "mute" else "fg"
        s.text(mid, y - 7, label, 12, t_col, "middle", halo=True)

    y = 172
    msg(y, D, V, "turn.start {turn_1} · 上行音频帧 · turn.end" if zh else "turn.start {turn_1} · audio frames · turn.end")
    y += 36
    msg(y, V, U, "commit_turn · request_response")
    y += 36
    msg(y, U, V, "流式文本与音频块（generation = 1）" if zh else "streaming text & audio chunks (generation = 1)", "blue")
    y += 36
    msg(y, V, D, "tts.start · tts.sentence_start · 按实时节拍下发音频" if zh else "tts.start · tts.sentence_start · paced audio frames", "blue")
    y += 28

    s.line(32, y, 1168, y, "orange", arrow=False, dash=True)
    s.text(
        44,
        y + 18,
        "播报中途用户按下按键或触发开放麦语音打断" if zh else "User interrupts mid-sentence (button press or open-mic speech onset)",
        12,
        "orange",
        bold=True,
    )
    y += 34

    s.box_label(
        D - 154,
        y,
        308,
        46,
        "单帧周期内立即停止本地播放" if zh else "Stop local playback in one tick",
        "本地播放代际 +1，记录已播毫秒数" if zh else "Local generation + 1; record played_ms",
        fill="orange_bg",
        stroke="orange",
    )
    y += 66
    msg(y, D, V, "playback.interrupted {played_ms} · abort · turn.start {turn_2}", "orange")
    y += 18

    s.box_label(
        V - 166,
        y,
        332,
        46,
        "仲裁器 generation + 1，清空队列" if zh else "Arbiter generation + 1; flush queue",
        "按回执 played_ms 截断本地权威上下文" if zh else "Truncate local context to played_ms",
        fill="orange_bg",
        stroke="orange",
    )
    y += 66
    msg(y, V, U, "cancel_response · truncate(audio_end_ms) · 闭合在途工具" if zh else "cancel_response · truncate(audio_end_ms) · close pending tools", "orange")
    y += 38
    msg(y, U, V, "网络在途迟到音频包（generation = 1）" if zh else "late in-flight audio frames (generation = 1)", "mute", dash=True)
    s.text(
        V + 14,
        y + 18,
        "代际校验不匹配：在网关侧直接丢弃，不进入新回合" if zh else "Rejected at generation fence: never leaks into turn_2",
        12,
        "orange",
        halo=True,
    )
    y += 46
    msg(y, V, D, "flush.start · flush.end · tts.stop {interrupted}", "orange")
    y += 36
    msg(y, V, D, "turn.closed {turn_1, interrupted} → 无缝进入 turn_2 推理" if zh else "turn.closed {turn_1, interrupted} → turn_2 proceeds cleanly")
    return s.render()


def xiaozhi_bridge(c: dict[str, str], lang: str) -> str:
    """Accent colors used (3): orange (ESP32 hardware & wire protocol), blue (XiaozhiBridgeSession adapter), green (vak 4 pipelines)."""
    zh = lang == "zh"
    s = Svg(520, c, markers=("mute", "orange", "blue", "green"))
    s.text(
        32,
        52,
        "xiaozhi-esp32 硬件固件免改刷桥接拓扑（vak bridge xiaozhi）"
        if zh
        else "Zero-Reflash Hardware Bridge for xiaozhi-esp32 Firmware (vak bridge xiaozhi)",
        20,
        bold=True,
    )
    s.text(
        32,
        78,
        "在不重刷 ESP32 固件的前提下，将轻量连接级设备协议映射为带 turn_id、代际冲刷与 MCP 代理的标准化运行时会话"
        if zh
        else "Maps xiaozhi-esp32's connection-level wire protocol onto vak's turn-fenced state machine and four interchangeable pipelines",
        14,
        "mute",
    )

    # Left column: Physical ESP32 Hardware (x=32..320)
    s.rect(32, 110, 288, 376, fill="orange_bg", stroke="orange")
    s.text(176, 138, "xiaozhi-esp32 硬件终端" if zh else "xiaozhi-esp32 Hardware", 14, "orange", "middle", bold=True)
    s.text(176, 158, "乐鑫 ESP32-S3 / C3 / P4 原厂固件" if zh else "Stock ESP32-S3 / C3 / P4 Firmware", 12, "mute", "middle")

    hw_blocks = (
        [
            ("声学前端与按键状态机", "PTT / Auto / Realtime + AFE"),
            ("Opus 硬件实时编解码", "上行 16 kHz / 下行 24 kHz (60 ms)"),
            ("浅解码队列（上限 1.2 s）", "仅 Speaking 准入，超速即丢包"),
            ("端侧内嵌 MCP Server", "音量 · 屏幕 · 摄像头 · GPIO"),
        ]
        if zh
        else [
            ("Acoustic Front-End & FSM", "PTT / Auto / Realtime + AFE"),
            ("Opus Audio Codec", "16 kHz in / 24 kHz out (60 ms)"),
            ("Shallow Queue (≤1.2 s)", "Drops frames if faster than 1x"),
            ("On-Device MCP Server", "Volume · Screen · Camera · GPIO"),
        ]
    )
    for idx, (a, b) in enumerate(hw_blocks):
        s.box_label(48, 178 + idx * 72, 256, 56, a, b, fill="bg", stroke="orange")

    # Wire arrows between Hardware and Bridge (x=320..448)
    s.line(320, 214, 444, 214, "orange", arrow=True)
    s.text(382, 196, "hello · listen" if zh else "hello · listen", 12, "fg", "middle")
    s.text(382, 210, "裸 Opus 帧" if zh else "raw Opus", 12, "mute", "middle")

    s.line(446, 294, 322, 294, "blue", arrow=True)
    s.text(384, 276, "tts · stt · llm" if zh else "tts · stt · llm", 12, "blue", "middle")
    s.text(384, 290, "60 ms 流控 Opus" if zh else "60 ms paced", 12, "mute", "middle")

    s.line(322, 374, 444, 374, "green", arrow=True, arrow_start=True, dash=True)
    s.text(383, 364, "JSON-RPC MCP", 12, "green", "middle")

    # Center column: XiaozhiBridgeSession (x=448..808)
    s.rect(448, 110, 360, 376, fill="blue_bg", stroke="blue")
    s.text(628, 138, "XiaozhiBridgeSession 协议桥接层" if zh else "XiaozhiBridgeSession Gateway", 14, "blue", "middle", bold=True)
    s.text(628, 158, "vak/bridge/xiaozhi.py（弥合协议能力差）" if zh else "vak/bridge/xiaozhi.py (protocol semantic translation)", 12, "mute", "middle")

    bridge_blocks = (
        [
            ("1. 合成回合标识（turn_id 补齐）", "将无回合 ID 的 listen 映射为显式回合"),
            ("2. 1× 实时节拍流控（60 ms Pacer）", "平滑发送 Opus 包，防止 1.2 s 队列溢出"),
            ("3. 打断代际围栏与播放时长估算", "收到 abort 递增代际并估算播放截断点"),
            ("4. 端侧 MCP 工具自动发现与代理", "拉取 tools/list 动态注入工具注册表"),
        ]
        if zh
        else [
            ("1. Synthetic Turn IDs (turn_id)", "Maps stateless listen to explicit turns"),
            ("2. 1x Real-Time Pacer (60 ms)", "Prevents MCU 1.2 s buffer overflow"),
            ("3. Abort Fence & Time Estimate", "Fences late frames; estimates played_ms"),
            ("4. Device MCP Tool Proxy", "Queries tools/list into vak registry"),
        ]
    )
    for idx, (a, b) in enumerate(bridge_blocks):
        s.box_label(464, 178 + idx * 72, 328, 56, a, b, fill="bg", stroke="blue", bold_title=True)

    # Arrows between Bridge and vak Runtime (x=808..888)
    s.line(808, 254, 884, 254, "blue", arrow=True)
    s.line(886, 314, 810, 314, "green", arrow=True)
    s.text(847, 242, "va/1", 12, "blue", "middle", bold=True)
    s.text(847, 334, "PCM/Opus", 12, "mute", "middle")

    # Right column: vak Core & 4 Pipelines (x=888..1168)
    s.rect(888, 110, 280, 376, fill="green_bg", stroke="green")
    s.text(1028, 138, "vak 核心与四链路切换" if zh else "vak Runtime & 4 Pipelines", 14, "green", "middle", bold=True)
    s.text(1028, 158, "仅改一行 pipeline 配置即可切换" if zh else "Switch topologies via agent.yaml", 12, "mute", "middle")

    vak_blocks = (
        [
            ("级联链路 (cascade)", "豆包 / 百炼 / Deepgram / FunASR"),
            ("半级联链路 (half_cascade)", "音频理解模型 + 自有流式 TTS"),
            ("端到端语音 (s2s)", "OpenAI / Qwen-Omni Realtime"),
            ("六终态工具收口 & Trace", "幂等保护 + JSONL 分段延迟统计"),
        ]
        if zh
        else [
            ("Cascade Pipeline", "Volcengine / Aliyun / Deepgram"),
            ("Half-Cascade Pipeline", "Audio LLM + streaming TTS"),
            ("End-to-End S2S Pipeline", "OpenAI / Qwen-Omni Realtime"),
            ("Tool Closure & JSONL Trace", "6-state closure & stage timings"),
        ]
    )
    for idx, (a, b) in enumerate(vak_blocks):
        s.box_label(904, 178 + idx * 72, 248, 56, a, b, fill="bg", stroke="green", bold_title=(idx == 3))

    return s.render()


DIAGRAMS = {
    "architecture": architecture,
    "barge-in": barge_in,
    "xiaozhi-bridge": xiaozhi_bridge,
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    count = 0
    for name, fn in DIAGRAMS.items():
        for theme in ("light", "dark"):
            # English canonical files (used by README.en.md)
            (OUT / f"{name}-{theme}.svg").write_text(fn(PAL[theme], "en"), encoding="utf-8")
            # Chinese localized files (used by README.md & Chinese docs)
            (OUT / f"{name}-zh-{theme}.svg").write_text(fn(PAL[theme], "zh"), encoding="utf-8")
            count += 2
    print(f"Generated {count} SVG files in {OUT}")


if __name__ == "__main__":
    main()
