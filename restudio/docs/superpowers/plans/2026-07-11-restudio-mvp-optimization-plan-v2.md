# restudio MVP 修复与优化计划 v2

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans
> **说明：** 本计划覆盖 restudio 主项目与 restudio-model-api 子项目，按优先级分阶段执行。每个 Task 独立，可由子代理并行处理无共享状态的任务。

**Goal:** 修复当前会阻塞开发、测试与交付的关键 bug 和工程债务，补齐 MVP 功能缺口，让 X2T→T2T→T2X 管线在本地-first 场景下稳定、可测试、可交付。

**Architecture:** 在已有的三段式架构与 provider registry 上补洞：先修复崩溃/阻塞问题，再补齐工程基础设施（Git、目录结构、工具配置），然后补全 MVP 功能（术语提取、校对回写、多形态输出），最后用真实视频验证黄金路径。所有改动不触碰设计锁。

**Tech Stack:** Python 3.11+/Pydantic v2/FastAPI/asyncio, React 19/TypeScript/Tailwind CSS/Vite, pytest, ruff.

---

## 文件结构总览

| 文件 | 当前职责 | 本次改动范围 |
|------|----------|--------------|
| `restudio/pyproject.toml` | 主项目构建/工具配置 | 修复 ruff 配置错误 |
| `restudio/tests/test_orchestrator.py` | 编排器测试 | 删除错误的硬编码断言 |
| `restudio/src/restudio/media/tts.py` | TTS 抽象层 | 删除重定义别名 |
| `restudio/src/restudio/pipeline/orchestrator.py` | 管线编排 | 补充 T2XOutputConfig 导入，删除未使用变量 |
| `restudio/src/restudio/pipeline_templates/store.py` | Pipeline 模板存储 | 删除未使用导入 |
| `restudio/tests/test_api.py` | API 测试 | 删除未使用导入 |
| `restudio/tests/test_t2t_fork_merge.py` | fork/merge 测试 | 删除未使用导入 |
| `restudio-model-api/pyproject.toml` | 模型 API 构建/测试配置 | 添加 pytest 配置 |
| `restudio-model-api/src/restudio_model_api/engines/manager.py` | 引擎管理器 | 修复 leading-space 语法错误 |
| `restudio-model-api/src/restudio_model_api/routers/admin.py` | 管理路由 | 修复 leading-space 语法错误 |
| `.git/` | 版本控制 | 初始化或修复 |
| `README.md` / `ARCHITECTURE.md` / `CLAUDE.md` / `TASKS.md`（根目录） | 旧版文档 | 清理或同步到子项目 |
| `restudio/src/restudio/providers/x2t/multimodal_llm.py` | 多模态 X2T | 实现或标记为 V1+ |
| `restudio/src/restudio/providers/t2t/llm.py` | 翻译节点 | 补充术语提取/校对回写 |
| `restudio/src/restudio/api/projects.py` | 项目 API | 增加校对回写端点 |
| `restudio/frontend/...` | 前端 UI | 可选增强 |

---

## Phase 0: 脊椎急救（已在本会话完成）

### Task 0.1: 修复 `restudio/pyproject.toml` 的 ruff 配置错误

**Files:** `restudio/pyproject.toml`

**Bug:** `[tool.ruff]` 下出现了非法的 `dev` 字段，导致 `ruff check` 无法解析 TOML。

- [x] **Step 1:** 删除 `[tool.ruff]` 下的 `dev = [...]` 行。
- [x] **Step 2:** 运行 `ruff check .` → 通过。

### Task 0.2: 修复 `test_review_node_pauses_pipeline` 硬编码错误

**Files:** `restudio/tests/test_orchestrator.py`

**Bug:** 测试只创建了 `review_pause` 项目，但断言 `p2` 和 `p5` 状态，导致 `KeyError`。

- [x] **Step 1:** 删除最后两行 `assert projects.get_project("p2")...` 和 `assert projects.get_project("p5")...`。
- [x] **Step 2:** 运行 `pytest tests/test_orchestrator.py -v` → 通过。

### Task 0.3: 修复 `restudio-model-api` 的语法错误

**Files:** `restudio-model-api/src/restudio_model_api/engines/manager.py`, `restudio-model-api/src/restudio_model_api/routers/admin.py`

**Bug:** 两个文件每行都有 leading space，导致 Python 无法解析。

- [x] **Step 1:** 删除两个文件的每行 leading space。
- [x] **Step 2:** 运行 `pytest -q` 和 `ruff check .` → 通过。

### Task 0.4: 修复 `restudio-model-api` 的测试配置

**Files:** `restudio-model-api/pyproject.toml`

**Bug:** 缺少 `[tool.pytest.ini_options]` 和 `pythonpath`，导致测试找不到模块。

