# Restudio PRD vNext — Frozen Summary

**Status:** FROZEN  
**Date:** 2026-09-13  
**Scope:** Product-definition freeze before L2 architecture implementation planning  
**Baseline:** Current Restudio v0.1 codebase; X2T → T2T → T2X fixed pipeline retained

---

## 1. Core Job To Be Done

> **“我已经有一份有价值的内容。我知道它还能发挥更多价值，但不一定完全知道应该把它做成什么、怎样做，以及怎样保证质量。帮我和 AI 一起确定最合适的下游产物，并专业地把它们生产出来。”**

Restudio starts from an existing valuable content asset, not from a blank prompt.

The user's target may range from fully specified to only a vague idea. Restudio must adapt the amount of analysis, recommendation, structuring and automation to the user's certainty level rather than forcing either a fully manual workflow or a fully autonomous AI workflow.

---

## 2. Product Positioning

**Restudio is an AI-native workstation for reproducing existing valuable content into higher-value downstream content.**

Core model:

```text
Existing Valuable X
        ↓
Understand Source X
        ↓
Understand Human Intent
        ↓
Human-AI Collaborative Target Design
        ↓
Target X Specification
        ↓
Transformation Harness
        ↓
X2T → T2T → T2X
        ↓
Review / Validation / Evidence
        ↓
High-quality Target X
        ↓
Learn from Production
```

Restudio is not defined by a particular model, media type, translation provider or generation technique.

Its durable product assets are:

1. **X2T → T2T → T2X Content Compiler**
2. **Content IR**
3. **Collaborative Target Design**
4. **X→X Transformation Harness Library**
5. **Human Practice Encoding**
6. **Production Memory**

---

## 3. Product Boundary

The durable boundary is:

> **Existing X → Better Downstream X**

Restudio is **not**:

- a general-purpose AI agent;
- a general workflow/DAG builder;
- a model gateway;
- a blank-canvas creative system for every task;
- only a video translator;
- only a content repurposing SaaS;
- a collection of provider configuration screens;
- a chat interface wrapping generation APIs.

Restudio starts from existing content whose value can be further released.

Initial Source-X focus:

- long-form knowledge video;
- technical/educational video;
- courses;
- professional interviews;
- podcast/audio;
- other content types only after product evidence supports expansion.

---

## 4. Human-AI Collaborative Target Design

The target is not exclusively chosen by the human and is not automatically decided by Restudio.

Restudio must support a continuum:

```text
Fully specified target
        ↓
Known target, incomplete specification
        ↓
Known purpose, unknown output form
        ↓
General direction only
        ↓
Vague idea
```

### 4.1 Fully specified

Example:

> 将这个英文维修教学视频制作成缅语配音版，保留讲师声音，并使用专业维修术语。

Restudio should avoid unnecessary ideation and move rapidly to specification validation and execution.

### 4.2 Known target, incomplete specification

Example:

> 做一个缅语版本。

Restudio helps determine audience, delivery form, quality level, voice strategy, review policy and auxiliary outputs.

### 4.3 Known purpose, unknown target form

Example:

> 我要拿这个视频培训缅甸维修技师。

Restudio may propose:

- localized training video;
- workshop procedure cards;
- bilingual terminology aid;
- training notes;
- diagnostic checklist.

The human confirms, modifies or rejects these proposals.

### 4.4 Vague idea

Example:

> 这个内容不错，我不知道还能拿它做什么。

Restudio performs stronger Content Direction: it analyzes the source, exposes reusable value, proposes Target-X portfolios, explains expected use/value/cost, and progressively helps the human form a concrete target.

---

## 5. Target X Specification

The result of target design is not merely a prompt. It is a structured, versioned **Target X Specification**.

Representative dimensions:

```yaml
target:
  type: localized_training_video

audience:
  role: automotive_technician

purpose:
  primary: workshop_training

locale:
  target: my-MM

content:
  preserve_technical_detail: true
  simplification: moderate

terminology:
  profile: toyota_repair

audio:
  preserve_speaker_identity: true

review:
  mode: exception_only

quality:
  level: professional
```

