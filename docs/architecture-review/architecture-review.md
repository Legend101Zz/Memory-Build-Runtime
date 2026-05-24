# MBR V2 Architecture Review

Date: 2026-05-23

Scope:

- Codebase: `/Users/comreton/Desktop/memory-layer/mvp-1`
- Architecture reference: `/Users/comreton/Desktop/memory-layer/memory-architecture-FINAL.md`
- Simulation evidence: `docs/architecture-review/simulation-results.json`

## Executive Assessment

MBR V2 has the right central instinct: authoritative evidence plus canonical artifact JSON, with markdown, SQLite IR, runtime sessions, packets, reports, and provider outputs treated as derived or auxiliary. That split is valuable and should be protected.

The current implementation is still an MVP, not a production memory runtime. It is closer to a deterministic file-backed memory compiler plus query service than to the full architecture in `memory-architecture-FINAL.md`. The biggest architectural risk is not that the repo is missing features. The risk is that thin placeholder layers are accumulating names from the target architecture without the underlying runtime semantics.

The system should pause feature expansion and harden the core primitives:

- event ingestion as an append-only, scalable evidence log
- source commits as recoverable transactions
- artifact schemas and operations as the only durable mutation surface
- IR as a rebuildable typed index with graph integrity checks
- runtime as a real session working set, not a stateless re-query wrapper
- daemon as a staged pipeline with durable proposal lifecycle and observability

## Actual Execution Paths

### Event Ingestion

Path:

```text
MemoryClient.submit_event
  -> EvidenceStore.append_event
  -> scan_and_redact
  -> content_hash
  -> load/rebuild derived evidence/hash-index.json
  -> find duplicate event id by content hash
  -> append events.jsonl
  -> update hash-index.json
  -> append spans.jsonl
  -> append redactions.jsonl when needed
```

Code:

- `src/mbr/api/client.py`
- `src/mbr/evidence/store.py`
- `src/mbr/evidence/secrets.py`

What works:

- Evidence is append-only.
- Duplicate content is linked by hash.
- Duplicate lookup uses derived `evidence/hash-index.json`, which is rebuildable from `events.jsonl`.
- Spans and blobs have separate append paths.
- Obvious secrets are redacted before persistence.

Architectural issue:

- The original linear duplicate scan has been replaced. The latest committed architecture simulation appends 2,000 events in about `0.6211s` on this machine.
- Redaction policy is hardcoded to default redact. There is a `RetentionPolicy`, but ingestion does not load it.
- Evidence is not indexed in IR as first-class rows. Temporal support edges use event IDs as `from_id`, but the IR has no event table, so those edges are not fully resolvable inside the graph.

### Patch / Source Commit

Path:

```text
MemoryClient.apply_patch
  -> SourceRepository.apply_patch
  -> write proposed patch
  -> _validate_and_apply_to_memory
  -> replace branch artifacts
  -> Compiler.compile
  -> write branch ref
  -> append commit log
  -> write accepted patch
  -> MemoryClient.rebuild_ir
```

Code:

- `src/mbr/source/models.py`
- `src/mbr/source/repository.py`
- `src/mbr/compiler/builder.py`
- `src/mbr/ir/repository.py`

What works:

- Durable mutation flows through `ArtifactPatch`.
- Missing patch evidence is rejected.
- Missing artifact and claim references are rejected for claim mutation ops.
- Supersede preserves old claims as historical and blocks scope-changing overwrites.
- A new build ID is created for each accepted patch.

Architectural issue:

- This is not a transaction. Source branch artifacts are replaced before compiler output, branch ref update, commit log append, and accepted patch persistence complete.
- No recovery journal exists. A crash after branch artifact replacement but before branch ref or commit log append can leave source state and commit metadata inconsistent.
- Link target integrity is not validated. A link can point to a missing entity/artifact/claim and still become a temporal edge.
- `validate_patch` dry-runs but calls the same method that records pass/fail results by side effect. That is acceptable locally but not a clean validation framework.

### Compiler / Artifact Generation

Path:

```text
Compiler.compile
  -> read source/branches/<branch>/artifacts
  -> delete artifacts/<build>
  -> write copied JSON
  -> write markdown per artifact
  -> write index, project-state, current-task, reports, manifest, time-links
```

Code:

- `src/mbr/compiler/builder.py`
- `src/mbr/compiler/renderer.py`

What works:

- Markdown is derived.
- Rendering is deterministic enough for small fixtures.
- Reports for stale claims and contradictions exist.

Architectural issue:

- The compiler rewrites whole build directories and has no dependency graph or incremental boundary.
- Reports are hardcoded strings, not a report subsystem.
- `current-task.md` is inferred from `artifact.metadata["state"]`, which is not validated by a task schema.
- The architecture says rendered markdown can be lazy. The implementation eagerly renders all markdown on every compile.

### IR / Graph

Path:

```text
IRRepository.rebuild
  -> delete existing SQLite DB
  -> create schema
  -> insert evidence spans
  -> load compiled artifact JSON
  -> insert artifacts/entities/claims/memory_objects/temporal_edges/FTS rows
```

Code:

- `src/mbr/ir/schema.py`
- `src/mbr/ir/repository.py`

What works:

- SQLite is derived and rebuildable.
- FTS exists.
- Claims, entities, memory objects, spans, temporal edges, and metadata are indexed.
- Provenance can map claim evidence IDs to spans.
- Activation explanation and blast-radius helpers exist.

Architectural issue:

