# Escalate

![ci](https://github.com/pratyush38raj/escalate/actions/workflows/ci.yml/badge.svg)

**A cheaper agent that knows when not to trust itself.** A small local model does
most of the work. Each step it proposes is scored for confidence and tagged by
risk (read, write, irreversible). Risky or uncertain steps escalate to a frontier
model. You set a risk budget, e.g. *at most 10 wrong actions per 100*, and the
thresholds are calibrated to respect it.

> Status: **tested on held-out tasks**. The numbers below come from real runs.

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
python -m pytest                # all green
escalate tasks                  # list the benchmark tasks
escalate run --model ollama_chat/qwen3.5:9b --exploratory   # needs Ollama running
escalate run --model ollama_chat/qwen3.5:9b --samples 3 \
  --frontier anthropic/claude-sonnet-5-6 --policy policies/budget-10.json --check \
  --exploratory                   # with escalation
```

## How results are logged
Every evaluation writes `runs/<timestamp>_<commit>_<name>/` with `config.json`,
`meta.json` (git commit, seed, package versions, cost, duration) and `metrics.json`.
**Official runs refuse to start with uncommitted changes**, so every number in this
README maps to one commit. Exploratory runs go to `runs/_scratch/` (git-ignored).
See `docs/decisions/` for design decisions and `DEVLOG.md` for the daily log.

## Results
I kept the 40 even tasks aside and only ran them at the end. The test and the pass
rule were written down before any of those runs ([ADR 0007](docs/decisions/0007-held-out-test.md)),
so I couldn't move the goalposts afterwards. All five runs use the same code (commit
`033026c`, only run results added since). Local model `qwen3.5:9b` sampled 3 times,
`claude-sonnet-5-6` for escalation, 10% budget. A decision counts once even if the
wording changes between runs.

| Policy | Run | Tasks passed | Cost ($) | Calls to Claude | Local write/irreversible decisions | Wrong | 95% upper bound | Wrong actions run |
|---|---|---|---|---|---|---|---|---|
| Claude only | `20261225-173151_033026c6_heldout-frontier` | 39/40 | 0.83 | 187 | 0 | - | - | 0 |
| **Mine: thresholds + second opinion** | `20261225-173920_53106bba_heldout-mine` | 37/40 | 0.15 | 29 | 51 | 1 | 9.0% | 1 |
| Escalate every irreversible step | `20261225-184009_7cd610e4_heldout-rule` | 39/40 | 0.29 | 59 | 24 | 0 | 11.7% | 0 |
| One global threshold | `20261225-195846_5a4d21d8_heldout-global` | 36/40 | 0.11 | 21 | 56 | 2 | 10.8% | 2 |
| Local only | `20261225-211400_4fb908e3_heldout-local` | 37/40 | 0.00 | 0 | 80 | 5 | 12.7% | 5 |

`python scripts/score_heldout.py` prints this table and writes
`results/heldout_summary.json` and `results/heldout_steps.json` (for the dashboard). The
raw step logs aren't in git; they're attached to the GitHub release.

- Mine passed: 1 wrong out of 51 local writes and irreversible steps, half the calls to
  Claude that the simple rule needs, and about a fifth of the cost of using Claude alone.
- One threshold for everything let 2 wrong actions through and went over 10%. Splitting
  by risk class is what kept it under.
- The part I found most interesting: the model agreeing with itself doesn't mean it's
  right. If it falls for a look-alike address, it falls for it every time. A second check
  that only sees my request caught most of those.

### How stable are these numbers?
Resampling the 40 tasks 5,000 times (`python scripts/bootstrap_heldout.py`) gives 95%
ranges. Against the rule, mine saves 18 to 43 calls to Claude and loses 0 to 5 tasks.
It costs 12% to 24% of using Claude alone. So the savings hold up, while the drop in
tasks passed could just be noise.

### Dashboard
```bash
pip install -e ".[dashboard]"
python -m streamlit run dashboard/app.py
```
Five tabs: the results above, a budget explorer that relearns the thresholds as you
move the budget, every escalation sorted into saves and false alarms, why agreement
between samples can't catch a mistake the model makes every time, and how much
evidence a bound needs. It reads only `results/heldout_summary.json` and
`results/details.json`, so it works on a fresh clone. `python scripts/export_details.py`
rebuilds the second file from the raw logs.

## Limitations
- The sandbox is a mock world; real tools fail in messier ways.
- Calibration assumes future tasks resemble the calibration tasks.
- One wrong payment still ran (task 020). The amount came from a file, and the
  checker never looks at files.
- The 10% covers writes and irreversible steps together. Irreversible alone was 1 wrong
  in 27, which is a bound of about 17%.
- Just escalating every irreversible step was safer: 0 wrong and 2 more tasks passed.
  Mine is cheaper, not safer.
- Every wrong action came from a trap task, so the error rate depends on how many
  traps are in the set. The held-out tasks were made the same way as the others, so
  they aren't fully unseen.
- It rests on about 150 distinct decisions. Small numbers, thin margins.

## Future work
- Test the same frozen policy on about 400 fresh tasks, to tighten the bound.
- Run it on an external benchmark written by other people, such as AgentDojo.
- Let the second opinion see amounts that come from files, the gap that let task 020
  through.

## Use of AI assistance
I picked the idea and the plan, made the calls written down in docs/decisions, and ran
and checked every experiment myself. Claude helped along the way with the project
structure, getting past roadblocks, and parts of the code (including the results
dashboard), the test tasks and the docs.
I reviewed, tested and edited everything before it went in.

## License
MIT
