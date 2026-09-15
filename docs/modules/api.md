# API (api + main)

REST（CRUD + glossary + provider 发现 + 运行注册/队列 + 音色资产）+ WebSocket
（流水线进度推送，F9.3）。

> 源码: `src/restudio/main.py`（入口 + `/ws/run`）· `src/restudio/api/`（路由模块）

基础 URL: `http://localhost:8000`

## 应用结构

```python
# main.py
app = FastAPI(title="restudio")
app.add_middleware(CORSMiddleware, allow_origins=[settings.ui_origin, "http://localhost:1420"])
app.include_router(projects.router)            # /api/projects/* + /api/providers + /api/schema/pipeline
app.include_router(glossary.router)            # /api/glossary/*
app.include_router(pipeline_templates.router)  # /api/pipeline-templates/*
app.include_router(runs.router)                # /api/runs + /api/queue
app.include_router(voices.router)              # /api/voices/*

@app.get("/health")            # {"ok": True, "service": "restudio"}
@app.websocket("/ws/run")      # 流水线运行 + 事件流
```

共享单例（orchestrator / run_manager / projects / glossaries / pipeline_templates /
voices）在 `deps.py`。其中 `orchestrator = Orchestrator(projects, glossaries, voices)`，
`run_manager = RunManager(orchestrator)`——运行生命周期（队列/取消/重连，B3/D1）
由 RunManager 拥有，orchestrator 只是引擎。

## REST 端点

### Provider 发现 / Schema

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/providers` | `{providers: {x2t,t2t,t2x}, schemas: {stage: {pid: [ParamSpec]}}}` — UI 按 param_schema 渲染表单 |
| GET | `/api/schema/pipeline` | PipelineConfig 的 JSON Schema（自动表单用） |

### Projects

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/projects` | 创建项目；可从 pipeline/glossary 模板快照配置 |
| GET | `/api/projects` | 列出项目 |
| GET | `/api/projects/{id}` | 项目详情（meta + config + artifacts） |
| DELETE | `/api/projects/{id}` | 删除项目 |
| GET | `/api/projects/{id}/status` | 运行状态：已完成阶段、当前阶段、产物 |
| PUT | `/api/projects/{id}/config` | 保存配置 |
| GET | `/api/projects/{id}/stage/{stage}` | 取某阶段 Transcript（校对 UI 用） |
| PUT | `/api/projects/{id}/stage/{stage}/segments` | 批量更新 segments（校对） |
| PUT | `/api/projects/{id}/stage/{stage}/segment/{seg_id}` | 改单段 + 可选术语回写 |
| GET | `/api/projects/{id}/artifacts` | 产物元数据 |
| GET | `/api/projects/{id}/artifacts/{format}/download` | 下载单个产物（含路径安全校验） |
| GET | `/api/projects/{id}/export` | 全部产物打包 zip |
| GET | `/api/projects/{id}/run-log` | 上次运行的事件日志 |
| GET | `/api/projects/{id}/glossary-terms` | 项目关联的术语表 |
| POST | `/api/projects/{id}/rerun` | 申请单段重跑，返回 `start_stage`（再走 /ws/run） |
| POST | `/api/projects/{id}/cancel` | 取消该项目的活动运行（running/paused，含排队中的）；无活动运行 → 404 |

### Runs / 队列（B3 / D1）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/runs` | `{runs: [{run_id, project_id, status}, ...]}` — 运行注册表，最新在前 |
| GET | `/api/queue` | `{active: {run_id,...}\|null, queued: [...]}` — 批处理队列：唯一活动运行 + FIFO 排队中的运行 |
| POST | `/api/runs/{run_id}/cancel` | 按 run_id 取消：排队中直接移除、paused 直接标记、running 在下一边界停；未知/已结束 → 404 |

运行状态（`RunStatus`）：`queued` / `running` / `paused` / `completed` / `failed` /
`cancelled`。注册表与队列在内存中（持久化是 V1）。

### Glossaries