- Graph semantics are underdesigned. `temporal_edges` mixes evidence-support edges, supersede edges, and artifact links without typed node tables.
- Evidence events are not IR nodes, but evidence IDs appear in temporal edges. This creates graph edges with unresolved `from_id` values by design.
- Entity resolution is a mixture of exact ID, SQL `LIKE`, and FTS. There is no ranking model, no scope filter, no alias lifecycle, and no ambiguity handling.
- Traversal is undirected. `from_id IN roots OR to_id IN roots` makes every relation symmetric during expansion, which can pull context through relations that should not be navigated both ways.
- FTS query construction is minimal and will not survive realistic punctuation, operators, or large mixed corpora.

### Runtime / Active Context

Path:

```text
MemoryClient.open_session
  -> rebuild_ir
  -> Runtime.open_session
  -> ActivationGraphBuilder.activate
  -> RuntimeSession JSON write

MemoryClient.request_context
  -> Runtime.load_session
  -> ContextPacketBuilder.build
  -> IR resolve/traverse/query again
  -> packet JSONL append
```

Code:

- `src/mbr/runtime/service.py`
- `src/mbr/runtime/activation.py`
- `src/mbr/runtime/packet.py`
- `src/mbr/runtime/sculptor.py`

What works:

- Sessions are persisted as JSON.
- Runtime objects have refs, generation, activation, pinning, and verification flags.
- Sculptor operations mutate the session object.
- Verification queue status now exists.

Architectural issue:

- Context packet generation ignores most of the session working set. It re-resolves and re-queries IR instead of selecting from `session.active`, `session.cold`, and `session.quarantine`.
- `hide`, `fold`, and `pin` do not reliably control packet output because packet construction does not use sculpted active state as the source of selection.
- Runtime generation transitions are helpers but not integrated.
- Closed sessions are just marked by a file. There is no runtime lifecycle state machine, lease, lock, TTL, invalidation, or cleanup.
- Runtime is therefore not yet "memory as a process." It is mostly a query packet builder with a session side file.

### Daemon / Provider Layer

Path:

```text
mbr daemon propose
  -> load event
  -> rebuild IR
  -> resolve related claims by event content
  -> build proposer from config
  -> propose_with_validation
  -> provider/fake propose
  -> Pydantic ArtifactPatch validation
  -> dry-run source validation
  -> write patch output
```

Code:

- `src/mbr/daemon/proposer.py`
- `src/mbr/daemon/config.py`
- `src/mbr/daemon/decision_policy.py`
- `src/mbr/daemon/extractor.py`
- `src/mbr/daemon/linker.py`
- `src/mbr/daemon/router.py`
- `src/mbr/daemon/janitor.py`

What works:

- Provider-specific code is contained behind proposer adapters.
- Fake proposer is deterministic.
- Hosted OpenAI, OpenRouter, generic OpenAI-compatible, and local servers share a boundary.
- Failed proposal metadata is persisted outside canonical source.

Architectural issue:

- Router, extractor, linker, proposer, validator, and janitor are names, not a pipeline. There is no durable daemon job, scheduler, event trigger registry, proposal queue, or stage-level observability.
- The fake extractor/linker are toy heuristics. That is fine for tests, but they should not shape the production architecture.
- Provider repair loop lives in `proposer.py`, not a daemon orchestration layer. This will become hard to reason about once router/extractor/linker become real.
- No refusal/rate-limit/capability model exists for providers.

## Core Primitives

Strong primitives worth keeping:

- `EvidenceEvent`
- `Artifact`
- `Claim`
- `Link`
- `ArtifactPatch`
- discriminated `ArtifactOp`
- `Commit`
- `BuildManifest`
- `RuntimeSession`
- `ContextPacket`

Weak primitives that need redesign:

- `ClaimSummary`: currently both IR row DTO and runtime selection object.
- `RuntimeObject`: has fields for a real runtime but no lifecycle enforcing them.
- `temporal_edges`: too generic and not backed by typed graph nodes.
- `Artifact.metadata`: carrying task state and other kind-specific semantics without validation.
- `DaemonConfig`: useful, but provider config is not the daemon architecture.

## Hidden Coupling

- `MemoryClient.open_session` always rebuilds IR. This hides build/index freshness concerns inside a read path and will not scale.
- `SourceRepository.apply_patch` directly invokes `Compiler`. Source commit and build compilation are coupled.
- `MemoryClient.apply_patch` rebuilds IR after source apply. Source, compiler, and IR are chained synchronously.
- `ContextPacketBuilder` queries IR directly instead of consuming a runtime activation result.
- CLI proposal chooses existing claims by resolving `event.content`, which couples daemon proposal quality to the read-side FTS heuristic.
- Task semantics are hidden in `Artifact.metadata`.

## Dead Or Stale Code

- Root compatibility modules (`src/mbr/models.py`, `ops.py`, `storage.py`, `renderer.py`, `client.py`, `errors.py`, `ids.py`) are intentionally kept for older imports but should not grow.
- `runtime/generations.py`, `runtime/refs.py`, and `runtime/verification.py` are helper stubs and are not integrated into the runtime flow.
- `daemon/janitor.py` is not scheduled or connected to source mutation.
- Adapter README files were stale placeholders; this review updated HTTP/MCP notes to reflect actual state.
- `docs/v2-agent-notes.md` is now marked as a historical snapshot.

## Architectural Verdict

The direction is correct at the source/derived boundary and the structured patch model. The runtime and daemon directions are not yet coherent enough for another feature wave.

The next phase should not add more provider backends, harnesses, or report types. It should define fewer, cleaner internal protocols:

- `EvidenceIndex`
- `SourceTransaction`
- `BuildPipeline`
- `MemoryGraph`
- `ActivationRuntime`
- `DaemonJob`
- `ValidationFramework`
- `ObservabilityEvent`

The project can survive five years only if those boundaries become real ownership lines instead of file names.
