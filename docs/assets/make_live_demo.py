"""Generate animated light & dark SVG hero demos for README (va/1 live waterfall + barge-in truncation).

Usage:
    python3 docs/assets/make_live_demo.py docs/assets

Uses pure declarative SVG <animate> (SMIL) — zero JavaScript, zero external fonts or images,
renders natively inside GitHub README <picture>/<img> tags in both light and dark themes.
"""

from __future__ import annotations

import sys
from pathlib import Path

FONT = "-apple-system, 'Segoe UI', 'PingFang SC', 'Noto Sans CJK SC', 'Microsoft YaHei', sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

PAL = {
    "light": dict(
        bg="#ffffff",
        card="#f6f8fa",
        panel="#ffffff",
        ribbon="#14171f",
        ribbon_fg="#eef1f6",
        badge_bg="#232836",
        badge_line="#32394c",
        fg="#1f2328",
        mute="#656d76",
        line="#d0d7de",
        track="#eaeef2",
        blue="#0969da",
        cyan="#0891b2",
        indigo="#4f46e5",
        green="#1a7f37",
        orange="#bc4c00",
        red="#cf222e",
        blue_bg="#ddf4ff",
        green_bg="#dafbe1",
        orange_bg="#fff8eb",
        orange_line="#e09f3e",
        red_bg="#ffebe9",
    ),
    "dark": dict(
        bg="#0d1117",
        card="#161b22",
        panel="#0d1117",
        ribbon="#161b22",
        ribbon_fg="#e6edf3",
        badge_bg="#21262d",
        badge_line="#30363d",
        fg="#e6edf3",
        mute="#8b949e",
        line="#30363d",
        track="#21262d",
        blue="#58a6ff",
        cyan="#39c5cf",
        indigo="#8b8dff",
        green="#3fb950",
        orange="#d29922",
        red="#f85149",
        blue_bg="#122d4d",
        green_bg="#12361f",
        orange_bg="#2b1d07",
        orange_line="#9e6a03",
        red_bg="#3d1418",
    ),
}

DUR = "10s"


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def anim_opacity(t_in: float, t_out: float = 0.94) -> str:
    """Fade in around `t_in` (0..1 of 10s), hold until `t_out`, reset cleanly."""
    t0 = max(0.0, round(t_in - 0.02, 3))
    t1 = round(t_in, 3)
    t2 = round(t_out, 3)
    t3 = min(0.99, round(t_out + 0.03, 3))
    return (
        f'<animate attributeName="opacity" '
        f'values="0;0;1;1;0;0" '
        f'keyTimes="0;{t0};{t1};{t2};{t3};1" '
        f'dur="{DUR}" repeatCount="indefinite"/>'
    )


def anim_width(target_w: int, t_start: float, t_end: float, t_out: float = 0.94) -> str:
    """Grow bar width from 0 -> target_w between [t_start, t_end], hold until t_out."""
    t0 = round(t_start, 3)
    t1 = round(t_end, 3)
    t2 = round(t_out, 3)
    t3 = min(0.99, round(t_out + 0.03, 3))
    return (
        f'<animate attributeName="width" '
        f'values="0;0;{target_w};{target_w};0;0" '
        f'keyTimes="0;{t0};{t1};{t2};{t3};1" '
        f'dur="{DUR}" repeatCount="indefinite"/>'
    )


