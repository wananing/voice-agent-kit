"""`vak probe <provider>`: run P0 probes against a real upstream and write
the results back into its capability declaration (spec 04 §6)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from vak.core.clock import MonotonicClock
from vak.probes.assets import ProbeAssets
from vak.probes.p0 import ProbeContext, probe_and_dump


def run_probes(
    *,
    provider: str,
    items: str,
    out: str | None,
    config: str | None,
    n: int,
    speech: str | None = None,
) -> int:
    from vak.config import AgentConfig
    from vak.core.clock import FakeClock
    from vak.probes.p0 import apply_report
    from vak.probes.p0 import run_probes as run_probe_suite
    from vak.upstream.pipelines import build_upstream
    from vak.upstream.providers import PROVIDERS, build_provider, capabilities_for, spec_for
    from vak.upstream.providers.mock import MockRealtimeS2S, MockReply, mock_caps

    options: dict = {}
    if provider == "config":
        if not config:
            print("vak probe config needs --config agent.yaml", file=sys.stderr)
            return 2
        cfg = AgentConfig.load(config)
        pc = cfg.providers.s2s or cfg.providers.full_duplex
        if pc is None:
            print("agent.yaml has no s2s / full_duplex provider to probe", file=sys.stderr)
            return 2
        provider, options = pc.type, pc.options()
    elif config:
        cfg = AgentConfig.load(config)
        for pc in (cfg.providers.s2s, cfg.providers.full_duplex, cfg.providers.audio_llm):
            if pc is not None and pc.type == provider:
                options = pc.options()

    ids = [s.strip() for s in items.split(",") if s.strip()] or None
    assets = ProbeAssets(speech_dir=speech)

    if provider == "mock":
        clock = FakeClock()
        caps = mock_caps()

        async def mock_factory(**kw):
            script = None
            if kw.get("tools"):
                tname = kw["tools"][0].name
                script = [MockReply(text="", tool_call={"id": f"call-{i}", "name": tname, "arguments": {"text": "ping"}}, audio_deltas=0) for i in range(max(1, n))]
            prov = MockRealtimeS2S(clock, script=script)
            return build_upstream("s2s", {"provider": prov}, caps=caps, clock=clock)

        async def _drive_mock():
            ctx = ProbeContext(upstream_factory=mock_factory, assets=ProbeAssets(speech_dir=speech, frame_ms=100), caps=caps, n=n, clock=clock)
            task = asyncio.create_task(run_probe_suite(ids, ctx))
            while not task.done():
                await clock.advance(100)
            return task.result()

        report = asyncio.run(_drive_mock())
        print(report.summary())
        if out:
            apply_report(caps, report)
            caps.dump(out)
            print(f"written: {out}")
        return 0

    if provider not in PROVIDERS:
        print(f"unknown provider {provider!r}; known: {sorted([*PROVIDERS, 'mock'])}", file=sys.stderr)
        return 2
    spec = spec_for(provider)
    caps = capabilities_for(provider)
    if caps is None:
        print(f"provider {provider!r} has no capability declaration to probe", file=sys.stderr)
        return 2
    clock = MonotonicClock()
    pipeline = "s2s" if spec.kind == "s2s" else "full_duplex"

    async def factory(**kw):
        key = "provider" if pipeline == "s2s" else "model"
        merged_opts = dict(options)
        if "turn_detection" in kw:
            merged_opts["turn_detection"] = kw["turn_detection"]
        for k, v in kw.items():
            if k not in ("tools", "history", "turn_detection", "is_committed"):
                merged_opts[k] = v
        prov_kw = {"clock": clock}
        if "is_committed" in kw:
            prov_kw["is_committed"] = kw["is_committed"]
        prov = build_provider(provider, merged_opts, **prov_kw) if pipeline == "s2s" else build_provider(provider, merged_opts)
        return build_upstream(pipeline, {key: prov}, caps=caps, clock=clock)

    ctx = ProbeContext(upstream_factory=factory, assets=assets, caps=caps, n=n, clock=clock)
    out_path = Path(out) if out else Path(__file__).resolve().parent.parent / "upstream" / "capabilities" / spec.capabilities_file
    report = asyncio.run(probe_and_dump(ids, ctx, out_path))
    print(report.summary())
    print(f"written: {out_path}")
    return 0
