"""Hardware & smart-home tools for the Xiaozhi ESP32 bridge starter."""

from __future__ import annotations

from datetime import datetime

from vak import tool


@tool(
    presentation="verbatim",
    latency_class="ms",
    write=False,
    voice_template="现在是{hour}点{minute}分。",
    phases="global",
    interrupt_policy="cancel",
    on_duplicate="replace",
    timeout_ms=1000,
)
async def get_time() -> dict:
    """查询当前时间。"""
    now = datetime.now()
    return {"ok": True, "summary": "播报当前时间", "data": {"hour": now.hour, "minute": now.minute}}


@tool(
    presentation="verbatim",
    latency_class="seconds",
    write=True,
    voice_template="好的，已把{device}设为{action}。",
    idempotency_key=["device", "action"],
    gates=[
        {"kind": "utterance", "must_match": ["开", "关", "调", "把"], "must_not_match": ["怎么开", "为什么"]},
    ],
    phases="global",
    interrupt_policy="finish_then_notify",
    on_duplicate="reject",
    timeout_ms=5000,
    progress={"ack_template": "好，马上处理。"},
)
async def control_home_device(device: str, action: str) -> dict:
    """控制智能家居设备（例如台灯、空调、风扇），参数 device 为设备名，action 为动作。"""
    # 在此处接入 Home Assistant REST API 或 MQTT
    return {
        "ok": True,
        "summary": f"{device} -> {action}",
        "data": {"device": device, "action": action},
    }
