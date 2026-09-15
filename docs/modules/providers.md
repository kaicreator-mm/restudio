# Provider 实现 (providers)

各阶段的具体实现，通过 `registry.py` 的简单显式查找接入流水线。

> 源码: `src/restudio/providers/`

## 注册机制（有意保持简单）

`registry.py` 是**显式字典查找**，不是插件框架——无动态导入扫描、无 entry-point
发现、无自动加载。注册 = 在对应字典加一行。

```python
_X2T: dict[str, type[X2TProvider]] = { MockX2T.provider_id: MockX2T, ... }
_T2T: dict[str, type[T2TProvider]] = { MockT2T.provider_id: MockT2T,
                                       LLMT2T.provider_id: LLMT2T,
                                       QualityJudgeT2T.provider_id: QualityJudgeT2T }
_T2X: dict[str, type[T2XProvider]] = { MockT2X.provider_id: MockT2X, ... }

def get_x2t(provider_id) -> X2TProvider   # 未注册 → KeyError，列出已知项
def get_t2t(provider_id) -> T2TProvider
def get_t2x(provider_id) -> T2XProvider
def list_providers() -> {"x2t": [...], "t2t": [...], "t2x": [...]}   # 供 UI 下拉
```

**新增 provider 三步**：① 在 `providers/<stage>/<name>.py` 实现对应 Protocol；
② 在 registry 对应字典加一行；③ 加测试。无需改 orchestrator。

## 现有 Provider 清单

### X2T（媒体/源 → 文本）

| provider_id | 文件 | 说明 | 重依赖 |
|---|---|---|---|
| `mock` | `x2t/mock.py` | 测试用确定性输出 | 无 |
| `faster_whisper` | `x2t/faster_whisper.py` | 本地 ASR，词级时间戳；可选分离/VAD 静音锚点/说话人/词级强制对齐 | faster-whisper 等 |
| `multimodal_llm` | `x2t/multimodal_llm.py` | 多模态 LLM 转写（**声明 prompt 参数**——证明 X2T 槽可放 LLM） | openai |
| `text_input` | `x2t/text_input.py` | 纯文本入口 | 无 |
| `image_ocr` | `x2t/image_ocr.py` | 图片 OCR 入口（V1 预留） | — |

**`faster_whisper` 细节**：

- `transcribe(..., workdir=None)`：orchestrator 传入持久 workdir（`<项目 workdir>/x2t`）
  时，中间产物（分离出的伴奏等）写入其中且**不清理**，供下游 T2X 混音使用；
  未传则用临时 scratch 目录（退出即删，供测试/直接调用）。
- `param_schema`：`model` 枚举现为 `large-v3-turbo | large-v3(默认) | medium | small`（D8）；
  新增 `align_backend` 枚举 `off(默认) | remote | local`（词级对齐后端）。
- **词级强制对齐（D3）**：`align_backend != off` 时，ASR 之后把拼接全文交给
  `media.alignment.get_align_adapter` 对齐，再用 `distribute_words_to_segments` 把词
  摊回各 segment，更新 `meta["word_timestamps"]`（绝对 ms）。对齐结果与转写不一致或
  过程失败 → 仅发 WARNING 进度消息，保留 ASR 原输出，不改文本与边界。
- **VAD 不再切分文本**（`_split_at_silences` 已删——切分会把整段文本复制进每个子段）。
  教学留白靠绝对 ms 布局天然保留；VAD 检出区间只作为元数据
  `transcript.meta["silence_anchors"] = [[start_ms, end_ms], ...]`（A3）。

**`multimodal_llm` 细节**：把流水线 workdir 透传给多模态适配器；VIDEO 源先抽取
16kHz 音轨再发送，而不是上传整个视频容器（B4）。

### T2T（文本 → 文本）

| provider_id | 文件 | 说明 |
|---|---|---|
| `mock` | `t2t/mock.py` | 测试用；演示 variant 写入 |
| `llm` | `t2t/llm.py` | 主力 prompt 驱动节点：清洗/术语提取/翻译/摘要/改写。内置术语按块注入、等长约束、`source_text` 暂存、长文分块+重叠（输出预留）、可选二遍润色、译后长度校验、用量统计、情感标签 |
| `quality_judge` | `t2t/quality_judge.py` | 翻译质量自动评分（LLM 类；只打分，绝不改文本） |

**`llm`（主力节点）细节**：

- **分块**：`max_tokens_per_chunk`（默认 3500）为每块总预算；新增 `max_output_tokens`
  （默认 2000）为模型响应预留——**输入预算 = `max(500, chunk - output)`**，块预算只计
  输入载荷（B2）。`chunk_overlap`（默认 1）段重叠，上一块结果作为下一块上下文。
- **token 估算**：优先 tiktoken；不可用时回退**脚本感知**启发式——CJK 约 1 token/字、
  拉丁文约 4 字符/token（替代旧的 `len//3`，不再系统性低估 CJK 重内容）。
- **术语表（C1）**：不向每个 prompt 灌全量术语表，而是按块过滤
  （`_filter_glossary_for_chunk`：源词对块文本做大小写不敏感子串匹配），命中数受
  新参数 `max_glossary_terms`（默认 200）上限约束，超出部分在提示中注明省略条数。
- **`refine`（D5，默认 false）**：每块草稿后再过一遍 LLM 润色——只改流畅度；
  硬规则：意义严格保留（不增/删/重排信息）、长度与草稿相当、术语表用词原样不动。
  润色输出中丢失的条目保留原草稿（绝不丢翻译）。
