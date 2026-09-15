# restudio Model API

FastAPI wrappers that turn the heavy models needed by [restudio](https://github.com/restudio) into local HTTP services. The restudio app itself keeps using the remote DeepSeek LLM endpoint; everything else (ASR, forced alignment, TTS, separation, VAD, diarization, time-stretch) can run on your own GPU and be exposed via this project.

Designed for an **NVIDIA V100 16GB** (no BF16, only FP16) — all selected checkpoints are public and fit comfortably on that card.

## Why this exists

restudio has a clean adapter layer in `media/asr.py`, `media/tts.py`, `media/timing.py`, etc. that already expects a remote URL. Instead of maintaining a fleet of unrelated tools, this repo provides one consistent FastAPI project that exposes the exact endpoints those adapters call.

## Model choices (re-checked from Hugging Face, 2026-07-09)

| Capability | Selected checkpoint | Safetensors size | Params | Why |
|------------|--------------------:|-----------------:|--------|-----|
| **ASR** | `Qwen/Qwen3-ASR-1.7B-hf` | **1.94 GB** | 2.04B | SOTA open ASR, 30 languages + 22 Chinese dialects, robust to BGM |
| **Forced alignment** | `Qwen/Qwen3-ForcedAligner-0.6B-hf` | **0.88 GB** | 0.92B | Word-level timestamps for the ASR output |
| **TTS (voice clone)** | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | **1.84 GB** | 1.93B | Fast discrete LM, 3-second voice clone, streaming capable |
| TTS alternative | `openbmb/VoxCPM2` | 2.18 GB | 2.29B | 48 kHz, 30 languages, but slower diffusion architecture |

V100 memory budget: one model per process is the safest plan. Even ASR + Aligner + TTS together (~4.7 GB of weights) would fit in 16 GB, but concurrent inference would be tight. The recommended deployment is **one service per process** (see scripts below).

## API surface

All endpoints are multipart unless noted. They mirror the contracts used by restudio's remote adapters.

| Endpoint | Purpose | restudio `.env` key |
|----------|---------|---------------------|
| `POST /audio/transcriptions` | ASR + optional forced alignment → timed segments | `RESTUDIO_ASR_API_URL` |
| `POST /align` | Forced alignment on arbitrary transcript | (custom) |
| `POST /tts` | Voice-clone TTS from reference audio | `RESTUDIO_TTS_API_URL` |
| `POST /stretch` | Pitch-preserving time-stretch | `RESTUDIO_ALIGN_API_URL` |
| `POST /separate` | Vocal/accompaniment separation | `RESTUDIO_SEP_API_URL` |
| `POST /vad` | Silence anchors | `RESTUDIO_VAD_API_URL` |
| `POST /diarize` | Speaker diarization | `RESTUDIO_DIAR_API_URL` |
| `POST /v1/chat/completions` | Optional LLM proxy to DeepSeek | (optional) |
| `GET /files/{name}` | Download generated audio files | — |
| `GET /health` | Health check | — |

## Installation

```bash
# 1. Clone and enter the project
cd restudio-model-api

# 2. Create a fresh Python 3.11/3.12 environment
python -m venv .venv
source .venv/bin/activate

# 3. Install Qwen3-ASR/Aligner support from source (until it lands in a stable release)
pip install git+https://github.com/huggingface/transformers

# 4. Install the wrapper and the model extras you need
pip install -e ".[asr,tts,align,media]"

# 5. Copy and edit config
cp .env.example .env
# edit .env: set MODEL_API_BASE_URL, MODEL_API_LLM_API_KEY, etc.
```

**Note for V100:** FlashAttention 2 is not supported on sm70. The wrapper automatically falls back to `sdpa` attention when `flash-attn` is missing.

## Run modes

### Development: all-in-one

```bash
uvicorn restudio_model_api.main:app --host 0.0.0.0 --port 8000
```

### Production: one model per process

This keeps memory predictable and avoids model contention on a single V100.

```bash
# terminal 1
MODEL_API_SERVICES=asr uvicorn restudio_model_api.main:app --port 8001

# terminal 2
MODEL_API_SERVICES=align uvicorn restudio_model_api.main:app --port 8002

# terminal 3
MODEL_API_SERVICES=tts uvicorn restudio_model_api.main:app --port 8003

# terminal 4 (light media utilities)
MODEL_API_SERVICES=stretch,sep,vad,diar uvicorn restudio_model_api.main:app --port 8004
```

Then point restudio `.env` to the correct ports:

```env
RESTUDIO_ASR_API_URL=http://localhost:8001
RESTUDIO_TTS_API_URL=http://localhost:8003
RESTUDIO_ALIGN_API_URL=http://localhost:8004
RESTUDIO_SEP_API_URL=http://localhost:8004
RESTUDIO_VAD_API_URL=http://localhost:8004
RESTUDIO_DIAR_API_URL=http://localhost:8004
```

If you set `MODEL_API_API_KEY`, every request must include `Authorization: Bearer <key>`.

## Example calls

### ASR

```bash
curl -X POST http://localhost:8001/audio/transcriptions \
  -F file=@sample.wav \
  -F language=Chinese \
  -F align=true
```

Response:

```json
{
  "text": "完整转写文本",
  "language": "Chinese",
  "segments": [
    {"text": "第一句", "start": 0.0, "end": 2.1},
    {"text": "第二句", "start": 2.1, "end": 4.5}
  ]
}
```

### TTS (voice clone)

```bash
curl -X POST http://localhost:8003/tts \
  -F text="这是要合成的目标文本" \
  -F reference_audio=@ref.wav \
  -F ref_text="参考音频的原文" \
  -F language=Chinese
```

Response:

```json
{"audio_url": "http://localhost:8003/files/abc123.wav"}
```

`ref_text` is optional; if omitted the model runs in `x_vector_only_mode` (lower clone quality but no transcript needed).

The optional `model` field selects the engine:

| `model` value | Engine | Languages |
|---------------|--------|-----------|
| `qwen3-tts` (default) | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | ~10 (zh, en, ja, ko, de, fr, ru, pt, es, it) |
| `voxcpm2` | `openbmb/VoxCPM2` | ~30 — needed for Burmese/Thai/Khmer targets |
| anything else | treated as a raw HF checkpoint id | — |

`language` accepts Qwen3 names (`Chinese`) or ISO tags (`zh-CN`, `my`, `th`); tags are normalized for Qwen3-TTS. Engines are swapped on demand (the previous one is unloaded first — see `GET /admin/status`, `POST /admin/unload`), so a single tts process can serve both models on one V100, one at a time.

### Forced alignment

```bash
curl -X POST http://localhost:8002/align \
  -F file=@sample.wav \
  -F transcript="The exact transcript" \
  -F language=English
```

## TTS vs. VoxCPM2

`Qwen3-TTS-1.7B-Base` is the DEFAULT because:

- Discrete LM architecture is faster and supports streaming.
- Weights are slightly smaller (1.84 GB vs 2.18 GB).
- It has an official `qwen-tts` package and an existing vLLM-Omni path.

But Qwen3-TTS only covers ~10 languages. restudio's small-language targets
(Burmese, Thai, ...) need `openbmb/VoxCPM2` (48 kHz, ~30 languages). Both
engines are implemented; select per request with `-F model=voxcpm2` on `/tts`,
or set `MODEL_API_VOXCPM_MODEL` to point at a specific checkpoint. The
`VoxCPMTTSEngine` binding dispatches duck-typed over known entry points — if a
new VoxCPM release changes its API, adjust `engines/engines.py::VoxCPMTTSEngine`.

## LLM proxy

The `llm` service is optional. If you want all external calls to pass through this gateway, set `MODEL_API_LLM_BASE_URL` and `MODEL_API_LLM_API_KEY` and mount `llm`. Otherwise, leave restudio pointing directly at DeepSeek.

## License

MIT. Model weights are governed by their own licenses (Apache-2.0 for the Qwen3 checkpoints selected here).
