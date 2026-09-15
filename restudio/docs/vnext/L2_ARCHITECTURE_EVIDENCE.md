# Restudio vNext — L2 Architecture Evidence

**Status:** Architecture Evidence / Decision Draft  
**Date:** 2026-09-13  
**Product baseline:** `Restudio PRD vNext — Frozen Summary`  
**Question:** Can the current codebase evolve smoothly toward the frozen vNext product model, specifically across Content IR, Collaborative Target Design, Transformation Harness, professional-service boundaries, and hybrid UI?

---

# 1. Executive Decision

## Verdict: YES — evolve, do not rewrite

All five target areas can evolve from the current implementation without replacing the X2T → T2T → T2X spine.

The most important architectural decision is:

> **Do not replace `PipelineConfig`. Demote it from the product model to the compiled low-level Execution Plan.**

vNext adds a product/domain layer *above* the current pipeline:

```text
Human / UI
    ↓
Collaborative Target Design
    ↓
Target X Specification
    ↓
Transformation Harness
    ↓
Production Plan Compiler
    ↓
PipelineConfig
    ↓
Existing X2T → T2T → T2X Orchestrator
```

This preserves the strongest part of the current system while allowing the product model to become substantially richer.

Current verification baseline:

- `restudio`: **190 passed, 4 skipped**
- `restudio-model-api`: **10 passed**

These tests should become the non-regression floor for vNext migration.

---

# 2. Current Architectural Assets

The current code already contains important seeds of the target architecture.

## 2.1 Existing weak Content IR

Current:

- `contracts/segment.py`
  - `Segment`
  - `Transcript`
  - optional timing/speaker metadata
  - open `meta`
  - variant text support
- X2T/T2T/T2X exchange the same canonical `Transcript`.

This is already an intermediate-representation pattern; it is simply too transcript-centric and weakly typed for the new product model.

## 2.2 Fixed compiler-like execution spine

Current:

- `contracts/pipeline.py`
- `pipeline/orchestrator.py`

The design explicitly freezes:

```text
X2T → persist → T2T → persist → T2X
```

T2T is an ordered chain with controlled fork/merge; T2X is parallel fan-out.

This should remain.

## 2.3 Schema-driven configuration seed

Current:

- provider `param_schema()`
- `ParamSpec`
- frontend `PipelineConfig.tsx` renders controls from provider schemas.

The present implementation is provider-centric, but the core mechanism is already “schema → UI”.

This is a direct migration path toward context-aware Dynamic Forms.

## 2.4 Template seed

Current:

- `PipelineTemplate`
- snapshot semantics
- SQLite `pipeline_templates`
- conversion to `PipelineConfig`.

This is a strong precursor to Transformation Harness, provided the current PipelineTemplate is kept as a low-level execution recipe rather than stretched into the whole vNext concept.

## 2.5 Human-in-the-loop seed

Current:

- pause after X2T;
- `REVIEW_REQUIRED`;
- proofreading APIs/UI;
- Run event replay;
- project-stage persistence.

The current T2T review checkpoint has a known correctness defect and the RunManager is in-memory, but the product concept is already present.

## 2.6 Service/adaptor seed

Current media layer already has protocols/adapters for:

- ASR;
- TTS;
- alignment;
- timing;
- separation;
- diarization;
- VAD;
- LLM.

Several adapters can call remote HTTP services.

`restudio-model-api` is already a separate service module.

This makes professional-service extraction substantially easier than starting from provider code directly coupled to models everywhere.

## 2.7 UI seed

Current React/Vite UI includes:

- Projects
- Pipeline configuration
- provider-driven parameter controls
- Queue
- Voice assets
- Glossary/templates
- Proofread
- Artifact list

The frontend is simple enough to evolve without a rewrite.

---

# 3. Evidence Pattern A — Content IR

## 3.1 External architecture evidence

### Pandoc: Reader → AST → Filter → Writer

Pandoc uses readers to parse many source formats into a canonical AST, applies transformations over that AST, then writers produce target formats.

The architectural shape is nearly identical to the intended Restudio model:

```text
Source X → Reader/X2T → IR → Filter/T2T → IR → Writer/T2X → Target X
```

This is strong evidence for retaining the three-phase compiler model.

### OpenTimelineIO: canonical editorial schema + adapters + metadata

OpenTimelineIO demonstrates several useful practices for media-heavy IR:

- stable canonical structure;
- explicit time/timeline model;
- adapters for external formats/tools;
- metadata extension points;
- schema versioning/backward compatibility.

Restudio should borrow these principles, not adopt OTIO as the complete Content IR.

### W3C PROV: entity/activity/agent/derivation provenance

The W3C provenance model validates the need to model:

- entities;
- transformations/activities;
- responsible agents;
- derivation;
- timestamps.

Restudio does not need full PROV-O, but the conceptual model is appropriate for Evidence and provenance.

## 3.2 Current-code fit

**Fit score: 8/10**

Strong existing base:

```text
Transcript
  └─ Segment[]
       ├─ text
       ├─ start/end
       ├─ speaker
       └─ meta
```

Weaknesses:

- `Transcript` semantically implies text/transcription, while vNext IR must cover richer content representations;
- `meta` is beginning to carry too many unrelated semantics;
- no explicit IR schema version;
- no first-class provenance;
- no typed structural hierarchy beyond segments;
- variants are encoded partly in metadata.

## 3.3 Decision

Introduce **ContentIR v1** as a compatibility envelope; do not immediately replace every `Transcript` provider signature.

Recommended first shape:

```text
ContentIR
├─ schema_version
├─ source
│  ├─ kind
│  ├─ asset_ref
│  ├─ language
│  ├─ duration/timebase
│  └─ source_metadata
├─ primary_content
│  └─ Transcript-compatible segments
├─ structure
│  ├─ chapters
│  └─ semantic groups
├─ variants
├─ annotations
├─ constraints
├─ provenance
└─ extensions
```

### Compatibility rule

For vNext M1:

```text
ContentIR.primary_content <-> existing Transcript
```

Existing providers continue operating on a `TranscriptView` or converted Transcript.

This gives the product a real IR without forcing a big-bang rewrite.

## 3.4 Persistence migration

Current:

```text
stage_x2t.json
stage_t2t.json
```

Recommended new envelope:

```json
{
  "schema_version": "content-ir/1",
  "variants": {
    "default": { "...": "ContentIR" }
  }
}
```

`ProjectStore` should retain backward-compatible loaders:

```text
old single Transcript
old variant map
new ContentIR envelope
```

The current loader already contains backward-compatibility logic, so this is a natural extension.

## 3.5 Important constraint

Do **not** turn `meta` into the permanent dumping ground for every new domain concept.

Use:

- typed first-class fields for durable cross-Harness semantics;
- namespaced extensions for optional/experimental service-specific data;
- legacy `meta` only for compatibility.

---

# 4. Evidence Pattern B — Collaborative Target Design

## 4.1 External architecture evidence

### JSON Schema conditional modeling

JSON Schema supports conditional schemas (`if` / `then` / `else`, dependent schemas), which maps naturally to context-aware target specification forms.

### react-jsonschema-form (RJSF)

RJSF separates:

- JSON Schema: what data is valid;
- uiSchema: how it should render.

Current RJSF also supports dynamic UI schema logic and context-aware rendering.

### Backstage Software Templates

Backstage provides a mature example of:

```text
Template
  + JSON-Schema parameters
  + multi-step forms
  + executable steps
  + review before execution
  + dry-run
```

This is highly relevant to Target-X Specification and Harness-driven UI.

### Structured model output

Modern model APIs can emit schema-constrained structured output. This supports a safe architecture in which Chat proposes structured patches rather than becoming the hidden state store.

## 4.2 Current-code fit

**Fit score: 7.5/10**

Current positives:

- provider `ParamSpec` already drives UI fields;
- React already stores PipelineConfig as structured state;
- project configs are persisted;
- templates already snapshot config.

Missing:

- `HumanIntent`;
- `TargetXProposal`;
- `TargetXSpecification`;
- persisted design-session state;
- chat channel;
- product-level schema catalog.