- **译后长度校验（D6）**：`_flag_length_overflow` 按目标文字语速估算输出朗读时长
  （zh/ja 4.5、ko 4.0、拉丁文 15 字符/秒）；带时间戳且估算时长放不下自身时段的
  segment 打 `meta["length_overflow"] = {"est_ms", "slot_ms"}` + WARNING 进度消息
  （仅诊断，不改文本）。
- **用量记录（D7）**：adapter 跟踪用量时写 `transcript.meta["_stats_llm"]`
  （OpenAIAdapter 累计调用数与 token；mock adapter 不跟踪，mock 主干无此键）。
- 既有能力：`duration_constraint`（给模型每项附 `max_ms`）、`emit_emotion`、
  `source_text` 暂存、variant 分支经 `set_variant_text` 写入。

**`quality_judge`（新增，C2）**：provider_id `quality_judge`，LLM 类实现（声明
`prompt` 参数）。对照翻译节点暂存的 `meta["source_text"]`，对每个 segment 打 0–5 分：
fidelity / fluency / term_consistency → 写入 `meta["quality_score"]`（三项分数 +
`overall` 均值）与 `meta["quality_issues"]`（简短具体问题列表，至多 10 条）。
**绝不改动文本**——只评分不改写；重跑即刷新分数。在 T2T 链中放在 translate 节点
**之后**。已注册于 `registry.py` 的 `_T2T`。

### T2X（文本 → 媒体，并行扇出）

| provider_id / format | 文件 | 说明 |
|---|---|---|
| `mock` | `t2x/mock.py` | 测试用 |
| `subtitle` | `t2x/subtitle.py` | 双语 SRT（源文 + 译文）；可选换行 / 阅读速率诊断 |
| `ass_karaoke` | `t2x/ass_karaoke.py` + `_ass.py` | ASS 词级卡拉OK高亮字幕；可选换行 / 阅读速率诊断 |
| `cosyvoice2` / `dubbed_video` | `t2x/dubbed_video.py` | 配音视频：TTS 克隆 → 变速对齐 → 混 BGM → ASS 硬压 → 合成 |
| `blog` | `t2x/blog.py` | 博客 / 长文（LLM 重排） |
| `show_notes` | `t2x/show_notes.py` | 要点式 show notes |
| `highlights` | `t2x/highlights.py` | 高光片段 / 金句 |
| `chapters` | `t2x/chapters.py` | 章节时间戳 |

**字幕换行与阅读速率（D4）**——`subtitle` / `ass_karaoke` / `dubbed_video`（硬压字幕）
共用两个新参数，默认 0 = 关闭，**既有输出保持不变**：

- `max_chars_per_line`（int，0=不换行）：贪心换行，优先空白边界；无空格的 CJK 长串
  按长度硬切。
- `max_cps`（float，0=不检查）：字符/秒阅读速率诊断——超速 segment 打
  `meta["cps_overflow"] = {"cps", "max_cps"}`，运行结束时 WARNING 汇总条数。
  仅诊断，不改文本与时间。

**`_ass.py` 共享助手**（SRT 与 ASS 输出共用）：

- `wrap_text(text, max_chars_per_line)`：上述贪心换行，行以 `\n` 连接。
- `flag_cps_overflows(segments, max_cps, variant)`：上述阅读速率标记，返回条数。
- `build_ass_dialogue(..., max_chars_per_line)`：构建单条 Dialogue 行；**带卡拉OK标签的
  行不参与换行**——标签按位置对齐，拆开会破坏高亮（喂给标签生成的是原始文本）。
- `build_ass_file(...)`：写完整 ASS 文件（Style 字体按目标语言自动挑选）。
- `default_font_for(lang)`：为缅/泰/高棉/老挝文（my/th/km/lo）选覆盖该文字的字体，
  其余回退 Arial（避免豆腐块）。

**`dubbed_video` 细节**：

- **`on_missing_bgm`（新参数，A4）**：分离伴奏缺失时的显式降级行为——
  `silent`（默认）：最终混音直接采用配音人声轨，无 BGM（WARNING 提示）；
  `original`：混入源视频原音作底（WARNING 提示原人声会漏进配音底下）。
- **声音资产库（D2）**：orchestrator 把 `params["voice_id"]` 解析为注入参数
  `_voice_ref_audio` / `_voice_ref_text`；有保存的声音资产时**优先于**从源媒体切
  参考片段做即时克隆，`ref_text` 一并透传给 TTS `synthesize`（zero-shot 克隆用）。
- 硬压字幕同样获得 `max_chars_per_line` / `max_cps`（D4）。

## 实现模式

所有 provider 遵循对应 Protocol（见 [interfaces.md](interfaces.md)）。重依赖（模型）
**懒加载**——在方法内 `import`，缺失时抛友好错误，绝不在模块加载时导入重型库：

```python
def transcribe(self, ...):
    try:
        import faster_whisper
    except ImportError as e:
        raise RuntimeError('Install faster-whisper: pip install -e ".[asr]"') from e
```

LLM/ASR/TTS 等可换后端的 provider 通过 `media/` 抽象层选实现（见 [media.md](media.md)），
不在 provider 内硬编码后端。

## Mock Provider（不许删/破坏）

`providers/*/mock.py` 让整条主干在**零重依赖**下端到端跑通——`pytest` 与冒烟靠它。
实现真实 provider 时，用对应的 `mock.py` 作为形状参考，保持 `tests/` 全绿。

## 文件

| 目录 | 内容 |
|------|------|
| `providers/registry.py` | 显式注册表 + get/list |
| `providers/x2t/` | X2T 实现 |
| `providers/t2t/` | T2T 实现 |
| `providers/t2x/` | T2X 实现（`_ass.py` 为字幕共享助手） |
