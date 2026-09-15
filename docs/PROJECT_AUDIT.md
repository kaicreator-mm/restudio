# Restudio 项目检查分析报告

> 更新时间：2026-07-17（重新审计，替代 2026-07-04 版）
> 用途：作为后续开发的依据与基线

---

## 1. 总体健康度

| 维度 | 状态 |
|------|------|
| 架构合规 | ✅ 全部 7 条设计锁均得到遵守 |
| Mock spine | ✅ 77 个测试，0 失败，6 跳过（跳过为未安装的可选重依赖） |
| 核心实现 | ✅ M1–M5 全部 providers 已实现并注册 |
| 前端 UI | ✅ React Web UI 已实现（三段配置 + 术语表 + WS 运行面板 + 校对），构建通过 |
| Lint | ✅ `ruff check` 全过；前端 `tsc -b` + `oxlint` 无 error |
| 真实端到端验证 | ⚠️ 尚未用真实视频/模型跑通（需可选重依赖 + LLM key） |

**MVP 后端功能已完成**：骨架、全部 providers、人在环机制、持久化、前端 UI 均已实现，
测试与构建全绿。剩余工作主要是**真实环境验证**（真实视频 + 真实模型），而非补功能。

---

## 2. 架构合规性（7 条设计锁）

| 锁 | 结论 |
|----|------|
| #1 段间契约是 TEXT | `Segment.text` 强制，时间戳/说话人可选；下游不假设 timing |
| #2 三段固定串行 | orchestrator 硬编码 X2T→T2T→T2X，无 DAG |
| #3 改配置不改拓扑 | PipelineConfig 只改 provider/params/prompt |
| #4 配置跟着实现走 | `param_schema()` 由 provider 声明；prompt 取决于是否 LLM 类 |
| #5 三段形状不同 | X2T 单对象、T2T 有序列表（含 fork/merge）、T2X 并行数组 |
| #6 术语库是质量基础设施 | 注入翻译节点 + 校对回写端点均在 |
| #7 护城河是工作流依赖 | 无导出走 CSV 的便捷口；术语/音色自动套用 |

---

## 3. 各模块完成度

### 3.1 Providers（全部已实现）

- **X2T**：`mock`、`faster_whisper`（含分离/VAD/说话人）、`multimodal_llm`（声明 prompt）、
  `text_input`、`image_ocr`
- **T2T**：`mock`、`llm`（分块+overlap、术语注入、等长约束、`source_text` 暂存、情感标签、
  JSON 容错修复）
- **T2X**：`mock`、`subtitle`（双语 SRT）、`ass_karaoke`（词级高亮）、`dubbed_video`
  （TTS→变速→混 BGM→ASS 硬压→合成）、`blog`、`show_notes`、`highlights`、`chapters`

### 3.2 Media 抽象层

`asr / separation / vad / diarization / timing / tts / llm` 全部实现 **Protocol + local/remote
适配器 + 工厂** 三层；重依赖懒加载，符合 "spine runs on mocks"。`timing` 本地缺 Rubberband
时回退 ffmpeg atempo；`tts` 有 Edge-TTS 轻量兜底。

### 3.3 Pipeline / API / Persistence

- orchestrator：fork/merge 变体、pause/resume/rerun、单段校对、T2X 并行错误隔离、事件桥接
- FastAPI REST（projects/glossary/pipeline_templates/providers/schema）+ WebSocket `/ws/run`
- 持久化：项目数据存 **JSON 文件**（`{data_dir}/projects/{id}/`）；glossary 与 pipeline 模板存
  **SQLite**。原子写；支持多变体阶段容器。

### 3.4 Frontend

React 19 + Vite + Tailwind v4 + TypeScript。RunContext（useReducer + WS）状态机、
PipelineConfig（按 param_schema 渲染）、ProofreadPanel（编辑/术语回写/搜索/多选）、
GlossaryEditor。`npm run build`（tsc + vite）通过。

---

## 4. 当前缺口与风险

| 缺口 | 优先级 | 说明 |
|------|--------|------|
| 真实视频 M1 验证 | 高 | faster_whisper + LLM + subtitle 是否产出可用双语 SRT |
| 真实视频 M3 验证 | 高 | 配音视频的 BGM 保留、变速对齐、教学留白是否生效 |
| 真实 LLM 端点验证 | 中 | `.env` 配 OpenAI 兼容端点，验证术语注入 + source_text |
| glossary extraction 节点示例 | 低 | 架构支持 `review=true`，可补一个 `id=glossary` 配置示例 |

> 2026-07-04 版提到的 "pytest 在 Windows 异常退出"、"UI 未实现"、"multimodal_llm 仅 stub"
> 均已解决：pytest 本地 77 全绿、前端已实现、multimodal_llm 已可用（委托 MultimodalOpenAIAdapter）。

---

## 5. 建议下一步

1. **立即**：装可选重依赖（`.[asr]` 等），用 1–2 分钟真实视频跑 M1 黄金路径
   （faster_whisper → llm → subtitle）验证输出。
2. **本周**：配 `.env` 的 LLM 端点，验证术语注入、source_text、blog/show_notes。
3. **下周**：跑 M3 配音视频真实端到端，重点检查 BGM 保留与变速对齐。

---

## 6. 文档

模块级详细文档见 `docs/modules/`：contracts / interfaces / pipeline / providers / media /
glossary / projects / api / frontend。设计与需求见 `docs/ARCHITECTURE.md`、`docs/PRD.md`。

---

## 7. 复审轮次记录（2026-08-07）

> 追加记录：审计修复与优化轮，已全部完成

本轮复审共发现 **20 个问题**，其中：

- **P0（5 项，真实路径正确性）**：
  1. BGM 分离结果写入临时目录、随后被删除，配音阶段无法回混原伴奏；
  2. demucs 调用参数错误（误带 `--mp3`），输出格式不符；
  3. VAD 静音锚点通过"复制文本再切分"实现，导致文本重复；
  4. 配音输出在缺少 BGM 时**静默**混回原视频音轨（用户无感知）；
  5. 缺少针对真实 provider 契约的测试。
- **P1 正确性**：CosyVoice 本地 TTS 多处缺陷（模型目录、ref_text、instruct2/跨语言回退）、
  LLM 分块对 CJK 的 token 估算与 `max_output_tokens` 预算、运行管理（run id、项目锁、
  取消、WS attach、暂停态、`/api/runs`）、multimodal X2T 误把整段视频而非抽取音频发给
  模型、API 小问题（重复参数等）。
- **P1 质量基础设施**：术语注入需按 chunk 过滤并设上限；缺少自动质量评分节点。
- **P2 功能**：批量队列、音色素材库、词级对齐接线、字幕规范（折行 + CPS 诊断）、
  翻译 refine 二次润色、长度后校验、成本可观测、large-v3-turbo 模型选项。
- **两个计划外发现的 bug**：前端 `pipelineTemplates.ts` 请求路径缺少
  `/pipeline-templates` 段；`config.py` 的 `data_dir` 相对**当前工作目录**解析，
  从不同目录启动 uvicorn 会各自创建独立的数据目录（如仓库根 `data/` 与
  `restudio/data/`）。

**结论：全部 20 项已在本轮 Phase A–E 中修复。** 测试增至 **188 通过 + 6 跳过**，
`ruff check` 全绿。逐项清单见 `restudio/TASKS.md` 的
"Milestone X — audit fixes & optimization round (COMPLETED)"。