The Target X Specification is the formal contract between human intent and executable production.

---

## 6. X2T → T2T → T2X Content Compiler

The fixed three-stage topology remains a frozen architectural principle.

The `T` evolves from “plain text” toward **Semantic Content IR**.

```text
X2T : Source X → Semantic Content IR
T2T : Semantic Content IR → Semantic Content IR
T2X : Semantic Content IR → Target X
```

### X2T responsibilities

- parsing/extraction;
- normalization;
- source structure;
- timing;
- speakers;
- chapters;
- source metadata;
- provenance.

### T2T responsibilities

- translation/localization;
- semantic rewriting;
- structure transformation;
- terminology;
- knowledge grounding;
- compression/expansion;
- style adaptation;
- quality reasoning;
- human review;
- complex decision escalation.

### T2X responsibilities

- localized video;
- subtitles;
- dubbed audio/video;
- article/blog;
- training notes;
- procedure/checklist;
- chapters/highlights;
- visual assets;
- other defined Target-X representations.

The top-level topology must **not** become a free-form DAG.

---

## 7. Content IR

Restudio evolves the current Transcript/Segment contract into a versioned **Content Intermediate Representation** while preserving backward compatibility.

Content IR must be able to carry:

- source identity and media characteristics;
- semantic segments;
- timing and speaker data;
- structural hierarchy;
- variants;
- typed annotations;
- terminology references;
- constraints;
- review/quality state;
- transformation provenance;
- links to external assets.

The IR is owned by Restudio.

External professional services may use different internal schemas; adapters translate between those schemas and Restudio Content IR.

---

## 8. Transformation Harness

A core long-term product asset is the **X→X Transformation Harness Library**.

A Harness answers:

> For this kind of Source X, purpose and Target X, how would a strong professional team normally perform the transformation?

Examples:

- Technical Video → Localized Technical Video
- Course Video → Training Notes
- Repair Tutorial → Workshop Checklist
- Podcast → Article
- Interview → Highlights
- Long-form Knowledge Video → Short-form Series
- Knowledge Content → Visual Summary

A Transformation Harness contains, as appropriate:

- workflow;
- techniques;
- patterns;
- anti-patterns;
- decision models;
- constraints;
- validation;
- acceptance criteria;
- failure patterns;
- recovery strategy;
- human review points;
- escalation policy.

The governing principle is:

> **Human Practice → Executable Production Harness**

A Harness configures/compiles the fixed X2T/T2T/T2X execution model; it does not introduce arbitrary topology.

---

## 9. Human Professional Practice

Restudio should capture and operationalize practices from:

- editing;
- translation/localization;
- subtitling;
- instructional design;
- content strategy;
- audio production;
- visual communication;
- publishing;
- QA/QC;
- content review and repurposing.

High-value knowledge includes not only best practices but also:

- exceptions;
- boundaries;
- failure patterns;
- anti-patterns;
- recovery practices.

A professional system must know not only the default path but also when the default path should not be used.

---

## 10. Professional Service Boundaries

Restudio consumes professional services but does not reimplement their domains.

### Cairn — Knowledge

Provides domain knowledge, facts, terminology, rules, references, patterns and reusable professional knowledge.

### dx-service — Reasoning

Handles high-value complex reasoning: ambiguity, conflict, exceptional decisions, Target-X choices, difficult restructuring and recovery decisions.

Normal paths should remain deterministic where possible.

### YISHU — Translation / Localization

Owns professional translation, localization, language quality, linguistic rules and terminology consistency.

### Audio Platform — Audio Production

Owns audio-specific professional capabilities including ASR/audio understanding where applicable, TTS, voice, timing, prosody, separation, mixing, loudness and audio QC.

### Formula — Visual Production

Owns visual-generation and visual-production capabilities such as thumbnail, cover, illustration, information graphic and visual assets.

