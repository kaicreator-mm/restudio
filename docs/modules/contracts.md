# 数据契约 (contracts)

阶段间传递的数据结构与配置格式。所有阶段共享同一套契约——这是解耦的根源。

> 源码: `src/restudio/contracts/`

## 核心设计锁

**段间强制契约是「文本 + 结构化元数据」**。`Segment.text` 是唯一必填字段；时间戳
(`start_ms`/`end_ms`) 与 `speaker_id` 是**可选标注**，仅当源为时基媒体（视频/音频）
时存在。纯文本 / 图片(OCR) 源没有时间戳。**下游绝不假设 Segment 有 timing。**

## Segment

```python
class Segment(BaseModel):
    id: str                    # 稳定 ID，如 'seg_0001'
    text: str                  # 文本，必有 —— 这就是契约
    start_ms: int | None       # 仅 video/audio
    end_ms: int | None         # 仅 video/audio
    speaker_id: str | None     # 仅开启说话人分离时
    meta: dict[str, Any]       # 结构化元数据 + 执行语义
```

**派生属性 / 方法：**

| 名称 | 说明 |
|------|------|
| `has_timing` | `start_ms` 与 `end_ms` 均非 None |
| `duration_ms` | `end_ms - start_ms`，无 timing 返回 None |
| `variant_text(variant)` | 取命名变体文本；无该变体时回退到 canonical `text` |
| `set_variant_text(variant, value)` | 写命名变体文本到 `meta["text_<variant>"]`；`variant=None` 时写 canonical `text` |

`meta` 可携带执行语义（`_variant`、`_fork_from`、`_merge_from`）与多语言变体文本
（`text_my`、`text_es`），以及业务元数据（`source_text`、`emotion`、`word_timestamps`）。
普通 provider 应将未知 meta 键视为不透明。常用键见下文「meta 键约定」。

## Transcript

```python
class Transcript(BaseModel):
    source_kind: SourceKind    # video / audio / image / text
    segments: list[Segment]
    meta: dict[str, Any]       # 含 _variant 等执行标记
```

| 名称 | 说明 |
|------|------|
| `is_timed` | `source_kind.is_time_based` |
| `variant` (property，可读写) | 执行分支标记，读写 `meta["_variant"]` |

**变体文本在 Segment 层处理**（`Segment.variant_text` / `set_variant_text`）。
Transcript 不提供整段级 variant 文本方法——fork/merge 时逐段对齐。

## meta 键约定

`Segment.meta` / `Transcript.meta` 是跨阶段传递业务信息的通道。以下键已在
provider 间形成事实约定（写入方 → 消费方）：

**Segment.meta：**

| 键 | 形状 | 写入方 → 消费方 |
|----|------|------------------|
| `text_<variant>` | `str` | fork/merge、translate 节点写入 → T2X 按 `variant` 经 `variant_text()` 取文本 |
| `source_text` | `str` | translate 节点替换文本前暂存原文 → 双语字幕并排显示、quality_judge 对照评分 |
| `word_timestamps` | `[[start_ms, end_ms, word], ...]`（绝对毫秒） | X2T（faster-whisper 词级时间戳 / 强制对齐）→ karaoke ASS、字幕对齐 |
| `quality_score` | `{fidelity, fluency, term_consistency, overall}`（0–5） | quality_judge 节点 → 校对 UI 评分徽章/排序 |
| `quality_issues` | `[str, ...]`（≤10 条） | quality_judge 节点 → 校对 UI tooltip |
| `length_overflow` | `{"est_ms", "slot_ms"}` | T2T 译后长度校验（D6，仅时基源）→ 校对 UI ⏱ 徽章 |
| `cps_overflow` | `{"cps", "max_cps"}` | 字幕类 T2X 阅读速率诊断（D4）→ 提示重新译短 |
| `emotion` | `str`（neutral/excited/calm/emphatic） | LLM T2T（`emit_emotion`）→ TTS 情感合成 |

**Transcript.meta：**

