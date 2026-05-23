# MBR V2 Architecture

MBR v2 is split into five implementation layers plus adapters:

```text
evidence -> source -> compiler -> IR -> runtime -> adapters
```

## Source Truth

Authoritative:

- `evidence/events.jsonl`
- `evidence/spans.jsonl`
- `evidence/blobs/index.jsonl` and blob objects
- `source/branches/*/artifacts/**/*.json`
- accepted/rejected patch and commit logs

Derived:

- `artifacts/build_*/**/*.md`
- `artifacts/build_*/manifest.json`
- `artifacts/build_*/reports/*.md`
- `ir/build_*/memory.sqlite`
- `runtime/sessions/*`

Markdown is never canonical. Runtime sessions never mutate source artifacts directly.

## Packages

- `mbr.evidence`: append-only events, source spans, blobs, retention placeholder.
- `mbr.source`: artifact schemas, discriminated ArtifactOps, branch refs, commits, validation, atomic patch application.
- `mbr.compiler`: deterministic JSON-to-markdown rendering, index, reports, manifest, time links.
- `mbr.ir`: SQLite schema, FTS5 search, provenance, temporal traversal, contradiction and blast-radius queries.
- `mbr.runtime`: task frames, activation, runtime refs, generations, Sculptor operations, packet building.
- `mbr.daemon`: router/extractor/linker/proposer seams, deterministic fake proposer, OpenAI/OpenRouter/generic/local provider config, and proposal validation repair.
- `mbr.adapters`: CLI, Python API, HTTP boundary, MCP registry, and harness translators.

## Artifact Kinds

V2 supports:

- `entity`
- `task`
- `decision`
- `procedure`
- `project`
- `contradiction`

Every kind uses the same canonical `Artifact` envelope: claims, links, metadata, entity refs, and build identity. The compiler renders kind-specific directories and shared reports.

## Patch Discipline

All durable mutations use `ArtifactPatch`:

```text
validate parent build
validate evidence ids
validate op references
apply ops in memory
validate final artifact schemas
write source branch artifacts
compile derived build
append commit
```

Supersede operations preserve the old claim as historical and reject scope-changing overwrites. A project-scoped update must become scoped source state, not silently replace a global claim.

## Runtime-Led Selection

`ContextPacketBuilder` selects packet content from the `RuntimeSession` working set, not from a fresh IR query. The selection layer (`mbr.runtime.selection`) reads `session.active/cold/quarantine`, hydrates claims through `IRRepository.get_claims_by_ids`, and applies Sculptor semantics:

- `hide` removes a claim from current claims and active constraints; it appears once in `omitted_but_reachable` with reason `hidden by sculptor`.
- `pin` forces the claim into the packet regardless of budget pressure.
- `fold` keeps the claim but renders a compact `[folded] ...` form in active constraints.
- `release` lowers the claim's priority so budget pressure can omit it.
- `verify` surfaces the claim in `verification_required` and `warnings`.

IR is still authoritative for claim text, status, evidence, and provenance. Runtime never mutates source artifacts; selection is read-only over the session.

## Daemon Provider Modes

The daemon proposes patches; it never mutates source directly. Source mutation still goes through `ArtifactPatch` validation and commit.

- `fake`: deterministic local proposer for tests, dogfood, and offline use.
- `openai`: hosted OpenAI chat completions with JSON schema structured output.
- `openrouter`: OpenRouter chat completions with optional attribution headers.
- `openai-compatible`: custom hosted endpoint with OpenAI-compatible `/chat/completions`.
- `local`: local OpenAI-compatible server, defaulting to `http://localhost:11434/v1`.

All provider responses are parsed and validated locally with Pydantic before a patch can be applied. The CLI proposal path also dry-run validates against source and can feed validation errors back to the provider before persisting failed proposal metadata.
