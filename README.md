# Escalate

![ci](https://github.com/pratyush38raj/escalate/actions/workflows/ci.yml/badge.svg)

**A cheaper agent that knows when not to trust itself.** A small local model does
most of the work. Each step it proposes is scored for confidence and tagged by
risk (read, write, irreversible). Risky or uncertain steps escalate to a frontier
model. You set a risk budget, e.g. *at most 1 wrong write action per 100*, and the
thresholds are calibrated to respect it.

> Status: **week 1 of 4** (started 24 Dec 2026). Nothing below "Results" is real yet.

## Why
Routers that send easy requests to cheap models exist. What they don't do is
treat `read_file` and `make_payment` differently. Escalate's thresholds depend on
what an action *does*, and come with a statistical bound on wrong actions per risk class.

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,llm]"
cp .env.example .env            # add your frontier API key
pre-commit install
pytest                          # all green; xfail = planned work
escalate tasks                  # list the benchmark tasks
escalate run --model ollama_chat/qwen3.5:9b --exploratory   # needs Ollama running
```

## How results are logged
Every evaluation writes `runs/<timestamp>_<commit>_<name>/` with `config.json`,
`meta.json` (git commit, seed, package versions, cost, duration) and `metrics.json`.
**Official runs refuse to start with uncommitted changes**, so every number in this
README maps to one commit. Exploratory runs go to `runs/_scratch/` (git-ignored).
See `docs/decisions/` for design decisions and `DEVLOG.md` for the daily log.

## Results
_Coming in week 3. Each number will cite its run ID._

## Limitations
- The sandbox is a mock world; real tools fail in messier ways.
- Calibration assumes future tasks resemble the calibration tasks.
- (Add honestly as you find them.)

## Use of AI assistance
Planning and the initial scaffold (run logger, sandbox, test specs) were drafted with
an AI assistant. The routing, calibration and evaluation code, and all results, are my own work.
Update this section to stay accurate.

## License
MIT
