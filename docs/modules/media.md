# 媒体抽象层 (media)

把可换的重型实现（ASR / 分离 / VAD / 说话人 / 变速 / TTS / LLM）抽象成 **Protocol + 本地/远程
适配器 + 工厂**。Provider 通过 `params["<x>_backend"]` 选实现，不硬编码后端。

> 源码: `src/restudio/media/`

## 统一模式

每个能力一个文件，结构一致：

```
@runtime_checkable
class XxxAdapter(Protocol):        # 统一接口
    def <verb>(self, ...) -> ...

class LocalXxx:  name = "local"    # 本地实现（重依赖懒加载）
class RemoteXxxClient: name = "remote"  # 调外部 HTTP API（httpx）
def get_xxx_adapter(backend, **kw)  # 工厂：'auto'/'local'/'remote' → 适配器
```

- **本地适配器**：重型依赖**懒加载**（方法内 `import`，缺失抛友好 `RuntimeError` 提示
  `pip install -e ".[extra]"`）。绝不在模块加载时 import torch/demucs/pyannote/…。
- **远程适配器**：调 OpenAI 兼容或自定义 HTTP 端点；URL/Key 从 `settings` 读
  （`RESTUDIO_<X>_API_URL` / `RESTUDIO_<X>_API_KEY`），仅当 `params["backend"]=="remote"` 时用。
- **工厂**：`backend` 小写后分发；`auto` 缺省走本地（timing 的 auto 会尝试 Rubberband，
  缺库回退 ffmpeg atempo）。例外：alignment 的 `auto` 走 **remote**（MVP 没有轻量本地
  对齐器）；llm 的 `auto` 走 OpenAI 兼容端点。

## 各能力

| 文件 | Protocol | 本地 | 远程 | 用途 |
|------|----------|------|------|------|
| `asr.py` | `ASRAdapter.transcribe()` | faster-whisper（词级时间戳） | OpenAI `/audio/transcriptions` | X2T 语音识别 |
| `separation.py` | `Separator.separate()` | Demucs htdemucs → (vocals, no_vocals) | `/separate` | BGM 保留 (F1.3) |
| `alignment.py` | `Aligner.align()` | LocalAlignStub（友好报错） | model-api `POST /align` | 词级强制对齐 (D3) |
| `vad.py` | `VADAdapter.silence_anchors()` | Silero VAD → 静音区间 | `/vad` | 教学留白保护 (F1.4) |
| `diarization.py` | `Diarizer.diarize()` | pyannote.audio → (start,end,speaker) | `/diarize` | 说话人分离 (F1.5) |
| `timing.py` | `TimeStretchAdapter.fit()` | Rubberband（缺则 ffmpeg atempo） | `/stretch` | 变速对齐 ±12% (F3.5) |
| `tts.py` | `TTSAdapter.synthesize()` | CosyVoice2（克隆）/ Edge-TTS（兜底） | `/tts` | 配音 (F3.1) |
| `llm.py` | `LLMAdapter.chat()` | MockLLMAdapter（测试） | OpenAI 兼容 chat | T2T/blog |

### 特殊

- **`separation.py`**：本地 Demucs 调用参数为 `--two-stems vocals -n <model> -o <out_dir>`
  （wav 输出，**不再传 `--mp3`**），产物是 `<out_dir>/<model>/vocals.wav` 与
  `no_vocals.wav`，缺失即抛错。`RemoteSeparatorClient` 把 wav 上传到 `{base}/separate`，
  从响应 JSON 的 `vocals_url`/`accompaniment_url` 下载进 `out_dir`（`vocals.wav` /
  `accompaniment.wav`）。URL/Key 取 `settings.sep_api_url`/`sep_api_key`
  （`RESTUDIO_SEP_API_URL` / `RESTUDIO_SEP_API_KEY`）。
