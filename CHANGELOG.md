# Changelog

Format: one section per tagged release. Tags follow the milestones.

## [1.0.0] - 2026-12-26
First public release. The 40-task held-out test, written up as a pilot.
### Added
- Results dashboard with five tabs (`dashboard/app.py`) and the small result files it reads (`results/`).
- Bootstrap ranges for the held-out results.
- Raw step logs for every official run, attached to the GitHub release.
### Changed
- The quickstart uses `python -m pytest`, and the README has a Future work section.

## [0.3.0] - 2026-12-26
Calibrated routing, tested on held-out tasks.
### Added
- Clopper-Pearson bound, a threshold per risk class, policy files the CLI can load.
- Escalation to the frontier model inside the agent loop (`--frontier`, `--policy`).
- Second opinion on irreversible steps (`--check`) and a rule that emails need an address.
- Tasks 041 to 080.
- Scripts to replay the logs, get a second opinion on logged steps and score the held-out runs.
- ADR 0006 (risk budget) and ADR 0007 (held-out test).
### Results
- Held-out test passed. See the README.

## [0.2.0] - 2026-12-25
Confidence signals and calibration data.
### Added
- Each step sampled 3 times, with agreement scored with and without free text.
- Whether the request names the target of an action.
- Right or wrong labels for write and irreversible steps, from a list of correct changes per task.
- Tasks 021 to 040 and calibration runs on the odd tasks.
- ADR 0004 (task split) and ADR 0005 (wrong-step labels).

## [0.1.0] - 2026-12-25
Baselines.
### Added
- Run logger with a clean-tree check for official runs.
- Mock sandbox with 15 tools tagged by risk class.
- Tasks 001 to 020 with deterministic checks, agent loop, SQLite step log and CLI.
- Local model choice (ADR 0003), frontier and local baseline runs.
- Starter and router specs as strict-xfail tests.
