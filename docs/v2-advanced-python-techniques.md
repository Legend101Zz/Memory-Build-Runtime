# V2 Advanced Python Techniques

MBR v2 uses advanced Python only where it protects architecture invariants.

## Pydantic Strict Models

Events, claims, artifacts, patches, commits, sessions, and packets are Pydantic models with `extra="forbid"`. Unknown fields fail fast instead of becoming silent source-state drift.

## Discriminated Unions

`ArtifactOp` is a discriminated union keyed by `kind`.

Why: the patch applier can handle each op explicitly and reject unsupported mutation shapes.

## Protocols

`PatchProposer` is a `Protocol`.

Why: fake, OpenAI, Anthropic, local, or future providers can all implement the same boundary while tests stay deterministic.

## Provider Factory

`daemon.config.DaemonConfig` and `daemon.proposer.build_proposer` isolate provider choice from runtime/source code.

Why: users can switch between fake, hosted OpenAI, a custom OpenAI-compatible endpoint, and a local model without changing the patch validation path.

## Context Managers For Locks

`core.locks.writer_lock` wraps source/evidence writes.

Why: evidence and source commits need one writer at a time.

## Atomic JSON Writes

`core.jsonio.atomic_write_json` writes through a temp file and `os.replace`.

Why: canonical JSON should not be left half-written.

## Exhaustive Op Handling

The source repository uses `assert_never` after known op branches.

Why: adding a new op should make unsupported handling visible.

## Package Boundaries

Imports follow layer direction:

```text
adapters -> api -> evidence/source/compiler/ir/runtime
daemon -> source models
runtime -> IR
IR -> compiled artifact JSON
compiler -> source models
source -> evidence + compiler
```

Runtime never imports adapters. Source never imports runtime.