| 键 | 形状 | 写入方 → 消费方 |
|----|------|------------------|
| `_variant` | `str` | fork 节点标记执行分支（`Transcript.variant` 读写它） |
| `_fork_from` | `str` | fork 节点记录来源变体名 |
| `_merge_from` | `[str, ...]` | merge 节点记录被合并的变体名列表 |
| `silence_anchors` | `[[start_ms, end_ms], ...]` | X2T VAD 静音区间（F1.4，只携带不切段）→ 配音保留停顿 |
| `_stats_llm` | `{calls, prompt_tokens, completion_tokens, total_tokens}` | LLM 类 T2T 节点成本（D7）→ 编排器按节点聚合进 `stage_done.data.stats`，UI 显示用量 |

以上诊断类键（`length_overflow` / `cps_overflow` / `quality_*`）**只读不改**——
provider 绝不因诊断结果擅自改文本；是否处理由人（校对）或下游参数决定。

## SourceKind

```python
class SourceKind(str, Enum):
    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"   # OCR（V1 输入，MVP 预留接口）
    TEXT  = "text"    # 纯文本（V1 输入，MVP 预留接口）

    is_time_based  # VIDEO/AUDIO 为 True
```

## PipelineConfig — UI 与后端唯一的配置契约

```python
class PipelineConfig(BaseModel):
    project_id: str
    input: InputSpec                    # { type: SourceKind, path: str }
    glossary_id: str | None             # 运行时注入 translate 节点
    x2t: X2TConfig                      # 单份配置（多源收敛）
    t2t: list[T2TNodeConfig]            # 有序节点链（可含 fork/merge）
    pause_after_x2t: bool = True        # 人在环：转写后默认暂停校对
    t2x: list[T2XOutputConfig]          # 并行输出数组
```

辅助方法：`enabled_t2t()`、`enabled_t2x()`（过滤 enabled），`t2t_variants()`（从
fork_to 声明推断当前变体集合）。

**三段形状不同（不强行对称）：**

| 段 | 形状 | 类型 |
|----|------|------|
| X2T | 单份配置（多进一出） | `X2TConfig` |
| T2T | 有序节点链（顺序=执行顺序） | `list[T2TNodeConfig]` |
| T2X | 并行扇出（独立兄弟） | `list[T2XOutputConfig]` |

### X2TConfig

```python
class X2TConfig(BaseModel):
    enabled: bool = True
    provider: str                 # 'faster_whisper' | 'multimodal_llm' | 'mock' | ...
    params: dict[str, Any]        # 有意义的键由 provider 的 param_schema() 声明
```

### T2TNodeConfig

```python
class T2TNodeConfig(BaseModel):
    id: str                       # 稳定节点 id
    enabled: bool = True
    provider: str                 # 'llm' | 'mock'；fork/merge 用 'control'
    prompt: str | None            # LLM 类实现才有意义
    review: bool = False          # True → 该节点输出需人工确认后继续
    fork_to: list[str] | None     # 复制当前 Transcript 为 N 个命名变体
    merge_from: list[str] | None  # 将命名变体合并回一份
    params: dict[str, Any]        # target_lang / temperature / duration_constraint ...
```

**Fork/Merge 是受控分支，不是自由 DAG。** 节点声明 `fork_to` 产生命名变体（段内
并行执行），`merge_from` 把变体合并回一份（各变体文本存入 `meta["text_<variant>"]`）。

### T2XOutputConfig

```python
class T2XOutputConfig(BaseModel):
    format: str                   # 'dubbed_video' | 'bilingual_srt' | 'blog_markdown' | ...
    enabled: bool = True
    provider: str | None          # provider_id；缺省用 format 查注册表
    prompt: str | None            # LLM 类输出（如 blog）才有意义
    variant: str | None           # 消费哪个 T2T 分支；None = default
    target_lang: str | None       # 目标语言提示（TTS/字幕渲染）
    params: dict[str, Any]
```

## 文件

| 文件 | 内容 |
|------|------|
| `contracts/segment.py` | Segment, Transcript, SourceKind |
| `contracts/pipeline.py` | PipelineConfig 及三段配置 |
| `contracts/glossary_template.py` | GlossaryTemplate |
| `contracts/pipeline_template.py` | PipelineTemplate（含 `to_pipeline_config()`） |
| `contracts/voice_asset.py` | VoiceAsset（音色资产，D2，见 [voices.md](voices.md)） |
