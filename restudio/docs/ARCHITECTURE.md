# Architecture & rationale

This explains *why* the code is shaped the way it is. `CLAUDE.md` lists the rules;
this file gives the reasoning so you can extend the system without violating its
intent. The full product requirements are in `PRD.md`.

## The one idea

> A long piece of content goes in. It passes through three fixed stages —
> **X2T → T2T → T2X** — and comes out as many languages and many formats, with a
> glossary that gets richer every run.

Everything else is a consequence of taking that pipeline seriously and refusing to
over-build around it.

## Why a fixed 3-stage pipeline (and not a workflow engine)

A node-graph/DAG editor (ComfyUI/Dify style) is the tempting "general" design. We
rejected it on purpose:

- The real domain only ever has three transformations: get text out of a source,
  transform text, turn text into media. A general graph buys flexibility nobody in
  this domain needs, and pays for it with UI complexity, validation hell, and a
  product that *looks* like a toy for engineers instead of a tool for creators.
- "Build a pipeline" here means **don't weld the three stages into one straight-line
  function.** We persist the output of each stage so we can: resume after a crash,
  re-run a single stage (e.g. retranslate without re-transcribing), and pause for
  human review. That's the entire reason `pipeline/` and `ProjectStore` exist. It is
  *not* an invitation to build an executor with arbitrary nodes and edges.

So: **change config, not topology.** The user's power is over *how each stage runs*
(which model, which params, which prompt), never over the *shape* of the pipeline.
This single line is the dividing wall between "deep professional control" (our
differentiator) and "node editor" (scope creep that turns us into a worse Dify).

## Why text is the inter-stage contract (timestamps optional)

The decoupling that makes the whole thing maintainable comes from one fact: **stages
exchange text, optionally enriched with structured metadata.** As long as a stage emits
text, the next stage doesn't care how it was produced. Swap faster-whisper for a
multimodal LLM in X2T — T2T is untouched.

`Segment.meta` and `Transcript.meta` are intentionally open dictionaries. They carry
small, stable annotations such as `source_text`, `emotion`, `chapter_title`, and
execution semantics like `_variant` / `_fork_from` / `_merge_from`. A special family of
keys, `text_<variant>`, lets a merged Transcript hold multiple target-language texts
while keeping the canonical `Segment.text` primary. Ordinary providers must treat unknown
meta keys as opaque.

Timestamps and speaker IDs are **optional annotations**, present only when the source
is time-based (video/audio). A plain-text or OCR source has none. We encode this in
`Segment` (text mandatory; `start_ms/end_ms/speaker_id` nullable) and in
`Transcript.is_timed`. Downstream consumers that need timing (dubbed video, subtitles)
require `is_timed`; consumers that don't (blog) ignore it. **Never assume a Segment is
timed.** This is also why timestamps are *absolute ms*, treated as the canonical clock
— alignment math uses absolute values so long videos don't accumulate drift.

## Why the three stages have different shapes

Symmetry would be prettier but wrong. Each stage's shape matches its real nature:

- **X2T — multimodal convergence (many-in → one-out).** Several source modalities
  (and, later, several inputs) converge into a single text track. One config object.