## 4.3 Decision

Introduce a server-owned **TargetDesignSession**.

Recommended model:

```text
TargetDesignSession
├─ source_analysis
├─ human_intent
├─ uncertainty
├─ target_proposals[]
├─ selected_targets[]
├─ target_spec_drafts[]
├─ unresolved_questions[]
├─ conversation_refs
└─ revision
```

The source of truth is structured state.

Chat is a command/explanation channel:

```text
User message
    ↓
Intent interpreter
    ↓
Validated structured patch
    ↓
TargetDesignSession
    ↓
Dynamic Form rerenders
```

Dynamic-form edits use the same state:

```text
Dynamic Form
    ↓
Validated patch
    ↓
TargetDesignSession
    ↓
Chat context sees new state
```

### Critical rule

> Chat history must never be the only place where confirmed product state exists.

## 4.4 Product schema vs provider schema

Keep both layers:

### Product-level schemas

Used for:

- audience;
- purpose;
- target type;
- quality;
- review policy;
- output requirements.

Use JSON Schema / Pydantic-generated schema.

### Provider-level schemas

Current `ParamSpec` remains available for:

- model/provider tuning;
- implementation-specific knobs;
- Advanced mode.

Do not expose low-level provider schemas as the primary vNext user experience.

## 4.5 LLM safety boundary

LLMs may:

- propose values;
- propose from an allowed target catalog;
- explain alternatives;
- generate patches matching a known schema.

LLMs should **not**:

- invent arbitrary executable field semantics;
- create arbitrary service endpoints/actions;
- bypass Harness constraints;
- silently change confirmed target specifications.

---

# 5. Evidence Pattern C — Transformation Harness

## 5.1 External architecture evidence

### Backstage templates

Backstage demonstrates the practical value of versioned declarative templates with:

- parameter schemas;
- ordered actions;
- conditional steps;
- review;
- dry-run.

### Pandoc filters

Pandoc validates the idea that transformations over a stable IR can be composed without changing reader/writer architecture.

The important Restudio adaptation is to keep transformation composition domain-bounded rather than opening a generic graph language.

## 5.2 Current-code fit

**Fit score: 9/10**

Current `PipelineTemplate` is already:

- reusable;
- persisted;
- project-agnostic;
- snapshot-copied into a project;
- convertible to `PipelineConfig`.

This is almost exactly the low-level compilation target needed by Harness.

## 5.3 Decision

Do **not** rename `PipelineTemplate` into `TransformationHarness`.

They are different layers.

Recommended relationship:

```text
TransformationHarness
        ↓ compile
ProductionPlan
        ↓ compile
PipelineConfig / PipelineTemplate snapshot
        ↓
Existing Orchestrator
```

### Proposed Harness contract

```yaml
id: technical-video-to-localized-video
version: 1.0.0

source_match:
  kinds: [video]
  domains: [technical_training]

target:
  kind: localized_training_video

intent_schema: ...

target_schema: ...

playbook:
  x2t:
    strategy: ...
  t2t:
    steps:
      - normalize
      - knowledge_ground
      - localize
      - timing_adapt
      - quality_check
  t2x:
    outputs:
      - localized_video
      - subtitle

rules: ...
review_policy: ...
acceptance: ...
evidence: ...
escalation: ...
```

This is declarative but **not** a general DAG.

## 5.4 Harness compilation rule

The Harness compiler may only produce constructs legal under the fixed execution model:

```text
1 X2T
ordered T2T chain
controlled T2T fork/merge
parallel T2X fan-out
```

No arbitrary cross-stage edge.

No user-defined executable code in Harness definitions.

## 5.5 Versioning

Every production should pin:

- Harness ID;
- Harness version;
- Target-X Specification revision;
- Content-IR version;
- referenced Production Rules.

This makes replay and Evidence meaningful.

## 5.6 Harness quality

Each Harness should eventually ship with:

- positive fixtures;
- boundary fixtures;
- failure fixtures;
- golden/expected decisions where practical;
- acceptance checks;
- cost/latency expectations;
- known non-goals.