Restudio decides **when, why and with what specification** these capabilities are used inside a Content Transformation Operation.

Restudio must not become a generic gateway exposing the underlying services directly.

---

## 11. Core Interaction Model

Restudio uses a hybrid interaction model:

> **Chat + Context-aware Dynamic Form + Industry-standard Professional Interaction Patterns**

### 11.1 Chat

Best for:

- vague ideas;
- intent expression;
- exploration;
- explanation and “why”;
- exceptional requirements;
- complex free-form changes.

Chat is not the system of record. Confirmed information must be converted into structured state.

### 11.2 Context-aware Dynamic Form

Best for:

- Target-X specification;
- constrained choices;
- parameter completion;
- review decisions;
- rule approval;
- acceptance criteria.

Forms are generated/adapted from Source X, Content IR, Human Intent, Harness and target type, rather than being one fixed form.

### 11.3 Mature professional interaction patterns

Restudio must not replace superior direct-manipulation interactions merely because AI is available.

Preferred interaction patterns include:

| Work | Primary interaction |
| --- | --- |
| subtitles/transcript | transcript editor + timeline |
| audio | waveform + timeline + playback |
| structured bulk review | table/grid |
| visual review/light editing | canvas/variants/properties |
| hierarchy | tree |
| asset management | library |
| change review | diff |
| issues/exceptions | inbox/queue |
| historical state | version/history |
| progress | workflow/stepper |
| metrics | dashboard |

Principle:

> **Best Interaction for the Decision**

---

## 12. Human Control Is Per Decision, Not Global

Human/AI control may differ across phases:

- Target Design
- Transformation Planning
- Execution
- Review
- Rule Approval
- Publish

Example:

```text
Target Design       Human-led
Planning            AI-assisted
Execution           Automatic
Review              Exception-only
Rule Approval       Human
Publish             Human approval
```

Another workflow may use more automation.

Restudio does not impose one global “AI autonomy level”.

---

## 13. Review: Case → Pattern → Rule

Restudio should reduce repeated human review.

```text
Review Case
    ↓
Pattern Detection
    ↓
Rule Proposal
    ↓
Historical Replay / Dry Run
    ↓
Impact Analysis
    ↓
Human Approval
    ↓
Production Rule
```

A repeated correction should be able to become a project rule, global production rule, or governed knowledge candidate rather than recurring manual work forever.

---

## 14. Production Memory

Production Memory exists to reduce future repetitive work, not merely to remember conversations.

It may include:

- Target preferences;
- Audience profiles;
- terminology preferences;
- style preferences;
- reusable Target-X specifications;
- review corrections;
- transformation preferences;
- Production Rules;
- quality policies;
- historical evidence.

Core expected behavior:

> The Nth execution of a similar X→X transformation should require materially less repeated human work than the first, while maintaining or improving quality.

---

## 15. Evidence-first Completion

A Production is not complete merely because an execution process returns `DONE`.

A deliverable should have an Evidence Package describing, as appropriate:

- what was executed;
- what knowledge/rules were used;
- important transformations;
- human review actions;
- quality gates passed/failed;
- unresolved issues;
- service/operation provenance;
- acceptance result.

---

## 16. Product-level Domain Objects

vNext introduces the following product-level concepts:

1. `SourceX`
2. `ContentIR`
3. `HumanIntent`
4. `TargetXProposal`
5. `TargetXSpecification`
6. `TransformationHarness`
7. `ProductionPlan`
8. `ProductionRun`
9. `ReviewCase`
10. `RuleProposal`
11. `ProductionRule`
12. `EvidencePackage`
13. `ProductionMemory`

Provider/model/prompt configuration remains an implementation layer, not the primary product model.

---

## 17. Initial Scope

vNext must avoid “Any X → Any X”.

### Initial Source X

Primary focus:

**Long-form Knowledge Video / Audio**

Particularly:

