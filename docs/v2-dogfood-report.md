# MBR V2 Dogfood Report

- memory_root: `.memory-dogfood`
- commit: `commit_7361bd0f60684241`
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
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_daemon_provider_validation` The daemon chooses fake, OpenAI, OpenRouter, generic OpenAI-compatible, or local providers through config, then locally parses and validates provider output as ArtifactPatch before source apply.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_task_build_v2` The active task is to build a harness-agnostic MBR v2 with evidence, source, compiler, IR, runtime, daemon, adapters, tests, dogfood, and docs.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_v2_missing` Production usefulness still depends on real Codex HTTP attachment verification, real Claude Code MCP attachment verification, live-provider verification, retention tombstones, CI gates, IR migrations, and larger evaluation fixtures.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration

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
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_daemon_provider_validation` The daemon chooses fake, OpenAI, OpenRouter, generic OpenAI-compatible, or local providers through config, then locally parses and validates provider output as ArtifactPatch before source apply.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_task_build_v2` The active task is to build a harness-agnostic MBR v2 with evidence, source, compiler, IR, runtime, daemon, adapters, tests, dogfood, and docs.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_v2_missing` Production usefulness still depends on real Codex HTTP attachment verification, real Claude Code MCP attachment verification, live-provider verification, retention tombstones, CI gates, IR migrations, and larger evaluation fixtures.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration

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
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_daemon_provider_validation` The daemon chooses fake, OpenAI, OpenRouter, generic OpenAI-compatible, or local providers through config, then locally parses and validates provider output as ArtifactPatch before source apply.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_procedure_daemon_validation` To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_task_build_v2` The active task is to build a harness-agnostic MBR v2 with evidence, source, compiler, IR, runtime, daemon, adapters, tests, dogfood, and docs.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_local_model_backends` Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration
- `claim_v2_missing` Production usefulness still depends on real Codex HTTP attachment verification, real Claude Code MCP attachment verification, live-provider verification, retention tombstones, CI gates, IR migrations, and larger evaluation fixtures.
  - evidence: event_262093e54d3d4307, event_706a2ea8b60947f7, event_17cdfacf9ac14296, event_68d2f4f84e034cac, event_37a2469a0a56486f, event_13eb737205744942, event_5d3422247d054953, event_04433209d1374094, event_88e3a0f25d2e410d, event_bb727f9e58a544c8, event_8d59a46a809843dd
  - selection_reason: runtime hydration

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
