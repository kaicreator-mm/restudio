#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

# Run every service in a single process. Best for development; on a V100 prefer
# one model per process (see README).
MODEL_API_SERVICES=asr,align,tts,stretch,sep,vad,diar,llm \
  uvicorn restudio_model_api.main:app --host 0.0.0.0 --port 8000