The product should prefer **few Strong Harnesses** over many weak ones.

---

# 6. Evidence Pattern D — Professional-Service Boundaries

## 6.1 External architecture evidence

The Anti-Corruption Layer pattern is directly applicable: place an adapter/facade boundary between systems with different domain semantics so that external service models do not dictate the application's internal domain model.

This is the right relationship between Restudio and Cairn/dx-service/YISHU/Audio Platform/Formula.

## 6.2 Current-code fit

**Fit score: 8/10**

Current strengths:

- several media interfaces already use Protocol/adaptor abstractions;
- remote HTTP adapters already exist;
- `restudio-model-api` is already externalized as an HTTP service;
- provider registry centralizes implementation selection.

Current coupling to remove gradually:

- Restudio directly imports/uses generic LLM SDK behavior in several paths;
- provider/service semantics are mixed;
- no explicit domain ports for knowledge/reasoning/translation/visual production.

## 6.3 Decision: Ports + Anti-Corruption Adapters

Introduce explicit Restudio-owned ports:

```text
KnowledgePort
ReasoningPort
TranslationPort
AudioProductionPort
VisualProductionPort
```

Example:

```python
class TranslationPort(Protocol):
    def localize(
        self,
        request: LocalizationRequest,
    ) -> LocalizationResult: ...
```

Adapters implement:

```text
YishuTranslationAdapter
LegacyLocalTranslationAdapter
MockTranslationAdapter
```

The domain layer depends on the port, not on YISHU SDK types.

## 6.4 Placement inside the pipeline

Do not put a giant `ServiceGateway` in `Orchestrator`.

Use normal domain/provider boundaries:

```text
X2T
  AudioPlatformX2TAdapter where appropriate

T2T
  CairnKnowledgeAdapter
  YishuTranslationAdapter
  DxReasoningAdapter on escalation

T2X
  AudioPlatformT2XAdapter
  FormulaVisualAdapter
```

Target Design may also use:

```text
Cairn
dx-service
```

through application-layer ports.

## 6.5 Sync vs async operations

vNext should define a common operation result abstraction that can represent both immediate and long-running service work:

```text
OperationResult
  = Completed(result)
  | Pending(operation_ref)
  | Failed(error_class)
```

Do not require all external professional services to expose identical transport mechanisms.

The adapter hides transport differences.

## 6.6 Failure semantics

Normalize external failures into Restudio domain classes:

- transient;
- unavailable;
- invalid request;
- policy rejection;
- quality failure;
- unsupported capability;
- human action required.

Harness recovery/escalation logic should depend on these domain classes, not vendor HTTP status codes.

---

# 7. Evidence Pattern E — Hybrid UI

## 7.1 External architecture evidence

Several mature UI ecosystems validate the proposed combination:

- RJSF: schema-driven and dynamic forms;
- Tiptap/ProseMirror: headless rich content editor that can be embedded in React;
- React/Konva: direct-manipulation canvas for visual tasks;
- modern data grids: batch edit, commit/cancel, undo/redo and specialized editors.

The architectural lesson is not to adopt every library immediately. It is to use task-appropriate interaction surfaces under one shared domain state.

## 7.2 Current-code fit

**Fit score: 8/10**

Current frontend is:

- React 19;
- TypeScript;
- Vite;
- simple local component state;
- provider-schema-driven controls;
- dedicated Proofread UI;
- run context.

It is not locked into a chat-centric architecture, so migration is straightforward.

## 7.3 Decision: Surface Registry

Introduce a UI-level Interaction Surface abstraction:

```text
chat
dynamic_form
transcript_editor
timeline
table
diff
inbox
library
canvas
dashboard
advanced_config
```

Domain state determines which surfaces are relevant.

Example:

```text
Target Design
  → Chat + Dynamic Form + Target Proposal Cards

Subtitle Review
  → Transcript Editor + Timeline + Diff

Batch terminology issue
  → Inbox + Table + Batch Action

Visual target
  → Variant Gallery + light Canvas/Properties where useful
```

## 7.4 Do not rebuild every professional tool

“Industry-standard interaction” does **not** mean:

