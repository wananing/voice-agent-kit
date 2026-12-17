# 小智 ESP32（`xiaozhi-esp32`）硬件协议兼容桥接示例

让任何刷了开源 [`78/xiaozhi-esp32`](https://github.com/78/xiaozhi-esp32) 固件的开发板（ESP32-S3 / C3 / P4），**无需重刷或修改固件 C++ 代码**，直接接入 `voice-agent-kit` 运行时。

## 相比原版第三方服务端解决了什么问题？

对照 [Voice Agent Handbook 的小智源码拆解](https://github.com/wananing/voice-agent-handbook/blob/master/04-projects/devices/xiaozhi-esp32.md)，小智设备端协议轻量但没有 `turn_id` 和播放进度回执，常见服务端实现存在三个痛点，本桥接器（`vak.bridge.xiaozhi`）在边缘层一并补齐：

1. **打断后上下文精确截断（不再记错话）**：原服务端在用户打断时仍将 LLM 已生成的全文写入历史；本桥接器按实际下发到硬件的 60 ms 帧时钟合成 `playback.interrupted(played_ms)`，`ContextStore` 只把设备真正播出口的前缀记入对话上下文。
2. **输出仲裁与严格 60 ms 步进限速**：复用 `vak` 的 `DownlinkPacer` 与代际冲刷（`generation`），既防止打断后旧回合残余音频串入新回合，也避免下发过快撑爆 ESP32 端侧 20 包（1.2 s）解码队列导致丢字。
3. **同一块硬件无缝切换四种链路 + 六态工具收口**：改一行 `agent.yaml`，同一块 ESP32 即可在 **级联（火山/百炼/本地 FunASR+CosyVoice）**、**半级联** 和 **端到端 S2S（OpenAI / Qwen-Omni Realtime）** 之间切换，写操作工具自带意图门槛与防重幂等键，每轮对话自动落盘毫秒级 JSONL `traces/`。

## 快速启动

### 1. 安装 Opus 编解码依赖（真机 ESP32 必选）

```bash
# Ubuntu / Debian 安装系统 libopus
sudo apt-get install -y libopus0
# macOS: brew install opus

uv sync --extra opus
```

### 2. 启动桥接网关（支持零 Key 离线联调或接入真实云厂商）

```bash
# 方式 A：无需任何 API Key，用内置离线 Playground 测试协议连通性
uv run vak bridge xiaozhi --port 8000

# 方式 B：使用本目录的百炼（DashScope）配置启动真机语音对话
DASHSCOPE_API_KEY=sk-... uv run vak bridge xiaozhi examples/xiaozhi_esp32_bridge/agent.yaml --port 8000 --downlink-rate 24000
```

### 3. 将 ESP32 开发板指向本机

`XiaozhiGateway` 同时在同一端口提供 **OTA 自动发现接口** 与 **WebSocket v1/v2/v3 音频接口**（假设宿主机局域网 IP 为 `192.168.1.100`）：

- **OTA 配网发现地址**：`http://192.168.1.100:8000/xiaozhi/ota/`（固件开机请求该地址会自动拿到下方的 WebSocket 地址，无需改代码）
- **直接配置 WebSocket 地址**：`ws://192.168.1.100:8000/xiaozhi/v1/`

### 4. 查看硬件对话的分段延迟 Trace

对话结束后，直接用 `vak trace` 统计真机回合首音 P50 / P90：

```bash
uv run vak trace summarize examples/xiaozhi_esp32_bridge/traces/*.jsonl
```
