# 编排器 (pipeline)

流水线主干。管理 X2T → T2T → T2X 三阶段执行、fork/merge 控制流、暂停/恢复/单段重跑、
T2X 并行扇出、进度事件，以及运行生命周期（队列/取消/断线重连，RunManager）。

> 源码: `src/restudio/pipeline/`（`orchestrator.py` + `run_manager.py` + `events.py`）

## 设计锁

- **阶段分离，不焊死**：x2t → 持久化 → t2t → 持久化 → t2x。每段输出落盘，支持崩溃恢复、
  单段重跑、人工暂停。不合并成一个直线函数。
- **段间载荷是 Transcript**（文本 + 可选结构化元数据）。
- **T2T 是控制流链**：有序节点可含 fork/merge，产生/合并命名变体；变体段内并行。
- **T2X 是并行扇出**：独立输出并发执行，一个失败不中止其他。
- **改配置不改拓扑**：orchestrator 只读 config，请求无法改三段形状。

Provider 可能是重型/同步（模型推理）。用 `asyncio.to_thread` 跑，保持 WebSocket 响应。

## 执行流程

```
Orchestrator.run(config, emit, start_stage=None, resume_past_pause=False, cancel_event=None)
    │
    ├─ X2T   registry.get_x2t(provider).transcribe(..., workdir=<项目 workdir>/x2t) → Transcript
    │        projects.save_stage(x2t, transcript)
    │        pause_after_x2t and not resume_past_pause → update_status("paused"), 发 PAUSED, return
    │
    ├─ T2T   for node in config.enabled_t2t():   # 顺序 = 执行顺序；每节点前查 cancel_event
    │          merge_from → _merge_variants()
    │          fork_to    → _fork_variants() (provider=='control' 则 continue)
    │          else       → 对所有当前变体 asyncio.gather 并行 provider.process()
    │          node.review → update_status("paused"), 发 REVIEW_REQUIRED, return (暂停)
    │        projects.save_stage_variants(t2t, variants)
    │
    └─ T2X   对每个 enabled 输出: 选变体 → 独立子工作目录 → asyncio.to_thread(generate)
             asyncio.gather 并行；单输出异常 → 发 ERROR 事件, 不影响其他
```

## 关键方法

### run()

```python
async def run(
    self, config: PipelineConfig, emit: EmitFn = _noop, *,
    start_stage: Stage | None = None,          # 指定则从该段开始(单段重跑 F6.3)
    resume_past_pause: bool = False,           # 继续通过 X2T 后的人工暂停
    cancel_event: threading.Event | None = None,  # 协作式取消 (B3)
) -> None
```

- `start_stage=None` → `_auto_resume_point()` 从第一个无保存输出的阶段继续（F6.2）。
- `cancel_event`（B3）：协作式取消，在阶段边界与每个 T2T 节点前检查；**不会**打断
  正在进行的 provider 推理，运行在下一个边界抛 `RunCancelled` 停止。
- 整个 run 包在 try/except/finally：出错 `update_status(failed)` + 发 ERROR + re-raise；
  `RunCancelled` → `update_status(cancelled)` + 发 CANCELLED + re-raise；
  finally 一律 `save_run_log`。
- 暂停（X2T 后的 `pause_after_x2t` 或 review 节点）时调 `update_status(pid, "paused")`，
  供 UI / `RunManager.attach` 找到暂停点。
- X2T 前校验：非 mock provider 且输入路径不存在 → `FileNotFoundError`。
- X2T 在**项目持有的持久工作目录** `<project workdir>/x2t` 中运行并传给 provider（A1）：
  分离出的伴奏等中间产物留在这里，供下游（T2X BGM 重混）读取，provider 不得清理。

### _run_t2t()

返回 `dict[str, Transcript] | None`。`None` 表示因 review 暂停。
变体字典以 `"default"` 起；fork 复制并打 `_variant` 标记；每个节点执行前先查
`cancel_event`（B3 取消边界）；每个节点对所有当前变体并行执行 `provider.process()`；
review 节点 `update_status("paused")` + 发事件后返回 None。
每个节点的 STAGE_DONE 事件带 `data={"stats": ...}`（D7）：`_aggregate_llm_stats()`
把各变体 `meta["_stats_llm"]`（LLM 适配器累计的 token 用量）按数值键求和——fork 分支
各跑各的 LLM 调用，节点成本是所有变体之和；无变体记录用量时（mock 主干）不带 stats。

### _run_t2x()

每个输出：按 `out_cfg.variant`（缺省 default）选 Transcript（variant 缺失但全局只有一个
变体时直接用那一个）；`target_lang`/`variant` 注入 params；分配独立子工作目录
（`{workdir}/{format}`）防并行兄弟互踩文件；`asyncio.to_thread(provider.generate, ...)`；
成功 `save_artifact` + 发 OUTPUT_READY。

