# V2 Testing Plan

Current tests cover:

- evidence append, source spans, blob records, and duplicate content hashes
- create, add, update, supersede, mark stale, quarantine, link, unlink, and reject-noise ops
- patch rejection for missing evidence and scope-changing supersede attempts
- deterministic compiler outputs, manifest, index, and build reports
- SQLite IR rebuild, exact entity resolution, provenance, temporal traversal, contradiction query, and blast-radius query
- runtime context packet citations, warning placement, session ID consistency, Sculptor API/CLI-facing operations, verification queue lifecycle, and omitted-but-reachable reasons
- decision-policy cases: novelty, reinforcement, supersede, scoped change, noise
- deterministic fake proposer behavior
- OpenAI structured-output fake transport
- OpenRouter fake transport, including `HTTP-Referer` and `X-Title` headers
- generic OpenAI-compatible fake transport
- local/Ollama-compatible fake transport
- provider invalid JSON, invalid `ArtifactPatch`, and missing triggering evidence citation
- provider validator-feedback retry/repair and failed proposal persistence
- evidence secret scanning/redaction records
- generic, Claude Code-style, HTTP TestClient, and MCP adapter smoke paths
- IR schema version metadata

Future hardening:

- property tests for patch idempotency and atomic failure behavior
- golden snapshots for all markdown renderers
- live provider tests are present but skipped unless credentials and `MBR_RUN_LIVE_PROVIDER_TESTS=1` are set
- long-running evaluation fixtures for context rot and self-degradation
- official MCP SDK server-process tests after that process exists

## Runtime-Led Packet Selection

Covered in `tests/test_runtime_selection.py`:

- `test_ir_get_claims_by_ids_hydrates_known_and_skips_missing`
- `test_select_for_packet_partitions_session_state`
- `test_packet_build_reflects_session_active_set`
- `test_hidden_claim_absent_from_active_constraints`
- `test_pinned_claim_survives_tight_budget`
- `test_folded_claim_appears_compactly`
- `test_released_claim_can_be_omitted_under_budget`
- `test_verification_queue_surfaces_in_warnings`
- `test_packet_still_cites_evidence`

Covered in `tests/test_architecture_simulation.py`:

- `test_run_simulation_offline`: confirms the simulation module runs end-to-end without live providers.
