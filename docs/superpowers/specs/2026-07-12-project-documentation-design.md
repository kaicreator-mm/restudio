# 设计文档：restudio 项目文档体系

**日期**: 2026-07-12
**状态**: 已批准

## 目标

为 restudio 项目创建完整的多文件文档结构，帮助开发者快速了解项目、定位代码、理解关键点。

## 文档结构

```
docs/
├── index.md              # 项目总览、核心概念、模块索引
├── quick-start.md        # 快速上手（安装/运行/测试）
├── architecture.md        # 架构详解（已有）
│
├── modules/
│   ├── contracts.md      # 数据契约（Segment, Transcript, PipelineConfig）
│   ├── interfaces.md     # Provider 协议（X2T, T2T, T2X）
│   ├── pipeline.md       # 编排器（Orchestrator 流程）
│   ├── providers.md      # 所有 Provider（x2t/t2t/t2x 各实现）
│   ├── glossary.md       # Glossary 质量基础设施
│   ├── projects.md       # 项目持久化（SQLite + 恢复）
│   └── api.md            # REST API + WebSocket 接口
│
└── key-points.md         # 开发关键点速查
```

## 每个模块文档内容

- **模块职责**：这个模块做什么
- **核心结构**：关键类/函数及其关系
- **关键代码**：核心逻辑片段
- **依赖关系**：依赖谁、被谁依赖
- **扩展点**：如何新增 Provider/输出格式

## 维护机制（3 重保障）

### A. CLAUDE.md 约束

在 `CLAUDE.md` 中添加文档维护规则，要求代码修改后同步更新对应文档。

### B. Commit Hook 提示

建议在 git commit 前检查是否需要更新文档。

### C. Code Review 检查

Review 时验证文档是否同步。

## 实现状态

- [x] 创建 `docs/` 目录结构
- [x] 创建 `docs/index.md`
- [x] 创建 `docs/quick-start.md`
- [x] 创建 `docs/modules/contracts.md`
- [x] 创建 `docs/modules/interfaces.md`
- [x] 创建 `docs/modules/pipeline.md`
- [x] 创建 `docs/modules/providers.md`
- [x] 创建 `docs/modules/glossary.md`
- [x] 创建 `docs/modules/projects.md`
- [x] 创建 `docs/modules/api.md`
- [x] 创建 `docs/key-points.md`
- [x] 更新 `CLAUDE.md` 添加维护约束
- [ ] 提交到 git

## 决策记录

1. **文档格式**: 多文件结构，模块化组织
2. **维护方式**: CLAUDE.md 约束 + commit hook 提示 + code review 检查