- **T2T — serial chain with optional fork/merge (ordered).** Order is meaning:
  clean → extract glossary → translate. A list where position = execution order. Each
  node is *the same kind of thing* (text→text), differing only by prompt. This is why
  "add a capability" = "add a prompt," not "write a feature": summarize, rewrite,
  ELI5, tone-shift are all just T2T nodes. The translate node is special only in that
  it gets the glossary injected.

  In addition, a node may declare `fork_to` (replicate the running Transcript into N
  named variants) or `merge_from` (collapse named variants back into one Transcript,
  storing each variant's text under `Segment.meta["text_<variant>"]`). This is **not**
  a general DAG — it is a strictly controlled, data-driven way to run the same chain
  over multiple target languages or editorial angles in parallel. Variants execute in
  parallel within the stage; T2X outputs then select which variant to consume via
  `variant`.
- **T2X — parallel fan-out (one-in → many-out).** Outputs are independent siblings
  reading the same data hub. They run concurrently and *one failing must not abort the
  others* (`asyncio.gather` with per-output error capture in the orchestrator). This
  is why a new output format costs <10%: it's a pure addition that touches nothing
  else.

## Why "config follows implementation, not stage"

A slot's configuration is declared by **what's plugged into it**, via each provider's
`param_schema()` (`interfaces/_common.py::ParamSpec`). Consequences:

- The UI renders a node's form from the *selected provider's* schema. faster-whisper
  shows VAD/diarization toggles; a multimodal-LLM X2T shows a `prompt` field.
- **A prompt is not a property of the T2T stage.** It's a property of LLM-class
  implementations. An LLM in the X2T slot takes a transcription prompt; a deterministic
  TTS in T2X takes none. We surface `prompt` as a first-class field on node configs
  because it's common, but its *relevance* is decided by the provider.

This is why the config structures differ across stages (X2T single, T2T list, T2X
list) and why we don't force a uniform schema. In MVP the schema is consumed lightly
(validation + which fields to show). In V1 it feeds an auto-generated form (RJSF).
**Design the data now, defer the auto-form.**

## Why the glossary is infrastructure, not a feature

Consistent terminology is the difference between "machine translation" and "usable
professional output," especially for technical/education content. So the glossary is
in the **quality floor**, alongside length-constrained paraphrase and BGM
preservation — not in the "nice polish later" bucket. It needs both:

- **Active management**: pre-seed terms before the first video; view/edit them.
- **Passive accumulation**: a fix at a proofreading point writes back via
  `upsert_term`, so the next run is already smarter.

Terms carry a **`target_lang` dimension** because one glossary must serve many target
languages in a fork/merge pipeline: `''` rows are language-neutral (applied to every
target); language-specific rows (`'my'`, `'th'`, ...) override the neutral ones for
that target only. The orchestrator resolves the language of each variant from the
node's `target_lang` param, falling back to the variant name (fork variants are named
after their target language), and fetches the matching term set per variant.

It's injected into the translate node's prompt as a *mandatory* term map. This is also
the seed of the moat (see below). Grouping, semantic match, team sharing, and
import/**export** are deferred to V1+ — and export is intentionally kept *controlled*,
because the moat is "the system already knows your preferences," not "here's a CSV you
can take to a competitor."

## Why local-first, WebSocket, no gRPC/Docker/remote node (yet)

MVP is a single local process. Data never leaves the machine (the actual
differentiator vs cloud SaaS), progress streams over a **WebSocket** (`/ws/run`),
and that's all the transport we need. gRPC, Docker-on-desktop, and a LAN compute node
solve a *V1* problem (heavy GPU work on a separate box) and would be pure overhead
now. Heavy model deps are optional extras imported lazily, so the spine stays light
and the mock pipeline always runs.

## The provider registry is a dict on purpose

`providers/registry.py` is an explicit dict lookup. Registering a provider is one
line. A dynamic plugin/entry-point/auto-discovery framework is a V1+ concern and would
be premature machinery. Resist "improving" it.

## How the orchestrator ties it together

`pipeline/orchestrator.py`:

1. Resolve a resume point (or an explicit `start_stage` for single-stage rerun).
2. **X2T**: run provider (off the loop via `to_thread`) → persist Transcript. If
   `pause_after_x2t` and not resuming, emit `PAUSED` and stop (human review).
3. **T2T**: run the enabled nodes **in order**, injecting the glossary per variant
   (each variant gets neutral terms plus its own target-language terms). A node with
   `fork_to` replicates the current Transcript into named variants that continue
   through the rest of the chain in parallel; a node with `merge_from` collapses those
   variants back into a single Transcript, storing each variant's text in
   `Segment.meta`. Nodes with `review=true` emit `REVIEW_REQUIRED`. Persist the variant
   set so resume/rerun keep working.
4. **T2X**: run enabled outputs **in parallel**; each output selects the T2T variant
   it consumes via `variant`. Capture per-output errors so one failure doesn't kill the
   batch; persist each artifact in its own sub-workdir so siblings do not overwrite
   each other.

Providers stay sync; the orchestrator owns all concurrency and all event emission.
A sync provider's `on_progress(msg, frac)` is bridged onto the async event channel.

## Extending the system — the litmus tests

Before adding anything, check it against the locks:

- New translation-like capability? → a **prompt** on a T2T node. Not code.
- New deliverable (podcast, highlights, SEO description)? → a new **T2X sibling**.
  Touches nothing else.
- New ASR/TTS engine? → a new **provider** + one line in the registry.
- Tempted to add stages, edges, or a node editor? → **stop.** That breaks lock #2/#3.
- Tempted to assume timing exists, or to add an ffmpeg flourish because it's easy? →
  **stop.** Check `is_timed`; ask "does the closed loop need it."

If a requested change can't be expressed as (new prompt | new provider | new T2X
sibling | new config field declared by a provider), it probably conflicts with the
architecture — surface that rather than bending the spine.
