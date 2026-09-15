# 前端 (frontend)

本地 Web UI（React + Vite + Tailwind + TypeScript）。三段配置手风琴（非节点编辑器）、
术语表、WS 实时进度、校对面板、运行队列（D1）、音色资产库（D2）。

> 源码: `restudio/frontend/src/` · 后端契约见 [api.md](api.md)、[contracts.md](contracts.md)

## 技术栈 / 命令

```bash
cd frontend
npm install
npm run dev      # vite 开发服（代理 /api、/ws 到 :8000）
npm run build    # tsc -b && vite build  ← 类型检查 + 打包
npm run lint     # oxlint
```

栈：react 19、vite、tailwindcss v4、typescript、oxlint。

## 结构

```
src/
  main.tsx                  # 入口，挂 <RunProvider><App/>
  App.tsx                   # 顶层布局：页签导航（Projects/Pipeline/Queue/Voices/模板们）
  types.ts                  # 与后端对齐的 TS 类型（PipelineConfig/ProgressEvent/...）
  api/                      # REST client（fetch 封装，统一前缀 /api）
    client.ts  index.ts
    projects.ts  glossary.ts  providers.ts
    pipelineTemplates.ts  glossaryTemplates.ts
    runs.ts  voices.ts      # 运行注册/队列（D1）与音色资产（D2）
  context/
    RunContext.tsx          # 运行状态机 + WebSocket 管理（useReducer）
  components/
    ProjectList.tsx  CreateProjectDialog.tsx
    PipelineConfig.tsx      # 三段配置表单（从 /api/providers 的 param_schema 渲染）
    PipelineTemplateList/Editor.tsx
    GlossaryEditor.tsx  GlossaryTemplateList.tsx
    RunPanel.tsx            # 运行控制（Run/Resume/Cancel）+ 进度 + 产物状态
    ProofreadPanel.tsx      # X2T/T2T 校对：编辑段、术语回写、质量评分、搜索/多选
    QueueView.tsx           # 全局运行队列（D1）
    VoiceAssetList.tsx      # 音色资产 CRUD（D2）
    ArtifactList.tsx
  utils/  constants.ts  format.ts
```

## RunContext — 运行状态机（核心）

`useReducer` 管理运行状态，`useRef` 持有 WebSocket。动作：

```
CONNECT / RESUME   → 重置状态, running=true（RESUME 保留 currentStage）
EVENT(event)       → 累积 events; 依 event.type 更新:
                     run_info → 握手消息，记 runId（不进事件日志）
                     stage_start → currentStage; t2x 开始时把所有 output 置 running
                     paused / review_required → paused=true + pausedStage
                     output_ready / error(node_id) → outputs[format]={ready|error,...}
                     done / cancelled / error(无 node_id) → running=false（终态）
DISCONNECT(error?) → running=false；**保留** events/outputs/paused ——
                     socket 关闭不代表运行结束（B3：服务端在流结束时主动关闭，
                     paused 运行也会关），重连 attach 后状态依旧可见
CLEAR              → 回 initialState
```

方法：`connect(config)`（新跑）、`resume(config)`（resume_past_pause=true）、
`rerun(config, startStage)`（先 POST /rerun 再以 start_stage 走 WS）、
`attach(projectId)`（发 `{attach}` 订阅已有 active/paused 运行：回放日志 + 实时事件，B3）、
`cancel(projectId)`（POST `/api/projects/{id}/cancel`，`cancelled` 事件经 WS 到达）、
`clear()`。

WS 消息：`{config, resume_past_pause, start_stage?}` 或 `{attach: project_id}` 发往
`/ws/run`，先收 `run_info`，再逐条收 `ProgressEvent`。

**自动重连**：App 加载项目详情时，若项目状态为 `running`/`paused`，自动
`attach(project_id)`——刷新页面/切换项目后能接上仍在跑（或暂停中）的运行（B3）。

## 组件要点

