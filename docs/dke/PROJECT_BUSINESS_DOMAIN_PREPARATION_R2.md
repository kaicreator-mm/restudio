# restudio — Five-stage business/domain preparation R2

> 2026-11-10 · [devkit Issue #5](https://github.com/kaicreator-mm/devkit/issues/5) · **BOUNDED BUSINESS MODEL CANDIDATE / NOT DKE QUALIFIED**. 现有 [R0](PROJECT_DOMAIN_ANALYSIS_R0.md) 与 [R1](https://github.com/kaicreator-mm/restudio/blob/1e6f4a88d7b0b346702255ee9419ae4b5a5e080b/docs/dke/PROJECT_DOMAIN_ANALYSIS_R1.md) 保留。固定来源 `a5002fec02a55feddcad90f6122f8da507006534`。完整跟踪路径/Blob 索引 [SOURCE_PATH_INVENTORY_R2.json](https://github.com/kaicreator-mm/restudio/blob/fe44f37d3cc9c229bbf3191a14518dd81c4102ac/docs/dke/SOURCE_PATH_INVENTORY_R2.json) 只是完整路径枚举，不是语义审计。

## G1 Project Intent / 项目目标

帮助已有内容的权利人把现成视频/音频/文档转换为面向新受众和用途的交付物，同时可追踪来源、信息损失和人工修正。

**主体/职责**：内容权利人／目标受众与目标确认人／Restudio 内容转换协调器／YISHU/Audio/Formula 专业能力／专业内容审稿者。

**完成的业务含义**：有明确目标、前提、来源、审核与交付/恢复事件；未经真实用户或专业评价不得把流程执行成功推断为用户价值/业务效果成功。非目标为大而全平台重写、无源世界知识、DKE 直接替代 Product、创造没有来源的业务权威。

## G2 Business System / 完整业务体系候选

### 目标驱动端到端流程
1. 上传/关联授权的 SourceX 并提取结构化 Transcript、片段和内容结构
2. 明确 TargetX 目标介质、受众、用途、语言和未确认限制
3. 按 X2T→T2T→T2X 将源内容映射到中间表示并生成目标
4. 调用外部专业翻译/音频/设计能力，不拥有外部领域事实
5. 验证结构 roundtrip、源忠实度、术语和时间对齐、专业审稿
6. 发布版本化产物与变更映射；错漏通过 Case/Pattern/Rule 审核修正

### 业务对象与生命周期
- SourceX/Transcript/Segment/ContentIR 及可追踪来源时间范围
- HumanIntent/TargetXSpecification/UnknownOptions 目标确认
- TransformStep/Mapping/LanguageContext 过程与责任
- QualityReview/InformationLoss/Correction 专业反馈
- TargetArtifact/Lineage/Revision 可见交付及可撤销性

### 不成功/反例路径（应作为 Failure Recovery 输入）
- 根据用户国籍自行决定输出缅语，而未询问明确语言需求
- 中间表示丢失片段但声称完全无损或可追溯
- 自动转换 pipeline 完成便宣称所有专业术语及听感/视觉质量正确

该模型覆盖主要业务路径但不是‘所有业务文件已逐项核对’；G2 验收仍需以冻结 Product、业务源码、测试、真实异常案例逐项审查，检查隐含审批、角色转换及恢复语义。

## G3 Domain System / 领域体系候选

以下为已记录 R1 Context 的工作底稿，**当前没有相应 Element/Package 冻结资格**。额外的跨域事实所有权约束：Restudio 拥有 Source→Target 目标和转换血缘；外部领域专业生成能力继续由 YISHU/Formula/Audio 所有；用户和专业审稿对源内容准确性有裁定权。

## 一、候选知识领域/子领域/边界

| 领域 Context | 具体知识、关系、过程 | 领域所有者与外部边界 |
| --- | --- | --- |
| 已有内容理解 | SourceX/Transcript/Segment/ContentIR/信息完整性 | Restudio 来源内容工作域 |
| 目标与受众选择 | HumanIntent/TargetXSpecification/用途/受众/语言 | Restudio 负责转化目标，非专业翻译事实 |
| X2T-T2T-T2X 转化 | 抽取/语义处理/再输出/结果映射 | Restudio 负责内容路径，YISHU/Audio/Formula 分别负责能力 |
| 评审/演化 | Case→Pattern→Rule、专业复核、信息损失 | 真实专业审稿是质量权威 |

**Element 原则**：上表 Context 是知识范围入口，不自动映射为一个 Element、函数或 Package。全局约束需要明确 owner 与反例；1 个 Claim 不对应 1 个 Element。资料冲突时保存状态及来源，不凭 LLM 置信度抢夺行业权威。

## G4 Knowledge Scope / 应纳知识范围

将这些项目规则/实现行为/外部 Claim 拆开：

## 三、待抽取的结构化知识候选（不是已晋升知识）

| 编号 | 可验证的具体候选 | 来源类别 | 线索 | 必须能识别的失败/反例 |
| --- | --- | --- | --- | --- |
| R-01 | 不能根据缅甸受众国籍直接推断目标语言 | PROJECT_POLICY | target_design.py / test_vnext.py | 输入'缅甸技师培训'而直接固定 my-MM |
| R-02 | 目标目标必须有用途、受众、要求和待确认值；可推荐不同介质 | IMPLEMENTATION_BEHAVIOR | proposals_for + TargetXSpecification | 不确认语言仍导出本地化最终视频 |
| R-03 | ContentIR ↔ Transcript 结构 roundtrip 可保持文本内容 | IMPLEMENTATION_BEHAVIOR | test_content_ir_roundtrip_is_lossless | 语义/时间片段缺失后仍标记无损 |
| R-04 | 内容最终专业质量可以由单一自动分数证明 | EXTERNAL_DOMAIN_CLAIM_CANDIDATE | PRD 规定专业评审 | 出现技术错误但流水线全绿 |

知识候选后续需要 `id`、`source SHA + locator`、`kind`、`predicate/subject/object`、`applicability`、`review status`、`evidence/contradiction`、`scope owner`、`consumer impact`。以上 PROJECT_POLICY / IMPLEMENTATION_BEHAVIOR / EVIDENCE_STATUS / EXTERNAL_DOMAIN_CLAIM_CANDIDATE 是候选性质标签，**不是 DKE 已批准的规范 enum**，避免另造正式 schema。

DKE 输入应区分 `PROJECT_POLICY`、`IMPLEMENTATION_BEHAVIOR`、`EXTERNAL_DOMAIN_CLAIM_CANDIDATE`、`OBSERVED_CASE`、`LLM_CANDIDATE`。凡因变量/测试套件/框架存在的工程事实，仅可保留为实现行为，不可直接推广为行业科学或商业效果规律。所有 Claim 需要 repo、commit、blob、locator、owner、applicability、validity window、counterexamples、license 和 review status。

## G5 Extraction Readiness / 版本化准备清单

### SC01/SC02 Source & Authority
- 固定研究源 `a5002fec02a55feddcad90f6122f8da507006534`；完整 Git tracked blob 路径、分类与 hash 见 [R2 清单](https://github.com/kaicreator-mm/restudio/blob/fe44f37d3cc9c229bbf3191a14518dd81c4102ac/docs/dke/SOURCE_PATH_INVENTORY_R2.json)。清单的分类是机器路径启发式，不证明这个文件对业务知识有贡献；需要人工筛出‘相关业务源’并验证许可。
- 业务现行版本、权威 PRD/Issue/Tag 与产品代码之间仍要做完整 currentness 校准。静态 source SHA 只有锁定，绝不代表没有新的有效版本。
- R1 已定位一处业务源码与第二个测试/源码见证，属于 `BOUNDED_SOURCE_READ`，不是本轮测试执行证据。相关原始路径/Blob 与 Claim 见 [R1](https://github.com/kaicreator-mm/restudio/blob/1e6f4a88d7b0b346702255ee9419ae4b5a5e080b/docs/dke/PROJECT_DOMAIN_ANALYSIS_R1.md)。

### SC03 文档—代码—测试有界核查

**当前已知的具体对应关系**：R1 通过 target_design.py 与 test_vnext.py 的真实代码/测试文本支撑‘目标语言不可猜’和转换契约；未运行真实多媒体全链。

目前结果只可标 `BOUNDED_TEXT_SUPPORT`。完整 `DOC_CODE_TEST_MATRIX` 尚未运行，必须逐相关源区分 `MATCH / DOC_ONLY / CODE_ONLY / CONFLICT / EXTERNAL_ORACLE_REQUIRED`，测试源码里写有断言不等于测试通过。

### SC04 最小知识与 CQ 验证包
1. 给出‘缅甸技师培训视频’，目标语言是否必然为缅语？
2. ContentIR→Transcript roundtrip 的文字无损是否保证专业时序/含义无损？
3. 上游源文件补入一个关键步骤后，下游哪几个 TargetX 应标记 stale？

按每条 CQ 创建有来源的正例、反例、过期、源冲突、错误所有权与 `UNKNOWN`，必须由真正独立的语义 Oracle 判断；不能用一次模型自答替代专业评价。先形成 3–5 个 Claim + 一条真实跨 Context Relation + 2–3 CQ 的有限切片，再交 [domain-forge #209](https://github.com/kaicreator-mm/domain-forge/issues/209) 做可证伪实验。

### SC05 仍未关闭的条件

完整合法来源、专业语义评审、媒体转换真实样本、含失败案例的 E2E 收据尚未完成。

**门禁**：`G1=STRUCTURED_CANDIDATE`，`G2=BUSINESS_MODEL_CANDIDATE`，`G3=CONTEXT_CANDIDATE`，`G4=KNOWLEDGE_SCOPE_CANDIDATE`，`G5=PATHS_ENUMERATED_ONLY`；`EXTRACTION_READY=NO`；`INDEPENDENT_ORACLE=NOT_RUN`；`SAP_QUALIFIED=NO`；`ELEMENT_FREEZE=NO`；`DIS_PACKAGE=NOT_GENERATED`。

**推进规则**：本项目 DKE 分支是业务事实输入；devkit #5 只汇总 exact-SHA 与阶段判定，domain-forge #209 独立承载正式提取/资格/演化收据。后续更新 G1..G5 必须源先行地核查实际冲突与反例，不能以 R2 文档存在就打勾。
