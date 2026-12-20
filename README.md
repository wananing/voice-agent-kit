# voice-agent-kit

中文 · [English](README.en.md)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)
![Tests](https://img.shields.io/badge/tests-1072%20passing-brightgreen.svg)

<img src="docs/assets/social-preview.png" alt="voice-agent-kit — 面向实时语音 Agent 的协议驱动 Python 运行时" width="100%">

`voice-agent-kit`（Python 包名 `vak`）是一个按明确协议与模块规范实现的实时语音 Agent 运行时，内置客户端回合协议（`va/1`）、打断与代际冲刷、输出仲裁、工具调用收口、会话重建与分段延迟追踪（trace）。应用层只需提供人设配置、工具函数和 `agent.yaml`，即可在不修改设备通信协议与业务代码的前提下，将同一 Agent 运行于级联（STT → LLM → TTS）、半级联、端到端语音模型（S2S）和原生全双工四类链路上。

> **当前状态：v0.1。** 四种链路均已实现，并由 1072 项 Python 测试与 23 项浏览器端测试覆盖。火山引擎、阿里云、OpenAI、Deepgram、AssemblyAI 等厂商适配器以及 `xiaozhi-esp32` 协议桥接均已按协议规范实现，**尚未连接真实云服务或实体硬件运行验证**。详见[状态与限制](#状态与限制)。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-zh-dark.svg">
  <img alt="vak 的分层结构：客户端通过 va/1 协议连接 vak 运行时（传输层、核心模块、四种链路的上游适配层）；开发者编写 agent.yaml、persona.yaml、tools.py 和 state_schema.yaml；各厂商的 provider 接入最下层" src="docs/assets/architecture-zh-light.svg" width="100%">
</picture>

## 设计动机

语音 agent 的主要工程难点通常不在于选择哪家 ASR 或 TTS，而在于以下问题：

- **打断**：用户插话时，设备需要在约 100 ms 内停止播放，上一条回复的音频也不能进入新的回合。
- **工具调用**：模型在回复中途调用工具时，即使用户打断，这次调用也必须有确定的结局。结果由谁播报、何时播报需要有明确规则，写操作不能重复执行。
- **会话恢复**：网络中断或厂商会话过期后，上下文应当从本地记录恢复，而不是依赖厂商侧的副本。
- **首音定位**：首音延迟达到 3 秒时，需要能够定位耗时集中在哪一段。

这些问题与所选模型无关，却几乎在每个项目中被重复实现，而且往往要反复修正。voice-agent-kit 先把相关规则写成[七份规范](docs/specs/)，再据此实现一个各链路共用的运行时。

## 入门路径

本仓库与 [voice-agent-handbook](https://github.com/wananing/voice-agent-handbook) 配套使用：手册阐述设计原理，本仓库提供可运行、可测量的实现。建议按以下顺序阅读和实践：

1. **掌握基础概念。** 阅读手册的 [01-foundations](https://github.com/wananing/voice-agent-handbook/tree/master/01-foundations)，共六篇，涵盖音频基础、ASR、TTS、VAD 与判停的区别、传输方式，以及[延迟预算](https://github.com/wananing/voice-agent-handbook/blob/master/01-foundations/latency-budget.md)。
2. **运行示例。** 按[快速开始](#快速开始)在本地运行 agent，通过浏览器完成对话和打断。这一步不需要任何 API key。
3. **按专题深入。** 遇到具体问题时，先阅读手册中对应的机制页（[判停](https://github.com/wananing/voice-agent-handbook/blob/master/03-mechanisms/turn-detection.md)、[打断](https://github.com/wananing/voice-agent-handbook/blob/master/03-mechanisms/interruption.md)、[首音](https://github.com/wananing/voice-agent-handbook/blob/master/03-mechanisms/first-audio.md)、[工具回合](https://github.com/wananing/voice-agent-handbook/blob/master/03-mechanisms/tool-calls.md)），再查阅 `docs/specs/` 中的相应规范。
4. **测量与优化首音。** 按[首音实验指南](docs/first-audio-lab.md)查看各分段耗时，逐项对照各项优化的效果；接入真实厂商后，用 `vak bench` 在实际网络环境下比较候选方案。

## 开发者需要编写的内容

生成的项目包含 `agent.yaml`、`persona.yaml`、`state_schema.yaml`、`tools.py` 和 `cues/` 目录。链路与 provider 在 `agent.yaml` 中配置：

```yaml
# agent.yaml
profile: A          # A：无屏设备；B：带屏应用
mode: ptt           # ptt：按键说话；open_mic：开放麦（需要客户端回声消除）
pipeline: cascade   # cascade | half_cascade | s2s | full_duplex
providers:
  stt: { type: volcengine_stt, app_key: "${VOLC_ASR_APP_KEY}", access_key: "${VOLC_ASR_ACCESS_KEY}" }
  llm: { type: ark, api_key: "${ARK_API_KEY}", model: doubao-seed-2-0-mini-260428 }
  tts: { type: volcengine_tts, app_key: "${VOLC_ASR_APP_KEY}", access_key: "${VOLC_ASR_ACCESS_KEY}" }
```

工具是普通的异步函数。装饰器只声明工具的属性，播报方式由运行时决定：

```python
@tool(
    presentation="verbatim",              # 按固定模板播报，不经模型再生成
    latency_class="seconds",              # 秒级耗时，执行前先播报确认语
    write=True,                           # 写操作：必须配置前置校验规则（gates）与幂等键
    voice_template="好，{item} 已经记下了。",
    idempotency_key=["item"],
    gates=[{"kind": "utterance", "must_match": ["记", "加"], "must_not_match": ["怎么记"]}],
    interrupt_policy="finish_then_notify",
    progress={"ack_template": "好，我记一下。"},
)
async def add_note(item: str) -> dict:
    """记录用户提到的一件事项。"""
    return {"ok": True, "summary": f"记下了：{item}", "data": {"item": item}}
```

运行时根据这些字段完成以下工作：

- **选择播报路线**：直接播报模板；先播报确认语，再播报结果；或者将结果交由模型重新生成回复。
- **执行前置校验**：依据用户转写文本核验 `gates` 准入条件。
- **幂等去重**：按 `idempotency_key` 拦截重复调用。
- **状态收口**：保证每次调用均以六种确定终态之一闭合（`result`、`progress`、`interrupted`、`cancelled`、`superseded`、`duplicate`）。

未配置前置校验规则的写操作工具会在启动阶段被拒绝注册。业务代码中不涉及 `turn_id`、`generation`、`flush` 等底层协议字段。

## 运行时提供的能力

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/barge-in-zh-dark.svg">
  <img alt="打断时序：设备在本地停止播放并发送 playback.interrupted、abort、turn.start；vak 递增代际并冲刷队列，取消上游回复并截断至已播放位置，丢弃旧代际的迟到音频，以 interrupted 结束旧回合" src="docs/assets/barge-in-zh-light.svg" width="100%">
</picture>

- **回合协议**（[规范 01](docs/specs/01-turn-model-and-client-protocol.md)）：每一帧上下行音频均携带 `turn_id`，所有回合均收敛至明确终态。按键说话与开放麦共享同一状态机实现，连接中断后支持在 30 s 窗口内恢复会话。
- **输出仲裁**（[规范 02](docs/specs/02-output-arbiter.md)）：统一调度各音频源的发声授权与优先级。代际编号（`generation`）在入队、授权与逐帧下发三处进行校验，确保打断后的旧回合音频在服务端和设备端同步丢弃。对话历史中已呈现内容的结算以客户端播放回执为准，而非以服务端发送完成为准。
- **工具收口**（[规范 03](docs/specs/03-tool-registry-and-call-closure.md)）：包含工具注册表、四类播报路线、前置校验链、幂等键与六种闭合终态，防止因打断或超时遗留悬空调用。
- **上游接口规范**（[规范 04](docs/specs/04-upstream-adapter-capabilities.md)）：将四类链路统一抽象为九个操作原语。模型与厂商差异通过能力声明文件表达，核心层不包含针对特定厂商名称的条件分支；关键协议能力可通过 `vak probe` 实测后写回声明。
- **上下文与会话**（[规范 05](docs/specs/05-context-and-session.md)）：以本地上下文存储作为权威状态记录，上游模型会话仅作状态镜像；发生网络断连、上游会话过期或链路切换时，均依据本地记录重建上游会话。
- **trace 与评测**（[规范 06](docs/specs/06-trace-and-evaluation.md)）：按回合输出结构化 JSONL trace 记录。首音指标区分"有声音首音"与"有内容首音"，并按 STT、判停、LLM、切句、TTS 分段记录耗时；`vak eval` 提供决策层（L0）与对话层（L1）自动化评测。

针对级联链路的首音，运行时还在关键路径之外做了以下优化：

- **双向流式 STT**：识别连接在回合开始时建立。
- **预连接**：回合开始时预先连接 LLM 与 TTS，连接保持 60 s。
- **预合成**：播放当前句的同时合成下一句。
- **token 级 TTS 输入**：火山 TTS 按 token 接收 LLM 输出，每轮回复只建立一个会话。
- **关闭思考模式**：方舟与百炼默认关闭思考模式。

各项优化的测量与对照方法见[首音实验指南](docs/first-audio-lab.md)。

## 快速开始

```bash
git clone https://github.com/wananing/voice-agent-kit && cd voice-agent-kit
uv sync --extra dev
uv run vak new my_agent --pipeline cascade --profile A      # 默认离线配置，不需要 API key
uv run vak run my_agent/agent.yaml                           # 浏览器打开 http://localhost:8765/ 按住按钮说话
uv run vak trace summarize my_agent/traces/*.jsonl           # 统计首音 P50 / P90 及各分段耗时
```

省略配置路径直接运行 `uv run vak run` 会启动内置示例 `examples/playground/agent.yaml`。如仅需查看浏览器参考客户端的状态栏、分段瀑布图与打断截断展示，可访问[静态演示页](https://wananing.github.io/voice-agent-kit/?demo=1)（页面由前端脚本按协议时序模拟输入与回执，不连接后端网关）。

切换到真实厂商有两种方式：用预设重新生成项目（例如 `--providers volcengine`），或者直接修改 `agent.yaml` 中的 `providers:`。容器化运行配置见 `Dockerfile` 与 `docker-compose.selfhost.yml`，完整接入步骤见 [docs/getting-started.md](docs/getting-started.md)。

## 链路形态

| 链路 | 组成 | 适用场景 |
|---|---|---|
| `cascade` 级联 | 流式 STT → 文本 LLM → 流式 TTS | 需要可控性、出声前护栏和模型可替换性；中文生产环境的首选 |
| `half_cascade` 半级联 | 音频理解模型（仅输出文本）→ TTS | 需要保留部分副语言信息，同时保留出声前的文本审核层 |
| `s2s` 端到端 | OpenAI Realtime、Qwen-Omni Realtime | 首音延迟优先；可控程度取决于厂商提供的能力 |
| `full_duplex` 原生全双工 | moshi 类模型 | 研究与演示 |

按键模式与开放麦模式适用于所有链路。"可打断的开放麦"是一种交互模式，而非第五种链路。

## 已接入的上游

| 类型 | provider |
|---|---|
| 流式 STT | `volcengine_stt`（bigmodel_async）、`aliyun_stt`（paraformer-realtime-v2）、`openai_realtime_stt`、`deepgram_stt`、`assemblyai_stt`、`funasr`（自托管）；另有非流式的 `openai_stt` |
| LLM | `openai_compat`（任意 OpenAI 兼容接口）、`ark`（火山方舟，默认关闭思考并启用 `service_tier: fast`）、`bailian`（阿里云百炼，默认关闭思考） |
| 流式 TTS | `volcengine_tts`（双向流式，按 token 输入）、`aliyun_tts`（CosyVoice 云服务）、`openai_tts`、`cosyvoice`（自托管） |
| 端到端 S2S | `openai_realtime`、`dashscope_realtime` |
| 全双工 | `moshi` |

`vak new --providers` 提供以下级联预设：

| 预设 | 组成 | 所需凭据 |
|---|---|---|
| `volcengine` | 火山语音识别 + 火山方舟 + 火山语音合成 | 一组火山引擎凭据 |
| `aliyun` | 百炼语音识别 + 百炼大模型 + CosyVoice | 一个 DashScope API key |
| `cloud` | 三个环节均使用 OpenAI | OpenAI API key |
| `selfhost_zh` | FunASR + CosyVoice + 自部署 LLM | 无 |

新增 provider 只需实现一个小型接口，见[贡献指南 §5](docs/contributing.md#5-加一个-provider)。各 provider 的配置项、环境变量与已知问题见 [docs/providers.md](docs/providers.md)。

## 命令行工具

| 命令 | 功能 |
|---|---|
| `vak new` | 从模板生成 agent 项目 |
| `vak run` | 启动 WebSocket 网关并提供浏览器参考客户端（未指定配置文件时加载 `examples/playground`） |
| `vak bridge xiaozhi` | 启动 `xiaozhi-esp32` WebSocket 协议桥接服务，将设备会话转换为 `va/1`（见 [examples/xiaozhi_esp32_bridge](examples/xiaozhi_esp32_bridge/README.md)） |
| `vak probe` | 对 S2S 上游运行 P0 能力探针，并将结果写回能力声明 |
| `vak trace check / summarize` | 校验 trace，统计首音及分段耗时 |
| `vak eval l0 / l1` | 决策层与对话层评测 |
| `vak bench` | 在当前网络环境下测量级联各环节候选方案的耗时，支持导出 Markdown（[docs/bench.md](docs/bench.md)、[BENCHMARKS.md](BENCHMARKS.md)） |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/xiaozhi-bridge-zh-dark.svg">
  <img alt="xiaozhi-esp32 硬件固件免改刷桥接拓扑：通过 XiaozhiBridgeSession 补齐 turn_id、执行 60 ms 实时节拍流控、建立打断代际围栏并代理端侧 MCP 工具，无缝接入 vak 四种链路" src="docs/assets/xiaozhi-bridge-zh-light.svg" width="100%">
</picture>

## 与 pipecat、LiveKit Agents、TEN 的关系

上述项目是通用语音编排框架，具备完整的插件生态、WebRTC 传输层和电话网（SIP）接入支持。`voice-agent-kit` 的职责范围更集中，且不基于上述任一框架构建；它是一个依据明确规范文件（`docs/specs/`）实现的网关运行时，核心关注以下四项机制：

- 面向资源受限硬件的设备协议；
- 输出仲裁；
- 工具调用收口；
- 四种链路之间基于能力声明的降级。

如果项目需要 WebRTC 房间、电话线路或大量现成集成，建议选用上述框架。如果项目需要对打断、工具与会话行为做出明确规定、能够测试并移植到固件，voice-agent-kit 更为适合。

本项目的设计取舍源自对 28 个开源语音项目的分析，上述三个框架均包括在内，分析结果整理为 [voice-agent-handbook](https://github.com/wananing/voice-agent-handbook)。规范与代码注释中的出处简写（KM、HC、`notes/…` 等）可按 [docs/specs/README.md](docs/specs/README.md#出处简写对照) 中的对照表在手册中查到。

## 文档

| 文档 | 内容 |
|---|---|
| [getting-started](docs/getting-started.md) | 在本地运行默认配置，再切换到真实 provider |
| [architecture](docs/architecture.md) | 分层结构、四种链路如何统一到同一接口、模块接口、集成约定 |
| [specs/](docs/specs/) | 规范 00–06（契约本体）；代码注释中的"spec 0X §y"均指此处 |
| [first-audio-lab](docs/first-audio-lab.md) | 首音的分段测量、各项优化的位置与对照实验方法 |
| [protocol](docs/protocol.md) | 设备协议 va/1，以及接入新客户端或固件的步骤 |
| [providers](docs/providers.md) | provider 配置、环境变量、已知问题与待验证事项 |
| [bench](docs/bench.md) | 测速方法，以及注明来源的参考数据（结果归档格式见 [BENCHMARKS.md](BENCHMARKS.md)） |
| [contributing](docs/contributing.md) | 契约文件、代码与测试约定、新增 provider 的方法 |
| [examples/](examples/) | 示例项目（含 `xiaozhi-esp32` 协议桥接示例）与测速配置 |
| [clients/web/](clients/web/) | 无依赖的浏览器参考客户端；`protocol.js` 可移植到固件 |

## 状态与限制

- **已验证**：
  - 1072 项 Python 测试与 23 项浏览器客户端 Node 测试全部通过。
  - 四种链路均覆盖了完整回合、打断、工具收口、文本回合、开放麦判停和 WebSocket 续接。
  - 四种链路均通过同一套上游一致性（conformance）测试。
- **尚未在真实服务与硬件上验证**：
  - 各厂商 provider（含 OpenAI Realtime GA 与 DashScope Qwen-Omni Realtime 的协议字段适配）目前只有协议层假桩测试，尚未连接真实线上服务运行。
  - 尚未对真实上游运行 P0 探针，能力声明中的关键字段仍为 `doc`、`code_read` 或 `unknown`。
  - `xiaozhi-esp32` 桥接器仅通过了协议帧与会话仿真测试，尚未连接实体 ESP32 开发板联调。
  - 各 provider 的待验证事项见 [docs/providers.md](docs/providers.md)。
- **未校准**：规范中标注为【建议值，需实测】的参数。
- **尚未实现**：
  - 开放麦模式下的抢先生成。
  - 自托管 CosyVoice 的首块流式输出（官方服务端未开启流式）。
  - `aliyun_tts` 的 token 级输入。
  - WebRTC 传输。

现阶段最有价值的贡献是真实上游的测量数据，包括 `vak bench` 输出、探针结果或 trace，请同时注明网络条件。

## 参与贡献

请先阅读 [docs/contributing.md](docs/contributing.md)。提交前请运行：

```bash
uv run pytest -q && uv run ruff check vak tests && node --test clients/web/*.test.mjs
```

以上检查均不需要网络连接或 API key。

## 许可证

本项目采用 [MIT](LICENSE) 许可证。[voice-agent-handbook](https://github.com/wananing/voice-agent-handbook) 单独采用 CC BY 4.0 许可证。
