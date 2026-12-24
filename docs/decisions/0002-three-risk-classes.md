# 0002. Three risk classes per tool

- Date: 2026-12-24
- Status: accepted

## Context
The project's claim is that escalation should depend on what an action does.
That needs a fixed taxonomy every tool is tagged with.

## Options
1. Binary: read-only vs side-effect.
2. Three classes: read / write (undoable) / irreversible.
3. Continuous risk score per tool.

## Decision
Option 2. It mirrors the read-only and destructive hints that MCP tool
annotations already express, is easy to explain, and gives three calibration groups.

## Consequences
- Each class gets its own threshold and its own wrong-action budget.
- Edge cases (e.g. overwriting a file is "write" but loses data) are documented in
  the tool description; revisit if results show the classes are too coarse.
