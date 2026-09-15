#!/usr/bin/env bash
set -euo pipefail

# Usage: run_single.sh SERVICE PORT
# Example: run_single.sh asr 8001
SERVICE=${1:-asr}
PORT=${2:-8001}

MODEL_API_SERVICES="$SERVICE" uvicorn restudio_model_api.main:app --host 0.0.0.0 --port "$PORT"
