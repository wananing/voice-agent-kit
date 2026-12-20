# 分段延迟测量记录（`vak bench`）

本文件用于归档通过 `vak bench` 测得的级联链路分段耗时数据。测量方法与指标定义见 [`docs/bench.md`](docs/bench.md)。

## 1. 指标口径

`vak bench` 按运行时在级联链路中的实际调用顺序计时：

- **`stt.final_ms`**：连接在首帧音频前已建立，按 20 ms 帧实时节奏送入 16 kHz 单声道真实语音；计时从 `finish()`（说话结束）起，至收到最终转写文本止。建连耗时单独记入 `connect_ms`。
- **`llm.first_segment_ms`**：连接经 `warmup()` 预热后串行请求，携带系统提示词与工具表；计时从请求发出起，至凑出首个可送交 TTS 的切句片段（`vak.audio.text.split_sentences`）或首个工具调用止。
- **`tts.first_audio_ms`**：连接经 `warmup()` 预热后，从请求发出起，至收到第一块非空 PCM16 音频数据止。
- **`combinations.estimate_ms`**：上述三项 P50 的简单相加，用于在同一网络条件下对候选组合排序；该数值不包含开放麦判停等待与客户端播放缓冲，不等于端到端首音实测。

## 2. 架构级首音参考值

以下数据引自 [voice-agent-handbook](https://github.com/wananing/voice-agent-handbook)（`01-foundations/latency-budget.md`），起算点为用户停止说话（或松开按键），终点为设备播出第一个有内容的字：

| 链路形态 | 普通回合有内容首音 | 工具回合有内容首音 | 口径说明 |
|---|---:|---:|---|
| 级联（朴素实现，开放麦） | 3600 ms | 4500 ms | 推算值：800 ms 固定静音判停、整句转写、整句 TTS、无预热 |
| 级联（优化后，开放麦） | 1080–1400 ms | 1400–1800 ms | 推算值：语义判停、流式 STT、关闭思考模式、短首段切句、TTS 预热 |
| 半级联（按键） | ≤1100 ms | 1450 ms | 目标值，尚无端到端实测 |
| 端到端 S2S（按键） | 870–960 ms | 2100 ms | 实践笔记实测；工具回合若跳过模型再生成改为本地 TTS 播报，推算约为 1320 ms |

## 3. 采集与提交格式

运行命令：

```bash
# 仅测试 LLM 与 TTS（不需要录音文件）
OPENAI_API_KEY=sk-... uv run vak bench --only llm,tts --runs 5 --site "城市 运营商或云可用区" --export-md bench_result.md

# 测试 STT + LLM + TTS（需提供一段 16 kHz 单声道 PCM16 真实人声 WAV）
DASHSCOPE_API_KEY=sk-... uv run vak bench --audio ./speech_16k.wav --runs 5 --site "城市 运营商或云可用区" --export-md bench_result.md
```

提交测量结果时，请保留 `--export-md` 输出的环境信息行（`vak` 版本、时间、`--site`、样本量与音频时长），追加至下方第 4 节，不要删除或修改他人记录中的测试条件。

## 4. 实测记录归档

目前尚无已归档的真实网络记录。
