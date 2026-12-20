#!/usr/bin/env python3
"""Generate razor-sharp, high-density vector SVG diagrams and hero banners for voice-agent-kit.

Usage:
    python3 docs/assets/make_diagrams.py docs/assets

Design System:
- Midnight Cyan-Indigo-Violet Precision Architecture (no milky frosted glass, no raster blur).
- Dual-theme (`-light.svg` and `-dark.svg`) + bilingual (`en` default and `-zh-` localized) diagrams.
- Explicit geometric <polygon> arrowheads for 100% cross-renderer fidelity.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
FONT = "-apple-system, 'Segoe UI', 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"

PAL = {
    "dark": {
        "bg": "#060913",
        "grid": "#0c1326",
        "card": "#0b1120",
        "inset": "#070b16",
        "elev": "#111a2e",
        "fg": "#f1f5f9",
        "sub": "#cbd5e1",
        "mute": "#7c8ba1",
        "line": "#1e293b",
        "line_hi": "#334155",
        "blue": "#38bdf8",
        "blue_bg": "#0b2239",
        "blue_line": "#0284c7",
        "indigo": "#818cf8",
        "indigo_bg": "#151b3d",
        "indigo_line": "#6366f1",
        "purple": "#c084fc",
        "purple_bg": "#22143a",
        "purple_line": "#9333ea",
        "green": "#34d399",
        "green_bg": "#092620",
        "green_line": "#059669",
        "orange": "#fbbf24",
        "orange_bg": "#291d09",
        "orange_line": "#d97706",
    },
    "light": {
        "bg": "#ffffff",
        "grid": "#f1f5f9",
        "card": "#f8fafc",
        "inset": "#ffffff",
        "elev": "#f1f5f9",
        "fg": "#0f172a",
        "sub": "#334155",
        "mute": "#64748b",
        "line": "#cbd5e1",
        "line_hi": "#94a3b8",
        "blue": "#0284c7",
        "blue_bg": "#e0f2fe",
        "blue_line": "#0284c7",
        "indigo": "#4f46e5",
        "indigo_bg": "#e0e7ff",
        "indigo_line": "#4f46e5",
        "purple": "#9333ea",
        "purple_bg": "#f3e8ff",
        "purple_line": "#9333ea",
        "green": "#059669",
        "green_bg": "#d1fae5",
        "green_line": "#059669",
        "orange": "#d97706",
        "orange_bg": "#fef3c7",
        "orange_line": "#d97706",
    },
}


def est_width(text: str, size: int, mono: bool = False) -> float:
    w = 0.0
    ascii_factor = 0.62 if mono else 0.56
    for ch in text:
        w += size * (1.02 if ord(ch) > 127 else ascii_factor)
    return w


def lerp_hex(c1: str, c2: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    r1, g1, b1 = int(c1[1:3], 16), int(c1[3:5], 16), int(c1[5:7], 16)
    r2, g2, b2 = int(c2[1:3], 16), int(c2[3:5], 16), int(c2[5:7], 16)
    return f"#{round(r1 + (r2 - r1) * t):02x}{round(g1 + (g2 - g1) * t):02x}{round(b1 + (b2 - b1) * t):02x}"


def brand_grad(t: float) -> str:
    """Midnight cyan -> indigo -> violet -> magenta stop interpolation (100% pure solid hex)."""
    stops = [(0.0, "#38bdf8"), (0.46, "#818cf8"), (0.80, "#c084fc"), (1.0, "#e879f9")]
    t = max(0.0, min(1.0, t))
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            return lerp_hex(c0, c1, (t - t0) / max(1e-6, t1 - t0))
    return stops[-1][1]


def gradient_text_svg(x: float, y: float, text: str, size: int, letter_spacing: str = "-1.2", t_range: tuple[float, float] = (0.0, 1.0)) -> str:
    n = max(1, len(text) - 1)
    tspans = []
    for idx, ch in enumerate(text):
        u = t_range[0] + (t_range[1] - t_range[0]) * (idx / n if len(text) > 1 else 0.5)
        esc = "&amp;" if ch == "&" else ch
        tspans.append(f'<tspan fill="{brand_grad(u)}">{esc}</tspan>')
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="700" letter-spacing="{letter_spacing}">{"".join(tspans)}</text>'


class Svg:
    def __init__(self, height: int, palette: dict[str, str], width: int = 1280):
        self.w = width
        self.h = height
        self.c = palette
        self.defs: list[str] = []
        self.parts: list[str] = []

    def add_def(self, raw_def: str) -> None:
        self.defs.append(raw_def)

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str = "card",
        stroke: str | None = "line",
        dash: bool = False,
        rx: int = 6,
        sw: float = 1.2,
    ) -> None:
        fc = self.c.get(fill, fill)
        sc = f' stroke="{self.c.get(stroke, stroke)}" stroke-width="{sw}"' if stroke else ""
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fc}"{sc}{d}/>')

    def accent_card(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        accent: str = "blue",
        fill: str = "card",
        rx: int = 8,
    ) -> None:
        self.rect(x, y, w, h, fill=fill, stroke="line", rx=rx, sw=1.2)
        ac = self.c.get(f"{accent}_line", self.c.get(accent, accent))
        self.parts.append(f'<rect x="{x + 1:.1f}" y="{y + 1:.1f}" width="{w - 2:.1f}" height="3.2" rx="2" fill="{ac}"/>')

    def pill(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        accent: str = "blue",
        size: int = 12,
        bold: bool = True,
        mono: bool = False,
    ) -> None:
        assert est_width(label, size, mono=mono) <= w - 8, f"Pill overflow: {label!r} ({est_width(label, size, mono=mono):.1f} > {w - 8:.1f})"
        self.rect(x, y, w, h, fill=f"{accent}_bg", stroke=f"{accent}_line", rx=int(h // 2), sw=1.2)
        self.text(x + w / 2, y + h / 2 + size * 0.36, label, size, accent, "middle", bold=bold, mono=mono)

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
        halo_fill: str = "bg",
        mono: bool = False,
    ) -> None:
        if halo:
            tw = est_width(s, size) + 10.0
            th = size + 5.0
            rx = x - 5.0 if anchor == "start" else (x - tw / 2.0 if anchor == "middle" else x - tw + 5.0)
            ry = y - size - 1.0
            self.parts.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{tw:.1f}" height="{th:.1f}" rx="3" fill="{self.c.get(halo_fill, halo_fill)}"/>'
            )
        b = ' font-weight="600"' if bold else ""
        fm = f' font-family="{MONO}"' if mono else ""
        col = self.c.get(color, color)
        esc = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.parts.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{col}" text-anchor="{anchor}"{b}{fm}>{esc}</text>')

    def _arrow_head(self, x_tip: float, y_tip: float, ux: float, uy: float, col: str, size: float = 6.8) -> None:
        bx = x_tip - ux * size
        by = y_tip - uy * size
        px, py = -uy * (size * 0.48), ux * (size * 0.48)
        p1 = f"{x_tip:.1f},{y_tip:.1f}"
        p2 = f"{bx + px:.1f},{by + py:.1f}"
        p3 = f"{bx - px:.1f},{by - py:.1f}"
        self.parts.append(f'<polygon points="{p1} {p2} {p3}" fill="{col}"/>')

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
        col = self.c.get(color, color)
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy)
        sx1, sy1, sx2, sy2 = x1, y1, x2, y2
        if dist > 1e-3:
            ux, uy = dx / dist, dy / dist
            if arrow:
                sx2 -= ux * 5.0
                sy2 -= uy * 5.0
            if arrow_start:
                sx1 += ux * 5.0
                sy1 += uy * 5.0
        d = ' stroke-dasharray="5 4"' if dash else ""
        self.parts.append(f'<line x1="{sx1:.1f}" y1="{sy1:.1f}" x2="{sx2:.1f}" y2="{sy2:.1f}" stroke="{col}" stroke-width="{width}"{d}/>')
        if dist > 1e-3:
            if arrow:
                self._arrow_head(x2, y2, dx / dist, dy / dist, col)
            if arrow_start:
                self._arrow_head(x1, y1, -dx / dist, -dy / dist, col)

    def box_label(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        line1: str,
        line2: str | None = None,
        fill: str = "inset",
        stroke: str = "line",
        dash: bool = False,
        title_color: str = "fg",
        sub_color: str = "mute",
        bold_title: bool = False,
        rx: int = 6,
    ) -> None:
        self.rect(x, y, w, h, fill=fill, stroke=stroke, dash=dash, rx=rx)
        cx = x + w / 2
        if line2 is None:
            assert est_width(line1, 13) <= w - 8, f"Label overflow: {line1!r} ({est_width(line1, 13):.1f} > {w - 8:.1f})"
            self.text(cx, y + h / 2 + 4.5, line1, 13, title_color, "middle", bold=bold_title)
        else:
            assert est_width(line1, 13) <= w - 8, f"Line1 overflow: {line1!r} ({est_width(line1, 13):.1f} > {w - 8:.1f})"
            assert est_width(line2, 11) <= w - 8, f"Line2 overflow: {line2!r} ({est_width(line2, 11):.1f} > {w - 8:.1f})"
            mid = y + h / 2
            self.text(cx, mid - 3, line1, 13, title_color, "middle", bold=bold_title)
            self.text(cx, mid + 13.5, line2, 11, sub_color, "middle")

    def header(self, tag: str, title: str, subtitle: str, accent: str = "blue") -> None:
        tw = est_width(tag, 11, mono=True) + 28
        self.pill(32, 22, tw, 22, tag, accent=accent, size=11, bold=True, mono=True)
        self.text(32, 70, title, 21, "fg", bold=True)
        self.text(32, 94, subtitle, 13, "mute")

    def render(self) -> str:
        defs_block = f"<defs>{''.join(self.defs)}</defs>\n" if self.defs else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="100%" font-family="{FONT}">\n'
            f"{defs_block}"
            f'<rect x="0" y="0" width="{self.w}" height="{self.h}" rx="10" fill="{self.c["bg"]}"/>\n'
            f'<rect x="1" y="1" width="{self.w - 2}" height="{self.h - 2}" rx="10" fill="none" stroke="{self.c["line"]}" stroke-width="1.2"/>\n'
            + "\n".join(self.parts)
            + "\n</svg>\n"
        )


def hero_banner(lang: str = "zh") -> str:
    """Pure vector 1280x640 (2:1) midnight cyan-violet hero banner for voice-agent-kit (zero frosted glass, infinite clarity)."""
    zh = lang == "zh"
    c = PAL["dark"]
    s = Svg(640, c, width=1280)

    # Explicit subtle architectural coordinate grid lines (avoids <pattern> incompatibilities across SVG 1.1 renderers)
    for gx in range(64, 1280, 64):
        s.parts.append(f'<line x1="{gx}" y1="2" x2="{gx}" y2="638" stroke="#0b1122" stroke-width="0.8"/>')
    for gy in range(64, 640, 64):
        s.parts.append(f'<line x1="2" y1="{gy}" x2="1278" y2="{gy}" stroke="#0b1122" stroke-width="0.8"/>')

    # Top GitHub mark + repository slug
    s.parts.append(
        '<g transform="translate(56, 42)">'
        '<path fill="#f1f5f9" d="M12 0C5.37 0 0 5.37 0 12c0 5.31 3.435 9.795 8.205 11.385.6.105.825-.255.825-.57 '
        '0-.285-.015-1.23-.015-2.235-3.015.555-3.795-.735-4.035-1.41-.135-.345-.72-1.41-1.23-1.695-.42-.225-1.02-.78-.015-.795'
        '.945-.015 1.62.87 1.845 1.23 1.08 1.815 2.805 1.305 3.495.99.105-.78.42-1.305.765-1.605-2.67-.3-5.46-1.335-5.46-5.925 '
        '0-1.305.465-2.385 1.23-3.225-.12-.3-.54-1.53.12-3.18 0 0 1.005-.315 3.3 1.23.96-.27 1.98-.405 3-.405s2.04.135 3 .405'
        'c2.295-1.56 3.3-1.23 3.3-1.23.66 1.65.24 2.88.12 3.18.765.84 1.23 1.905 1.23 3.225 0 4.605-2.805 5.625-5.475 5.925'
        '.435.375.81 1.095.81 2.22 0 1.605-.015 2.895-.015 3.3 0 .315.225.69.825.57A12.02 12.02 0 0024 12c0-6.63-5.37-12-12-12z"/>'
        "</g>"
    )
    s.text(92, 59, "wananing /", 16, "mute", mono=True)
    s.text(196, 59, "voice-agent-kit", 16, "fg", bold=True, mono=True)
    s.text(1224, 59, "MIT License · Python 3.11+ · Package: vak", 13, "mute", "end", mono=True)

    # Right-side Vector Optical Routing Sphere + Isometric Kernel Cube + 4 Refracted Pipeline Beams
    cx, cy, r = 934.0, 276.0, 128.0
    # Incoming sinusoidal acoustic ribbons from x=684 to x=806 (solid interpolated blues/indigos)
    for phase, col in ((0.0, "#38bdf8"), (1.1, "#4f46e5"), (2.2, "#6b21a8")):
        pts = []
        for step in range(45):
            u = step / 44.0
            wx = 684.0 + u * (cx - r - 684.0)
            amp = 26.0 * math.sin(u * math.pi)
            wy = cy + amp * math.sin(u * 9.0 + phase)
            pts.append(f"{wx:.1f},{wy:.1f}")
        s.parts.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="1.6"/>')

    # Optical sphere + concentric reticle rings
    s.parts.append(
        f'<circle cx="{cx}" cy="{cy}" r="{r + 36}" fill="none" stroke="#0f1a33" stroke-width="1.0"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r + 18}" fill="none" stroke="#1e293b" stroke-width="1.0" stroke-dasharray="3 6"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#080e1f" stroke="#6366f1" stroke-width="1.8"/>'
        f'<path d="M {cx - r:.1f} {cy:.1f} A {r:.1f} {r:.1f} 0 0 1 {cx:.1f} {cy - r:.1f}" fill="none" stroke="#38bdf8" stroke-width="2.0"/>'
        f'<path d="M {cx:.1f} {cy - r:.1f} A {r:.1f} {r:.1f} 0 0 1 {cx + r:.1f} {cy:.1f}" fill="none" stroke="#c084fc" stroke-width="2.0"/>'
    )
    # Waveform bars inside sphere (cyan -> indigo -> violet solid hex)
    for i in range(25):
        t = i / 24.0
        u = t * 2.0 - 1.0
        bh = max(6.0, 126.0 * math.exp(-2.8 * u * u) * (0.6 + 0.4 * abs(math.cos(i * 0.8))))
        bx = cx - 84.0 + i * 7.0
        s.parts.append(f'<rect x="{bx - 1.3:.1f}" y="{cy - bh / 2:.1f}" width="2.6" height="{bh:.1f}" rx="1.3" fill="{brand_grad(t)}"/>')

    # Isometric precision prism outline inside right half of sphere
    px0, py0 = cx + 18.0, cy
    s.parts.append(
        f'<polygon points="{px0},{py0 - 58} {px0 + 52},{py0 - 30} {px0 + 52},{py0 + 30} {px0},{py0 + 58} {px0 - 52},{py0 + 30} {px0 - 52},{py0 - 30}" '
        f'fill="#0b152b" stroke="#818cf8" stroke-width="1.5"/>'
        f'<polyline points="{px0 - 52},{py0 - 30} {px0},{py0} {px0 + 52},{py0 - 30}" fill="none" stroke="#38bdf8" stroke-width="1.2"/>'
        f'<line x1="{px0}" y1="{py0}" x2="{px0}" y2="{py0 + 58}" stroke="#c084fc" stroke-width="1.2"/>'
    )

    # 4 Refracted crisp pipeline beams exiting to the right (x=px0+52 -> 1126)
    beams = [
        (cy - 96, "#38bdf8", "blue", "cascade"),
        (cy - 32, "#34d399", "green", "half_cascade"),
        (cy + 32, "#c084fc", "purple", "s2s"),
        (cy + 96, "#fbbf24", "orange", "full_duplex"),
    ]
    for ty, hex_col, acc, bname in beams:
        s.parts.append(f'<line x1="{px0 + 52:.1f}" y1="{py0:.1f}" x2="1126" y2="{ty:.1f}" stroke="{hex_col}" stroke-width="2.0"/>')
        s.pill(1128, ty - 12, 106, 24, bname, accent=acc, size=11, mono=True)

    # Main Left Typography
    s.parts.append('<text x="56" y="198" font-size="74" font-weight="700" fill="#ffffff" letter-spacing="-1.5">Voice Agent</text>')
    s.parts.append(gradient_text_svg(56, 286, "Runtime Kit", 76, letter_spacing="-1.5"))

    s.text(
        56,
        342,
        "协议驱动、支持四类链路无缝切换的实时语音 Agent 运行时"
        if zh
        else "Specification-Driven Python Runtime for Real-Time Voice Agents",
        20,
        "sub",
        bold=True,
    )
    s.text(
        56,
        372,
        "内置 va/1 回合协议、三级代际打断仲裁、六终态工具收口、小智 ESP32 免改刷桥接与分段延迟 Trace"
        if zh
        else "Built-in va/1 turn protocol, 3-stage generation fencing, 6-state tool closure & ESP32 bridge",
        14,
        "mute",
    )

    pills = (
        [
            ("va/1 回合协议", "blue"),
            ("三级代际打断", "green"),
            ("六终态工具收口", "orange"),
            ("xiaozhi-esp32 桥接", "purple"),
            ("分段 JSONL Trace", "indigo"),
        ]
        if zh
        else [
            ("va/1 Protocol", "blue"),
            ("3-Stage Barge-In", "green"),
            ("6-State Closure", "orange"),
            ("ESP32 Bridge", "purple"),
            ("JSONL Trace & Bench", "indigo"),
        ]
    )
    px = 56.0
    for plabel, paccent in pills:
        pw = est_width(plabel, 13) + 26.0
        s.pill(px, 404, pw, 32, plabel, accent=paccent, size=13, bold=True)
        px += pw + 10.0

    # Clean Horizontal Hairline + 3-Column Bottom Specification Strip (NO frosted glass)
    s.line(56, 496, 1224, 496, "line", width=1.2, arrow=False)
    cols = (
        [
            (56, "4", (0.0, 0.25), "类链路零改码切换", "级联 · 半级联 · 端到端 S2S · 原生全双工"),
            (456, "6", (0.42, 0.65), "种工具确定性收口终态", "前置校验门控 · 幂等保护 · 静默直报路线"),
            (884, "1072", (0.72, 1.0), "项自动化契约测试", "内置零密钥离线仿真组件与 vak bench 测速"),
        ]
        if zh
        else [
            (56, "4", (0.0, 0.25), "Interchangeable Pipelines", "Cascade · Half-Cascade · Native S2S · Duplex"),
            (456, "6", (0.42, 0.65), "Deterministic Tool States", "Mandatory write gates · Idempotency · Verbatim"),
            (884, "1072", (0.72, 1.0), "Automated Contract Tests", "Offline zero-key simulation & vak bench"),
        ]
    )
    for idx, (mx, num, trng, mtitle, msub) in enumerate(cols):
        if idx > 0:
            s.line(mx - 26, 518, mx - 26, 596, "line", width=1.2, arrow=False)
        s.parts.append(gradient_text_svg(mx, 574, num, 52, letter_spacing="-1.0", t_range=trng))
        num_w = len(num) * 31 + 16
        s.text(mx + num_w, 550, mtitle, 16, "fg", bold=True)
        s.text(mx + num_w, 576, msub, 13, "mute")

    return s.render()


def architecture(c: dict[str, str], lang: str) -> str:
    zh = lang == "zh"
    s = Svg(676, c)
    s.header(
        "VAK RUNTIME LAYERED ARCHITECTURE",
        "voice-agent-kit (vak) 分层运行时架构" if zh else "Layered Architecture of voice-agent-kit (vak)",
        "业务层仅编写四份声明与工具文件；回合协议、三级代际仲裁、六终态收口与四链路能力降级由内核统一提供"
        if zh
        else "Application code supplies four declarative files; turn protocol, arbitration, closure, and pipeline adaptation live in the runtime",
        accent="blue",
    )

    # Left Column: Clients & Firmware (x=32..256)
    s.accent_card(32, 114, 224, 410, accent="indigo")
    s.text(144, 142, "终端与固件接入" if zh else "Clients & Firmware", 14, "fg", "middle", bold=True)
    s.box_label(48, 160, 192, 54, "浏览器 / 原生客户端" if zh else "Browser / Native App", "clients/web 参考实现" if zh else "clients/web reference", fill="inset", stroke="indigo_line", bold_title=True)
    s.box_label(48, 224, 192, 54, "xiaozhi-esp32 硬件固件" if zh else "xiaozhi-esp32 Firmware", "经 vak bridge xiaozhi 接入" if zh else "Via vak bridge xiaozhi", fill="orange_bg", stroke="orange_line", bold_title=True)

    s.line(48, 294, 240, 294, "line", arrow=False)
    s.pill(72, 308, 144, 22, "Wire Protocol va/1", accent="blue", size=11, mono=True)
    proto_specs = (
        [
            "WebSocket JSON 控制信令",
            "16 字节头二进制音频帧",
            "帧级 turn_id + u32 序号",
            "断线 30 s 窗口序号续传",
            "DAC 实际播放样本回执",
            "ping / pong 时钟偏移锚点",
        ]
        if zh
        else [
            "WebSocket JSON control",
            "16-byte binary frame header",
            "Per-frame turn_id & u32 seq",
            "30 s reconnect frame resume",
            "DAC-consumed play receipts",
            "ping / pong clock anchors",
        ]
    )
    for idx, ps in enumerate(proto_specs):
        s.text(144, 352 + idx * 24, ps, 12, "sub" if idx % 2 == 0 else "mute", "middle")

    s.line(256, 206, 306, 206, "blue", arrow=True)
    s.line(308, 240, 258, 240, "indigo", arrow=True)

    # Center Kernel: vak Runtime (x=308..992)
    s.accent_card(308, 114, 684, 410, accent="blue")
    s.text(328, 142, "vak 核心运行时（零厂商名硬编码分支）" if zh else "vak Core Runtime (zero vendor-name branches)", 14, "blue", bold=True)
    s.pill(838, 126, 136, 20, "docs/specs/ 01–06", accent="blue", size=11, mono=True)

    s.rect(328, 158, 644, 54, fill="inset", stroke="line_hi", rx=6)
    s.text(344, 179, "传输与协议网关层 (vak.transport & vak.bridge)" if zh else "Transport & Protocol Gateway (vak.transport & vak.bridge)", 13, "fg", bold=True)
    s.text(
        344,
        198,
        "va/1 帧编解码 · lead_ms 下行节拍流控 · 断线缓存补发 · xiaozhi-esp32 会话桥接与端侧 MCP 代理"
        if zh
        else "va/1 codec · lead_ms downlink pacing · reconnect ring buffer · xiaozhi-esp32 bridge & MCP proxy",
        11,
        "mute",
    )

    s.text(328, 234, "链路无关状态机与策略内核 (vak.core)" if zh else "Pipeline-Independent Policy Kernel (vak.core)", 12, "mute", bold=True)
    core_mods = (
        [
            ("回合状态机", "PTT / 开放麦统一", "blue"),
            ("输出仲裁器", "三级代际围栏", "indigo"),
            ("工具收口层", "A0–A3 · 六终态", "purple"),
            ("权威上下文", "按实听回执截断", "green"),
            ("Trace 评测", "分段首音 · L0/L1", "orange"),
        ]
        if zh
        else [
            ("Turn Engine", "PTT & open-mic", "blue"),
            ("Arbiter", "3-stage fence", "indigo"),
            ("Tool Closure", "A0–A3 · 6 states", "purple"),
            ("ContextStore", "Receipt truncate", "green"),
            ("Trace & Eval", "Stages · L0/L1", "orange"),
        ]
    )
    mw, mgap = 119.2, 12.0
    for idx, (m1, m2, macc) in enumerate(core_mods):
        mx = 328 + idx * (mw + mgap)
        s.box_label(mx, 246, mw, 60, m1, m2, fill=f"{macc}_bg", stroke=f"{macc}_line", bold_title=True)

    s.line(604, 312, 604, 350, "blue", arrow=True)
    s.line(696, 350, 696, 312, "green", arrow=True)
    s.text(592, 335, "9 个统一操作原语" if zh else "9 upstream primitives", 12, "blue", "end", bold=True)
    s.text(708, 335, "标准化事件流" if zh else "Normalized events", 12, "green", bold=True)

    s.text(
        328,
        374,
        "上游链路适配层（按 YAML 能力声明优雅降级，支持 vak probe 实测写回）"
        if zh
        else "Upstream Pipeline Adapters (capability-driven degradation; empirical probing via vak probe)",
        12,
        "mute",
        bold=True,
    )
    pipes = (
        [
            ("cascade", "STT → LLM → TTS", "blue"),
            ("half_cascade", "音频 LLM → TTS", "indigo"),
            ("s2s", "端到端实时模型", "purple"),
            ("full_duplex", "原生全双工模型", "green"),
        ]
        if zh
        else [
            ("cascade", "STT → LLM → TTS", "blue"),
            ("half_cascade", "Audio LLM → TTS", "indigo"),
            ("s2s", "Realtime S2S model", "purple"),
            ("full_duplex", "Native duplex model", "green"),
        ]
    )
    pw, pgap = 152.0, 12.0
    for idx, (p1, p2, pacc) in enumerate(pipes):
        px = 328 + idx * (pw + pgap)
        s.box_label(px, 386, pw, 60, p1, p2, fill="inset", stroke=f"{pacc}_line", bold_title=True)

    s.rect(328, 462, 644, 44, fill="elev", stroke="line", rx=6)
    s.text(
        650,
        489,
        "CLI:  vak new  ·  vak run  ·  vak bridge xiaozhi  ·  vak probe  ·  vak trace  ·  vak eval  ·  vak bench",
        12,
        "sub",
        "middle",
        mono=True,
    )

    # Right Column: Application Layer (x=1036..1248)
    s.accent_card(1036, 114, 212, 410, accent="green")
    s.text(1142, 142, "业务层编写 (4 份文件)" if zh else "Application Layer", 14, "green", "middle", bold=True)
    app_files = (
        [
            ("agent.yaml", "选链路与厂商配置"),
            ("persona.yaml", "分节人设与音色"),
            ("tools.py", "@tool 门控与幂等键"),
            ("state_schema.yaml", "状态块与生效策略"),
        ]
        if zh
        else [
            ("agent.yaml", "Pipeline & providers"),
            ("persona.yaml", "Persona & voice"),
            ("tools.py", "@tool gates & keys"),
            ("state_schema.yaml", "Tracked state schema"),
        ]
    )
    for idx, (f1, f2) in enumerate(app_files):
        s.box_label(1052, 166 + idx * 84, 180, 64, f1, f2, fill="inset", stroke="green_line", bold_title=True)
    s.line(1036, 318, 994, 318, "green", arrow=True)

    # Bottom Providers Matrix (y=552..652)
    s.line(650, 524, 650, 550, "mute", arrow=True)
    s.rect(32, 552, 1216, 100, fill="card", stroke="line_hi", rx=8)
    s.text(50, 580, "已内置厂商适配" if zh else "Built-in Providers", 14, "fg", bold=True)

    p_rows = (
        [
            ("STT", "火山引擎双向流式 (bigmodel_async) · 阿里云 Paraformer · Deepgram · AssemblyAI · OpenAI · 本地 FunASR"),
            ("LLM", "任意 OpenAI 兼容接口 · 火山方舟（默认关闭 thinking + fast 层）· 阿里云百炼（默认关闭 thinking）"),
            ("TTS", "火山引擎 v3（token 级双向流复用会话）· 阿里云 CosyVoice · OpenAI · 自托管 CosyVoice"),
        ]
        if zh
        else [
            ("STT", "Volcengine Bi-Stream · Aliyun Paraformer · Deepgram · AssemblyAI · OpenAI · Self-hosted FunASR"),
            ("LLM", "OpenAI-compatible · Volcengine Ark (thinking off + fast tier) · Aliyun Bailian (thinking off)"),
            ("TTS", "Volcengine v3 (token-level bi-stream) · Aliyun CosyVoice · OpenAI · Self-hosted CosyVoice"),
        ]
    )
    for idx, (pk, pv) in enumerate(p_rows):
        s.pill(174 if zh else 184, 566 + idx * 26, 48, 20, pk, accent="blue", size=11, mono=True)
        s.text(232 if zh else 242, 580 + idx * 26, pv, 12, "sub")

    r_rows = [
        ("S2S", "purple", "OpenAI Realtime GA · Qwen-Omni Realtime"),
        ("Duplex", "green", "Moshi 原生全双工" if zh else "Moshi native full-duplex"),
        ("Mock", "orange", "离线零密钥确定性仿真组件" if zh else "Zero-key deterministic simulators"),
    ]
    for idx, (rk, racc, rv) in enumerate(r_rows):
        s.pill(872, 566 + idx * 26, 62, 20, rk, accent=racc, size=11, mono=True)
        s.text(944, 580 + idx * 26, rv, 12, "sub")

    return s.render()


def barge_in(c: dict[str, str], lang: str) -> str:
    zh = lang == "zh"
    s = Svg(688, c)
    s.header(
        "BARGE-IN & 3-STAGE GENERATION FENCING",
        "打断与三级代际冲刷时序（实听回执截断与迟到帧拦截）"
        if zh
        else "Barge-In Sequence: Three-Stage Generation Fencing & Playback-Receipt Truncation",
        "用户在播报中途按键或开口：终端单周期停播并上报实听毫秒数，运行时递增 generation 冲刷队列并拦截网络在途旧包"
        if zh
        else "Mid-utterance interruption: local stop within one tick, playback-receipt context truncation, and stale-generation rejection",
        accent="orange",
    )

    D, V, U = 216.0, 640.0, 1064.0
    lanes = (
        [(D, "终端 / 硬件固件", "indigo"), (V, "vak 运行时内核", "blue"), (U, "上游模型 / 流式 TTS", "purple")]
        if zh
        else [(D, "Client / Device", "indigo"), (V, "vak Core Runtime", "blue"), (U, "Upstream Model / TTS", "purple")]
    )
    for lx, lname, lacc in lanes:
        s.accent_card(lx - 112, 114, 224, 40, accent=lacc)
        s.text(lx, 139, lname, 13, "fg", "middle", bold=True)
        s.line(lx, 154, lx, 660, "line_hi", arrow=False, width=1.4)

    def msg(y: float, a: float, b: float, label: str, color: str = "mute", dash: bool = False) -> None:
        end = b - 4 if b > a else b + 4
        s.line(a, y, end, y, color, arrow=True, dash=dash, width=1.6)
        mid = (a + b) / 2
        t_col = color if color != "mute" else "sub"
        s.text(mid, y - 8, label, 12, t_col, "middle", bold=(color != "mute"), halo=True, mono=True)

    y = 188
    msg(y, D, V, "turn.start {turn_1} · audio frames · turn.end")
    y += 36
    msg(y, V, U, "commit_turn · request_response")
    y += 36
    msg(y, U, V, "sentence + audio chunks (generation = 1)", "blue")
    y += 36
    msg(y, V, D, "tts.start · tts.sentence_start · paced audio (gen = 1)", "blue")
    y += 28

    s.line(32, y, 1248, y, "orange", arrow=False, dash=True, width=1.6)
    s.pill(44, y + 8, 344 if zh else 390, 22, "播报中途触发用户打断（按键按下或开放麦语音起始）" if zh else "Mid-sentence user barge-in (button press or speech onset)", accent="orange", size=11)
    y += 40

    s.box_label(
        D - 168,
        y,
        336,
        50,
        "1. 单事件周期内立即停止本地扬声器播放" if zh else "1. Stop local DAC playout within one tick",
        "本地 play_gen + 1，统计 DAC 实际消费样本毫秒数" if zh else "Increment local play_gen; compute exact played_ms",
        fill="orange_bg",
        stroke="orange_line",
        bold_title=True,
    )
    y += 70
    msg(y, D, V, "playback.interrupted {played_ms} · abort · turn.start {turn_2}", "orange")
    y += 18

    s.box_label(
        V - 202,
        y,
        404,
        50,
        "2. 仲裁器 generation + 1（入队/授权/发包三处围栏）" if zh else "2. Arbiter generation + 1 (enqueue/grant/send fences)",
        "按客户端回执 played_ms 将本地权威上下文截断至实听文本" if zh else "Truncate authoritative ContextStore to played_ms",
        fill="orange_bg",
        stroke="orange_line",
        bold_title=True,
    )
    y += 70
    msg(y, V, U, "cancel_response · truncate(audio_end_ms) · close_tools", "orange")
    y += 38
    msg(y, U, V, "in-flight stale audio delta (generation = 1)", "mute", dash=True)
    s.pill(
        V + 16,
        y + 6,
        352 if zh else 366,
        22,
        "代际不匹配 (gen 1 != gen 2)：网关当场丢弃，零串音" if zh else "Stale generation (1 != 2): dropped at fence, zero leak",
        accent="orange",
        size=11,
    )
    y += 46
    msg(y, V, D, "flush.start · flush.end · tts.stop {interrupted}", "orange")
    y += 36
    msg(y, V, D, "turn.closed {turn_1, interrupted} → turn_2 active", "green")
    return s.render()


def xiaozhi_bridge(c: dict[str, str], lang: str) -> str:
    """Exquisite, protocol-accurate 3-tier + wire-bus blueprint for `vak bridge xiaozhi` (zero blur, high technical density)."""
    zh = lang == "zh"
    s = Svg(668, c)
    s.header(
        "XIAOZHI-ESP32 HARDWARE PROTOCOL BRIDGE · VAK BRIDGE XIAOZHI",
        "xiaozhi-esp32 硬件固件免改刷桥接架构与帧级协议映射"
        if zh
        else "Zero-Reflash Hardware Bridge Architecture & Wire Mapping for xiaozhi-esp32",
        "在不修改与重刷 ESP32 固件的前提下，弥合轻量连接级硬件协议与 vak 回合级代际仲裁、四链路切换及 MCP 工具收口间的语义差"
        if zh
        else "Translates stock ESP32 connection-level Opus/JSON streams into turn-fenced va/1 sessions with 1x pacing and MCP tool closure",
        accent="orange",
    )

    # Column 1: Physical ESP32 Firmware (x=32..324)
    s.accent_card(32, 114, 292, 522, accent="orange")
    s.text(48, 142, "xiaozhi-esp32 物理固件终端" if zh else "Stock xiaozhi-esp32 MCU", 14, "orange", bold=True)
    s.text(48, 161, "ESP32-S3 / C3 / C6 / P4 (ESP-IDF 6.x)" if zh else "ESP32-S3 / C3 / C6 / P4 (ESP-IDF 6.x)", 11, "mute", mono=True)

    hw_cards = (
        [
            ("FreeRTOS 状态机与声学前端", "Idle ↔ Listening (3 模式) ↔ Speaking"),
            ("Opus 60 ms 硬件实时编解码", "上行 16 kHz (DTX) · 下行 24 kHz"),
            ("20 包浅解码环形队列 (≤ 1.2 s)", "仅 Speaking 入队，超速下发即丢包"),
            ("设备内嵌 JSON-RPC MCP Server", "音量 · 屏幕 · 摄像头 · GPIO 工具"),
        ]
        if zh
        else [
            ("FreeRTOS FSM & ESP-SR AFE", "Idle ↔ Listening (3 modes) ↔ Speaking"),
            ("Opus 60 ms Hardware Codec", "16 kHz uplink (DTX on) · 24 kHz downlink"),
            ("20-Packet Decode Ring (≤ 1.2 s)", "Speaking-gated; drops frames if >1x pace"),
            ("On-Device JSON-RPC MCP Server", "Volume · Screen · Camera · GPIO"),
        ]
    )
    for idx, (h1, h2) in enumerate(hw_cards):
        s.box_label(48, 178 + idx * 74, 260, 60, h1, h2, fill="inset", stroke="line_hi", bold_title=True)

    # Firmware Native Wire Gaps Callout inside Col 1 (y=480..620)
    s.rect(48, 482, 260, 138, fill="orange_bg", stroke="orange_line", rx=6)
    s.text(62, 505, "原厂线上协议的三项结构缺口" if zh else "Three Stock Firmware Wire Gaps", 12, "orange", bold=True)
    gaps = (
        [
            "• 仅有 session_id，无回合级 turn_id",
            "• 无终端 DAC 实际播放进度回执",
            "• 无下行反压信令，超速发包直接截断丢字",
            "→ 均由右侧 XiaozhiBridgeSession 补齐",
        ]
        if zh
        else [
            "• Connection session_id only; no turn_id",
            "• No client DAC playback progress receipt",
            "• No downlink backpressure; bursts drop",
            "→ Resolved in XiaozhiBridgeSession",
        ]
    )
    for idx, gline in enumerate(gaps):
        s.text(62, 528 + idx * 22, gline, 11, "fg" if idx == 3 else "sub", bold=(idx == 3))

    # Wire Protocol Bus (x=324..496) — 4 explicit bidirectional buses
    buses = [
        (206, True, "orange", "JSON: hello · listen", "start / stop / detect / abort"),
        (296, True, "blue", "Binary Opus (v1/v2/v3)", "16 kHz · 60 ms 裸帧/带头帧" if zh else "16 kHz · 60 ms Opus frames"),
        (392, False, "green", "1× Paced Opus (60 ms)", "tts {start/sentence/stop}" if zh else "tts {start/sentence/stop}"),
        (488, None, "purple", "JSON-RPC 2.0 over mcp", "tools/list ⇄ tools/call"),
    ]
    s.pill(344, 132, 132, 22, "/xiaozhi/v1/ WS", accent="blue", size=11, mono=True)
    for by, to_right, bcol, bl1, bl2 in buses:
        if to_right is True:
            s.line(324, by, 494, by, bcol, arrow=True, width=1.7)
        elif to_right is False:
            s.line(496, by, 326, by, bcol, arrow=True, width=1.7)
        else:
            s.line(326, by, 494, by, bcol, arrow=True, arrow_start=True, dash=True, width=1.7)
        s.text(410, by - 19, bl1, 11, bcol, "middle", bold=True, mono=True)
        s.text(410, by - 5, bl2, 11, "mute", "middle")

    s.rect(340, 548, 140, 68, fill="card", stroke="line", rx=6)
    s.text(410, 571, "配套 OTA 发现端点" if zh else "OTA Discovery HTTP", 11, "fg", "middle", bold=True)
    s.text(410, 589, "/xiaozhi/ota/", 11, "blue", "middle", mono=True)
    s.text(410, 606, "自动下发桥接 WS 地址" if zh else "Returns bridge WS URL", 10 + 2, "mute", "middle")

    # Column 2: XiaozhiBridgeSession Kernel (x=496..924)
    s.accent_card(496, 114, 428, 522, accent="blue")
    s.text(514, 142, "XiaozhiBridgeSession 协议语义弥合层" if zh else "XiaozhiBridgeSession Translation Kernel", 14, "blue", bold=True)
    s.pill(754, 126, 154, 20, "vak/bridge/xiaozhi.py", accent="blue", size=11, mono=True)
    s.text(514, 161, "将无状态硬件流精准映射为受规范 01–06 约束的内部会话" if zh else "Maps stateless MCU wire events onto spec 01–06 invariants", 11, "mute")

    mechs = (
        [
            (
                "01",
                "blue",
                "合成显式回合与 60 ms → 20 ms 帧切分",
                "收到 listen(start|detect) 分配单调 turn_id (c1, c2…) 并发出 turn.start；",
                "将上行 60 ms Opus 解码切分为 3 × 20 ms PCM16 标准帧送入运行时。",
            ),
            (
                "02",
                "green",
                "1× 实时节拍下行流控器 (Downlink Pacer)",
                "通过 LoopbackTransport 按 lead_ms 限速接收 20 ms 帧，攒满 60 ms",
                "（句尾不足补零）编码为 Opus 匀速下发，严防撑爆端侧 1.2 s 缓冲区。",
            ),
            (
                "03",
                "orange",
                "打断代际围栏与实听位置估算截断",
                "收到 abort 立即递增代际拦截旧包并下发 tts(stop)；按已发帧累计时长",
                "与单句起始墙钟的较小值估算 played_ms，驱动 ContextStore 截断历史。",
            ),
            (
                "04",
                "purple",
                "板载 MCP 工具自动枚举与六终态收口代理",
                "WebSocket 握手完成后自动请求设备 tools/list，将板载硬件控制工具",
                "动态包装为标准 vak 异步 @tool，纳入幂等与打断收口保护。",
            ),
        ]
        if zh
        else [
            (
                "01",
                "blue",
                "Turn ID Synthesis & 60 ms → 3×20 ms Slicing",
                "Maps stateless listen(start|detect) to monotonic turn_id (c1, c2…);",
                "decodes 60 ms Opus packets into three 20 ms PCM16 va/1 frames.",
            ),
            (
                "02",
                "green",
                "1× Real-Time Downlink Pacer (60 ms Aggregator)",
                "Buffers three 20 ms PCM16 frames (zero-padding tail) into 60 ms Opus,",
                "pacing transmission via lead_ms so the MCU 1.2 s ring never overflows.",
            ),
            (
                "03",
                "orange",
                "Abort Generation Fence & Playout Estimator",
                "Increments generation fence on abort; estimates played_ms as",
                "min(sent_audio_ms, sentence_wall_ms) to truncate ContextStore.",
            ),
            (
                "04",
                "purple",
                "On-Device MCP Discovery & 6-State Tool Proxy",
                "Queries tools/list post-hello and registers dynamic @tool proxies",
                "governed by vak's gate chain, idempotency keys, and 6-state closure.",
            ),
        ]
    )
    for idx, (midx, macc, mt, ml1, ml2) in enumerate(mechs):
        my = 178 + idx * 112
        s.rect(514, my, 392, 98, fill="inset", stroke=f"{macc}_line", rx=6)
        s.pill(526, my + 12, 34, 20, midx, accent=macc, size=11, mono=True)
        s.text(568, my + 27, mt, 13, "fg", bold=True)
        s.text(526, my + 54, ml1, 12, "sub")
        s.text(526, my + 76, ml2, 12, "mute")

    # Internal va/1 Loopback Connector (x=924..986)
    s.line(924, 320, 984, 320, "blue", arrow=True, width=1.8)
    s.line(986, 384, 926, 384, "green", arrow=True, width=1.8)
    s.text(955, 306, "va/1", 12, "blue", "middle", bold=True, mono=True)
    s.text(955, 404, "20ms", 11, "green", "middle", mono=True)

    # Column 3: vak Core & 4 Pipelines (x=986..1248)
    s.accent_card(986, 114, 262, 522, accent="green")
    s.text(1004, 142, "vak 运行时与四链路切换" if zh else "vak Core & 4 Pipelines", 14, "green", bold=True)
    s.text(1004, 161, "仅改一行 agent.yaml 即可切换" if zh else "Switch via 1 line in agent.yaml", 11, "mute")

    vak_cards = (
        [
            ("Cascade 级联链路", "豆包 · 百炼 · Deepgram · FunASR", "blue"),
            ("Half-Cascade 半级联", "音频理解 LLM + 自有流式 TTS", "indigo"),
            ("Native S2S 端到端", "OpenAI / Qwen-Omni Realtime", "purple"),
            ("Full-Duplex 全双工", "Moshi 80 ms 原生全双工", "green"),
            ("核心状态机与仲裁保护", "三级代际围栏 · 六终态工具收口", "orange"),
            ("分段延迟 JSONL Trace", "vak trace summarize 量化首音", "blue"),
        ]
        if zh
        else [
            ("Cascade Pipeline", "Volcengine · Aliyun · Deepgram", "blue"),
            ("Half-Cascade Pipeline", "Audio LLM + streaming TTS", "indigo"),
            ("Native S2S Pipeline", "OpenAI / Qwen-Omni Realtime", "purple"),
            ("Full-Duplex Pipeline", "Moshi 80 ms native duplex", "green"),
            ("Arbiter & Tool Closure", "3-stage fence · 6 terminal states", "orange"),
            ("Per-Stage JSONL Trace", "vak trace summarize & bench", "blue"),
        ]
    )
    for idx, (v1, v2, vacc) in enumerate(vak_cards):
        s.box_label(1002, 178 + idx * 74, 230, 60, v1, v2, fill="inset", stroke=f"{vacc}_line", bold_title=True)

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
            (OUT / f"{name}-{theme}.svg").write_text(fn(PAL[theme], "en"), encoding="utf-8")
            (OUT / f"{name}-zh-{theme}.svg").write_text(fn(PAL[theme], "zh"), encoding="utf-8")
            count += 2
    print(f"Generated {count} vector SVG files in {OUT}")


if __name__ == "__main__":
    main()
