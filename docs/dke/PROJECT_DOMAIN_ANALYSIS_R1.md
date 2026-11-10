# restudio — DKE 项目与领域分析 R1：证据化深化

> **SCOPE_CANDIDATE_R1 / NOT_KNOWLEDGE_QUALIFIED**；日期 2026-11-10。研究分支 `dke/domain-scope-r0` 从 `main@a5002fec02a55feddcad90f6122f8da507006534` 创建。保留 [R0](PROJECT_DOMAIN_ANALYSIS_R0.md) 原始领域范围；本文是**可复核的增量细化**，不是独立创建一份同名领域真相。已读真实代码/现有测试文本，但未运行测试或逐行完成整个代码库的扫描。
>
> 主题：**已有内容的专业再生产、目标选择与源内容保真**。此处说的是项目含有哪些 DKE 知识候选，而非产品是否已交付成功，更不是所有专业知识的真实性证明。

## 一、候选知识领域/子领域/边界

| 领域 Context | 具体知识、关系、过程 | 领域所有者与外部边界 |
| --- | --- | --- |
| 已有内容理解 | SourceX/Transcript/Segment/ContentIR/信息完整性 | Restudio 来源内容工作域 |
| 目标与受众选择 | HumanIntent/TargetXSpecification/用途/受众/语言 | Restudio 负责转化目标，非专业翻译事实 |
| X2T-T2T-T2X 转化 | 抽取/语义处理/再输出/结果映射 | Restudio 负责内容路径，YISHU/Audio/Formula 分别负责能力 |
| 评审/演化 | Case→Pattern→Rule、专业复核、信息损失 | 真实专业审稿是质量权威 |

**Element 原则**：上表 Context 是知识范围入口，不自动映射为一个 Element、函数或 Package。全局约束需要明确 owner 与反例；1 个 Claim 不对应 1 个 Element。资料冲突时保存状态及来源，不凭 LLM 置信度抢夺行业权威。

## 二、证据来源（精确输入与阅读边界）

| 类别 | 来源 | Blob / 状态 | 当前能证明 |
| --- | --- | --- | --- |
| 主要代码 | [`restudio/src/restudio/vnext/target_design.py`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/src/restudio/vnext/target_design.py) | `520b36ccd7eb18b28c0a186ecf97ad46f40229a5` | 该提交的实现/业务契约 |
| 对应测试 | [`restudio/tests/test_vnext.py`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/tests/test_vnext.py) | `2258db12580eb8740cd8a91e26795b10a10356a9` | 已定义的断言、负例；**未在本轮执行** |
| 产品文档 | [`restudio/docs/vnext/PRD_vNext_FROZEN.md`](https://github.com/kaicreator-mm/restudio/blob/a5002fec02a55feddcad90f6122f8da507006534/restudio/docs/vnext/PRD_vNext_FROZEN.md) | 完整 Blob 待 SC01 对齐 | 项目规定的期望，不等于外部专业事实 |

本分支 R1 中只引用源数据，不复制凭据、用户信息或受限制的第三方内容。一个引用来源的文件路径若将来变化，必须重新绑定新的精确 Git Blob 并记录原来的历史结论。

## 三、待抽取的结构化知识候选（不是已晋升知识）

| 编号 | 可验证的具体候选 | 来源类别 | 线索 | 必须能识别的失败/反例 |
| --- | --- | --- | --- | --- |
| R-01 | 不能根据缅甸受众国籍直接推断目标语言 | PROJECT_POLICY | target_design.py / test_vnext.py | 输入'缅甸技师培训'而直接固定 my-MM |
| R-02 | 目标目标必须有用途、受众、要求和待确认值；可推荐不同介质 | IMPLEMENTATION_BEHAVIOR | proposals_for + TargetXSpecification | 不确认语言仍导出本地化最终视频 |
| R-03 | ContentIR ↔ Transcript 结构 roundtrip 可保持文本内容 | IMPLEMENTATION_BEHAVIOR | test_content_ir_roundtrip_is_lossless | 语义/时间片段缺失后仍标记无损 |
| R-04 | 内容最终专业质量可以由单一自动分数证明 | EXTERNAL_DOMAIN_CLAIM_CANDIDATE | PRD 规定专业评审 | 出现技术错误但流水线全绿 |

知识候选后续需要 `id`、`source SHA + locator`、`kind`、`predicate/subject/object`、`applicability`、`review status`、`evidence/contradiction`、`scope owner`、`consumer impact`。以上 PROJECT_POLICY / IMPLEMENTATION_BEHAVIOR / EVIDENCE_STATUS / EXTERNAL_DOMAIN_CLAIM_CANDIDATE 是候选性质标签，**不是 DKE 已批准的规范 enum**，避免另造正式 schema。

## 四、Competency Questions 与负面测试

| CQ | 需要回答 | 核心反例/拒绝条件 |
| --- | --- | --- |
| CQ1 | 现有 Source X 的哪些片段支持目标输出中的哪个结论？ | 技术原句被误改而无来源血缘 |
| CQ2 | 缺少目标语言、目标受众或用途时哪些操作必须要求明确确认？ | 国籍或媒体类型推断语言 |

每个 CQ 应在产生图谱后逐个证明它由正确 Scope 中的 source/claim/relation 回答；全局聚合引用完备不等于本 Scope 的 CQ 真正可答。来源缺失、修订、适用范围不符必须 UNKNOWN 或 STALE，不给虚假的 SUCCEEDED。

## 五、可并行继续做的两个实事

1. 扫描 SourceX/ContentIR、TargetSpec、Review 及测试中的片段溯源/丢失负例。
2. 选择有版权许可的维修培训源材料，设计两个不同目标内容进行受众和保真盲评。

本轮的深度边界：**单条代表性源码 + 一条真实测试源码 + 相关 PRD/README 入口**；尚未完成所有核心模块目录逐文件抽取、外部可靠性调查、模型/人工独立审核、知识冲突裁决、跨版本消费者归因。不能因文件读回成功宣称 DKE Conformance PASS。

`DOMAIN_SCOPE_CANDIDATE=YES`；`FULL_CORPUS=NOT_BUILT`；`SCHEMA_ADOPTED=NO`；`ELEMENT_FREEZE=NO`；`SAP_QUALIFIED=NO`；`DIS_PACKAGE=NOT_GENERATED`。

## 六、统一协调入口

DKE 证据/验证方法仍以 [domain-forge #209](https://github.com/kaicreator-mm/domain-forge/issues/209) 作为唯一主索引。未来正式知识生产需先建立源有效期、外部权威映射、知识候选资格及失效反例；不得与原项目的业务 Product/L1 决策混并。