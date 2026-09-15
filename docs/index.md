# restudio 文档索引

## 项目概述

**restudio** — 本地优先的多语言内容再生成工作站。

- **输入**：一个长视频（YouTube 深度视频、课程、编程教程）
- **输出**：配音视频 + 双语字幕 + 可发布的博客/展示笔记
- **核心**：固定的 **X2T → T2T → T2X** 流水线架构

## 架构图

```
X2T (media → text)         T2T (text → text)          T2X (text → media)
multimodal convergence      serial node chain           parallel fan-out
many sources → one text     clean → glossary → translate one hub → N outputs
            │                        │                          │
            └── persist ────────────┴── persist ─────────────┘
```

## 模块索引

| 模块 | 文件 | 职责 |
|------|------|------|
| [快速上手](quick-start.md) | `quick-start.md` | 安装、运行、测试 |
| [数据契约](modules/contracts.md) | `contracts/` | Segment, Transcript, PipelineConfig |
| [Provider 协议](modules/interfaces.md) | `interfaces/` | X2T, T2T, T2X 接口定义 |
| [编排器](modules/pipeline.md) | `pipeline/` | Orchestrator 流水线编排 |
| [Provider 实现](modules/providers.md) | `providers/` | 各阶段具体实现 |
| [媒体抽象层](modules/media.md) | `media/` | ASR/分离/VAD/说话人/变速/TTS/LLM 可换后端 |
| [Glossary](modules/glossary.md) | `glossary/` | 术语表质量基础设施 |
| [音色资产](modules/voices.md) | `voices/` | 可复用声音克隆参考（D2） |
| [项目持久化](modules/projects.md) | `projects/` | JSON 状态持久化（resume/rerun） |
| [API](modules/api.md) | `api/` + `main.py` | REST + WebSocket 接口 |
| [前端](modules/frontend.md) | `frontend/` | React Web UI + 运行状态机 |

## 开发关键点

详见 [key-points.md](key-points.md)

## 设计约束

- 三个阶段固定串行，不做 DAG/节点图编辑器
- 配置跟随实现（Provider 声明参数 Schema）
- 重依赖懒加载，不在模块加载时导入
- 阶段间用 Text 传输，时间戳可选
