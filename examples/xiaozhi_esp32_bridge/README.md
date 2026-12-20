# `xiaozhi-esp32` 协议桥接示例

将使用 [`78/xiaozhi-esp32`](https://github.com/78/xiaozhi-esp32) WebSocket 协议（v1 / v2 / v3）的客户端会话转换为 `va/1` 协议并接入 `vak` 运行时。

> **状态说明**：本桥接模块（`vak/bridge/xiaozhi.py`）目前已通过协议帧编解码与会话状态仿真测试（`tests/unit/bridge/test_xiaozhi_bridge.py`），**尚未在实体 ESP32 开发板上完成真机联调**。

## 协议映射说明

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../../docs/assets/xiaozhi-bridge-zh-dark.svg">
  <img alt="xiaozhi-esp32 硬件固件与 vak 运行时的协议桥接拓扑" src="../../docs/assets/xiaozhi-bridge-zh-light.svg" width="100%">
</picture>

`xiaozhi-esp32` 设备协议本身不包含 `turn_id` 和播放进度回执（代码分析见手册 [`04-projects/devices/xiaozhi-esp32.md`](https://github.com/wananing/voice-agent-handbook/blob/master/04-projects/devices/xiaozhi-esp32.md)）。桥接层在服务端侧做如下转换：

- **回合标识**：收到 `listen(state="start")` 或 `listen(state="detect")` 时，由桥接层分配客户端回合号 `c1, c2, ...` 并向内部 `Session` 发送 `va/1` 的 `turn.start`；收到 `listen(state="stop")` 时发送 `turn.end`。
- **帧长与编码**：上行 60 ms Opus（或 PCM16）帧解码后切分为三帧 20 ms PCM16 送入 `Session`；下行由 `LoopbackTransport` 按 `lead_ms` 限速输出 20 ms 帧，桥接层攒满 60 ms（句尾不足部分补零）后编码下发。
- **打断与上下文估算截断**：由于设备不回传实际播放样本数，桥接层按已下发音频帧时长与单句起始墙钟时间的较小值估算 `played_ms`。收到 `abort`（或播报期间再次收到 `listen start`）时，桥接层向 `Session` 发送 `playback.interrupted(played_ms)` 与 `abort`，使 `ContextStore` 按该估算位置截断助手文本，并向设备下发 `tts(state="stop")`。

## 启动方式

真机使用 Opus 编码时需先安装系统 `libopus` 与可选依赖：

```bash
# Debian / Ubuntu: sudo apt-get install -y libopus0
# macOS: brew install opus
uv sync --extra opus
```

运行桥接服务：

```bash
# 使用内置离线配置验证协议流程
uv run vak bridge xiaozhi --port 8000

# 使用本目录配置（默认阿里云百炼，需设置 DASHSCOPE_API_KEY）
DASHSCOPE_API_KEY=sk-... uv run vak bridge xiaozhi examples/xiaozhi_esp32_bridge/agent.yaml --port 8000 --downlink-rate 24000
```

监听端口同时提供两项接口（假设宿主机地址为 `192.168.1.100:8000`）：

- WebSocket 接口：`ws://192.168.1.100:8000/xiaozhi/v1/`
- OTA 地址下发接口：`http://192.168.1.100:8000/xiaozhi/ota/`（返回包含上述 WebSocket 地址的 JSON）
