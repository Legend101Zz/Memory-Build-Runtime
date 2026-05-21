# AGENTS.md

## Project

This repository is the MVP implementation of Memory Build Runtime (MBR): a harness-agnostic local memory service/library for AI coding agents.

MBR stores durable beliefs as canonical JSON artifacts, not vector chunks or loose notes. Raw evidence is append-only. All artifact changes happen through structured `ArtifactOps`. Derived layers build readable markdown, a SQLite IR, and runtime context packets for agents.

## Source Of Truth

The architecture source is:

`/Users/comreton/Desktop/memory-layer/memory-architecture-FINAL.md`

Read it before changing core behavior. If implementation and architecture disagree, either update the implementation to match the architecture or record a conscious MVP deviation in `docs/decisions.md`.

## Core Invariants

- Evidence is append-only. Do not delete or rewrite `events.jsonl` except through a future explicit retention policy.
- Artifact JSON is canonical. Markdown is rendered and regenerable.
- The IR SQLite database is derived. It can be dropped and rebuilt from artifact JSON.
- Runtime sessions are ephemeral. They must not mutate source artifacts directly.
- Every durable claim must cite evidence IDs.
- Every accepted patch must validate before commit.
- ArtifactOps are the only source-state mutation interface.
- V2 supports `entity`, `task`, `decision`, `procedure`, `project`, and `contradiction` artifacts. Do not reintroduce entity-only behavior unless it is recorded as a conscious deviation.
- The project must stay harness-agnostic. Do not make Codex, Claude Code, Cursor, Aider, SWE-agent, one IDE, one LLM provider, or one workflow a hard dependency.

## Coding Style

- Python code lives under `src/mbr`.
- Prefer small modules with explicit responsibilities: `evidence`, `source`, `compiler`, `ir`, `runtime`, `daemon`, `api`, and `adapters`.
- Use Pydantic models for canonical schemas and validation.
- Use `pathlib.Path`, `sqlite3`, `json`, and deterministic file writes.
- Keep generated markdown deterministic and plain.
- Avoid hidden global state. Pass the memory root explicitly or through `MemoryStore`.

## Test Requirements

Run:

```bash
pytest
```

Core behavior should have tests for:

- evidence append and dedupe hash behavior
- patch validation and atomic apply
- create/add/update/supersede/stale/link/noise ops
- markdown rendering
- SQLite IR rebuild
- session open and context packet generation
- acceptance-style inspection questions for packet claims

## How To Run

Install in editable mode:

```bash
python -m pip install -e ".[dev]"
```

Initialize a memory root:

```bash
mbr init .memory
```

Submit evidence:

```bash
mbr event submit --kind user_msg --content "User likes hiking" --source-pointer "manual:demo"
```

Apply a structured patch:

```bash
mbr patch apply patch.json
```

Rebuild derived layers:

```bash
mbr ir rebuild
```

Open a runtime context packet:

```bash
mbr context "user hiking preference"
```

## What Not To Change Casually

- Do not make markdown editable source.
- Do not bypass `ArtifactPatch` and mutate artifact JSON directly in product code.
- Do not treat vector search as the primary memory source.
- Do not make the CLI the core architecture. The CLI is just one adapter.
- Do not make a specific LLM provider required for local core tests.
- Do not collapse evidence, artifacts, IR, and runtime into one store.

## Harness-Agnostic Design Rules

- Core APIs must accept plain data structures and return plain data structures.
- Adapter code belongs under `adapters/` or a small boundary module, not deep inside core logic.
- Agents should integrate through `submit_event`, `open_session`, `request_context`, and `close_session`.
- Store harness-specific notes in `adapters/harnesses/*.md`; keep core code generic.
- Avoid assumptions about prompts, terminal sessions, IDE tabs, model names, or tool-call formats.

## Docs Update Protocol

When changing architecture-relevant behavior:

1. Update `docs/v2-implementation-status.md`.
2. Record tradeoffs in `docs/decisions.md`.
3. Update `docs/v2-testing-plan.md` when tests change.
4. Update `docs/v2-adapter-contract.md` when public integration contracts change.
5. Update `docs/v2-production-readiness-audit.md` when production gaps are closed or new gaps are found.
6. Keep docs concise and implementation-aligned.
