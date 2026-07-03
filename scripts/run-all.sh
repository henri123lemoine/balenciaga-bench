#!/bin/sh
# Sequential by design: each run ends in interactive human scoring.
set -e
cd "$(dirname "$0")/.."

run() { uv run inspect eval balenciaga_bench.py --model "$1" -T agent="$2" -T clarify=1 --reasoning-effort "$3"; }

run anthropic/claude-haiku-4-5-20251001 claude-code max
run anthropic/claude-sonnet-5 claude-code max
run anthropic/claude-fable-5 claude-code max
run openai/gpt-5.5 codex-cli xhigh
run google/gemini-3.1-pro-preview gemini-cli max
