#!/usr/bin/env bash
set -euo pipefail
REPO_URL="${1:-https://github.com/kaicreator-mm/restudio.git}"
COMMIT_MSG="${2:-feat: establish Restudio v0.2.0 baseline}"
rm -rf .git
git init
git add .
git commit -m "$COMMIT_MSG"
git branch -M main
git remote add origin "$REPO_URL"
git push -u origin main --force
