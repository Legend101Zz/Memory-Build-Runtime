# Architecture Gap Analysis

Date: 2026-05-23

Reference: `/Users/comreton/Desktop/memory-layer/memory-architecture-FINAL.md`

## Summary Table

| Subsystem | Exists | Partial | Missing / Diverged |
|---|---|---|---|
| Evidence | JSONL events, spans, blobs, redactions | no indexed duplicate table | retention lifecycle, event IR table, integrity audit |
| Source artifacts | generic artifact envelope and ArtifactOps | kind semantics in metadata | per-kind schemas, split/merge, transaction journal |
| Compiler | deterministic markdown/reports/build dirs | eager full rebuild | dependency graph, lazy render, golden snapshots |
| IR | SQLite claims/entities/edges/FTS | schema metadata | typed graph model, migrations, scope-aware ranking |
| Runtime | sessions, active/cold/quarantine, Sculptor fields | packet still re-queries IR | true active-set selection, lifecycle, invalidation |
| Daemon | fake and provider proposers | repair loop | staged durable daemon pipeline and scheduler |
| Temporal model | status, valid_from/until, build IDs | time-links report | temporal query API, tiering, timeline invariants |
| Adapters | CLI, Python API, HTTP, MCP registry, harness translators | optional HTTP tests | auth, MCP SDK process, real harness fixture corpus |
| Observability | minimal reports and explain_activation | no structured event log | trace IDs, commit timeline, debug graph, metrics |

## Evidence Layer

What exists:

- `events.jsonl`
- `spans.jsonl`
- blob index and blob objects
- content hashes
- duplicate pointer
- pre-append obvious-secret redaction records

What is partial:

- Retention policy exists as config text, not behavior.
- Redaction records exist, but already-persisted content is not redacted or tombstoned.
- Duplicate detection works but scans every event.

What is missing:

- event index by hash
- event table in IR
- integrity audit command
- PII policy
- retention state machine
- append batching
- event type normalization beyond adapters

Divergence:

The reference architecture treats evidence as the irreplaceable base layer. The implementation preserves append-only behavior, but it does not yet make evidence inspectable at runtime scale. Evidence is source truth but not a first-class graph node.

## Artifact / Source Layer

What exists:

- canonical JSON artifacts
- generic `Artifact` envelope
- six V2 artifact kinds
- discriminated `ArtifactOp`
- patch validation
- branch refs
- commit log
- accepted/rejected/proposed patch records

What is partial:

- Branching exists but merge/rebase/conflict does not.
- `checkout_build` exists but does not create a clear rollback commit.
- Rejected patches are persisted, but failure diagnostics are thin.

What is missing:

- split/merge ops
- rich per-kind schemas
- kind-specific validators
- source transaction journal
- recovery command
- patch diff/explain command
- link target integrity validation

Divergence:

The reference says ArtifactOps are atomic and idempotent given a parent build. The implementation validates before writing, but commit is not crash-atomic across source, compiler, ref, commit log, and patch records. That is the most serious source-layer production gap.

## Compiler / Build Layer

What exists:

- build directories
- copied canonical JSON
- markdown per artifact
- index
- project state
- current task
- stale and contradiction reports
- manifest
- time-links

What is partial:

- Rendering is deterministic string assembly.
- Reports exist but are shallow.
- Build IDs are clear.

What is missing:

- incremental build graph
- lazy markdown rendering
- report plugin boundary
- stable golden snapshot suite
- compiler input/output manifest with hashes
- build invalidation policy

Divergence:

The architecture frames markdown as rendered and regenerable, possibly lazy. The implementation eagerly renders all markdown each build. That is fine for MVP but will be expensive and too coarse once artifacts grow.

## IR / Graph Layer

What exists:

- SQLite DB per build
- artifacts, entities, claims, memory_objects, evidence_spans, temporal_edges
- FTS5
- provenance lookup
- contradiction query
- blast-radius helper
- activation explanation

What is partial:

- Schema version metadata exists.
- FTS query has minimal escaping.
- Traversal is 1-2 hop and deterministic.

What is missing:

- graph node table
- event node table
- edge type semantics
- direction-aware traversal policy
- scope-aware filtering
- migrations
- query planner/ranking abstraction
- orphan/stale-edge audit
- alias lifecycle
- entity merge/split

Divergence:

The architecture describes IR as a typed index. The implementation is closer to a denormalized query cache with a generic edge table. It works locally but is not a stable memory graph abstraction yet.

## Runtime Layer

What exists:

- session JSON
- active/cold/quarantine dicts
- runtime refs
- generations enum
- Sculptor methods
- verification queue
- context packet builder

What is partial:

- Session ID consistency is fixed.
- Sculptor operations persist inside session JSON.
- Verification lifecycle exists as fields.

What is missing:

- active-set-first packet selection
- runtime invalidation when source build changes
- generation promotion/decay integration
- weak/scoped/derived/watcher reference semantics
- session locks
- session lineage/resume semantics
- runtime GC
- packet selection explainability beyond `selection_reason`

Divergence:

This is the largest conceptual gap. The reference says runtime is the active working set. The implementation stores a working set, but packet construction re-queries IR and mostly ignores sculpted state. This makes runtime a sidecar, not the central read process.

## Daemon Layer

What exists:

- fake proposer
- provider adapters
- OpenAI/OpenRouter/generic/local config
- Pydantic parse/validation
- retry repair loop
- failed proposal metadata
- toy router/extractor/linker
- disconnected janitor

What is partial:

- Provider boundary is clean enough for MVP.
- Structured output is enforced locally.
- CLI proposal can repair simple bad outputs.

What is missing:

- daemon job table
- durable event trigger pipeline
- batch processing
- scheduled janitor
- correction/query-miss/session-start triggers
- stage-level traces
- provider capability registry
- refusal/rate-limit handling
- daemon-owned proposal queue

Divergence:

The reference describes a daemon with router, extractor, linker, proposer, validator, and janitor modes. The implementation has modules with those names, but no durable daemon process or pipeline. This should be treated as not implemented, not "mostly done."

## Temporal Model

What exists:

- event observed time
- claim asserted time
- valid_from/valid_until
- build IDs
- superseded_by
- time-links file

What is partial:

- Historical and stale claims can appear in packets.
- Supersede chains exist for claims.

What is missing:

- query-at-build API
- query-at-time API
- tiered hot/warm/cold time-link retention
- temporal edge compaction
- temporal invariants
- replay/debug timeline

Divergence:

The architecture has four time axes. The implementation stores fields from those axes but does not expose temporal reasoning as a first-class capability.

## Active Context Handling

What exists:

- budget fitting by rough text length
- warnings near top
- omitted-but-reachable list
- citations
- decisions/procedures sections

What is partial:

- High-risk query heuristic requests verification.
- Confidence and verification influence sort order.

What is missing:

- packet policy object
- task-aware ranking
- recency/frequency scoring
- graph path scoring
- anti-stale filtering
- packet diff/explain tooling
- pinned/folded/hidden state enforcement

Divergence:

The packet is good as a formatting artifact, but not yet a runtime memory scheduler.

## Dependency Structure

What is good:

- adapters point inward
- source does not import runtime
- runtime imports IR
- daemon imports source models but not adapters
- HTTP/FastAPI and MCP are optional

What is risky:

- source imports compiler directly
- API client orchestrates source/IR/runtime rebuild details
- CLI has direct IR query logic for daemon proposal
- provider repair loop writes daemon failure records directly

The dependency structure is still manageable, but without a `BuildPipeline` or `DaemonJob` boundary, orchestration logic will continue leaking into adapters and clients.

## Overengineered Areas

- Provider backends are more developed than daemon lifecycle.
- Compatibility wrappers create surface area before there is an external compatibility contract.
- Runtime models have refs/generations/watchers without behavior.
- Multiple docs describe current state with slight drift.

## Underdesigned Areas

- Source transactions.
- Runtime selection.
- Graph integrity.
- Entity lifecycle.
- Temporal query semantics.
- Observability.
- Evidence indexing.

## Brutal Verdict

The system has a solid storage/compiler spine and a promising structured mutation model. It does not yet have a real memory runtime. The next phase must make runtime and daemon semantics real, or the codebase will accumulate features around a weak center.