- build a full DAW;
- build a full Photoshop;
- build a full NLE.

Restudio should support the depth needed for:

- target design;
- review;
- correction;
- acceptance;
- light direct editing.

Deep specialist editing remains the responsibility of specialist services/tools when appropriate.

## 7.5 Existing Pipeline UI

The current Pipeline page should remain available as:

```text
Advanced / Execution
```

It should no longer be the default product interface.

This is a low-risk migration because the existing component can remain functional while the new product UI is introduced in parallel.

---

# 8. Durable Human-in-the-Loop Execution

This is a prerequisite for vNext.

The current code already has pause/review concepts, but:

- T2T review checkpoint/resume currently has a known persistence/resume defect;
- `RunManager` state is in-memory;
- long human pauses need explicit persisted cursor/state.

External durable-workflow systems such as Temporal validate an important architectural principle: running workflows need explicit stateful interaction semantics (read/query, asynchronous signal, validated update).

## Decision

Do **not** adopt Temporal in vNext merely because the pattern is useful.

Instead borrow the semantics:

```text
ProductionRunState
├─ execution_cursor
├─ status
├─ pending_review
├─ compiled_plan_revision
├─ stage/step state
├─ operation refs
└─ last durable event
```

Persist it locally.

Expose explicit operations such as:

```text
GET current state
POST/PUT review decision
POST resume
POST cancel
```

If Restudio later becomes distributed/multi-worker at a scale where durable execution infrastructure becomes a major burden, re-evaluate Temporal then.

---

# 9. Storage Architecture

Current file-based project storage is excellent for large IR/artifact payloads but vNext introduces more structured state.

Recommended hybrid:

## SQLite

Store compact structured metadata:

- projects;
- productions;
- target-design sessions;
- Target-X specs/revisions;
- Harness references;
- run/checkpoint state;
- ReviewCases;
- RuleProposals;
- ProductionRules;
- Evidence index;
- ProductionMemory index.

## Filesystem

Store large/versioned payloads:

- Content IR JSON snapshots;
- source assets;
- intermediate media;
- output artifacts;
- detailed evidence payloads;
- export packages.

No PostgreSQL is required for vNext local-first baseline.

---

# 10. Proposed vNext Layering

```text
┌─────────────────────────────────────────────┐
│ UI                                          │
│ Chat / Dynamic Form / Timeline / Diff / ... │
└──────────────────────┬──────────────────────┘
                       ↓
┌─────────────────────────────────────────────┐
│ Application                                 │
│ Target Design / Review / Rules / Evidence   │
└──────────────────────┬──────────────────────┘
                       ↓
┌─────────────────────────────────────────────┐
│ Production Domain                           │
│ SourceX / TargetSpec / Harness / Plan        │
│ ContentIR / ProductionRun / ProductionMemory│
└───────────────┬─────────────────────────────┘
                ↓
┌─────────────────────────────────────────────┐
│ Harness Compiler                            │
│ TargetSpec + Harness → ProductionPlan        │
│ ProductionPlan → PipelineConfig              │
└───────────────┬─────────────────────────────┘
                ↓
┌─────────────────────────────────────────────┐
│ Existing Execution Core                     │
│ X2T → T2T → T2X Orchestrator                │
└───────┬───────────────────────────────┬─────┘
        ↓                               ↓
┌─────────────────┐          ┌─────────────────┐
│ Service Ports   │          │ Local Stores    │
│ Cairn / dx /    │          │ SQLite + files  │
│ YISHU / Audio / │          │                 │
│ Formula         │          │                 │
└───────┬─────────┘          └─────────────────┘
        ↓
┌─────────────────────────────────────────────┐
│ Anti-Corruption Adapters                    │
│ HTTP/SDK/protocol mapping                   │
└─────────────────────────────────────────────┘
```

---

# 11. Domain State Machine

Recommended high-level Production state:

```text
DRAFT
  ↓
SOURCE_UNDERSTOOD
  ↓
TARGET_DESIGNING
  ↓
TARGET_CONFIRMED
  ↓
PLAN_COMPILED
  ↓
RUNNING
  ↔ AWAITING_REVIEW
  ↓
VALIDATING
  ↓
READY
  ↓
DELIVERED
```