- technical training;
- educational courses;
- professional tutorials;
- podcast;
- professional interviews;
- long-form knowledge content.

### Initial Target X

Priority targets:

- Localized Video
- Subtitle
- Dubbed Video / Audio
- Article / Blog
- Training Notes
- Procedure / Checklist
- Highlights / Chapters
- Thumbnail / Visual Asset

### Initial Strong Harness candidates

- Technical Video → Localized Technical Video
- Course Video → Training Notes
- Repair Tutorial → Workshop Checklist
- Long-form Knowledge Video → Article
- Knowledge Content → Visual Summary

The number of supported transformations is less important than making the first few genuinely professional.

---

## 18. Explicit Non-goals

vNext does not:

- become Any-X-to-Any-X;
- become a generic AI agent;
- become a free-form workflow/DAG editor;
- become a model gateway;
- duplicate Cairn/dx-service/YISHU/Audio Platform/Formula;
- make Prompt Engineering the primary product;
- convert all professional interactions into chat;
- let AI unilaterally decide final Target X;
- support every media type at launch;
- build dozens of weak Transformation Harnesses.

---

## 19. Product Hypotheses to Validate

- **H1:** Users often have valuable Source X without a fully specified Target X.
- **H2:** Restudio Target-X proposals can be meaningfully better than generic LLM brainstorming.
- **H3:** A professional Transformation Harness produces measurably better outcomes than directly prompting a strong model.
- **H4:** Human professional practice can be encoded into stable, testable machine-executable guidance.
- **H5:** Production Memory reduces repeated manual effort on later similar work.
- **H6:** Composition of professional services improves quality/determinism/maintainability versus a single generic model.
- **H7:** Chat + dynamic forms + mature professional interaction patterns outperform a pure-chat or pure-configuration UI for the intended workflows.

---

## 20. Product Metrics

Primary measures should focus on professional outcome and declining manual effort:

- Target Proposal Acceptance Rate
- Target Specification Completion Effort
- Human Review Minutes / Source Hour
- Harness Success Rate
- Harness vs General-LLM Quality Gain
- Rule Reuse Rate
- Repeat Production Manual Effort Reduction
- Quality Gate Failure Rate
- Target-X Actual Use / Publish Rate
- Unresolved Issue Rate
- Evidence Completeness

The long-term north-star constraint:

> **For repeated comparable transformations, human repetitive effort should decline while accepted quality remains stable or improves.**

---

## 21. Frozen Product Principles

1. **Existing X First**
2. **Human Intent First**
3. **Collaborative Target Design**
4. **Harness before Prompt**
5. **X2T → T2T → T2X remains fixed**
6. **Professional services keep clear domain boundaries**
7. **Chat + Dynamic Form + mature software interaction**
8. **Best Interaction for the Decision**
9. **Review by Exception**
10. **Rule over Repeated Case**
11. **Evidence before Done**
12. **Learn from Production**
13. **No premature generalization**

---

## 22. Product Vision

Restudio does not aim to prove that AI can generate anything.

It aims to make this true:

> **“给我一份已经存在且有价值的内容。从完全明确的目标到只有一个模糊 idea，我都可以和 AI 一起确定它接下来最值得变成什么。系统知道专业团队通常应该怎样完成这种转换，并能利用最合适的知识、推理、翻译、音频和视觉能力，把它真正生产成达到专业质量的下游内容。”**

### One-line definition

> **Restudio 帮助人把一份已经有价值的内容，变成接下来最值得成为的高质量内容。**

---

## 23. Freeze Decision

The product definition above is **FROZEN for vNext architecture work**.

L2/L3 may refine implementation and sequencing, but they must not silently change the following without explicit product review:

- Existing-X boundary
- Human-AI Collaborative Target Design
- Target-X Specification as a first-class object
- fixed X2T → T2T → T2X topology
- Transformation Harness as a first-class asset
- professional-service boundaries
- hybrid interaction model
- Review→Rule and Production Memory direction
