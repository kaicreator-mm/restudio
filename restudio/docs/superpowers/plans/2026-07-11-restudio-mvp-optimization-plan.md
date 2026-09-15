 # restudio MVP 修复与优化计划
 
 > **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans
 > **说明：** 本计划覆盖后端编排、provider、前端 UI 三个紧密耦合的子系统，合并为按阶段执行的单一计划，避免任务间产生不可集成的中间状态。
 
 **Goal:** 修复当前 MVP 中会阻塞真实用户的 bug，补齐关键技术债务与交互缺口，让 X2T→T2T→T2X 管线在本地-first 场景下稳定、可测试、可交付。
 
 **Architecture:** 在已有的三段式架构与 provider registry 上补洞：先修复会导致崩溃/阻塞的高优先级 bug，再增强后端可靠性（重试、清理、校验），最后补齐前端本地体验（文件选择、状态持久化、fork/merge UI）。所有改动不触碰设计锁：不改三段拓扑、不强制对称、不破坏 mock spine。
 
 **Tech Stack:** Python 3.11+/Pydantic v2/FastAPI/asyncio, React 19/TypeScript/Tailwind CSS/Vite, pytest。
 
 ---
 
 ## 文件结构总览
 
 | 文件 | 当前职责 | 本次改动范围 |
 |------|----------|--------------|
 | `restudio/src/restudio/providers/t2x/dubbed_video.py` | 配音视频 T2X | 修复 `_build_ass` 未定义 `variant` bug；优化 reference 音频提取 |
 | `restudio/src/restudio/pipeline/orchestrator.py` | 管线编排 | 修复 review 节点不真正暂停；更新项目状态生命周期；优化进度桥接 |
 | `restudio/src/restudio/projects/store.py` | 项目持久化 | 增加 `update_status` / 原子状态更新 |
 | `restudio/src/restudio/config.py` | 应用配置 | 使用平台用户目录作为默认 `data_dir` |
 | `restudio/src/restudio/media/llm.py` | LLM 适配器 | 增加重试机制 |
 | `restudio/src/restudio/providers/t2t/llm.py` | LLM T2T provider | 使用 tokenizer 估算分块 |
 | `restudio/src/restudio/providers/x2t/faster_whisper.py` | X2T provider | 清理临时目录 |
 | `restudio/src/restudio/api/projects.py` | REST API | 校验输入文件存在性；同步项目状态 |
 | `restudio/frontend/src/context/RunContext.tsx` | 运行上下文 | WebSocket URL 可配置；断线重连 |
 | `restudio/frontend/src/components/App.tsx` | 主应用 | 增加文件选择器；加载持久化 artifacts |
 | `restudio/frontend/src/components/PipelineConfig.tsx` | 管线配置 | 增加 `fork_to` / `merge_from` 字段 |
 | `restudio/tests/` | 测试 | 补充新行为测试 |
 
 ---
 
 ## Phase 0: 脊椎健康（Bug 修复 + 测试可运行）
 
 ### Task 1: 修复 `dubbed_video` ASS 字幕中的未定义 `variant` 变量
 
 **Files:**
 - Modify: `restudio/src/restudio/providers/t2x/dubbed_video.py`
 - Test: `restudio/tests/test_dubbed_video.py`
 
 **Bug:** `_build_ass` 静态方法引用 `variant`，但该变量未定义；当 `burn_ass=True` 时会抛出 `NameError`。
 
 - [ ] **Step 1: 在 `test_dubbed_video.py` 增加复现测试**
 
 ```python
 def test_build_ass_uses_variant(tmp_path):
     from restudio.providers.t2x.dubbed_video import DubbedVideoT2X
     from restudio.contracts.segment import Segment, SourceKind, Transcript
 
     transcript = Transcript(
         source_kind=SourceKind.VIDEO,
         segments=[
             Segment(id="s0", text="hello", start_ms=0, end_ms=1000, meta={"source_text": "你好"}),
         ],
     )
     path = DubbedVideoT2X._build_ass(transcript, str(tmp_path), variant="zh-CN")
     assert os.path.exists(path)
 ```
 
 - [ ] **Step 2: 运行测试确认失败**：`cd restudio && python -m pytest tests/test_dubbed_video.py::test_build_ass_uses_variant -v` → Expected `NameError`。
 - [ ] **Step 3: 修改 `_build_ass` 签名并传递 variant**
 
 ```python
 @staticmethod
 def _build_ass(transcript: Transcript, workdir: str, variant: str | None = None) -> str:
     ...
     text = seg.variant_text(variant).replace("\n", "\\N")
 ```
 
 - [ ] **Step 4: 更新 `generate` 调用点**：`ass_path = self._build_ass(transcript, workdir, variant=variant)`
 - [ ] **Step 5: 运行测试确认通过**：`cd restudio && python -m pytest tests/test_dubbed_video.py -v`
 - [ ] **Step 6: Commit**：`git add ... && git commit -m "fix(t2x): pass variant into ASS builder to avoid NameError"`
 
 ---
 
 ### Task 2: 修复 T2T `review` 节点不真正暂停
 
 **Files:**
 - Modify: `restudio/src/restudio/pipeline/orchestrator.py`
 - Test: `restudio/tests/test_orchestrator.py`
 
 **Bug:** `review` 节点仅发出 `REVIEW_REQUIRED`，编排器继续执行后续节点。
 
 - [ ] **Step 1: 编写失败测试**
 
 ```python
 @pytest.mark.asyncio
 async def test_review_node_pauses_pipeline(orch, stores, collector):
     projects, _ = stores
     projects.create("review_pause", "demo")
     cfg = make_config("review_pause", pause=False)
     cfg.t2t.insert(0, T2TNodeConfig(
         id="glossary", provider="llm", prompt="extract terms", review=True, params={"llm_backend": "mock"}
     ))
     await orch.run(cfg, collector)
     assert any(e.type == EventType.REVIEW_REQUIRED for e in collector.events)
     assert not any(e.type == EventType.DONE for e in collector.events)
     assert projects.get_project("review_pause")["status"] == "paused"
 ```
 
 - [ ] **Step 2: 运行测试确认失败**：`python -m pytest tests/test_orchestrator.py::test_review_node_pauses_pipeline -v`
 - [ ] **Step 3: 在 `_run_t2t` 中让 review 节点返回**
 
 ```python
 if node.review:
     await self.projects.update_status(config.project_id, "paused")
     await emit(ProgressEvent(
         type=EventType.REVIEW_REQUIRED, stage=Stage.T2T, node_id=node.id,
         message=f"Node '{node.id}' requests review ({len(variants)} variants).",
     ))
     return variants
 ```
 
 - [ ] **Step 4: 在 `run()` 中处理 review 返回**
 
 ```python
 if run_from <= order.index(Stage.T2T):
     t2t_variants = await self._run_t2t(config, transcript, emit)
     if t2t_variants is None:
         return
     self.projects.save_stage_variants(config.project_id, Stage.T2T.value, t2t_variants)
 ```
 
 - [ ] **Step 5: 运行测试确认通过**：`python -m pytest tests/test_orchestrator.py -v`
 - [ ] **Step 6: Commit**
 
 ---
 
 ### Task 3: 让测试脊椎可运行
 
 **Files:** `restudio/pyproject.toml`, `restudio/tests/`
 
 - [ ] **Step 1: 安装开发依赖**：`cd restudio && python -m pip install -e ".[dev]"`
 - [ ] **Step 2: 运行完整测试套件**：`cd restudio && python -m pytest -q --tb=short` → Expected all PASS。
 - [ ] **Step 3: 修复任何因此次环境变化暴露的导入错误**
 - [ ] **Step 4: Commit**
 
 ---
 
 ## Phase 1: 后端可靠性
 
 ### Task 4: 校验输入文件存在性
 
 **Files:** `restudio/src/restudio/api/projects.py`, `restudio/src/restudio/pipeline/orchestrator.py`
 
 - [ ] **Step 1: 在 `create_project` 中校验**
 
 ```python
 import os
 from fastapi import HTTPException
 if body.input_path and not os.path.exists(body.input_path):
     raise HTTPException(status_code=400, detail=f"Input path does not exist: {body.input_path}")
 ```
 
 - [ ] **Step 2: 在 `orchestrator.run` 开头校验**
 - [ ] **Step 3: 补充测试**：`test_create_project_rejects_missing_input`
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 5: 给 LLM 调用加指数退避重试
 
 **Files:** `restudio/src/restudio/media/llm.py`, `restudio/tests/test_t2t_llm.py`
 
 - [ ] **Step 1: 新增 `_with_retry` 工具函数**
 
 ```python
 import time, random
 def _with_retry(fn, max_retries=3, base_delay=1.0):
     last_exc = None
     for attempt in range(max_retries):
         try:
             return fn()
         except Exception as exc:
             last_exc = exc
             if attempt == max_retries - 1:
                 raise
             time.sleep(base_delay * (2 ** attempt) + random.random())
 ```
 
 - [ ] **Step 2: 在 `OpenAIAdapter.chat` 中包装请求**
 - [ ] **Step 3: 测试重试行为**
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 6: 清理 X2T 临时目录
 
 **Files:** `restudio/src/restudio/providers/x2t/faster_whisper.py`
 
 - [ ] **Step 1: 引入上下文管理器**
 
 ```python
 import tempfile, shutil
 from contextlib import contextmanager
 
 @contextmanager
 def _x2t_workdir():
     d = tempfile.mkdtemp(prefix="restudio_x2t_")
     try:
         yield d
     finally:
         shutil.rmtree(d, ignore_errors=True)
 ```
 
 - [ ] **Step 2: 在 `transcribe` 中使用 `with _x2t_workdir() as workdir:`**
 - [ ] **Step 3: 测试临时目录已清理**
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 7: T2T 分块使用 tokenizer 估算
 
 **Files:** `restudio/src/restudio/providers/t2t/llm.py`, `restudio/tests/test_t2t_llm.py`
 
 - [ ] **Step 1: 新增 `_estimate_tokens` 函数**
 
 ```python
 def _estimate_tokens(text: str, model: str | None = None) -> int:
     try:
         import tiktoken
         enc = tiktoken.encoding_for_model(model or "gpt-3.5-turbo")
         return len(enc.encode(text))
     except Exception:
         return max(len(text) // 3, 1)
 ```
 
 - [ ] **Step 2: 在 `_chunk_segments` 中调用 `_estimate_tokens(seg.text, model)`**
 - [ ] **Step 3: 在 `pyproject.toml` 的 `dev` 或 `llm` 可选依赖中加入 `tiktoken`**
 - [ ] **Step 4: 测试中文场景分块更准确**
 - [ ] **Step 5: Commit**
 
 ---
 
 ### Task 8: 优化进度桥接
 
 **Files:** `restudio/src/restudio/pipeline/orchestrator.py`
 
 - [ ] **Step 1: 替换 `asyncio.run_coroutine_threadsafe(...).result(timeout=0)`**
 
 ```python
 def _bridge(emit, stage, node_id=None):
     loop = asyncio.get_running_loop()
     def progress(message, fraction):
         try:
             loop.call_soon_threadsafe(
                 lambda: asyncio.create_task(
                     emit(ProgressEvent(...))
                 )
             )
         except Exception:
             pass
     return progress
 ```
 
 - [ ] **Step 2: 运行测试确认进度事件仍正确**
 - [ ] **Step 3: Commit**
 
 ---
 
 ## Phase 2: 项目状态与前端体验
 
 ### Task 9: 引入项目状态生命周期
 
 **Files:** `restudio/src/restudio/projects/store.py`, `restudio/src/restudio/pipeline/orchestrator.py`
 
 - [ ] **Step 1: 在 `ProjectStore` 增加 `update_status`**
 
 ```python
 def update_status(self, project_id: str, status: str) -> None:
     data = self._read_project(project_id)
     data["status"] = status
     data["updated_at"] = datetime.now().isoformat()
     _atomic_write_json(self._project_json_path(project_id), data)
 ```
 
 - [ ] **Step 2: 在 `orchestrator.run` 中设置 `running`/`paused`/`completed`/`failed`**
 - [ ] **Step 3: 测试状态流转**
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 10: 前端 WebSocket URL 可配置
 
 **Files:** `restudio/frontend/src/context/RunContext.tsx`, `restudio/frontend/.env.example`
 
 - [ ] **Step 1: 从环境变量或 `window.location` 推导 URL**
 
 ```typescript
 const WS_URL = import.meta.env.VITE_WS_URL || (() => {
   const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
   return `${proto}//${window.location.host}/ws/run`
 })()
 ```
 
 - [ ] **Step 2: 创建 WebSocket 时使用 `WS_URL`**
 - [ ] **Step 3: 新增 `.env.example` 并更新 `README.md` 前端启动说明**
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 11: 前端增加文件选择器
 
 **Files:** `restudio/frontend/src/components/App.tsx`
 
 - [ ] **Step 1: 在 Input 区块增加 `<input type="file" accept="video/*,audio/*">`**
 - [ ] **Step 2: 选择文件后更新 `config.input.path`**
 - [ ] **Step 3: 说明当前仅支持绝对路径或 Tauri/electron 环境**
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 12: 前端加载持久化 artifacts
 
 **Files:** `restudio/frontend/src/components/App.tsx`, `restudio/frontend/src/api.ts`
 
 - [ ] **Step 1: 在 `getProjectStatus` 接口中读取 `artifacts` 和 `status`**
 - [ ] **Step 2: 选中项目时加载持久化 artifacts 并传给 `ArtifactList`**
 - [ ] **Step 3: Commit**
 
 ---
 
 ### Task 13: 管线配置 UI 支持 fork/merge
 
 **Files:** `restudio/frontend/src/components/PipelineConfig.tsx`
 
 - [ ] **Step 1: 当 T2T 节点 `provider === 'control'` 时显示 `fork_to` 和 `merge_from` 输入框**
 - [ ] **Step 2: 输入以逗号分隔，解析为 `string[]`**
 - [ ] **Step 3: 在 provider 下拉中加入 `control` 选项**
 - [ ] **Step 4: Commit**
 
 ---
 
 ## Phase 3: 架构与测试补强
 
 ### Task 14: 使用平台用户目录作为默认 data_dir
 
 **Files:** `restudio/src/restudio/config.py`
 
 - [ ] **Step 1: 引入 `platformdirs`**
 
 ```python
 import platformdirs
 def _default_data_dir() -> Path:
     return Path(platformdirs.user_data_dir(appname="restudio", appauthor=False))
 ```
 
 - [ ] **Step 2: 将 `data_dir` 默认值改为 `Field(default_factory=_default_data_dir)`**
 - [ ] **Step 3: 在 `pyproject.toml` 中加入 `platformdirs` 依赖**
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 15: 后端校验 provider params 是否符合 schema
 
 **Files:** `restudio/src/restudio/providers/validation.py`（新建），`restudio/src/restudio/api/projects.py`
 
 - [ ] **Step 1: 创建 `validate_params` 函数**
 
 ```python
 from restudio.providers import registry
 def validate_params(provider_id: str, stage: str, params: dict) -> None:
     getter = {"x2t": registry.get_x2t, "t2t": registry.get_t2t, "t2x": registry.get_t2x}[stage]
     schema = getter(provider_id).param_schema()
     allowed = {s.name for s in schema}
     for key in params:
         if key not in allowed:
             raise ValueError(f"Unknown param '{key}' for {stage}/{provider_id}")
 ```
 
 - [ ] **Step 2: 在 `save_config` 和 WS run 入口调用校验**
 - [ ] **Step 3: 测试未知参数报错**
 - [ ] **Step 4: Commit**
 
 ---
 
 ### Task 16: 补充关键测试覆盖
 
 **Files:** `restudio/tests/`
 
 - [ ] **Step 1: 为 `GlossaryStore` 写 CRUD 测试**
 - [ ] **Step 2: 为 `PipelineTemplateStore` 写测试**
 - [ ] **Step 3: 为 `blog_llm` 和 `chapters` T2X 写 smoke 测试**
 - [ ] **Step 4: 为 `ProjectStore` 变体 save/load 写测试**
 - [ ] **Step 5: Commit**
 
 ---
 
 ## 自检清单
 
 - [ ] 所有高优先级 bug（variant 未定义、review 不暂停、测试不可运行）都有对应任务和测试。
 - [ ] 没有使用 "TBD" / "TODO" 占位符；每步都有代码或命令。
 - [ ] 文件路径在整个计划中保持一致。
 - [ ] 所有任务都尊重设计锁：不改三段拓扑、不破坏 mock spine。
 - [ ] 用户输入校验、重试、清理、状态生命周期等关键可靠性能力被覆盖。
 
 ## 执行方式选择
 
 **Plan complete and saved to `docs/superpowers/plans/2026-07-11-restudio-mvp-optimization-plan.md`.**
 
 Two execution options:
 
 1. **Subagent-Driven (recommended)** — 每个 Task 拆给一个独立子代理执行，每阶段结束后 review，适合快速并行推进。
 2. **Inline Execution** — 在当前会话按 Phase 顺序执行，我可以逐 Task 改代码、跑测试、提交。
 
 Which approach do you prefer?