Failure/recovery are explicit states/transitions rather than only log lines.

Target design and execution should have separate states; a user may revise targets before execution without corrupting an in-progress run.

---

# 12. Migration Plan

## Phase 0 — Closure prerequisite

Before adding vNext product layers, close known execution/security blockers:

- fix T2T review checkpoint/resume;
- persist enough execution cursor state for reliable resume;
- validate safe project identifiers/paths;
- exclude `.env` from review/release packages;
- close model-service authentication boundaries;
- update stale docs/test counts.

No new product behavior is required here.

## Phase 1 — Contracts without behavior change

Add:

- `ContentIR` compatibility envelope;
- `HumanIntent`;
- `TargetXProposal`;
- `TargetXSpecification`;
- `TransformationHarness`;
- `ProductionPlan`;
- service-port protocols;
- schema versions.

Create adapters from existing Transcript/PipelineTemplate/PipelineConfig.

All existing tests must remain green.

## Phase 2 — Harness compiler

Implement:

```text
TargetSpec + Harness
→ ProductionPlan
→ existing PipelineConfig
```

Seed initial Harnesses from existing Pipeline Templates.

Add dry-run/plan-preview tests.

## Phase 3 — Collaborative Target Design backend

Add:

- TargetDesignSession persistence;
- Source-X analysis result;
- target proposals;
- structured chat patches;
- Target-X spec revisions;
- JSON Schema generation/catalog.

No new UI dependency is required to validate the backend.

## Phase 4 — Professional-service adapters

Add ports/adapters incrementally:

1. YISHU for T2T localization
2. Audio Platform for X2T/T2X
3. Cairn for grounding/knowledge
4. dx-service for escalation/complex target decisions
5. Formula for visual T2X

Keep legacy/local adapters during migration.

## Phase 5 — Hybrid UI

Introduce new default navigation:

```text
Inbox
Projects
Productions
Assets
Rules
```

Production workspace:

```text
Overview
Direction
Content
Translation
Audio
Visual
Reviews
Evidence
Outputs
Advanced
```

Add Chat + Dynamic Form first.

Then add specialized surfaces according to actual Harness requirements.

Existing PipelineConfig remains under `Advanced`.

## Phase 6 — Rule/Memory loop

Implement:

```text
ReviewCase
→ Pattern
→ RuleProposal
→ Replay/Impact
→ Approval
→ ProductionRule
```

Only after the core production flow is stable.

---

# 13. Proposed Repository Evolution

The repository already contains multiple cooperating modules and should remain a monorepo for Restudio-owned code.

Do not combine a large directory move with semantic migration.

After contracts stabilize, a target structure can be:

```text
restudio/
├─ apps/
│  ├─ api/                 # Python/FastAPI
│  └─ web/                 # React
├─ packages/
│  ├─ schemas/             # language-neutral JSON Schema contracts
│  └─ fixtures/            # shared contract fixtures
├─ harnesses/
│  ├─ technical-video-localization/
│  ├─ course-to-notes/
│  └─ ...
├─ services/
│  └─ model-api-legacy/     # only while still Restudio-owned
├─ tests/
│  ├─ contract/
│  ├─ integration/
│  ├─ critical-journey/
│  └─ hidden-validation/
└─ docs/
```

Cairn, dx-service, YISHU, Audio Platform and Formula remain external services/projects; they should not be vendored into this repository.

---

# 14. Migration Risk Matrix

| Area | Current base | Migration risk | Smooth evolution verdict |
| --- | --- | --- | --- |
| Content IR | Transcript/Segment already canonical | Medium | **YES** — compatibility envelope |
| Collaborative Target Design | schema-driven config exists, target domain missing | Medium | **YES** — add product state above pipeline |
| Transformation Harness | PipelineTemplate already exists | Low | **YES** — Harness compiles to current config |
| Professional services | adapters + model API already exist | Medium | **YES** — ports + anti-corruption layer |
| Hybrid UI | React UI is simple and modular | Low-Medium | **YES** — new workspace alongside current Pipeline UI |
| Durable HITL | pause/review exists but checkpoint bug/in-memory run state | Medium-High | **YES after Phase 0** |
| Persistence | files + SQLite already present | Medium | **YES** — hybrid metadata/files |

