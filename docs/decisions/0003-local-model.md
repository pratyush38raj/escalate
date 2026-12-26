# 0003. Local model: qwen3.5:9b

- Date: 2026-12-25
- Status: accepted

## Context
I need a local model that can call tools and fits on my 16 GB MacBook Air.

## Options
1. qwen2.5:7b, the older one named in the README.
2. qwen3.5:9b, newer, 7.6 GB on disk (`ollama list`, model ID d63f830f28d5).

## Decision
Use qwen3.5:9b.

## Consequences
- Passed all 5 starter tasks in a practice run, not an official one.
- Five tasks don't say much, so I need harder ones.
- Served with Ollama 0.40.25 (`ollama -v`, checked 2026-12-26). Record the version again if it changes before later runs.
