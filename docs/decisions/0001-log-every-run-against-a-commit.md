# 0001. Log every run against a commit

- Date: 2026-12-24
- Status: accepted

## Context
Results in an LLM project drift with prompts, model versions and seeds. A number
in the README is worthless if nobody can say which code produced it.

## Options
1. Log runs loosely (notebook outputs, screenshots).
2. Use an experiment tracker service.
3. A small in-repo run logger tied to git.

## Decision
Option 3: `escalate.runlog.start_run` writes config, seed, git commit, package
versions, cost and metrics to `runs/<timestamp>_<commit>_<name>/`. Official runs
refuse to start on a dirty working tree.

## Consequences
- Every reported number cites a run ID that maps to one commit.
- Before an official run, commit code *and* the previous run's summary files.
- Raw step logs (`*.sqlite`) are git-ignored and attached to GitHub Releases instead.
