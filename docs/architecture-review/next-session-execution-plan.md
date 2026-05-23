# Next-Session Execution Plan

Date: 2026-05-23

This plan is intentionally narrow. The next session should reduce architectural risk, not add more surface area.

## Immediate Priorities

### P0: Make Runtime Actually Runtime-Led — Done

`src/mbr/runtime/selection.py` plus `IRRepository.get_claims_by_ids` now drive packet construction from the session working set. Sculptor hide/pin/fold/release/verify operations produce observable packet differences. Tests live in `tests/test_runtime_selection.py`. The remaining runtime gaps (session lock/TTL, generation promotion automation, source-build invalidation) stay open.

### P0: Add Source Commit Journal

Problem:

`SourceRepository.apply_patch` is not crash-recoverable across branch artifact replacement, compile, branch ref update, commit log append, and accepted patch write.

Work:

1. Add `SourceTransaction` model.
2. Write `source/journal/<tx_id>.json` before replacing artifacts.
3. Mark stages: `validated`, `source_written`, `compiled`, `ref_written`, `commit_logged`, `accepted_patch_written`, `committed`.
4. Add `mbr source recover`.
5. Add tests for interrupted temp dirs and half-written journal states.

Done when:

- Recovery can explain and repair incomplete local commits.
- Source branch ref and commit log cannot silently disagree after simulated interruption.

### P0: Evidence Hash Index

Problem:

Stress simulation spent `7.1669s` appending 2,000 events because duplicate detection scans JSONL.

Work:

1. Add derived or auxiliary `evidence/hash-index.json`.
2. Rebuild it from `events.jsonl`.
3. Update append to check the index under writer lock.
4. Add integrity command: `mbr evidence audit`.

Done when:

- 2,000 event append time is no longer dominated by O(n²) duplicate scans.
- The index is rebuildable and not authoritative.

## Architecture Debt

### Runtime State Is Not Enforced

Models expose strong ideas: generations, refs, Sculptor state, verification queue. The packet path does not enforce those ideas. This is dangerous because future features will assume runtime behavior exists when it does not.

### Graph Has Edges Before It Has Node Semantics

`temporal_edges` contains evidence-support edges and artifact-link edges. Evidence IDs are not graph nodes. Traversal is undirected. This works for small tests but will become incoherent with large graphs.

### Source Owns Compilation

`SourceRepository.apply_patch` directly calls `Compiler`. That creates convenient synchronous behavior but weak ownership. A `BuildPipeline` should orchestrate source apply, compile, IR rebuild, and runtime invalidation.

### Daemon Is Provider-Heavy And Pipeline-Light

Provider support is useful, but router/extractor/linker/janitor are skeletal. The daemon should become a job pipeline before more provider semantics are added.

## Required Missing Layers

### Runtime IR

A runtime-specific projection should sit between persistent IR and packet rendering:

```text
IR rows -> ActivationCandidate -> RuntimeObject -> PacketItem
```

Do not pass `ClaimSummary` everywhere.

### Memory Scheduler

Needed responsibilities:

- session start activation
- query miss expansion
- verification queue scheduling
- idle janitor scheduling
- stale/quarantine escalation
- runtime cleanup

### Daemon Pipeline

Minimum stage model:

```text
DaemonJob
  -> route
  -> extract
  -> link
  -> propose
  -> validate
  -> enqueue/apply
  -> observe result
```

Every stage should have status, timestamps, input hash, output hash, error, and redacted provider metadata.

### Graph Abstraction

Needed primitives:

- `GraphNode`
- `GraphEdge`
- `EdgePolicy`
- `TraversalPolicy`
- `IntegrityReport`

Do not keep adding SQL helpers directly to `IRRepository`.

### Validation Framework

Move validator checks into composable validators:

- parent build validator
- evidence validator
- op reference validator
- link target validator
- schema validator
- scope validator
- kind-specific validator

Return structured results instead of raising inside each check.

### Observability / Debug Tooling

Add:

- `mbr inspect build`
- `mbr inspect graph`
- `mbr inspect packet`
- `mbr inspect patch`
- `mbr evidence audit`
- `mbr source recover --dry-run`

## Refactor Recommendations

### Introduce `BuildPipeline`

Current:

```text
SourceRepository.apply_patch -> Compiler.compile
MemoryClient.apply_patch -> IRRepository.rebuild
```

Recommended:

```text
BuildPipeline.accept_patch
  -> SourceRepository.validate/apply_source_transaction
  -> Compiler.compile
  -> IRRepository.rebuild
  -> RuntimeInvalidator.invalidate_build
```

Source should own canonical source writes. Pipeline should own derived rebuild orchestration.

### Split `IRRepository`

Current file is too broad:

- schema rebuild
- entity resolution
- graph traversal
- provenance
- contradiction query
- blast-radius query
- row mapping

Recommended modules:

- `ir/repository.py`: DB connection and rebuild entry point
- `ir/indexer.py`: artifact-to-row insertion
- `ir/resolver.py`: entity/claim resolution
- `ir/graph.py`: traversal and integrity checks
- `ir/provenance.py`: evidence/span lookup
- `ir/queries.py`: user-facing query helpers

### Replace Metadata-Driven Task State

Task state in `Artifact.metadata["state"]` is too loose.

Add either:

- per-kind task schema, or
- `ArtifactKindValidator` that validates metadata contracts per kind.

### Make Compatibility Wrappers Explicitly Deprecated

Files like `src/mbr/storage.py` and `src/mbr/ops.py` should stay for now but should emit documentation-level deprecation. Do not add new behavior there.

## Scalability Risks

### Evidence Append O(n²)

Immediate bottleneck. Fix with rebuildable hash index.

### Graph Explosion

Undirected traversal over a generic edge table will pull unrelated context as links grow.

### Artifact Bloat

No split/merge means artifacts can grow indefinitely.

### Context Degradation

Budget fitting is text-length and confidence based. It does not account for task relevance, path quality, recency, scope, pinning, or user intent class.

### Temporal Corruption

Timestamps exist but no temporal query model enforces them.

### Runtime Memory Leaks

Session directories have no TTL, cleanup, lock, or invalidation.

### Build/Runtime Mismatch

Sessions keep `build_id`, but there is no invalidation if source advances while a session is open.

## Suggested Architecture Direction

Adopt this spine:

```text
EvidenceLog
  -> DaemonJobPipeline
  -> ArtifactPatch
  -> SourceTransaction
  -> BuildPipeline
  -> MemoryGraph IR
  -> ActivationRuntime
  -> ContextPacket
  -> Observability/Audit
```

Keep the existing file-backed MVP, but make these ownership lines explicit before the repo grows.

## Recommended Next Session Order

1. Runtime selection refactor.
2. Source transaction journal.
3. Evidence hash index and audit.
4. IR graph integrity report.
5. Daemon job model, without adding live provider behavior.

That order attacks the center of the system first: runtime semantics, source safety, evidence scale, graph validity, then daemon lifecycle.
