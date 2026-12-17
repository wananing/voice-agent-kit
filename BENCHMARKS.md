# Voice Agent Community Latency Leaderboard (`vak bench`)

实时语音 Agent 的端到端首音延迟高度依赖 **测试者所在的网络区域 / 运营商**，以及 **是否按真实级联工作方式计时**。许多公开评测存在三个常见失真：

1. **把建连算进首包，或反过来忽略流式发送节奏**：在真实级联链路中，流式 STT 在用户开口（回合开始）时已建连，真正决定首音的是用户停话后的 **定稿残余耗时（`stt.final_ms`）**。
2. **不带工具表或未关闭推理模型的思考模式（Thinking）测 LLM**：真实 Agent 请求携带 System Prompt 与 Function Calling 工具表，且需等到**首个可送 TTS 的切句片段（`llm.first_segment_ms`）**，而非仅仅第一个 token。
3. **把 HTTP 响应头或静音控制帧当作 TTS 首包**：`vak bench` 严格在连接预热（`warmup()`）后，以收到 **第一帧非空 PCM16 音频样本（`tts.first_audio_ms`）** 计时。

所有上榜数据均由 `vak bench` 统一口径测得，并保留完整的测试地点、时间与样本量元数据。详细方法论见 [`docs/bench.md`](docs/bench.md)。

---

## 1. 架构级首音参考基线（来自 Voice Agent Handbook）

在对比具体厂商前，先对照不同架构形态的端到端首音数量级（从用户停止说话 / 松开按键到客户端播出第一个有内容的字，详见 [交互式首音延迟计算器](https://wananing.github.io/voice-agent-handbook/01-foundations/calculator)）：

| 链路形态 | 普通回合首音 (Content-First) | 工具回合首音 (Content-First) | 口径与关键前提 |
|---|---:|---:|---|
| 级联 · 朴素实现（开放麦） | ~3600 ms | ~4500 ms | 手册推算：800 ms 固定静音判停 + 整句 ASR + 整句 TTS + 冷连接 |
| 级联 · 全链路优化（开放麦） | ~1080–1400 ms | ~1400–1800 ms | 语义判停 + 流式 STT + 关思考 + 短首段切句 + 流式 TTS 预热 |
| 半级联（AudioLLM → TTS，按键） | ≤1100 ms（目标） | ~1450 ms | 省去独立 ASR 定稿等待，保留出声前文本审核层 |
| 端到端 S2S（按键实测） | **870–960 ms** | **2100 ms**（本地直念可压至 ~1320 ms） | 实践笔记实测：普通回合最快，工具回合必须配静默收口 + 本地播报 |

---

## 2. 社区实测级联组合榜（Community Cascade Combinations）

> `Est. Critical-Path Sum P50` = `stt.final_ms P50` + `llm.first_segment_ms P50` + `tts.first_audio_ms P50`（不含开放麦判停等待 `endpoint_ms` 与客户端播放缓冲 `net_ms`）。
> 欢迎不同城市、云区域（华东/华北/华南、AWS `us-west-2`、`ap-northeast-1`、本地 GPU 自托管）的开发者提交实测 PR！

| Est. Critical-Path Sum P50 (ms) | STT (`final_ms`) | LLM (`first_segment_ms`) | TTS (`first_audio_ms`) | Site / Network | Date | Contributor |
|---:|---|---|---|---|---|---|
| *(待你提交首条实测 PR)* | `volcengine_stt` | `ark:doubao-seed-2-0-mini-260428` | `volcengine_tts` | 中国大陆（待认领：北京/上海/深圳） | - | [提交数据](../../issues/new?template=benchmark_submission.yml) |
| *(待你提交首条实测 PR)* | `aliyun_stt` | `bailian:qwen-flash` | `aliyun_tts` | 中国大陆（待认领：华东/华北） | - | [提交数据](../../issues/new?template=benchmark_submission.yml) |
| *(待你提交首条实测 PR)* | `openai_realtime_stt:gpt-4o-transcribe` | `openai_compat:gpt-4o-mini` | `openai_tts:gpt-4o-mini-tts` | 海外 / 云区域（待认领：US-West / Tokyo / SG） | - | [提交数据](../../issues/new?template=benchmark_submission.yml) |
| *(待你提交首条实测 PR)* | `funasr` (Local) | `vllm / ollama` (Local GPU) | `cosyvoice` (Local GPU) | 本地自托管 GPU（请注明显卡型号） | - | [提交数据](../../issues/new?template=benchmark_submission.yml) |

---

## 3. 三步提交你的实测数据（Fork & PR 上榜）

### 第一步：先在本地零密钥预览导出格式（可选）

```bash
uv run vak bench --mock --runs 3 --site "Local Preview" --export-md -
```

### 第二步：使用你手头的任一云厂商密钥或自托管地址跑真实测速

无需编写配置文件，`vak bench` 会自动检测环境变量中已配置的厂商（`OPENAI_API_KEY`、`DASHSCOPE_API_KEY`、`VOLC_ASR_APP_KEY` + `ARK_API_KEY`、`DEEPGRAM_API_KEY`、`FUNASR_URL`、`COSYVOICE_URL`），未配置的厂商会自动跳过：

```bash
# 仅测 LLM + TTS（无需准备录音 WAV）
OPENAI_API_KEY=sk-... DASHSCOPE_API_KEY=sk-... \
  uv run vak bench --only llm,tts --runs 5 --site "上海 电信千兆" --export-md bench_result.md

# 测完整 STT + LLM + TTS（需提供一段 2~5 秒的 16 kHz 单声道 PCM16 真实人声 WAV）
DASHSCOPE_API_KEY=sk-... \
  uv run vak bench --audio ./my_speech_16k.wav --runs 5 --site "北京 联通" --export-md bench_result.md
```

### 第三步：提交 PR 或 Issue

- **方式 A（推荐，列入仓库 Contributors）**：Fork 本仓库 → 将 `bench_result.md` 中的组合行填入上方 §2 表格（并在下方 §4 附上单环节明细块）→ 提交 Pull Request。
- **方式 B（免克隆）**：直接打开 [Benchmark Submission Issue](../../issues/new?template=benchmark_submission.yml) 粘贴终端输出的 Markdown。

---

## 4. 单环节实测明细归档（Per-Stage Archives）

<!-- 新增 PR 请将 `vak bench --export-md` 输出的完整 `### Benchmark Run — ...` 小节追加在此处下方 -->
