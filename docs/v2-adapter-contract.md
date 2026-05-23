# V2 Adapter Contract

Adapters translate harness-native state into plain MBR contracts.

## Write Side

Use:

```python
client.submit_event(EventInput(...))
client.apply_patch(ArtifactPatch(...))
```

Adapters must not edit artifact JSON or rendered markdown directly.

## Read Side

Use:

```python
session = client.open_session(intent, agent_id="my-harness")
packet = client.request_context(session.id)
```

Packets include:

- build id
- task/session id
- goal and intent
- active constraints
- current and historical claims
- decisions and procedures
- warnings and verification requirements
- evidence citations and source spans
- omitted-but-reachable claims with reasons
- rendered markdown

## Harness Translators

Implemented translators:

- generic JSON coding-agent events
- Codex-style role/thread events
- Claude Code-style transcript messages and tool-use blocks
- Aider-style chat/diff events
- SWE-agent-style action/observation events

Harness-specific policy stays in adapters. Core source, IR, and runtime modules accept plain Pydantic models.

## Daemon CLI Contract

Patch proposal is an adapter operation:

```bash
mbr daemon propose <event_id> --backend fake --output patch.json
```

Provider configuration can come from flags or environment:

- `MBR_DAEMON_BACKEND`: `fake`, `openai`, `openrouter`, `openai-compatible`, or `local`
- `MBR_DAEMON_MODEL`: provider model name
- `MBR_DAEMON_BASE_URL`: OpenAI-compatible base URL
- `MBR_DAEMON_API_KEY` or `OPENAI_API_KEY`: hosted OpenAI/generic provider credential
- `OPENROUTER_API_KEY`: OpenRouter credential
- `MBR_DAEMON_SITE_URL`: optional OpenRouter `HTTP-Referer` value
- `MBR_DAEMON_APP_TITLE`: optional OpenRouter `X-Title` value
- `MBR_DAEMON_RESPONSE_FORMAT`: `none`, `json_object`, or `json_schema`

Adapters may call the same proposer boundary directly, but accepted memory still requires `client.apply_patch(...)`. The CLI proposal path now uses a bounded validator-feedback loop: provider JSON is parsed into `ArtifactPatch`, dry-run validated against source, and validation errors are fed back to the provider before a final failure is persisted under `daemon/failed-proposals*` without mutating source.

Public runtime focus operations are also adapter-safe:

```python
client.focus(session_id, claim_id)
client.fold(session_id, claim_id)
client.hide(session_id, claim_id, reason="too noisy")
client.restore(session_id, claim_id)
client.pin(session_id, claim_id)
client.verify(session_id, claim_id, status="requested")
client.release(session_id, claim_id)
```

The CLI equivalent is:

```bash
mbr session sculpt <session_id> verify <claim_id> --verification-status requested
```

Verification queue statuses are `requested`, `checked`, `passed`, `failed`, `expired`, and `released`.
