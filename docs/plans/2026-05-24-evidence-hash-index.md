# Evidence Hash Index Plan

Goal: ship P0-D from `docs/next-session-production-prompt.md`: add a rebuildable derived `evidence/hash-index.json` so duplicate detection no longer scans `events.jsonl` on every append.

## Tasks

- [ ] Add focused tests for the derived hash index.
  - Appending an event creates `evidence/hash-index.json`.
  - Appending duplicate content sets `duplicate_of` from the index.
  - Deleting the index and running `mbr evidence audit` rebuilds and verifies it.

- [ ] Implement index support in `EvidenceStore`.
  - Add `hash_index_path`.
  - Rebuild the index from `events.jsonl`; first event for a hash wins.
  - During `append_event`, read or rebuild the index under the existing writer lock, consult it for duplicate detection, append the event, then atomically update the index.
  - Keep `events.jsonl` append-only; the index is derived and disposable.

- [ ] Add `mbr evidence audit`.
  - Rebuild `evidence/hash-index.json` from `events.jsonl`.
  - Print a compact JSON report with event count, indexed hash count, whether the prior index matched, and whether it was rebuilt.

- [ ] Update docs and simulation findings.
  - Mark the hash index done in implementation status and production audit.
  - Add a decision record explaining that the index is derived and never authoritative.
  - Re-run `make architecture-sim`; if the 2k append number materially improves, update `docs/architecture-review/simulation-findings.md`.

## Validation

Run:

```bash
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```