- [x] **Step 1:** 添加：
  ```toml
  [tool.pytest.ini_options]
  pythonpath = ["src"]
  testpaths = ["tests"]
  asyncio_mode = "auto"
  ```
- [x] **Step 2:** 运行 `pytest -q` → 通过。

### Task 0.5: 修复主项目 ruff 报告的其他 lint 错误

**Files:** `restudio/src/restudio/media/tts.py`, `restudio/src/restudio/pipeline/orchestrator.py`, `restudio/src/restudio/pipeline_templates/store.py`, `restudio/tests/test_api.py`, `restudio/tests/test_t2t_fork_merge.py`

**Bug:** 未使用导入、变量未使用、未定义名称、重定义别名。

- [x] **Step 1:** 删除 `tts.py` 中的 `synthesize_sync = synthesize` 别名。
- [x] **Step 2:** 在 `orchestrator.py` 中导入 `T2XOutputConfig` 并替换 `T2TNodeConfig` 导入。
- [x] **Step 3:** 删除 `orchestrator.py` 中未使用的 `progress` 变量。
- [x] **Step 4:** 删除 `pipeline_templates/store.py` 中未使用的 `json` 导入。
- [x] **Step 5:** 删除 `tests/test_api.py` 和 `tests/test_t2t_fork_merge.py` 中未使用的导入。
- [x] **Step 6:** 运行 `ruff check .` 和 `pytest -q` → 全部通过。

---

## Phase 1: 工程基础设施

### Task 1.1: 初始化或修复 Git 版本控制

**Files:** `.git/`, `README.md`

**Bug:** 根目录存在 `.git/` 但内容为空，项目无法使用 `git status` 等命令。

- [ ] **Step 1:** 在 `D:\Develop\claude\restudio` 运行 `git init`。
- [ ] **Step 2:** 添加 `.gitignore` 文件，排除 `node_modules/`、`.pytest_cache/`、`.ruff_cache/`、`__pycache__/`、`data/` 等。
- [ ] **Step 3:** 提交初始版本（包含当前可运行的代码）。
- [ ] **Step 4:** 验证 `git status` 返回正常。

### Task 1.2: 清理根目录重复文档

**Files:** `README.md`, `ARCHITECTURE.md`, `CLAUDE.md`, `AGENTS.md`, `TASKS.md`, `align_readme.md`, `asr_readme.md`, `tts_readme.md`, `多语言内容再生工作站_概要与MVP_PRD_最终版.md`（根目录）

**Bug:** 根目录包含旧版文档副本，与 `restudio/` 子项目中的最新版本重复或冲突。

- [ ] **Step 1:** 对比根目录与 `restudio/` 子项目中的同名文档，确认哪个版本更新。
- [ ] **Step 2:** 将根目录旧版文档移动或删除（如果内容已过时）。
- [ ] **Step 3:** 确保项目入口文档（`README.md`）位于根目录且指向 `restudio/` 子项目。
- [ ] **Step 4:** 更新或删除 `package.json`（如果根目录不需要 Node 脚本）。
- [ ] **Step 5:** 运行 `pytest` 和 `ruff` 确保无破坏。

### Task 1.3: 统一两个子项目的 CI/开发脚本

**Files:** `restudio/scripts/dev.sh`, `restudio-model-api/scripts/run_all.sh`

**Bug:** 两个子项目分别管理，缺少统一的本地开发入口。

- [ ] **Step 1:** 在根目录创建 `scripts/`（如果需要），或更新子项目脚本。
- [ ] **Step 2:** 确保 `restudio/scripts/dev.sh` 可以在 Windows 下运行或提供 `.ps1` 版本。
- [ ] **Step 3:** 验证后端启动命令 `uvicorn restudio.main:app --reload` 和 `restudio-model-api` 启动命令都能工作。

---

*** End of File
## Phase 2: MVP 功能补全

### Task 2.1: 实现 glossary extraction 节点配置示例

**Files:** `restudio/src/restudio/contracts/pipeline_template.py`, `restudio/src/restudio/pipeline_templates/store.py`, `restudio/tests/test_orchestrator.py`

**Bug:** 架构已支持 `review=true`，但缺少一个默认的 `id=glossary` T2T 节点配置示例，导致用户无法开箱即用地使用术语提取。

- [ ] **Step 1:** 在 `pipeline_templates/store.py` 中新增一个默认模板（如 `default_subtitle`），包含 `glossary` 节点：
  ```python
  T2TNodeConfig(
      id="glossary",
      provider="llm",
      prompt="提取视频中的高频专有名词和对应译名，返回 JSON 数组...",
      review=True,
      params={"llm_backend": "mock"},
  )
  ```