**音色资产解析（D2）**：`params["voice_id"]` 存在且注入了 `voices` 库
（`Orchestrator(projects, glossaries, voices=None)`，可选）时，把资产解析为
`params["_voice_ref_audio"]` / `params["_voice_ref_text"]` 注入，TTS provider 直接用已存
音色而非临时克隆；资产找不到则发 WARNING 并回退 provider 默认。

### _fork_variants() / _merge_variants()

```python
_fork_variants(variants, ["my","th"], node_id)
# 每个现有变体复制 N 份，打 _variant/_fork_from；单源时返回 {name: copy}

_merge_variants(variants, ["my","th"], node_id)
# 缺变体 → KeyError；以第一个变体为基，逐段校验 id 对齐(不齐 → ValueError)，
# 各变体文本经 Segment.set_variant_text 存入 meta["text_<variant>"]，返回 {"default": base}
```

### _auto_resume_point()

```python
if not has_stage(x2t): return Stage.X2T
if not has_stage(t2t): return Stage.T2T
return Stage.T2X
```

## 运行生命周期 — RunManager (run_manager.py, B3+D1)

Orchestrator 仍是引擎；RunManager 在外面包一层运行生命周期：run 作为 asyncio task 执行，
**与 WebSocket 解耦**（客户端断线不停 run）；每个 run 保留完整事件日志，后到的订阅者可
重放。注册表与队列纯内存（持久化是 V1）。

```python
class RunCancelled(Exception)   # cancel_event 被置时由 orchestrator 在边界抛出

class RunStatus(str, Enum): QUEUED | RUNNING | PAUSED | COMPLETED | FAILED | CANCELLED

@dataclass
class Run:
    run_id: str
    project_id: str
    status: RunStatus = QUEUED
    log: list[ProgressEvent]              # 完整事件日志（重放用）
    cancel_event: threading.Event         # 协作式取消信号
    task: asyncio.Task | None
    _subscribers: set                     # 订阅队列（私有）
```

`RunManager(orchestrator)`（duck-typed，避免循环 import）：

- `start(config, *, start_stage=None, resume_past_pause=False) -> Run`
  - 同一项目已有 running/queued 的 run → `RuntimeError` 拒绝并发启动；
  - **全局 FIFO 批处理队列（D1）**：全局同时至多一个 run 在跑（长媒体任务抢同一份
    CPU/GPU，串行化胜过让 N 个项目拖垮机器），其余排队；
  - 执行结束按结果落 status（COMPLETED / CANCELLED / FAILED），`_pump()` 腾出执行槽
    启动队列里下一个；`_gc()` 把注册表限制在 200 条（先丢最旧的终态 run）。
- `attach(project_id) -> Run | None`：该项目最近一个仍相关的 run（running/paused）。
  completed 会顶掉更早的 paused（暂停点已被越过）；failed/cancelled 不顶（暂停点仍是
  恢复点）。
- `cancel(run_id) -> bool`：queued → 直接撤销；paused → 直接标记 cancelled（其协程已
  返回）；running → `cancel_event.set()`，orchestrator 在下一边界观察到。
  `cancel_project(project_id)` 按项目找 run 再取消。
- `list_runs()`：全部 run，新者在前（UI 队列视图）；`queue_state()`：`{"active", "queued"}`。
- `events(run)` 异步迭代器：先把已记录的 `log` **重放**给晚到的订阅者，再转实时流；
  重放与订阅之间没有 await，事件循环内原子完成——不漏不重。收到
  DONE/ERROR/CANCELLED/PAUSED/REVIEW_REQUIRED 之一即结束流。

已暂停 run 的协程已经返回：“恢复”总是一个**新** run（`start(resume_past_pause=True)`）；
对 paused run `attach`/`events` 只是重放日志，让重连客户端看到停在哪。

## 事件系统 (events.py)

```python
class Stage(str, Enum): X2T | T2T | T2X
class EventType(str, Enum):
    STAGE_START | PROGRESS | STAGE_DONE | PAUSED | REVIEW_REQUIRED
    | OUTPUT_READY | DONE | ERROR | CANCELLED   # CANCELLED: 用户取消了运行 (B3)

class ProgressEvent(BaseModel):
    type: EventType
    stage: Stage | None = None
    node_id: str | None = None   # t2t 节点 id 或 t2x format
    message: str = ""
    fraction: float = 0.0        # 当前工作单元内 0.0~1.0
    data: dict[str, Any] = {}    # 如 {"artifact": path} / {"stats": ...} / 错误详情
```

`_bridge(emit, stage, node_id)` 把同步 Provider 的 `ProgressFn(str, float)` 适配到异步
emit 通道（`loop.call_soon_threadsafe` + `create_task`）；桥接异常只 `logger.warning`
记录（不静默吞掉），保证模型线程不崩。

## 文件

| 文件 | 内容 |
|------|------|
| `pipeline/orchestrator.py` | Orchestrator 主类 + `_bridge` + `_aggregate_llm_stats` |
| `pipeline/run_manager.py` | RunCancelled, RunStatus, Run, RunManager（队列/取消/重连, B3+D1） |
| `pipeline/events.py` | Stage, EventType, ProgressEvent |
