# restudio — 项目分析与 DKE 领域范围 R0

> **SCOPE_CANDIDATE / DOC_CODE_SAMPLED / NOT_SEMANTICALLY_QUALIFIED**  
> 2026-11-10；研究分支 `dke/domain-scope-r0`；基线 `main@a5002fec02a55feddcad90f6122f8da507006534`（不可变快照）。  
> 本文件用于知识范围调查，不修改已有产品范围、正式权威、版本、业务数据或运行时；不表示已完成独立语义资格、Element Freeze、Graph 或 Package。当前证据是代表性文档和单份领域源码抽样，尚非全仓审计。

## 一、项目与使用边界

- **项目定位**：已有内容的专业再生产与跨媒介转换。
- **主要用户**：课程、访谈、技术视频、播客等现有内容持有人与内容制作团队。
- **关键业务旅程**：已有 Source X → 结构/语义理解 → 人机协作选择目标 → Target X Specification → X2T/T2T/T2X → 校验、人工复核、交付。
- **产品版本/资料权威提醒**：vNext Product PRD 已冻结，当前仓库 README 为 v0.2.0。三段编译架构属于产品设计，不意味着每种媒介的质量已获真实验证。
- **主要模块与业务证据位置**：
- restudio/src/restudio/vnext/target_design.py（目标建议/人类意图抽取）
- restudio/src/restudio/vnext/harness.py（内容转换 Harness）
- restudio/src/restudio/contracts/（内容/目标的稳定契约）
- restudio/src/restudio/pipeline/（X2T、T2T、T2X 执行）
- restudio-model-api/（可选模型服务，不拥有内容语义）

## 二、涉及领域、子领域和职责

### 1. 来源内容理解
媒体来源、章节/片段、时间线、主旨、专业术语、来源忠实性。

候选 DKE 责任范围只描述知识对象、关系、适用性和可验证的 CQ；不要因为源码存在一个包/函数就直接生成同名 Element。

### 2. 目标内容设计
受众、目的、目标载体、表达密度、语言与使用情境，HumanIntent 到 TargetXSpec 的条件。

候选 DKE 责任范围只描述知识对象、关系、适用性和可验证的 CQ；不要因为源码存在一个包/函数就直接生成同名 Element。

### 3. 转换方法与信息保持
源内容的抽取/解释/重组/再表达，语义保真与允许的精简/扩展。

候选 DKE 责任范围只描述知识对象、关系、适用性和可验证的 CQ；不要因为源码存在一个包/函数就直接生成同名 Element。

### 4. 生产质量与人工协作
制作实践、审稿/纠错、目标达成标准、案例→方法→规则晋升边界。

候选 DKE 责任范围只描述知识对象、关系、适用性和可验证的 CQ；不要因为源码存在一个包/函数就直接生成同名 Element。

## 三、建议纳入的知识资产

- Concept：SourceX、SemanticContentIR、HumanIntent、TargetX、TargetSpecification、Audience、SourceSegment、ProfessionalReview。
- Relation：源段支持哪个下游段；选择的目标为何适用；语言/术语转换适用于何种专业语境。
- Rule/Practice：仅显式目标语言才能确认本地化；不能根据国籍猜语言；技术细节删改必须受目标要求限制。
- Case：从专业教程生成缅语培训片/操作卡、信息损失反例、人工修订与上下游失败。

所有知识候选必须保留 `sourceRepo` / `sourceSha` / `sourcePath` / `sourceLocator` / `kind` / `applicability` / `confidenceOrQualification` / `evidence` / `unknownOrConflict` / `derivation` / `reviewDecision`。`PROJECT_POLICY`、`IMPLEMENTATION_BEHAVIOR`、`EXTERNAL_DOMAIN_CLAIM`、`OBSERVED_CASE`、`MODEL_DERIVED` 是**不同来源类型**，不能只因测试存在就自动晋升知识为真实的行业事实。

## 四、明确排除与外部知识权限

- 不把 ASR、TTS、FFmpeg、模型封装当作领域知识；专业语言译法应引用 YISHU，音频修复引用 Audio Platform，视觉制作引用 Formula。
- 不创建通用 Agent/DAG 领域；X2T→T2T→T2X 是当前应用固定流程，不是所有内容产业的自然定律。
- 不能将自动建议评分当成真实用户偏好或收益证明。

## 五、现有资料清单与源码钉住

- [`README.md`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/README.md)
- [`restudio/docs/vnext/PRD_vNext_FROZEN.md`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/docs/vnext/PRD_vNext_FROZEN.md)
- [`restudio/src/restudio/vnext/target_design.py`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/src/restudio/vnext/target_design.py)
- [`restudio/src/restudio/vnext/harness.py`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/src/restudio/vnext/harness.py)
- [`restudio/src/restudio/contracts`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/src/restudio/contracts)
- [`restudio/src/restudio/pipeline`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/src/restudio/pipeline)

**本轮真正抽样的领域源码**：[`restudio/src/restudio/vnext/target_design.py`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/src/restudio/vnext/target_design.py)，Git Blob `520b36ccd7eb18b28c0a186ecf97ad46f40229a5`。其余路径用于后续资料清点与文档-代码一致性审计，**没有声明已逐个读取该目录全部文件**。

### 可能复用/共享的领域关系

- Forge：业务商业事实归 Forge，Restudio 仅拥有从已有内容到目标内容的再生产决策。
- YISHU/Audio/Formula：专业能力可按消费契约使用，不重建它们的领域事实。

## 六、可证伪的领域问题（Competency Questions）

1. **CQ-01** 给定课程片段和具体培训受众，如何证明选中的目标形式具有用途及源内容依据？
2. **CQ-02** 目标语言是用户明确选择还是模型猜测？若未确认应如何保持 UNKNOWN？
3. **CQ-03** 哪些信息可以精简，哪些技术细节必须保留？
4. **CQ-04** 输入内容更新后，下游哪些章节/翻译/评审结果需要重做？

对每个 CQ：准备源码/外部源正例、缺失证据、例外、错误版本、冲突来源及错误 Element 归属的反例；保持 UNKNOWN，不允许推断成 SUCCEEDED。

## 七、未确认事项

- 内容 IR 与真实输入样本的完整溯源映射尚未做全仓巡检。
- 应通过独立专业审稿比较原文与目标产物，而非只验证流水线结构。

后续 DKE：**SC01** 枚举权威版本与全业务源文件；**SC02** 术语与知识分类；**SC03** 对照源码实现与测试并标记 MATCH/DOC_ONLY/CODE_ONLY/CONFLICT；**SC04** 独立来源/专业 Oracle；**SC05** 对比 Context/Global/Recursive 等 Element 拆分并检验全局约束；**SC06** 增量变更与影响传播；**SC07** 再决定下游 DIS 消费适配。本阶段未执行上述全量任务。

`FULL_CODEBASE_REVIEW=NOT_RUN`；`CANONICAL_KG=NOT_BUILT`；`SAP_QUALIFIED=NO`；`DOMAIN_ELEMENT_FREEZE=NO`；`PACKAGE_GENERATION=NOT_RUN`。

**协作事实源**：研究输入留在本仓库；跨项目 DKE Demo 与经验汇总遵循 [domain-forge #209](https://github.com/kaicreator-mm/domain-forge/issues/209)，产品/领域 Blueprint 方案见 [#207](https://github.com/kaicreator-mm/domain-forge/issues/207)，不得创造第二份竞争性规范真相。