- **PipelineConfig**：从 `GET /api/providers` 的 `schemas` 按选中 provider 的
  `param_schema()` 渲染字段（config 跟随实现）；`prompt` 类型渲染文本域。组装出
  `PipelineConfig` 交给 RunContext。
- **RunPanel**：Run / Continue past pause / **Cancel**（运行中或暂停时可见，调
  `cancel(project_id)`）+ 单段重跑按钮 + 事件日志。**D7 LLM 用量行**：把各 t2t
  节点 `stage_done` 事件里的 `data.stats` 求和，显示
  `Σ N calls · total tok (in / out)`。
- **ProofreadPanel**：校对 `pausedStage` 的 Transcript。编辑段 → `PUT .../segments`
  批量保存；"+ Add to glossary" → `upsertTerm`（被动累积）；搜索过滤 + 多选。
  - **质量评分徽章（C2）**：读 `meta.quality_score.overall`（quality_judge 节点），
    按分数着色（<3 红、<4 琥珀、≥4 绿），tooltip 列出 fidelity/fluency/
    term_consistency 子分与 `quality_issues`；"Lowest score first" 开关把低分段
    排到最前（未评分段保持原序在后）。
  - **长度溢出徽章（D6）**：`meta.length_overflow` 存在时显示 ⏱ 及
    `est_ms/slot_ms` 百分比，tooltip 说明超出时间槽。
  - **hooks 全部在组件顶部无条件调用**（`useMemo` 的派生值先于提前 return），遵守
    React hooks 规则。
- **QueueView（Queue 页签，D1）**：轮询 `GET /api/queue` + `GET /api/runs`（2s），
  展示唯一活动运行 + FIFO 排队 + 最近运行历史（状态徽章着色）；每行可取消
  （`POST /api/runs/{run_id}/cancel`）、点项目跳转。
- **VoiceAssetList（Voices 页签，D2）**：音色资产完整 CRUD 表单
  （id/name/language/description/ref_audio_path/ref_text），列表 + 内联创建/编辑。
  页面提示用法：把 T2X 输出的 `voice_id` 参数设为某个资产 id 即自动套用。
- **GlossaryEditor**：术语 CRUD（`glossaryTemplates` API），元数据 dirty 跟踪。

## 与后端的类型对齐

`types.ts` 手写镜像后端契约：`PipelineConfig`（含 `fork_to`/`merge_from`/`variant`）、
`ProgressEvent`（type 含 `cancelled` 与握手用的 `run_info`；
type/stage/node_id/fraction/run_id/data）、`SegmentData`/`TranscriptData`、
`WSStartMessage` / `WSAttachMessage` 等。改后端契约时同步改这里。

api 模块：`projects.ts`（含 `cancelProjectRun`）、`glossary.ts`、`glossaryTemplates.ts`、
`providers.ts`、`runs.ts`（`listRuns`/`getQueue`/`cancelRun`）、`voices.ts`
（`listVoices`/`createVoice`/`updateVoice`/`deleteVoice`）。
`pipelineTemplates.ts` 的 BASE 是 `/pipeline-templates`——client 统一前缀 `/api`，
与后端路由 `/api/pipeline-templates` 对齐（B5）。

## 文件

| 文件 | 内容 |
|------|------|
| `src/context/RunContext.tsx` | 运行状态机 + WS（connect/resume/rerun/attach/cancel） |
| `src/components/PipelineConfig.tsx` | 三段配置表单 |
| `src/components/RunPanel.tsx` | 运行控制 + 取消 + LLM 用量汇总 |
| `src/components/ProofreadPanel.tsx` | 校对面板（评分徽章/低分优先/长度溢出） |
| `src/components/QueueView.tsx` | 运行队列页签（D1） |
| `src/components/VoiceAssetList.tsx` | 音色资产页签（D2） |
| `src/api/*.ts` | REST client |
| `src/types.ts` | 契约类型镜像 |
