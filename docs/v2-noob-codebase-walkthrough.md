# MBR V2 Noob Codebase Walkthrough

This guide explains what happens in the code when MBR remembers something.

## 1. Event Submit

Entry point: `mbr.api.client.MemoryClient.submit_event`.

```text
EventInput
  -> EvidenceStore.append_event
  -> content hash
  -> duplicate check by hash
  -> append events.jsonl
  -> append spans.jsonl when spans exist
```

Example:

```python
client.submit_event(EventInput(
    kind="user_msg",
    content="User prefers compact packets",
    source_pointer="codex:thread:123",
))
```

The raw event is evidence, not yet a durable belief.

## 2. ArtifactPatch Changes Memory

Durable source changes enter through `mbr.source.repository.SourceRepository.apply_patch`.

```text
ArtifactPatch
  -> validate parent build
  -> validate evidence ids
  -> validate every op reference
  -> apply ops to in-memory artifact copies
  -> validate final Pydantic artifacts
  -> write canonical source JSON
  -> compile a new build
  -> append commit
```

An `ArtifactPatch` is made of structured `ArtifactOps`, not text diffs. This keeps source mutation auditable and testable.

The daemon can propose an `ArtifactPatch` from an event:

```bash
mbr daemon propose evt_123 --backend fake --output patch.json
```

For real models, `--backend openai` uses hosted OpenAI structured output, `--backend openrouter` uses OpenRouter, `--backend openai-compatible` targets any hosted OpenAI-compatible API, and `--backend local` sends the same patch request to an OpenAI-compatible local server such as Ollama, llama.cpp, vLLM, or LM Studio.

The CLI proposal path does not trust provider output:

```text
provider response
  -> parse JSON
  -> Pydantic ArtifactPatch validation
  -> dry-run source validation
  -> feed validation errors back to provider if needed
  -> write failed proposal metadata if repair is exhausted
```

Only `apply_patch` can mutate canonical source.

## 3. Validation

Validation protects invariants:

- claims and links must cite evidence
- missing artifacts or claims reject the whole patch
- a supersede cannot silently change scope
- rejected patches do not create a new build
- final artifacts must pass Pydantic validation

If one op fails, no op is accepted.

## 4. Compiler

Entry point: `mbr.compiler.builder.Compiler.compile`.

The compiler reads source JSON and writes:

- `index.md`
- `project-state.md`
- `current-task.md` when tasks are open
- `entities/*.md`
- `tasks/*.md`
- `decisions/*.md`
- `procedures/*.md`
- `reports/stale-claims.md`
- `reports/contradictions.md`
- `manifest.json`
- `time-links.jsonl`

The compiler does not invent claims. It renders only what source JSON already says.

## 5. IR Rebuild

Entry point: `mbr.ir.repository.IRRepository.rebuild`.

```text
compiled artifact JSON
  -> artifacts table
  -> memory_objects table
  -> claims table
  -> entities table
  -> evidence_spans table
  -> temporal_edges table
  -> FTS5 index
```

The IR can be deleted and rebuilt from canonical artifacts.

## 6. Runtime Selection

Entry point: `mbr.runtime.service.Runtime.open_session`.

```text
intent
  -> resolve entity roots
  -> traverse 1-2 hop temporal edges
  -> create runtime objects
  -> split active/cold/quarantine sets
```

Runtime objects have refs such as provenance and invalidates. They can be focused, folded, hidden, restored, pinned, verified, and released.

The public API exposes those operations:

```python
client.pin(session.id, "claim_theme")
client.verify(session.id, "claim_theme", status="requested")
client.release(session.id, "claim_theme")
```

Verification queue items move through `requested`, `checked`, `passed`, `failed`, `expired`, and `released`.

## 7. Context Packet

Entry point: `mbr.runtime.packet.ContextPacketBuilder.build`.

The packet puts active constraints and warnings early, historical context later, and a final reminder at the end. This is deliberate because long prompts lose information in the middle.

Every selected claim includes:

- selection reason
- evidence IDs
- source spans when available
- verification requirement when source-sensitive

## 8. Adapters

Adapters live under `mbr.adapters`.

They translate from harness-native events into `EventInput` and consume `ContextPacket`. They do not own memory semantics.

Examples:

- Claude Code message with a `tool_use` block becomes `agent_msg` plus `tool_call` evidence.
- SWE-agent action output becomes `test_result`, `file_diff`, or `tool_result`.
- MCP clients call registry tools that delegate to `MemoryClient`.

## 9. Why Some Files Are Empty

`src/mbr/py.typed` is intentionally empty. It is a Python packaging marker that tells type checkers the package ships type information.

Runtime roots such as `.memory-dogfood/`, build directories, lock files, and cache directories are generated outputs. They are ignored by git and can be deleted/rebuilt.