def build_svg(theme: str) -> str:
    c = PAL[theme]
    h = 516
    p: list[str] = []

    p.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {h}" width="100%" font-family="{FONT}">'
    )
    # ClipPaths for progressive sentence reveal before barge-in at t=0.42 (4.2s)
    p.append(
        "<defs>"
        '<clipPath id="clip-s0"><rect x="44" y="196" width="510" height="28">'
        f'{anim_width(510, 0.14, 0.27)}'
        "</rect></clipPath>"
        '<clipPath id="clip-s1-heard"><rect x="44" y="232" width="298" height="28">'
        f'{anim_width(298, 0.28, 0.42)}'
        "</rect></clipPath>"
        "</defs>"
    )

    # Outer canvas
    p.append(f'<rect x="0" y="0" width="1200" height="{h}" rx="10" fill="{c["bg"]}" stroke="{c["line"]}" stroke-width="1.5"/>')

    # Top header bar
    p.append(f'<text x="28" y="34" font-size="16" font-weight="700" fill="{c["fg"]}">voice-agent-kit</text>')
    p.append(
        f'<text x="162" y="34" font-size="13" fill="{c["mute"]}" font-family="{MONO}">'
        "va/1 inspector · live latency waterfall · generation-fenced barge-in</text>"
    )
    p.append(
        f'<rect x="1028" y="15" width="144" height="26" rx="13" fill="{c["blue_bg"]}" stroke="{c["blue"]}" stroke-width="1"/>'
    )
    p.append(
        f'<text x="1100" y="32" font-size="12" font-weight="600" fill="{c["blue"]}" text-anchor="middle">'
        "LIVE TURN REPLAY</text>"
    )

    # Dark Arbiter telemetry ribbon (y=50..92)
    p.append(
        f'<rect x="24" y="50" width="1152" height="42" rx="7" fill="{c["ribbon"]}" stroke="{c["badge_line"]}" stroke-width="1"/>'
    )

    # State badge: RESPONDING (0.04..0.42) -> INTERRUPTED (0.42..0.94)
    p.append(f'<rect x="36" y="58" width="186" height="26" rx="4" fill="{c["badge_bg"]}" stroke="{c["badge_line"]}"/>')
    p.append(
        f'<g opacity="1">'
        f'<circle cx="50" cy="71" r="4.5" fill="#3b82f6"/>'
        f'<text x="62" y="75" font-size="12" font-weight="700" fill="#ffffff" font-family="{MONO}">RESPONDING (c2)</text>'
        f'<animate attributeName="opacity" values="1;1;0;0;1" keyTimes="0;0.415;0.425;0.95;1" dur="{DUR}" repeatCount="indefinite"/>'
        f"</g>"
    )
    p.append(
        f'<g opacity="0">'
        f'<circle cx="50" cy="71" r="4.5" fill="#f59e0b"/>'
        f'<text x="62" y="75" font-size="12" font-weight="700" fill="#ffd480" font-family="{MONO}">INTERRUPTED ⚡ c2</text>'
        f'{anim_opacity(0.425)}'
        f"</g>"
    )

    # Generation badge: gen 2 -> gen 3 (flashes amber on barge-in at t=0.42!)
    p.append(f'<rect x="232" y="58" width="128" height="26" rx="4" fill="{c["badge_bg"]}" stroke="{c["badge_line"]}"/>')
    p.append(
        f'<text x="296" y="75" font-size="12" fill="{c["ribbon_fg"]}" text-anchor="middle" font-family="{MONO}">'
        "arbiter gen #2"
        f'<animate attributeName="opacity" values="1;1;0;0;1" keyTimes="0;0.415;0.425;0.95;1" dur="{DUR}" repeatCount="indefinite"/>'
        "</text>"
    )
    p.append(
        f'<g opacity="0">'
        f'<rect x="232" y="58" width="128" height="26" rx="4" fill="#4a3410" stroke="#d99016" stroke-width="1.5"/>'
        f'<text x="296" y="75" font-size="12" font-weight="700" fill="#ffd480" text-anchor="middle" font-family="{MONO}">gen #2 → #3</text>'
        f'{anim_opacity(0.425)}'
        f"</g>"
    )

    # Floor holder badge
    p.append(f'<rect x="370" y="58" width="248" height="26" rx="4" fill="{c["badge_bg"]}" stroke="{c["badge_line"]}"/>')
    p.append(
        f'<text x="494" y="75" font-size="12" fill="{c["ribbon_fg"]}" text-anchor="middle" font-family="{MONO}">'
        "floor: UPSTREAM/cascade@c2"
        f'<animate attributeName="opacity" values="1;1;0;0;1" keyTimes="0;0.415;0.425;0.95;1" dur="{DUR}" repeatCount="indefinite"/>'
        "</text>"
    )
    p.append(
        f'<g opacity="0">'
        f'<text x="494" y="75" font-size="12" fill="#9ca3af" text-anchor="middle" font-family="{MONO}">floor: flushed (19 ms)</text>'
        f'{anim_opacity(0.425)}'
        f"</g>"
    )

    # Zero-leak safety counter badge
    p.append(f'<rect x="628" y="58" width="286" height="26" rx="4" fill="#133123" stroke="#216e47"/>')
    p.append(
        f'<text x="771" y="75" font-size="12" font-weight="600" fill="#8ce9b5" text-anchor="middle" font-family="{MONO}">'
        "stale leaks: 0 · fenced frames: 5</text>"
    )

    p.append(
        f'<text x="1160" y="75" font-size="11.5" fill="#9ca3af" text-anchor="end" font-family="{MONO}">'
        "pcm16@24kHz · lead 60ms</text>"
    )

    # ===================== LEFT COLUMN: User Turn + Speaker Playback + Truth Diff =====================
    # Panel 1: User Transcript (y=106..162)
    p.append(f'<rect x="24" y="106" width="564" height="56" rx="7" fill="{c["card"]}" stroke="{c["line"]}"/>')
    p.append(f'<text x="40" y="126" font-size="11" font-weight="700" fill="{c["mute"]}">USER TRANSCRIPT (STT FINAL)</text>')
    p.append(f'<text x="40" y="148" font-size="13" fill="{c["mute"]}" font-family="{MONO}">c2</text>')
    p.append(
        f'<text x="68" y="148" font-size="14" font-weight="600" fill="{c["fg"]}">'
        "给我讲讲今天上海的天气和出行建议</text>"
    )

    # Panel 2: Assistant Playback & Context Settlement (y=174..492)
    p.append(f'<rect x="24" y="174" width="564" height="318" rx="7" fill="{c["panel"]}" stroke="{c["line"]}"/>')
    p.append(
        f'<text x="40" y="196" font-size="11" font-weight="700" fill="{c["mute"]}">'
        "ASSISTANT PLAYBACK &amp; BARGE-IN CONTEXT SETTLEMENT</text>"
    )

    # Sentence c2#0 (fully played: 1300 ms)
    p.append(
        f'<g clip-path="url(#clip-s0)">'
        f'<text x="40" y="222" font-size="12" fill="{c["mute"]}" font-family="{MONO}">c2#0</text>'
        f'<text x="82" y="222" font-size="13.5" fill="{c["fg"]}">今天上海多云转晴，最高气温二十二度。</text>'
        f"</g>"
    )
    p.append(
        f'<text x="572" y="222" font-size="11.5" fill="{c["green"]}" text-anchor="end" font-family="{MONO}" opacity="0">'
        "ended 1300 ms ✓"
        f'{anim_opacity(0.27)}'
        "</text>"
    )

    # Sentence c2#1: heard prefix + struck-through unplayed tail on barge-in at t=0.42
    p.append(
        f'<g clip-path="url(#clip-s1-heard)">'
        f'<text x="40" y="252" font-size="12" fill="{c["mute"]}" font-family="{MONO}">c2#1</text>'
        f'<text x="82" y="252" font-size="13.5" font-weight="600" fill="{c["blue"]}">下午东南风两级，体感非常舒</text>'
        f"</g>"
    )
    # Unspoken tail of c2#1 + barge-in marker appearing at t=0.425
    p.append(
        f'<g opacity="0">'
        f'<text x="266" y="252" font-size="13.5" fill="{c["red"]}" text-decoration="line-through">适，很适合出门散步或者骑行。</text>'
        f'<text x="572" y="252" font-size="11.5" font-weight="600" fill="{c["orange"]}" text-anchor="end" font-family="{MONO}">⚡ 760 ms</text>'
        f'{anim_opacity(0.425)}'
        f"</g>"
    )

    # Sentence c2#2: queued upstream sentence dropped by Arbiter gen fence
    p.append(
        f'<g opacity="0">'
        f'<text x="40" y="280" font-size="12" fill="{c["mute"]}" font-family="{MONO}">c2#2</text>'
        f'<text x="82" y="280" font-size="13" fill="{c["mute"]}" text-decoration="line-through">晚上降温到十四度左右，如果晚归记得带薄外套。</text>'
        f'<text x="572" y="280" font-size="11" fill="{c["mute"]}" text-anchor="end" font-family="{MONO}">dropped (gen #2)</text>'
        f'{anim_opacity(0.44)}'
        f"</g>"
    )

    # Barge-in event banner + ContextStore Truth Settlement box (slides/fades in at t=0.44, stays until 0.94)
    p.append(
        f'<g opacity="0">'
        f'<rect x="40" y="298" width="532" height="30" rx="5" fill="{c["red_bg"]}" stroke="{c["red"]}" stroke-width="1"/>'
        f'<text x="52" y="317" font-size="12" font-weight="600" fill="{c["red"]}" font-family="{MONO}">'
        "⚡ User Barge-In → playback.interrupted(played_ms=760) + flush(gen=3)</text>"
        f'<rect x="40" y="338" width="532" height="140" rx="6" fill="{c["orange_bg"]}" stroke="{c["orange_line"]}" stroke-width="1.2"/>'
        f'<text x="54" y="360" font-size="11.5" font-weight="700" fill="{c["orange"]}" font-family="{MONO}">'
        "CONTEXTSTORE TRUTH SETTLEMENT (LOCAL HISTORY != RAW LLM STREAM)</text>"
        f'<text x="54" y="384" font-size="12" font-weight="700" fill="{c["mute"]}" font-family="{MONO}">text_generated:</text>'
        f'<text x="54" y="403" font-size="12.5" fill="{c["mute"]}">'
        "今天上海多云转晴，最高气温二十二度。下午东南风两级，体感非常舒适，很适…</text>"
        f'<text x="54" y="431" font-size="12" font-weight="700" fill="{c["green"]}" font-family="{MONO}">'
        "text_presented (saved to ContextStore @ 2060 ms heard):</text>"
        f'<text x="54" y="452" font-size="13" font-weight="600" fill="{c["fg"]}">'
        "今天上海多云转晴，最高气温二十二度。下午东南风两级，体感非常舒</text>"
        f'{anim_opacity(0.44)}'
        f"</g>"
    )

    # ===================== RIGHT COLUMN: Turn Latency Waterfall (from T0) =====================
    p.append(f'<rect x="604" y="106" width="572" height="386" rx="7" fill="{c["panel"]}" stroke="{c["line"]}"/>')
    p.append(
        f'<text x="622" y="128" font-size="11" font-weight="700" fill="{c["mute"]}">'
        "TURN LATENCY WATERFALL (FROM USER SPEECH END T0 = 0 ms)</text>"
    )

    # 4 KPI cards at top of waterfall
    kpis = [
        ("SOUND-FIRST", "795 ms", "green", 0.17),
        ("CONTENT-FIRST", "795 ms", "green", 0.17),
        ("LLM TTFT", "310 ms", "blue", 0.11),
        ("FLUSH LATENCY", "19 ms", "orange", 0.43),
    ]
    for idx, (lbl, val, col_key, t_appear) in enumerate(kpis):
        kx = 622 + idx * 136
        p.append(f'<rect x="{kx}" y="142" width="126" height="54" rx="6" fill="{c["card"]}" stroke="{c["line"]}"/>')
        p.append(f'<text x="{kx + 10}" y="160" font-size="10.5" font-weight="600" fill="{c["mute"]}">{lbl}</text>')
        p.append(
            f'<text x="{kx + 10}" y="184" font-size="17" font-weight="700" fill="{c[col_key]}" font-family="{MONO}" opacity="0">'
            f"{val}{anim_opacity(t_appear)}</text>"
        )

    # Waterfall tracks (scale = 1000 ms across 340 px -> 0.34 px / ms)
    # Track X starts at 756, width = 340 (ends at 1096), value label at 1156
    wf_rows = [
        ("VAD / Commit", 0, 240, "#64748b", 0.03, 0.07),
        ("LLM First Token", 240, 310, c["blue"], 0.07, 0.12),
        ("Sentence Split", 550, 85, c["cyan"], 0.12, 0.14),
        ("TTS First Chunk", 635, 160, c["indigo"], 0.14, 0.17),
    ]
    track_x = 758
    track_w = 336
    scale_ms = 900.0

    p.append(
        f'<text x="622" y="220" font-size="11.5" fill="{c["mute"]}" font-family="{MONO}">'
        "turn c2 (chat) · pipeline=cascade · T0 → first speaker sample</text>"
    )

    for idx, (label, start_ms, dur_ms, bar_color, t0, t1) in enumerate(wf_rows):
        ry = 236 + idx * 36
        bx = track_x + round((start_ms / scale_ms) * track_w)
        bw = max(6, round((dur_ms / scale_ms) * track_w))
        p.append(f'<text x="622" y="{ry + 15}" font-size="12" fill="{c["fg"]}" font-family="{MONO}">{esc(label)}</text>')
        p.append(f'<rect x="{track_x}" y="{ry}" width="{track_w}" height="20" rx="4" fill="{c["track"]}"/>')
        p.append(
            f'<rect x="{bx}" y="{ry + 2}" width="{bw}" height="16" rx="3" fill="{bar_color}">'
            f"{anim_width(bw, t0, t1)}"
            f"</rect>"
        )
        p.append(
            f'<text x="1156" y="{ry + 15}" font-size="12" font-weight="600" fill="{c["fg"]}" text-anchor="end" font-family="{MONO}" opacity="0">'
            f"{dur_ms} ms{anim_opacity(t1)}</text>"
        )

    # Milestone pills & Protocol Frame Log snippet at bottom-right (y=390..478)
    p.append(
        f'<g opacity="0">'
        f'<rect x="622" y="386" width="224" height="26" rx="5" fill="{c["green_bg"]}" stroke="{c["green"]}"/>'
        f'<text x="734" y="403" font-size="12" font-weight="700" fill="{c["green"]}" text-anchor="middle" font-family="{MONO}">'
        "● Content-First: 795 ms</text>"
        f'{anim_opacity(0.17)}'
        f"</g>"
    )
    p.append(
        f'<g opacity="0">'
        f'<rect x="858" y="386" width="298" height="26" rx="5" fill="{c["orange_bg"]}" stroke="{c["orange_line"]}"/>'
        f'<text x="1007" y="403" font-size="12" font-weight="700" fill="{c["orange"]}" text-anchor="middle" font-family="{MONO}">'
        "⚡ Barge-in @ +2060 ms → gen #3</text>"
        f'{anim_opacity(0.43)}'
        f"</g>"
    )

    p.append(f'<rect x="622" y="422" width="534" height="56" rx="5" fill="{c["card"]}" stroke="{c["line"]}"/>')
    p.append(
        f'<text x="634" y="442" font-size="11.5" fill="{c["blue"]}" font-family="{MONO}" opacity="0">'
        "→ playback.interrupted {turn_id:&quot;c2&quot;, sentence_id:1, played_ms:760}"
        f'{anim_opacity(0.43)}</text>'
    )
    p.append(
        f'<text x="634" y="464" font-size="11.5" fill="{c["green"]}" font-family="{MONO}" opacity="0">'
        "← trace.turn {turn_id:&quot;c2&quot;, terminal:&quot;interrupted&quot;, heard_ms:2060, leaks:0}"
        f'{anim_opacity(0.45)}</text>'
    )

    p.append("</svg>\n")
    return "\n".join(p)


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    out_dir.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        target = out_dir / f"live-demo-{theme}.svg"
        target.write_text(build_svg(theme), encoding="utf-8")
        print(f"wrote {target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
