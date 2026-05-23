# MBR V2 Dogfood Report

- memory_root: `.memory-dogfood`
- commit: `commit_ac68ff101d064c48`
- build: `build_002`
- evidence_count: 11

## Seven Inspection Questions

- Why active? Selected claims have temporal-neighborhood selection reasons in the packet.
- What evidence? Every selected dogfood claim cites the submitted repo evidence IDs.
- Belief time? Claims carry `asserted_at` in canonical JSON and IR rows.
- Replacement chain? Supersede chains are represented by `superseded_by` and time links; no dogfood claim was superseded in this run.
- Blast radius? `IRRepository.what_would_break_if_removed` can report dependent links for selected objects.
- Status? Packet separates current, historical, stale, conflicted, and quarantined claims.
- Inclusion reason? Packet `selection_reasons` records why each claim was included.

## Context: Daemon Provider Validation

# MBR Context Packet

## Active Constraints

- `claim_decision_json_canonical` Artifact JSON is canonical; markdown, SQLite IR, and runtime packets are rebuildable derived layers.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_daemon_provider_validation` The daemon chooses fake, OpenAI, OpenRouter, generic OpenAI-compatible, or local providers through config, then locally parses and validates provider output as ArtifactPatch before source apply.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_task_build_v2` The active task is to build a harness-agnostic MBR v2 with evidence, source, compiler, IR, runtime, daemon, adapters, tests, dogfood, and docs.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_v2_missing` Production usefulness still depends on live-provider verification, source crash recovery, HTTP auth, official MCP SDK process wiring, retention tombstones, and larger evaluation fixtures.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood

## Warnings And Verification

No warnings.

## Goal And Intent

- intent: how does the daemon choose and validate providers?

## Decisions

- `claim_decision_json_canonical` Artifact JSON is canonical; markdown, SQLite IR, and runtime packets are rebuildable derived layers.

## Procedures

- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.

## Historical Context

No historical claims matched.

## Omitted But Reachable

No reachable claims omitted.

## End Constraints

Use current claims over stale or historical claims; verify warnings before action.


## Context: Remaining Production Gaps

# MBR Context Packet

## Active Constraints

- `claim_decision_json_canonical` Artifact JSON is canonical; markdown, SQLite IR, and runtime packets are rebuildable derived layers.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_daemon_provider_validation` The daemon chooses fake, OpenAI, OpenRouter, generic OpenAI-compatible, or local providers through config, then locally parses and validates provider output as ArtifactPatch before source apply.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_task_build_v2` The active task is to build a harness-agnostic MBR v2 with evidence, source, compiler, IR, runtime, daemon, adapters, tests, dogfood, and docs.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_v2_missing` Production usefulness still depends on live-provider verification, source crash recovery, HTTP auth, official MCP SDK process wiring, retention tombstones, and larger evaluation fixtures.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood

## Warnings And Verification

No warnings.

## Goal And Intent

- intent: what remains before production?

## Decisions

- `claim_decision_json_canonical` Artifact JSON is canonical; markdown, SQLite IR, and runtime packets are rebuildable derived layers.

## Procedures

- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.

## Historical Context

No historical claims matched.

## Omitted But Reachable

No reachable claims omitted.

## End Constraints

Use current claims over stale or historical claims; verify warnings before action.


## Context: Local Model Backends

# MBR Context Packet

## Active Constraints

- `claim_decision_json_canonical` Artifact JSON is canonical; markdown, SQLite IR, and runtime packets are rebuildable derived layers.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_daemon_provider_validation` The daemon chooses fake, OpenAI, OpenRouter, generic OpenAI-compatible, or local providers through config, then locally parses and validates provider output as ArtifactPatch before source apply.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_task_build_v2` The active task is to build a harness-agnostic MBR v2 with evidence, source, compiler, IR, runtime, daemon, adapters, tests, dogfood, and docs.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood
- `claim_v2_missing` Production usefulness still depends on live-provider verification, source crash recovery, HTTP auth, official MCP SDK process wiring, retention tombstones, and larger evaluation fixtures.
  - evidence: event_ba6377051f34412e, event_962baec418124251, event_840ee327cfe24ac4, event_c6e7232e09de4aa4, event_5da999bf8c074a90, event_6862988d8c9e4297, event_7ac1ba7ead6540bc, event_f67cf377b31445cd, event_47f42ee64a484cc4, event_1c339b09ca424270, event_7615d6772c274faa
  - selection_reason: temporal neighborhood

## Warnings And Verification

No warnings.

## Goal And Intent

- intent: how do local model backends work?

## Decisions

- `claim_decision_json_canonical` Artifact JSON is canonical; markdown, SQLite IR, and runtime packets are rebuildable derived layers.

## Procedures

- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.

## Historical Context

No historical claims matched.

## Omitted But Reachable

No reachable claims omitted.

## End Constraints

Use current claims over stale or historical claims; verify warnings before action.