- [ ] **Step 2:** 在 `/api/pipeline-templates` 中返回该默认模板。
- [ ] **Step 3:** 编写测试验证 glossary 节点触发 `REVIEW_REQUIRED` 事件。

### Task 2.2: 实现 proofreading writeback（被动沉淀）

**Files:** `restudio/src/restudio/api/projects.py`, `restudio/src/restudio/projects/store.py`, `restudio/tests/test_proofread.py`

**Bug:** 校对点修改文本时，没有自动将改动写回术语库。

- [ ] **Step 1:** 在 `api/projects.py` 中增加 `PUT /api/projects/{project_id}/proofread` 端点，接收 `stage`, `segment_id`, `text`, `upsert_glossary` 标志。
- [ ] **Step 2:** 当 `upsert_glossary=True` 且文本改动被确认时，调用 `GlossaryStore.upsert_term` 将源词/译名写入术语库。
- [ ] **Step 3:** 更新 `test_proofread.py` 验证 writeback 行为。

### Task 2.3: 实现 show-notes / highlights / chapter timestamps

**Files:** `restudio/src/restudio/providers/t2x/`, `restudio/tests/`

**Bug:** PRD 中要求的多形态输出（blog/show notes/highlights）已有 blog 和 chapters，但缺少 show-notes 和 highlights 的默认实现。

- [ ] **Step 1:** 新增 `providers/t2x/show_notes.py` 作为 T2X 输出，使用 LLM 将翻译后的文本生成 show notes。
- [ ] **Step 2:** 新增 `providers/t2x/highlights.py` 作为 T2X 输出，生成金句/时间戳。
- [ ] **Step 3:** 在 `registry.py` 注册新 provider。
- [ ] **Step 4:** 编写 smoke 测试，验证新输出能与 subtitle/dubbed_video 并行运行。

### Task 2.4: 实现 emotion passthrough

**Files:** `restudio/src/restudio/providers/t2t/llm.py`, `restudio/src/restudio/providers/t2x/dubbed_video.py`

**Bug:** TASKS.md 中的 Milestone 3 标记 emotion passthrough 未实现。

- [ ] **Step 1:** 确认 `llm.py` 的 `emit_emotion` 参数已生效（测试中已验证）。
- [ ] **Step 2:** 确认 `dubbed_video.py` 已将 `emotion` 传递给 TTS adapter。
- [ ] **Step 3:** 编写集成测试验证端到端 emotion 传递。

### Task 2.5: 完成 multimodal_llm X2T 或标记为 V1+

**Files:** `restudio/src/restudio/providers/x2t/multimodal_llm.py`

**Bug:** 当前为接口 stub，没有实际实现。

- [ ] **Step 1:** 决定 MVP 是否需要实现（根据 PRD 非目标，OCR/多模态可推迟到 V1）。
- [ ] **Step 2:** 如果需要实现，编写基于 OpenAI 兼容接口的多模态转写 provider。
- [ ] **Step 3:** 如果推迟，在文件中明确注释并更新 PRD 非目标。

---

## Phase 3: 真实端到端验证

### Task 3.1: 用真实视频跑通 M1（转写 → 翻译 → 双语字幕）

**Files:** `restudio/src/restudio/providers/x2t/faster_whisper.py`, `restudio/src/restudio/providers/t2t/llm.py`, `restudio/src/restudio/providers/t2x/subtitle.py`

**Bug:** 当前仅在 mock 上验证，真实视频未跑通。

- [ ] **Step 1:** 准备一段 1-2 分钟的真实视频。
- [ ] **Step 2:** 配置 `.env` 中的 LLM 端点（或使用 model-api 的 LLM proxy）。
- [ ] **Step 3:** 运行 faster_whisper → llm → subtitle，检查双语 SRT 质量。
- [ ] **Step 4:** 记录问题并修复（如时间戳漂移、术语未注入、分块错误）。

### Task 3.2: 用真实视频跑通 M3（配音视频）

**Files:** `restudio/src/restudio/providers/t2x/dubbed_video.py`, `restudio/src/restudio/media/timing.py`, `restudio/src/restudio/media/tts.py`

**Bug:** 真实视频配音的 BGM 保留、变速对齐、教学留白未验证。

- [ ] **Step 1:** 准备一段带 BGM 和教学留白的真实视频。
- [ ] **Step 2:** 配置 TTS（本地 CosyVoice 或 remote model-api）。
- [ ] **Step 3:** 运行完整流程，检查配音时长对齐、BGM 保留、停顿保留。
- [ ] **Step 4:** 记录问题并修复。

### Task 3.3: 验证 resume/rerun 在真实流程中可用

**Files:** `restudio/src/restudio/pipeline/orchestrator.py`, `restudio/src/restudio/api/main.py`

