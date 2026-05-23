# MBR V2 Data Flow

## Event Submit

```mermaid
sequenceDiagram
  participant Agent
  participant API
  participant Evidence
  Agent->>API: EventInput
  API->>Evidence: append event under writer lock
  Evidence-->>API: EvidenceEvent with id/hash/span ids
```

The event remains in `events.jsonl` even if later rejected as noise.

## Patch Apply

```mermaid
sequenceDiagram
  participant Daemon
  participant Source
  participant Compiler
  participant IR
  Daemon->>Source: ArtifactPatch
  Source->>Source: validate all ops
  Source->>Source: write branch source JSON
  Source->>Compiler: compile build_N
  Compiler-->>Source: manifest/time-links/reports
  Source->>IR: rebuild SQLite
```

## Context Request

```text
intent/query
  -> resolve roots by exact id / FTS
  -> traverse temporal edges
  -> classify current, historical, warning, procedure, decision claims
  -> fit token budget
  -> cite evidence and spans
  -> render packet with active constraints and warnings near the top
```

The packet carries omitted-but-reachable claims with reasons so context trimming is explicit.