注意前缀是 **`/api/glossary`**（单数）。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET/POST | `/api/glossary` | 列出 / 创建（创建 body 用 `glossary_id`） |
| GET/PUT/DELETE | `/api/glossary/{id}` | 详情（含 terms）/ 更新元数据 / 删除 |
| PUT | `/api/glossary/{id}/term` | 增/改术语（upsert）；body `{source, target, target_lang}`，`''` = 语言无关 |
| DELETE | `/api/glossary/{id}/term/{source}?target_lang=` | 删术语 |

### Voices（音色资产，D2）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/voices` | `{voices: [...]}`，按 updated_at 倒序 |
| POST | `/api/voices` | 创建；body `{id?, name, description, language, ref_audio_path, ref_text}` |
| GET | `/api/voices/{voice_id}` | `{voice: {...}}`；不存在 → 404 |
| PUT | `/api/voices/{voice_id}` | 更新（id 以路径为准，保留 created_at）；不存在 → 404 |
| DELETE | `/api/voices/{voice_id}` | 删除（幂等）→ `{ok: true}` |

校验规则：创建必须带 `id`（缺 → 400）；id 重复 → **409**；`ref_audio_path` 必须
在磁盘上存在（否则 400）。详见 [voices.md](voices.md)。

### Pipeline 模板

`/api/pipeline-templates/*` — 模板的 CRUD（存 SQLite `pipeline_templates` 表），
创建项目时快照成项目配置，模板后续改动不影响已建项目。创建重复 id → 409。
前端客户端以 `/api` + `/pipeline-templates` 访问这组路由（B5）。

## WebSocket `/ws/run`

**运行归 RunManager 所有，WebSocket 只是订阅（B3）**：客户端要么发起新运行并订阅，
要么 attach 到已有运行。**断开连接只退订，不取消运行**——运行在服务端继续，
客户端可重连 attach，回放错过的事件日志。

**入站**（一条 JSON，二选一）：

```json
{ "config": { "...PipelineConfig..." },
  "start_stage": "x2t|t2t|t2x" | null,
  "resume_past_pause": false }
```

或

```json
{ "attach": "<project_id>" }
```

`attach` 订阅该项目**仍在关注期内**的运行（running 或 paused）：先回放其已记录的
事件日志，再转实时事件。无活动运行 → 回一条 `error` 消息。项目已有活动/排队运行
时再发 `config` 启动 → 同样回 `error`（并发启动被拒绝）。

**出站**：先回一条握手消息，然后是流式 `ProgressEvent`（`model_dump`）：

```json
{ "type": "run_info", "run_id": "run_3", "status": "running" }
```

事件类型：

| 类型 | 说明 |
|------|------|
| `stage_start` / `stage_done` | 阶段开始/完成（t2t 节点的 `stage_done` 可带 `data.stats` = LLM 用量，D7） |
| `progress` | 细粒度进度（含 fraction 0~1） |
| `paused` | X2T 后人工校对暂停 |
| `review_required` | T2T 节点请求人工确认 |
| `output_ready` | 某 T2X 产物就绪（data.artifact） |
| `error` | 错误（data 含 error_type/traceback/provider） |
| `done` | 流水线完成 |
| `cancelled` | 运行被用户取消（B3） |

`done` / `error` / `cancelled` / `paused` / `review_required` 都会**结束订阅流**
（paused 时运行协程已返回，"继续"是一次带 `resume_past_pause` 的新运行）。

异常会先以 `{"type":"error","message":...}` 发给客户端再关闭连接。

## 文件

| 文件 | 内容 |
|------|------|
| `main.py` | FastAPI 入口、CORS、路由注册、`/health`、`/ws/run` |
| `deps.py` | 共享单例（orchestrator/run_manager/stores，含 voices） |
| `api/projects.py` | 项目 + provider + schema + cancel 路由 |
| `api/glossary.py` | glossary 路由（前缀 `/api/glossary`） |
| `api/pipeline_templates.py` | 模板路由 |
| `api/runs.py` | 运行注册表 / 队列 / 按 run_id 取消（B3/D1） |
| `api/voices.py` | 音色资产 CRUD（D2） |
