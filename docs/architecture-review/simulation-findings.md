# Simulation Findings Report

Date: 2026-05-23

Simulator:

- Library: `src/mbr/testing/architecture_simulation.py`
- CLI: `scripts/mbr_architecture_simulation.py` (thin wrapper)
- Make target: `make architecture-sim`
- Output: `docs/architecture-review/simulation-results.json`
- Sandbox root: `/tmp/mbr-architecture-sim`

The simulation uses real `MemoryClient`, `EvidenceStore`, `SourceRepository`, compiler, IR, runtime session, sculptor, and context packet paths. It deliberately avoids live provider calls so results are deterministic.

## Scenario A: Conversational Memory Evolution

Simulated:

- user preference
- assistant response
- tool call
- tool result
- correction
- stale implementation fact
- conflicting preference

Observed results:

```json
{
  "build_id": "build_003",
  "event_count": 7,
  "claim_statuses": {
    "claim_packet_compact": "historical",
    "claim_packet_detailed_reviews": "current",
    "claim_packet_builder_reads_ir": "stale",
    "claim_quick_status_compact": "quarantine"
  },
  "packet_current": [
    "claim_packet_detailed_reviews",
    "claim_review_task_open"
  ],
  "packet_historical": [
    "claim_packet_builder_reads_ir",
    "claim_packet_compact"
  ],
  "verification_required": [
    "claim_quick_status_compact"
  ]
}
```

What worked:

- Supersede changed the old preference to `historical`.
- Stale and quarantine states survived source commit, compile, IR rebuild, and packet generation.
- Packet warnings surfaced quarantined claims before ordinary context.
- Evidence IDs were preserved through claims.

What failed or is weak:

- The tool call event itself was just evidence; no daemon routing lifecycle processed it.
- There is no automatic conflict creation. The simulation had to manually add and quarantine the conflicting claim.
- The stale claim remained reachable and appeared in historical context. That may be correct, but there is no policy for how stale content should decay, compact, or require verification.
- Current and historical selection is driven by graph reachability and confidence, not by a runtime memory policy.

## Scenario B: Multi-Session Continuity

Simulated:

- open first session
- pin and verify a claim
- close session
- open resumed session with similar intent
- request context

Observed results:

```json
{
  "first_active_count": 2,
  "first_pinned_claim": "claim_packet_detailed_reviews",
  "closed_marker_exists": true,
  "resumed_active_count": 2,
  "resumed_current_claims": [
    "claim_packet_detailed_reviews",
    "claim_review_task_open"
  ]
}
```

What worked:

- Runtime session files round-tripped.
- Close marker was written.
- Similar intent reactivated relevant memory.

What failed or is weak:

- Pinning and verification did not carry into the resumed session. That is acceptable if sessions are strictly ephemeral, but there is no explicit policy deciding which runtime learnings should become source, verification queue, or evidence.
- Resumption is just another entity-resolution query. There is no session lineage, interrupted-workflow model, active task handoff, or goal stack continuity.
- `ContextPacketBuilder` did not consume the sculpted active set from the first session. Runtime operations are local side effects, not global continuity signals.

## Scenario C: Build Runtime Integrity

Simulated:

- re-render current build
- rebuild IR
- open/load/request context from runtime session
- inspect temporal edge resolvability

Observed results:

```json
{
  "build_id": "build_003",
  "artifact_file_count": 11,
  "deterministic_except_manifest": {
    "changed": [],
    "added": [],
    "removed": []
  },
  "session_file_exists": true,
  "orphan_edges": {
    "total_edges": 7,
    "from_unknown": 5,
    "to_unknown": 0
  }
}
```

What worked:

- Re-rendering did not change files in this run.
- IR rebuild succeeded.
- Runtime hydration/dehydration worked for a session.

What failed or is weak:

- `from_unknown` edges exist because evidence IDs are represented in `temporal_edges` without corresponding event nodes in IR. This is a graph-model smell. It is not a data loss bug, but it means the graph is not internally closed.
- Runtime sessions are written without locking. This is acceptable for a single local process, not for a daemon/server.
- No weak-reference behavior exists despite `RuntimeRefKind` supporting `weak`, `scoped`, `derived`, and `watcher`.
- Orphan cleanup does not exist. The system can count orphans only through custom inspection.

## Scenario D: Stress / Scale Test

Simulated:

- 2,000 evidence events
- 180 stress artifacts
- 720 stress claims plus pre-existing scenario claims
- 180 artifact links
- context query for `stress:42`

Observed results:

```json
{
  "event_count": 2000,
  "artifact_count": 180,
  "event_append_seconds": 0.6823,
  "patch_apply_seconds": 0.2928,
  "context_seconds": 0.0532,
  "ir_counts": {
    "claims": 725,
    "entities": 182,
    "edges": 907
  },
  "packet_current_count": 20,
  "packet_omitted_count": 0
}
```

What worked:

- Derived `evidence/hash-index.json` removed the linear duplicate-detection scan; 2,000 event appends now complete in under 1s on this machine.
- Source commit, compiler, and IR rebuild handled hundreds of artifacts/claims quickly.
- Context query remained fast at this scale.
- The graph did not explode for a simple ring-link structure.

What failed or is weak:

- The hash index is derived and rebuildable, but broader evidence integrity checks for spans, blobs, redactions, and cross-file references are still incomplete.
- One large patch containing all stress artifacts committed successfully, but there is no chunking, transaction journal, or partial failure recovery.
- Context selection returned 20 current claims with no omissions. That is because depth and budget limited the reachable graph, not because a sophisticated ranking policy exists.
- The stress graph was structurally simple. A real coding-agent memory graph will have denser links, aliases, supersedes, tasks, files, commands, and procedures.

## Overall Simulation Conclusions

1. Source state transitions are basically correct for an MVP.
2. Runtime is now session-led. Context generation reads from `session.active/cold/quarantine` and uses IR only to hydrate claim content. Remaining gaps: session TTL, locking, build invalidation on source advance.
3. Evidence append needs an index before scale work continues.
4. The IR graph needs typed node semantics and integrity checks.
5. The daemon has no lifecycle beyond synchronous proposal.
6. The current system is useful for local MVP dogfood but not yet an operational memory runtime.
