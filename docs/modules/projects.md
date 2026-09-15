# 项目持久化 (projects)

让流水线**可恢复、可单段重跑、可暂停**的持久层。存当前状态，不存版本史（F6 / 非目标）。

> 源码: `src/restudio/projects/`（`store.py` + `db.py`）

## 存储选型（重要）

- **项目数据 = JSON 文件**，存于 `{data_dir}/projects/{project_id}/`。
  项目元数据、各阶段结果、产物索引、运行日志都是盘上 JSON，便于手动查看/调试。
  原子写入（写临时文件再 rename）。**项目不用 SQLite。**
- **Glossary、pipeline 模板与音色资产 = SQLite**（`{data_dir}/restudio.db`，见
  `db.py`、[glossary.md](glossary.md) 与 [voices.md](voices.md)）。`voices` 表：
  `id, name, description, language, ref_audio_path, ref_text, created_at, updated_at`。

每个项目目录：

```
{data_dir}/projects/{project_id}/
  project.json       # { id, name, status, created_at, config }
  stage_x2t.json     # X2T 输出（单 Transcript 或 {variant: Transcript} 容器）
  stage_t2t.json     # T2T 输出（支持多变体容器）
  artifacts.json     # { format: { path, created_at } }
  run_log.json       # { events: [...] } 上一次运行的事件快照
```

## ProjectStore

```python
class ProjectStore:
    def __init__(self, conn=None, root: Path | None = None): ...
    # conn 仅为向后兼容而接受（忽略）；root 缺省 settings.projects_dir

    # 项目
    def create(self, project_id, name, config=None) -> None
    def get_project(self, project_id) -> dict            # 元数据 dict（无 → KeyError）
    def delete_project(self, project_id) -> None         # 删整个目录
    def save_config(self, project_id, config) -> None
    def get_config(self, project_id) -> PipelineConfig | None
    def update_status(self, project_id, status) -> None  # created/running/paused/completed/failed/cancelled
    def list_projects(self) -> list[dict]                # 按 created_at 倒序
    def workdir(self, project_id) -> str                 # 确保目录存在并返回路径

    # 阶段结果（resume / 单段重跑）
    def save_stage(self, project_id, stage, model)                 # 兼容：存为 {"default": model}
    def load_stage(self, project_id, stage, model_cls)             # 取 default/单变体
    def save_stage_variants(self, project_id, stage, variants)     # {name: Transcript}
    def load_stage_variants(self, project_id, stage, model_cls)    # → dict[str, T]
    def has_stage(self, project_id, stage) -> bool
    def update_segment(self, project_id, stage, segment_id, text=None, meta=None) -> Transcript

    # 产物
    def save_artifact(self, project_id, fmt, path) -> None
    def list_artifacts(self, project_id) -> dict[str, str]         # {format: path}
    def list_artifact_meta(self, project_id) -> dict[str, dict]    # {format: {path, created_at}}

    # 运行日志
    def save_run_log(self, project_id, events) -> None
    def load_run_log(self, project_id) -> list[dict]
```

**状态流转**（由 orchestrator 写入 `update_status()`）：`created` →（开始运行）
`running` →（X2T 后暂停 / T2T review）`paused` →（恢复并完成）`completed`；
运行被取消 → `cancelled`；异常 → `failed`。前端选中 `running`/`paused` 的项目时
会自动 attach 到其运行（见 [frontend.md](frontend.md)）。

## 变体持久化（T2T fork/merge）

一个阶段可存多个 Transcript **变体**（fork 后每个目标语言一份）。存成单个容器 JSON
`{variant_name: Transcript}`，resume 与单段重跑透明工作。`load_stage()` 向后兼容：
读 default/单变体；旧格式（直接是单个 model）自动包成 `{"default": ...}`。

## 恢复机制

```python
# orchestrator._auto_resume_point()
if not has_stage(x2t): return Stage.X2T
if not has_stage(t2t): return Stage.T2T
return Stage.T2X
```

单段重跑：`POST /api/projects/{id}/rerun {stage}` 校验上游输出存在，返回 `start_stage`，
客户端再以该 `start_stage` 走 `/ws/run`。

## 设计原则

1. **阶段分离**：每段完成立即落盘。
2. **只存恢复/重跑所需状态**，不存完整版本史（V1）。
3. **JSON 文件**，可手动查看/调试；原子写防半截文件。
4. **工作目录隔离**：每项目独立目录；T2X 输出再分 `{format}` 子目录。

## 文件

| 文件 | 内容 |
|------|------|
| `projects/store.py` | ProjectStore（JSON 文件） |
| `projects/db.py` | SQLite 连接 + schema + 轻量迁移（glossary/模板/voices 用） |
| `api/projects.py` | REST 路由 |