- **`alignment.py`** (D3)：`Aligner.align(audio_path, transcript, language) ->
  [(start_ms, end_ms, word), ...]`（绝对毫秒，与 faster-whisper 词级时间戳同形）。
  `RemoteAlignClient` 向 `{base}/align` POST multipart（`file` + `transcript` + 可选
  `language`），响应 `{"words": [...]}` 以**秒**为单位（兼容 `start`/`end` 与引擎原始
  `start_time`/`end_time` 两种键）。`LocalAlignStub` 抛友好错误，指向
  `RESTUDIO_ALIGN_API_URL`。`distribute_words_to_segments(segments, words)` 按归一化
  文本（小写字母数字，保留 CJK，去空格标点）贪心把整段对齐词分配到各 segment 的
  `meta["word_timestamps"]`；对齐与转录文本分歧时返回 `None`（调用方保留 ASR 结果并告警）。
  对齐只加词级细节，不改 segment 文本与边界。
- **`llm.py`** 还含 `repair_json_array()`（容错解析 LLM 返回的 JSON 数组：去 markdown
  围栏、尾逗号、单引号）、`_with_retry()`（指数退避+抖动）。
  `OpenAIAdapter` 累计 `resp.usage` 到 `self.usage` = `{calls, prompt_tokens,
  completion_tokens, total_tokens}`（D7 成本可观测性，供 LLM T2T → orchestrator → UI
  逐级上浮）。`MultimodalOpenAIAdapter`（多模态 X2T 用）把音/图以 base64 发给多模态
  模型，但 **VIDEO 输入先抽音轨**（16kHz wav，B4）而不是上传整个容器：给了 `workdir`
  就写进 `workdir`（流水线会传），否则写入自管的临时目录并在结束后清理。
- **`tts.py`**：所有适配器的 `synthesize` 都接受 `ref_text: str | None = None`
  （参考音频的转录文本；能用的适配器克隆质量明显更好，Edge-TTS 忽略）。
  CosyVoice 本地后端：模型目录取构造参数或 `settings.cosyvoice_model_dir`
  （`RESTUDIO_COSYVOICE_MODEL_DIR`），未配置抛友好 `RuntimeError`；有参考音频时，
  带 `emotion` 优先 `inference_instruct2`（hasattr 守卫，缺则回落）、无 `ref_text`
  优先 `inference_cross_lingual`（hasattr 守卫）、否则
  `inference_zero_shot(text, ref_text or "", reference_wav)`；输出按 24000 Hz 保存。
  `edge` 是轻量本地兜底（无克隆，按 `language` 选对应语种的 Edge 声音）；
  `EdgeTTSAdapter.synthesize` 是同步包装（内部 `asyncio.run` 调 async edge-tts）。
  `RemoteTTSClient` 以 multipart 提交（`text`/`reference_audio`/`ref_text`/`emotion`/
  `language`/`model`），`model` 选引擎（默认 qwen3-tts，可选 voxcpm2）。
- **`timing.py` 的 `fit()` 返回 `(out_path, fit_ok)`**：超出 `max_ratio`（默认 ±12%）时
  钳制并置 `fit_ok=False`，由上层决定是否接受失真。

## ffmpeg_ops.py — 只做闭环必需（PRD F10）

功能性封装，shell 出系统 `ffmpeg`（系统依赖，需在 PATH）：

```python
extract_audio(video, out_wav, sr=16000)   # 抽单声道 PCM（X2T 输入）
mix(vocal_wav, background_wav, out_wav)   # 人声音 + 锁定背景轨混音（BGM 保留）
burn_subtitles(video, ass_or_srt, out)    # ASS/SRT 硬压
compose(video, audio, out)                # 新音轨合成回原视频（copy 视频流）
```

**不进 MVP**（无论 ffmpeg 多容易）：转场、调色、水印、PiP、格式互转、冻结帧补时差 → V1+。

## 设计约束

1. 重型依赖是**可选 extras**：`pip install -e ".[asr|sep|diar|align]"`，TTS 多从源码装。
2. Mock 主干零重依赖可跑（见 providers mock）；这里只被真实 provider 按需调用。
3. 新增后端 = 加一个适配器类 + 在工厂加一行分支，不改 provider。

## 文件

| 文件 | 内容 |
|------|------|
| `media/asr.py` `separation.py` `alignment.py` `vad.py` `diarization.py` `timing.py` `tts.py` `llm.py` | 各能力抽象层 |
| `media/ffmpeg_ops.py` | ffmpeg 功能封装（闭环必需） |
