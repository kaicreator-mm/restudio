# MVP 代码整理与优化 — 设计规格

> 日期: 2026-07-17 · 分支: `mvp-optimization`
> 任务: 整理分析代码 → 检查功能完整性 → 补缺或优化 → 生成详细文档

## 1. 评估结论

对 `restudio` 后端 + 前端做了完整盘点：

- **功能完整性**: 全部 MVP providers (PRD F1–F10) 已实现并注册。X2T (mock/faster_whisper/multimodal_llm/text_input/image_ocr)、T2T (mock/llm)、T2X (mock/subtitle/dubbed_video/blog/show_notes/highlights/chapters/ass_karaoke)。**无缺漏功能需要补充。**
- **测试**: 77 passed, 6 skipped (跳过的为未安装的可选重依赖)。全绿。
- **Lint**: `ruff check` 全过。`ruff format` 有 32 文件格式漂移(纯样式，不处理)。
- **架构**: 7 条设计锁全部遵守。

**结论**: 功能已完成。任务转为 **修复缺陷 + 优化 + 文档**。

## 2. 发现的缺陷 (本次要修的)

| # | 位置 | 问题 | 严重度 |
|---|------|------|--------|
| 1 | `frontend/src/components/ProofreadPanel.tsx:195` | `useMemo` 在 `if(!visible\|\|!transcript) return null`(144行) **之后** 调用 → 违反 React hooks 规则，hook 顺序跨渲染变化，可能崩溃 | 高 |
| 2 | `ProofreadPanel.tsx:118` | `glossaryWrites` state 声明但从未读取 → `tsc -b` 报 TS6133 → `npm run build` (= `tsc -b && vite build`) **失败** | 高 |
| 3 | `ProofreadPanel.tsx:185` | `toggleSelectAll` 引用 `filteredSegments`，但后者在 195 行才定义 — 靠闭包时序侥幸工作，hooks 一旦重排即坏 | 中 |
| 4 | `src/restudio/contracts/segment.py:114-123` | `Transcript.variant_text` / `set_variant_text` 引用不存在的 `self.text`；**全代码库零调用** = 坏的死代码 | 中 |
| 5 | `docs/modules/providers.md`, `contracts.md`, `README`, `PROJECT_AUDIT.md` | 文档与代码脱节：providers.md 用错误的注册表名(`X2T_PROVIDERS` dict，实际为 `_X2T`+`get_x2t()`)、错误的 provider 示例；contracts.md 仍记录将被删的 `set_variant_text`；README/audit 说 "STUB/未实现" 指已实现代码 | 低 |

前端其余文件 (`GlossaryEditor`, `RunContext`) 结构健康，仅有 lint 警告(`exhaustive-deps`、fast-refresh export)，非缺陷，不动。

## 3. 设计方案

### 3.1 ProofreadPanel.tsx — 修 hooks + 构建 + 重构 (最高价值)

- 把所有 hooks 与派生值 (`useMemo(filteredSegments)`、`segments`、`editedCount`) 移到 `if (!visible || !transcript) return null` 提前 return **之前**，保证每次渲染 hook 顺序稳定。`useMemo` 内部用 `transcript?.segments ?? []` 容忍 null。
- 重排声明顺序：`segments`/`filteredSegments` 等派生值先于使用它们的 handler (`toggleSelectAll`)。
- 删除从未读取的 `glossaryWrites` state（writeback 已直接走 `upsertTerm` + 本地 `glossaryTerms` 缓存）→ `tsc -b` 通过 → `npm run build` 恢复。
- 净效果：UI/行为不变，hook 纪律正确，构建转绿。

### 3.2 segment.py — 删除坏的死代码

- 删除 `Transcript.variant_text` / `set_variant_text` (114-123 行)。它们引用不存在的 `self.text`，零调用，且与正确的 per-`Segment` API 重复。删除消除隐患、收缩契约面。
- **保留** `Segment.variant_text` / `set_variant_text`（健康，被 orchestrator/llm/t2x 多处使用）。
- 备选(实现正确版本)已否决：零调用，YAGNI。

### 3.3 文档 — 同步 + 详细模块文档

分两层：

**同步 (修正错误陈述)**:
- `README.md` (根 + restudio/) "Status" 段 → 反映已实现的 providers/frontend。
- `docs/PROJECT_AUDIT.md` → 按当前状态重新审计(77 测试、frontend 存在、M1–M5 完成)。
- `docs/modules/providers.md` → 修正注册表机制描述 + provider 清单。

**详细模块文档 (主要交付物)** — 在 `docs/modules/` 下，按代码实况重写/补全，每个模块含：职责、核心类型/签名、数据流、扩展点、设计约束：
- `contracts.md` — Segment/Transcript/SourceKind/PipelineConfig + fork-merge 语义 (修正 set_variant_text 描述)
- `interfaces.md` — X2T/T2T/T2X Protocol + ParamSpec
- `pipeline.md` — orchestrator 三阶段 + fork/merge + 事件 + 持久化
- `providers.md` — 全部 provider 清单 + 注册机制 + 如何新增
- `media.md` (新) — asr/separation/vad/diarization/timing/tts/llm/ffmpeg_ops 抽象层 (local/remote/factory 模式)
- `glossary.md`, `projects.md`, `api.md` — 核对现状
- `frontend.md` (新) — React 组件结构 + RunContext WS 状态机 + api client

只写与代码一致的事实，不写愿景式陈述。

## 4. 验证

完成后全部转绿：
- `pytest` (77 passed)
- `ruff check src tests`
- 前端 `tsc -b` (无错) + `oxlint` (无 error) + `npm run build` (tsc+vite 全过)

## 5. 非目标 (不做)

- 不重构 `GlossaryEditor`/`RunContext` 的 lint 警告 (非缺陷)。
- 不跑 `ruff format` 修 32 文件格式漂移 (纯样式，会污染 diff)。
- 不动任何设计锁 (不加 node editor / plugin 框架 / DAG)。
- 不新增功能 (功能已完整)。
- 不碰 `restudio-model-api/` (独立包，不在本次范围)。
