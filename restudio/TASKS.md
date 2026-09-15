# TASKS.md — ordered backlog

Work top-to-bottom. Each task says **what**, **where**, and **done-when**. Keep
`pytest` green after every task (the spine runs on mocks; don't break it).

> Legend: 🟢 = scaffold present, fill it in · 🟡 = partial/functional, extend · ⬜ = new

---

## Milestone 0 — verify the spine (no code)
- [ ] Run `pip install -e ".[dev]"` then `pytest`. All tests pass on mock providers.
- [ ] Run `uvicorn restudio.main:app --reload`; `GET /health` and `GET /api/providers`
      return data. Read `CLAUDE.md` + `docs/ARCHITECTURE.md` + `docs/PRD.md`.

## Milestone 1 — first REAL output: transcript → subtitles
Goal: a real video in → real bilingual `.srt` out. Smallest end-to-end real path.

1. 🟢 **faster-whisper X2T** — `providers/x2t/faster_whisper.py`
   - Implement transcription with word timestamps; set absolute ms on Segments.
   - Done-when: a short mp4 produces a `Transcript` with correct timing.
2. 🟡 **LLM translate node** — `providers/t2t/llm.py`
   - Already functional for short input. Add: stash original text into
     `Segment.meta['source_text']` before replacing with the translation (so the
     subtitle output can be bilingual). Verify glossary injection works against a
     real endpoint (set `.env`).
   - Done-when: translated Transcript keeps source text in meta; glossary terms honored.
3. 🟡 **Subtitle output** — `providers/t2x/subtitle.py` (already builds bilingual SRT)
   - Done-when: real run yields a correct bilingual `.srt`.
4. ✅ **Checkpoint**: `provider: faster_whisper` + `llm` + `subtitle` produces a real
   bilingual subtitle file from a real video. Mocks still pass.

## Milestone 2 — BGM preservation + long-video robustness
5. 🟢 **Vocal separation** — `media/separation.py` (Demucs). Wire into faster_whisper
   X2T when `params['separate_bgm']`; keep accompaniment path on the Transcript meta.
6. 🟢 **VAD silence anchors** — `media/vad.py` (Silero). Prevent segments spanning long
   pauses; carry anchors for the dubbing stage. (F1.4 teaching-pause protection.)
7. 🟡 **Long-input chunking in LLM T2T** — `providers/t2t/llm.py` (see its TODO):
   sentence-boundary chunks with overlap + glossary/decided-terms injected per chunk.
   - Done-when: a 30+ min transcript translates consistently without context loss.

## Milestone 3 — the flagship: dubbed video
8. 🟢 **Time-stretch align** — `media/timing.py` (Rubberband/atempo, cap ±~12%).
9. 🟢 **Dubbed video T2X** — `providers/t2x/dubbed_video.py` (full spec in the file):
   TTS voice-clone per segment (CosyVoice2/F5-TTS) → align → place on vocal track
   honoring silence anchors → re-mix with locked accompaniment → (optional) burn ASS
   → mux onto original video.
   - Use `media/ffmpeg_ops.py` (functional) for extract/mix/burn/compose.
   - Done-when: real video in → dubbed video out with original BGM preserved and
     teaching pauses intact.
10. ⬜ **Emotion passthrough**: add a small T2T node (or extend translate prompt) that
    emits an emotion label into `Segment.meta`; dubbed_video passes it to the TTS.

## Milestone 4 — glossary UX + human-in-the-loop
11. 🟡 **Glossary extraction node**: configure a `llm` T2T node with id `glossary`,
    `review=true`, prompt = "extract top terms + suggested translations". On
    `REVIEW_REQUIRED`, the client shows terms; confirmed terms call
    `PUT /api/glossary/{id}/term`. (Active management, F4.2.)
12. ⬜ **Proofreading writeback**: at the post-X2T pause and the post-translate review,
    edits that change a term should `upsert_term` (passive accumulation, F4.4).
13. ⬜ **Resume/rerun endpoints or WS flags** already supported by the orchestrator
    (`start_stage`, `resume_past_pause`) — ensure the client uses them (F6.2/F6.3).

## Milestone 5 — multi-format re-generation (the differentiator)
14. 🟡 **Blog output** — `providers/t2x/blog.py` (functional). Verify it runs in the
    parallel fan-out alongside dubbed_video + subtitles.
15. ⬜ **Show-notes / highlights / chapter timestamps**: add as additional `llm` T2T
    nodes or T2X outputs (prompts only — this is the whole point of the abstraction).
    Each new output is an independent T2X sibling; do not touch the spine.

## Milestone 6 — minimal UI (optional for MVP; see frontend/README.md)
16. ⬜ Local web UI: 3-stage accordion (render forms from `/api/providers` schemas),
    glossary table, run over `/ws/run` with live progress, proofreading panels.
    NO node-graph editor. Tracks via wavesurfer.js + Canvas (not 1000s of DOM nodes).

## Milestone X — audit fixes & optimization round (COMPLETED)

Follow-up to the 2026-08-07 audit round (see `docs/PROJECT_AUDIT.md` in the monorepo
root): 20 issues found, all fixed across Phases A–E. Tests now 188 passing + 6
skipped, `ruff check` clean.

### Phase A — P0 fixes (real-path correctness)
- [x] **A1 X2T persistent workdir** — `interfaces/x2t.py` gains `workdir`; the
      orchestrator passes `<project workdir>/x2t`, so the separated accompaniment
      survives for later BGM re-mix.
- [x] **A2 demucs output format** — `media/separation.py`: dropped the invalid
      `--mp3` argument; accompaniment kept as WAV.
- [x] **A3 VAD silence anchors** — `media/vad.py`: anchors now travel as segment
      metadata instead of a text-duplicating re-split.
- [x] **A4 dubbing BGM fallback** — `providers/t2x/dubbed_video.py`: explicit
      `on_missing_bgm` param, silent fallback by default (never quietly mixes the
      original audio back in).
- [x] **A5 real-path contract tests** — `tests/test_real_path_contract.py` locks the
      real-provider contracts without needing heavy deps installed.

### Phase B — P1 correctness
- [x] **B1 CosyVoice fixes** — `media/tts.py`: model dir from settings, `ref_text`,
      instruct2 / cross_lingual fallbacks.
- [x] **B2 token budget** — `providers/t2t/llm.py`: CJK-aware token estimation +
      `max_output_tokens` budget.
- [x] **B3 RunManager** — `pipeline/run_manager.py` + `api/runs.py`: run ids, project
      lock, cancel, WS attach, paused state, `/api/runs`.
- [x] **B4 multimodal X2T payload** — `providers/x2t/multimodal_llm.py`: sends the
      extracted audio, not the whole video file.
- [x] **B5 minor API fixes** — removed a duplicate query param; frontend
      `pipelineTemplates.ts` corrected to include the `/pipeline-templates` path
      segment.

### Phase C — P1 quality infrastructure
- [x] **C1 glossary injection** — `providers/t2t/llm.py`: per-chunk term filtering
      plus a size cap.
- [x] **C2 quality judge** — `providers/t2t/quality_judge.py`: auto-scoring T2T node
      + score badges in the frontend.

### Phase D — P2 features
- [x] **D1 batch queue** — FIFO `QUEUED` runs in `pipeline/run_manager.py`
      (one run executes at a time; one active/queued run per project).
- [x] **D2 voice asset library** — `voices/store.py` + `api/voices.py`
      (+ `contracts/voice_asset.py`).
- [x] **D3 word-level alignment** — `media/alignment.py` wired through the
      ASR/dubbing path.
- [x] **D4 subtitle conventions** — `providers/t2x/subtitle.py`: line wrap + CPS
      diagnostics (`tests/test_subtitle_conventions.py`).
- [x] **D5 translate refine pass** — `providers/t2t/llm.py` (`refine` param).
- [x] **D6 length post-validation** — `providers/t2t/llm.py` flags
      `meta['length_overflow']` on timed sources.
- [x] **D7 cost observability** — token/cost reporting on LLM calls
      (`media/llm.py`).
- [x] **D8 large-v3-turbo** — model option in
      `providers/x2t/faster_whisper.py` `param_schema`.

---

### Definition of done for MVP
A real long video, processed locally, yields **dubbed video + bilingual subtitles +
blog**, with a glossary that is pre-seedable, enforced during translation, and grown
from proofreading. BGM preserved, teaching pauses intact, resume/single-stage rerun
works, and the mock spine + tests remain green.

### Explicitly OUT of MVP (do not build now)
Node editor, dynamic plugin registry, scenario templates/auto-forms, four-track
timeline polish, lip-sync (LatentSync/MuseTalk), multi-channel publishing (OAuth),
project version history, glossary export/team-share, remote/LAN compute node,
Docker-on-desktop, gRPC, freeze-frame retiming, OCR/plain-text inputs. (See PRD §12.)