Overall architectural evolution confidence: **High (~8.5/10)**.

---

# 15. Architecture Decisions to Freeze

## ADR-vNext-01 — Fixed topology

`X2T → T2T → T2X` remains fixed. No generic DAG.

## ADR-vNext-02 — PipelineConfig becomes execution IR

`PipelineConfig` remains supported but is no longer the primary product contract.

## ADR-vNext-03 — ContentIR is versioned and backward compatible

Introduce ContentIR above/around Transcript, with compatibility conversion.

## ADR-vNext-04 — Structured Target Design state

Chat and forms mutate validated `TargetDesignSession` / `TargetXSpecification`; chat history is not the source of truth.

## ADR-vNext-05 — Harness compiles downward

Transformation Harness → ProductionPlan → PipelineConfig.

## ADR-vNext-06 — External-service anti-corruption layer

Restudio domain types never depend directly on Cairn/dx/YISHU/Audio/Formula internal models.

## ADR-vNext-07 — Persist human-in-loop checkpoints

Review state and execution cursor survive UI disconnects and process restart.

## ADR-vNext-08 — Hybrid UI

Use Chat + dynamic forms + task-appropriate professional surfaces; current PipelineConfig becomes Advanced mode.

## ADR-vNext-09 — Hybrid storage

SQLite for structured metadata/state; filesystem for large IR/assets/artifacts.

## ADR-vNext-10 — No premature infrastructure escalation

No Kafka/Redis/Temporal/general workflow engine solely for vNext. Add infrastructure only when measured operational requirements demand it.

---

# 16. Architecture Anti-patterns to Reject

Do not:

1. turn Transformation Harness into a generic executable DAG;
2. let arbitrary LLM-generated schemas/actions execute without a known contract;
3. keep expanding `Segment.meta` until it becomes an untyped database;
4. call Cairn/dx/YISHU/Audio/Formula directly from React;
5. put all professional-service logic into `Orchestrator`;
6. replace current PipelineConfig and break the existing test baseline;
7. rebuild a DAW/NLE/Photoshop inside Restudio;
8. use chat history as persistent product state;
9. make external-service HTTP errors leak into product-level recovery rules;
10. introduce distributed workflow infrastructure before local durable-state needs justify it.

---

# 17. L2 Conclusion

The frozen PRD is architecturally compatible with the current codebase.

The current implementation already contains the right lower-level shape:

```text
canonical stage payload
+ fixed 3-stage pipeline
+ provider schemas
+ templates
+ persistence
+ review hooks
+ remote adapters
+ React UI
```

The required change is primarily **adding higher-level product/domain structure above the pipeline**, not replacing the pipeline.

The recommended target is therefore:

> **Keep the existing execution spine, introduce a versioned Content IR, compile Target-X Specifications through Transformation Harnesses into the existing PipelineConfig, isolate professional services behind domain ports/adapters, and evolve the React frontend into a hybrid Human-AI workstation while preserving the current Pipeline UI as Advanced mode.**

This is a feasible incremental evolution with a strong non-regression path.

---

# 18. External Evidence Used

Architecture evidence was cross-checked against the following mature patterns and projects:

- Pandoc reader → AST → filter → writer architecture
- OpenTimelineIO canonical editorial schema, adapters, metadata and schema versioning
- W3C PROV data model concepts for provenance
- JSON Schema conditional validation
- react-jsonschema-form schema/uiSchema and dynamic UI patterns
- Backstage Software Templates parameter-schema / step / review / dry-run design
- Temporal workflow message-passing semantics (used as a durability pattern, **not** recommended as a vNext dependency)
- Microsoft Azure Architecture Center Anti-Corruption Layer pattern
- Tiptap/ProseMirror headless editor pattern
- React/Konva direct-manipulation canvas pattern
- modern data-grid batch-edit/commit/undo patterns
