# Provider 协议 (interfaces)

每个阶段的 Provider 接口。任何实现只需满足对应 Protocol（结构化子类型，无需继承）
即可接入流水线。

> 源码: `src/restudio/interfaces/`

## 核心设计：Config 跟随实现（不跟随段）

Provider 通过 `param_schema()` **声明**它接受哪些参数。UI 据此渲染配置表单——同一个
槽位填入不同实现时显示不同字段（faster_whisper 显示 VAD/分离/说话人开关；多模态 LLM
X2T 显示 `prompt` 字段）。**有没有 prompt，取决于实现是不是 LLM 类，与它在第几段无关。**

## ParamSpec

```python
class ParamSpec(BaseModel):
    name: str
    type: Literal["str", "int", "float", "bool", "prompt", "enum"]
    default: Any = None
    label: str = ""
    required: bool = False
    choices: list[str] | None = None   # type == "enum" 用

    is_prompt  # property：type == "prompt" 时为 True（即该实现是 LLM 类）
```

`prompt` 类型的参数是 LLM 指令。声明了它的 provider 按定义就是该槽位的 LLM 类实现。

## ProgressFn

```python
ProgressFn = Callable[[str, float], None]
# on_progress("synthesizing sentence 5/120", 0.04) — message + fraction(0.0~1.0)
```

Provider（同步）调用它报告细粒度进度；orchestrator 用 `_bridge()` 把它桥接到异步
WebSocket 事件通道。

## X2TProvider — 媒体/源 → 文本（多进一出）

```python
@runtime_checkable
class X2TProvider(Protocol):
    provider_id: ClassVar[str]

    @classmethod
    def param_schema(cls) -> list[ParamSpec]: ...

    def transcribe(
        self, input_path: str, source_kind: SourceKind,
        params: dict, on_progress: ProgressFn,
        workdir: str | None = None,
    ) -> Transcript: ...
```

可以是确定性 ASR（faster_whisper）或多模态 LLM；输出契约相同（Transcript）。
**必须** 设置 `Transcript.source_kind`；时间戳仅在 `source_kind.is_time_based` 时附。

- `workdir`：给定则是**项目持有的持久目录**（orchestrator 传入 `<project workdir>/x2t`）。
  provider 想留给下游阶段的中间产物——典型是分离出的伴奏轨，供 T2X BGM 重混 (F1.3)——
  **必须**写在这里，且 provider **不得删除**它们；为 `None` 时 provider 自管临时目录
  （可随时清理）。
- 全部 5 个 X2T provider 都接受该参数：faster_whisper、multimodal_llm 实际使用
  （抽音轨/分离产物落盘于此）；mock、text_input、image_ocr 接受但忽略（不产生
  需要保留的媒体产物）。

## T2TProvider — 文本 → 文本（串行链中的一个节点）

```python
@runtime_checkable
class T2TProvider(Protocol):
    provider_id: ClassVar[str]

    @classmethod
    def param_schema(cls) -> list[ParamSpec]: ...

    def process(
        self, transcript: Transcript, prompt: str | None, params: dict,
        glossary_terms: dict[str, str] | None, on_progress: ProgressFn,
    ) -> Transcript: ...
```

- `prompt`：节点指令（非 LLM provider 忽略）。
- `glossary_terms`：source→target 术语映射，翻译节点注入 prompt 强制套用（质量基础设施）。
- `params`：如 `{"target_lang", "duration_constraint", "temperature"}`。
  `duration_constraint=true` 且 segment 有 timing 时，应把 `duration_ms` 传入 prompt
  做长度约束（等长意译）。
- 长输入：按句子边界分块 + 重叠，术语表 + 已定译名注入每块保持一致。

## T2XProvider — 文本 → 媒体（并行扇出，一进多出）

```python
@runtime_checkable
class T2XProvider(Protocol):
    provider_id: ClassVar[str]
    output_format: ClassVar[str]   # 'dubbed_video' | 'bilingual_srt' | 'blog_markdown' | ...

    @classmethod
    def param_schema(cls) -> list[ParamSpec]: ...

    def generate(
        self, transcript: Transcript, source_media: str | None,
        prompt: str | None, params: dict, workdir: str, on_progress: ProgressFn,
    ) -> str: ...   # 返回产物文件路径
```

- `source_media`：原始媒体路径（dubbed_video 用它回混锁定的背景轨；纯文本输出忽略）。
- 需要 timing 的输出（dubbed_video、字幕）要求 `transcript.is_timed`；blog 不需要。
- 各输出是并行独立兄弟：一个失败不拖垮其他。新增输出 = 纯增量，不动主干。

## 文件

| 文件 | 内容 |
|------|------|
| `interfaces/_common.py` | ParamSpec, ProgressFn |
| `interfaces/x2t.py` | X2TProvider |
| `interfaces/t2t.py` | T2TProvider |
| `interfaces/t2x.py` | T2XProvider |