- [ ] **Step 1:** 在 X2T 后暂停，修改 transcript，继续。
- [ ] **Step 2:** 单段重跑 T2T，确认不重复转写。
- [ ] **Step 3:** 单段重跑 T2X，确认不重复翻译。

---

## Phase 4: 前端/UI（可选但已有代码）

### Task 4.1: 验证前端可以运行

**Files:** `restudio/frontend/`

- [ ] **Step 1:** 运行 `npm install` 和 `npm run dev`。
- [ ] **Step 2:** 检查前端是否能连接后端 `/health` 和 `/api/providers`。
- [ ] **Step 3:** 修复任何启动错误。

### Task 4.2: 前端支持 fork/merge 配置

**Files:** `restudio/frontend/src/components/PipelineConfig.tsx`

- [ ] **Step 1:** 当 T2T 节点 `provider === 'control'` 时显示 `fork_to` 和 `merge_from` 输入框。
- [ ] **Step 2:** 输入以逗号分隔，解析为 `string[]`。
- [ ] **Step 3:** 在 provider 下拉中加入 `control` 选项。

### Task 4.3: 前端支持校对点

**Files:** `restudio/frontend/src/components/`

- [ ] **Step 1:** 当 WebSocket 返回 `PAUSED` 或 `REVIEW_REQUIRED` 时显示校对面板。
- [ ] **Step 2:** 允许用户修改 segment 文本并提交继续。
- [ ] **Step 3:** 提供"将改动加入术语库"的复选框。

---

## Phase 5: 架构与测试补强

### Task 5.1: 增加 provider 参数校验

**Files:** `restudio/src/restudio/providers/validation.py`（新建）, `restudio/src/restudio/api/projects.py`

- [ ] **Step 1:** 创建 `validate_params` 函数，根据 `param_schema()` 校验未知参数。
- [ ] **Step 2:** 在 `save_config` 和 WS run 入口调用校验。
- [ ] **Step 3:** 编写测试验证未知参数报错。

### Task 5.2: 增强 LLM 适配器测试

**Files:** `restudio/src/restudio/media/llm.py`, `restudio/tests/test_t2t_llm.py`

- [ ] **Step 1:** 测试 `_with_retry` 的重试行为。
- [ ] **Step 2:** 测试 OpenAI 适配器在没有 `tiktoken` 时的回退。
- [ ] **Step 3:** 测试错误提示信息。

### Task 5.3: 清理 faster_whisper 临时目录

**Files:** `restudio/src/restudio/providers/x2t/faster_whisper.py`

- [ ] **Step 1:** 引入上下文管理器 `_x2t_workdir()`。
- [ ] **Step 2:** 在 `transcribe` 中使用。
- [ ] **Step 3:** 编写测试验证临时目录已清理。

### Task 5.4: 补充项目与术语库测试

**Files:** `restudio/tests/`

- [ ] **Step 1:** 为 `GlossaryStore` 编写 CRUD 测试。
- [ ] **Step 2:** 为 `PipelineTemplateStore` 编写测试。
- [ ] **Step 3:** 为 `ProjectStore` 的变体 save/load 编写测试。

---

## 验证矩阵

| 命令 | 预期结果 |
|------|----------|
| `cd restudio && pytest -q` | 60 passed, 6 skipped |
| `cd restudio && ruff check .` | All checks passed |
| `cd restudio-model-api && pytest -q` | 2 passed |
| `cd restudio-model-api && ruff check .` | All checks passed |
| `cd restudio && uvicorn restudio.main:app --reload` | 服务可启动 |
| `cd restudio-model-api && python -m restudio_model_api` | 服务可启动 |

---

## 自检清单

- [ ] 所有高优先级 bug（测试失败、ruff 错误、model-api 语法）已修复。
- [ ] 工程基础设施（Git、文档、脚本）已整理。
- [ ] MVP 功能缺口（glossary extraction、proofreading writeback、show-notes/highlights）有明确任务。
- [ ] 真实端到端验证有明确任务。
- [ ] 前端/UI 任务明确（可选）。
- [ ] 没有使用 "TBD" / "TODO" 占位符。
- [ ] 所有文件路径一致。
- [ ] 尊重设计锁：不改三段拓扑、不破坏 mock spine。

---

## 执行方式选择

**Plan complete and saved to `docs/superpowers/plans/2026-07-11-restudio-mvp-optimization-plan-v2.md`.**

Two execution options:

1. **Subagent-Driven (recommended)** — 每个 Task 拆给一个独立子代理执行，每阶段结束后 review，适合快速并行推进。
2. **Inline Execution** — 在当前会话按 Phase 顺序执行，我可以逐 Task 改代码、跑测试、提交。

Which approach do you prefer?
