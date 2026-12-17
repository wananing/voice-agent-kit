from __future__ import annotations

from pathlib import Path

from vak.cli import main as cli_main
from vak.eval.bench import Report, Result


def test_report_markdown_renders_stages_and_combinations() -> None:
    report = Report(
        source={
            "vak_version": "0.1.0",
            "started_at": "2026-12-17T05:00:00+00:00",
            "site": "Shanghai Telecom",
            "audio": "speech.wav",
            "audio_ms": 2400,
            "runs": 5,
            "warmup": 1,
            "python": "3.12.0",
            "platform": "Linux",
        },
        results=[
            Result("stt", "aliyun_stt", samples=[{"final_ms": 140.0, "connect_ms": 80.0}, {"final_ms": 160.0, "connect_ms": 85.0}]),
            Result("llm", "bailian:qwen-flash", samples=[{"first_token_ms": 180.0, "first_segment_ms": 290.0}, {"first_token_ms": 200.0, "first_segment_ms": 310.0}]),
            Result("tts", "aliyun_tts", samples=[{"first_audio_ms": 190.0, "rtf": 0.22}, {"first_audio_ms": 210.0, "rtf": 0.24}]),
            Result("tts", "skipped_tts", skipped="missing key"),
        ],
    )
    md = report.markdown()
    assert "### Benchmark Run — Shanghai Telecom (2026-12-17)" in md
    assert "`aliyun_stt`" in md
    assert "`bailian:qwen-flash`" in md
    assert "`aliyun_tts`" in md
    assert "skipped_tts" not in md
    assert "#### Combination Estimate Rows" in md
    assert "| **650** | `aliyun_stt` | `bailian:qwen-flash` | `aliyun_tts` | Shanghai Telecom | 2026-12-17 |" in md


def test_cli_bench_export_md_writes_file(tmp_path: Path) -> None:
    out_md = tmp_path / "bench_pr.md"
    rc = cli_main(["bench", "--mock", "--only", "llm,tts", "--runs", "1", "--site", "UnitTest", "--export-md", str(out_md)])
    assert rc == 0
    content = out_md.read_text(encoding="utf-8")
    assert "### Benchmark Run — UnitTest" in content
    assert "`mock:llm-fast`" in content
    assert "`mock:tts-stream`" in content
