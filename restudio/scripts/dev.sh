#!/usr/bin/env bash
set -euo pipefail
# Start the backend in dev mode.
uvicorn restudio.main:app --reload --port 8000
