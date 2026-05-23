# Runtime-Led Packet Selection — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `RuntimeSession` the authoritative source of packet selection (honouring Sculptor state — hide/pin/fold/release/verify) and refactor the one-off architecture simulation script into a reusable module under `src/mbr/testing/`.

**Architecture:** Today `ContextPacketBuilder.build()` ignores `session.active/cold/quarantine` and re-runs `IR.resolve_entity → claims_for_neighborhood`. We introduce a `RuntimeSelectionPolicy` in `src/mbr/runtime/selection.py` that (1) gathers candidate claim IDs from the session working set, (2) hydrates them through a new `IRRepository.get_claims_by_ids` method, (3) applies Sculptor semantics (pinned forced-in, hidden excluded, folded compact, released decay-eligible, quarantine → warnings, verification queue → warnings), then (4) returns a `RuntimeSelectionResult` the packet builder consumes. Runtime stays read-only with respect to canonical artifacts: it never mutates source, only hydrates from IR.

**Tech Stack:** Python 3.12+, Pydantic v2 (`StrictModel`), SQLite via `sqlite3`, pytest, ruff, mypy.

---

## Why This Slice

The architecture review (`docs/architecture-review/architecture-review.md`, `gap-analysis.md`, `simulation-findings.md`) found that runtime models expose Sculptor state, generations, refs, and a verification queue, but **the packet path never reads them**. That makes the runtime layer cosmetic. This slice closes that gap:

- `RuntimeSession.active/cold/quarantine` become the canonical selection surface.
- `Sculptor.hide/pin/fold/release/verify` produce observable packet changes.
- `IRRepository` is demoted to a hydration/provenance role for the packet path.
- The one-off `scripts/mbr_architecture_simulation.py` becomes a reusable, testable module so the simulation never silently rots again.

## Invariants Preserved

- Evidence remains append-only (no touches under `evidence/`).
- Canonical artifact JSON is unchanged; runtime never writes there.
- All durable source mutation still flows through `ArtifactPatch` / `ArtifactOps`.
- IR is still rebuildable from artifact JSON; no schema migration in this slice.
- MBR remains harness-agnostic and provider-agnostic (no provider work).
- Existing public APIs on `MemoryClient` keep their signatures.

## Out Of Scope (Intentionally)

- No new provider backends, harnesses, or adapter surface.
- No source transaction journal (P0 separate item in execution plan).
- No evidence hash index (separate P0).
- No graph node redesign / typed edge tables.
- No generation promotion/decay automation beyond existing helpers.
- No session lock/TTL/invalidation work.

---

## File Structure

### Create

- `src/mbr/runtime/selection.py` — `RuntimeSelectionPolicy`, `PacketCandidate`, `RuntimeSelectionResult`, `select_for_packet()`.
- `src/mbr/testing/architecture_simulation.py` — moved scenario A/B/C/D logic + helpers, takes a `SimulationConfig` and returns a `SimulationReport`.
- `tests/test_runtime_selection.py` — unit + integration tests for hide/pin/fold/release/verify/citations.
- `tests/test_architecture_simulation.py` — verifies the simulation module runs offline and produces non-empty deterministic output.

### Modify

- `src/mbr/runtime/packet.py` — `ContextPacketBuilder.build()` now consumes `RuntimeSelectionResult` instead of re-querying IR.
- `src/mbr/ir/repository.py` — add `get_claims_by_ids(claim_ids, build)`; do not change schema.
- `src/mbr/runtime/__init__.py` — export `RuntimeSelectionPolicy`, `RuntimeSelectionResult`.
- `scripts/mbr_architecture_simulation.py` — thin CLI wrapper around `mbr.testing.architecture_simulation.run_simulation`.
- `Makefile` — add `architecture-sim` target.
- `docs/v2-architecture.md` — describe runtime-led selection.
- `docs/v2-implementation-status.md` — flip the runtime gap line.
- `docs/v2-testing-plan.md` — add Sculptor → packet test rows.
- `docs/architecture-review/next-session-execution-plan.md` — mark P0 runtime item as done.
- `docs/architecture-review/simulation-findings.md` — note simulation now lives in `src/mbr/testing/`.
- `docs/decisions.md` — D010 entry for runtime-led selection.
- `README.md` — add `make architecture-sim` to Useful Scripts.

### Untouched but referenced

- `src/mbr/runtime/models.py`, `sculptor.py`, `activation.py`, `service.py` — read only.
- `src/mbr/api/client.py` — unchanged surface.

---

## Design Decisions Locked Before Coding

1. **Hydration boundary.** `RuntimeObject` carries only `memory_object_id` (= claim_id) and Sculptor metadata; it does not duplicate `ClaimSummary` fields. The selection layer hydrates per claim via `IRRepository.get_claims_by_ids(ids, build)`. Hydration misses (IR row missing) drop the candidate silently and record `selection_reason="hydration-miss"` in the omitted list so debugging is possible.

2. **Selection priority order** (highest priority first):
   1. `pinned` (sculptor_state `pinned` OR `session.id in obj.pinned_by`) — always included if any candidate is included; bypass budget. Order ties by `activation` desc.
   2. `focused` — sort by `activation` desc, then `claim_id`.
   3. `folded` — sort by `activation` desc but rendered compactly; counted against budget at a reduced text size.
   4. `released` — eligible for inclusion only if budget remains after focused/folded; budget pressure may omit.

3. **Hidden semantics.** A claim in `session.hidden` (or in `session.cold` with state `hidden`) is excluded from `current_claims` and `active_constraints`. It is recorded once in `omitted_but_reachable` with `reason="hidden by sculptor"`.

4. **Folded representation.** In `active_constraints`, folded text is `f"[folded] {text[:80].rstrip()}..."` (or full text if shorter than 80 chars). In `current_claims`, the `ClaimSummary` is returned unchanged but with `selection_reason="folded by sculptor"`. Budget cost for folded uses the truncated string length, not the full text length.

5. **Released semantics.** Stays in `current_claims` if budget allows, last in priority; omitted with `reason="released by sculptor; budget pressure"` otherwise.

6. **Quarantine.** All `session.quarantine` claims hydrate and appear in `warnings` regardless of Sculptor state. They never count against `current_claims` budget.

7. **Verification.** `verification_required` is the union of:
   - claim_ids whose `session.active[*].must_verify_before_use is True` and which are selected,
   - claim_ids in `session.verification_queue` with status in `{requested, checked, failed}`.
   The `_high_risk_query` heuristic for the *query string* is preserved — it forces verification of *selected* claims when the user query looks risky.

8. **Decisions / procedures.** Continue to use the artifact-id / entity-id prefix heuristic, but now applied to the hydrated selected set (not a fresh IR neighborhood). This keeps the public packet shape unchanged.

9. **Historical context.** Comes from `session.cold` entries that are *not* hidden, hydrated and filtered to `status in {historical, stale}`.

10. **Roots/intent.** `task_frame.intent` is still recorded on the packet but no longer drives selection — selection trusts the working set. The query argument to `request_context()` only affects `_high_risk_query()`.

---

## Task 1 — Add `IRRepository.get_claims_by_ids`

**Files:**
- Modify: `src/mbr/ir/repository.py`
- Test: `tests/test_runtime_selection.py` (new file)

This is the IR seam the selection layer depends on. It returns hydrated `ClaimSummary` rows for explicit claim IDs without imposing a status filter or running entity resolution.

- [ ] **Step 1: Write the failing test**

Create `tests/test_runtime_selection.py` and add this test (keep imports at top of file — they will be reused by later tasks):

```python
from __future__ import annotations

from pathlib import Path

from mbr.api.client import MemoryClient
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.evidence.models import EventInput
from mbr.source.models import (
    AddClaimOp,
    ArtifactDraft,
    ArtifactPatch,
    Claim,
    CreateArtifactOp,
    MarkStaleOp,
    QuarantineOp,
)


def _client(root: Path) -> MemoryClient:
    client = MemoryClient(root)
    client.init()
    return client


def _seed_two_claims(client: MemoryClient) -> tuple[str, str]:
    event = client.submit_event(
        EventInput(kind="user_msg", content="seed", source_pointer="test:seed")
    )
    now = now_iso()
    client.apply_patch(
        ArtifactPatch(
            patch_id=new_id("patch"),
            parent_build_id=client.source.current_build_id(),
            target_artifact_id="user-default",
            evidence_ids=[event.id],
            rationale="seed",
            proposed_by="test",
            proposed_at=now,
            ops=[
                CreateArtifactOp(
                    kind="create_artifact",
                    artifact=ArtifactDraft(
                        artifact_id="user-default",
                        kind="entity",
                        title="User",
                        entity_refs=["user:default"],
                        last_modified=now,
                        claims=[
                            Claim(
                                id="claim_alpha",
                                status="current",
                                confidence=0.9,
                                text="Alpha claim text.",
                                predicate="p",
                                object="alpha",
                                evidence=[event.id],
                                section="s",
                                asserted_at=now,
                            ),
                            Claim(
                                id="claim_beta",
                                status="current",
                                confidence=0.8,
                                text="Beta claim text.",
                                predicate="p",
                                object="beta",
                                evidence=[event.id],
                                section="s",
                                asserted_at=now,
                            ),
                        ],
                    ),
                )
            ],
        )
    )
    return "claim_alpha", "claim_beta"


def test_ir_get_claims_by_ids_hydrates_known_and_skips_missing(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    rows = client.ir.get_claims_by_ids([alpha, "claim_missing", beta])
    by_id = {row.claim_id: row for row in rows}
    assert set(by_id) == {alpha, beta}
    assert by_id[alpha].text == "Alpha claim text."
    assert by_id[beta].status == "current"
    assert by_id[alpha].selection_reason == "runtime hydration"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_runtime_selection.py::test_ir_get_claims_by_ids_hydrates_known_and_skips_missing -v`

Expected: FAIL with `AttributeError: 'IRRepository' object has no attribute 'get_claims_by_ids'`.

- [ ] **Step 3: Implement `get_claims_by_ids` in IR repository**

Modify `src/mbr/ir/repository.py`. Add this method to `IRRepository` (place it directly after `get_warning_claims`, before `traverse_temporal_edges`):

```python
    def get_claims_by_ids(
        self, claim_ids: list[str], build: str | None = None
    ) -> list[ClaimSummary]:
        if not claim_ids:
            return []
        placeholders = ",".join("?" for _ in claim_ids)
        with closing(self.connect(build)) as conn:
            rows = conn.execute(
                f"SELECT * FROM claims WHERE id IN ({placeholders})",
                list(claim_ids),
            ).fetchall()
        by_id = {row["id"]: _row_to_claim(row, "runtime hydration") for row in rows}
        return [by_id[cid] for cid in claim_ids if cid in by_id]
```

The method preserves caller-supplied ordering and silently drops unknown IDs. Existing `_claims` helper is left alone.

- [ ] **Step 4: Run test to verify it passes**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_runtime_selection.py::test_ir_get_claims_by_ids_hydrates_known_and_skips_missing -v`

Expected: PASS.

- [ ] **Step 5: Run full suite and lint, then commit**

Run:
```
PATH="$PWD/.venv/bin:$PATH" pytest
PATH="$PWD/.venv/bin:$PATH" ruff check src tests
PATH="$PWD/.venv/bin:$PATH" mypy src/mbr
```

Expected: all green (existing tests untouched).

Commit:
```
git add src/mbr/ir/repository.py tests/test_runtime_selection.py
git commit -m "ir: add get_claims_by_ids for runtime hydration"
```

---

## Task 2 — Create `RuntimeSelectionPolicy` and `select_for_packet`

**Files:**
- Create: `src/mbr/runtime/selection.py`
- Test: `tests/test_runtime_selection.py`

The selection module is the heart of this slice. It is pure logic over `RuntimeSession` + `IRRepository`. It does not write anywhere.

- [ ] **Step 1: Write the failing test (policy returns selected/folded/hidden/quarantine for a simple session)**

Append to `tests/test_runtime_selection.py`:

```python
from mbr.runtime.selection import (
    RuntimeSelectionPolicy,
    RuntimeSelectionResult,
    select_for_packet,
)


def test_select_for_packet_partitions_session_state(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    # Move beta to cold via hide
    client.hide(session.id, beta, reason="too noisy")
    from mbr.runtime.service import Runtime
    session = Runtime(client.root).load_session(session.id)
    result = select_for_packet(session, client.ir, query=None)
    assert isinstance(result, RuntimeSelectionResult)
    selected_ids = [c.claim.claim_id for c in result.selected]
    assert alpha in selected_ids
    assert beta not in selected_ids
    omitted_ids = [c.claim_id for c in result.omitted]
    assert beta in omitted_ids
    omitted_reasons = {c.claim_id: c.reason for c in result.omitted}
    assert "hidden" in omitted_reasons[beta].lower()
```

Note: We use `Runtime(client.root).load_session(session.id)` directly rather than adding a property on `MemoryClient`, to avoid changing the public API surface.

- [ ] **Step 2: Run test to verify it fails**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_runtime_selection.py::test_select_for_packet_partitions_session_state -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'mbr.runtime.selection'`.

- [ ] **Step 3: Implement the selection module**

Create `src/mbr/runtime/selection.py`:

```python
"""Runtime-led packet selection.

Treats `RuntimeSession.active/cold/quarantine` as the authoritative selection
surface. Uses the IR purely to hydrate claim text, status, citations, and
provenance. Honors Sculptor state: hide/pin/fold/release/verify.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from mbr.ir.repository import IRRepository
from mbr.runtime.models import ClaimSummary, RuntimeObject, RuntimeSession

SelectedTag = Literal["pinned", "focused", "folded", "released"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class RuntimeSelectionPolicy(StrictModel):
    """Knobs for the selection algorithm. Defaults are MVP-sane."""

    folded_text_max: int = 80
    high_risk_query_tokens: tuple[str, ...] = (
        "edit",
        "delete",
        "migrate",
        "deploy",
        "recommend",
        "change",
        "fix",
    )
    min_budget_token_estimate: int = 8


class PacketCandidate(StrictModel):
    claim: ClaimSummary
    runtime_object: RuntimeObject
    tag: SelectedTag
    selection_reason: str
    display_text: str
    token_estimate: int


class OmittedCandidate(StrictModel):
    claim_id: str
    reason: str


class RuntimeSelectionResult(StrictModel):
    selected: list[PacketCandidate] = Field(default_factory=list)
    warnings: list[ClaimSummary] = Field(default_factory=list)
    historical: list[ClaimSummary] = Field(default_factory=list)
    omitted: list[OmittedCandidate] = Field(default_factory=list)
    verification_required: list[str] = Field(default_factory=list)
    high_risk_query: bool = False


def select_for_packet(
    session: RuntimeSession,
    ir: IRRepository,
    query: str | None = None,
    policy: RuntimeSelectionPolicy | None = None,
) -> RuntimeSelectionResult:
    policy = policy or RuntimeSelectionPolicy()
    build = session.build_id
    high_risk = _is_high_risk(query or session.task_frame.intent, policy)

    active_ids = list(session.active.keys())
    cold_ids = list(session.cold.keys())
    quarantine_ids = list(session.quarantine.keys())
    all_ids = list(dict.fromkeys([*active_ids, *cold_ids, *quarantine_ids]))
    hydrated = {c.claim_id: c for c in ir.get_claims_by_ids(all_ids, build=build)}

    omitted: list[OmittedCandidate] = []
    candidates: list[PacketCandidate] = []
    for claim_id in active_ids:
        obj = session.active[claim_id]
        claim = hydrated.get(claim_id)
        if claim is None:
            omitted.append(
                OmittedCandidate(claim_id=claim_id, reason="hydration-miss")
            )
            continue
        if claim_id in session.hidden or obj.sculptor_state == "hidden":
            omitted.append(
                OmittedCandidate(claim_id=claim_id, reason="hidden by sculptor")
            )
            continue
        tag, reason, display, est = _classify(claim, obj, policy)
        candidates.append(
            PacketCandidate(
                claim=claim,
                runtime_object=obj,
                tag=tag,
                selection_reason=reason,
                display_text=display,
                token_estimate=est,
            )
        )

    selected = _fit_budget(candidates, session.budget_tokens, omitted)

    warnings: list[ClaimSummary] = []
    for claim_id in quarantine_ids:
        claim = hydrated.get(claim_id)
        if claim is not None:
            warnings.append(claim)

    historical: list[ClaimSummary] = []
    for claim_id in cold_ids:
        obj = session.cold[claim_id]
        if claim_id in session.hidden or obj.sculptor_state == "hidden":
            omitted.append(
                OmittedCandidate(claim_id=claim_id, reason="hidden by sculptor")
            )
            continue
        claim = hydrated.get(claim_id)
        if claim is None:
            continue
        if claim.status in {"historical", "stale"}:
            historical.append(claim)

    verification: list[str] = []
    for cand in selected:
        if cand.runtime_object.must_verify_before_use or high_risk:
            if cand.claim.claim_id not in verification:
                verification.append(cand.claim.claim_id)
    for claim_id, item in session.verification_queue.items():
        if item.status in {"requested", "checked", "failed"}:
            if claim_id not in verification:
                verification.append(claim_id)

    return RuntimeSelectionResult(
        selected=selected,
        warnings=warnings,
        historical=historical,
        omitted=omitted,
        verification_required=verification,
        high_risk_query=high_risk,
    )


def _classify(
    claim: ClaimSummary,
    obj: RuntimeObject,
    policy: RuntimeSelectionPolicy,
) -> tuple[SelectedTag, str, str, int]:
    if obj.sculptor_state == "pinned" or obj.pinned_by:
        tag: SelectedTag = "pinned"
        reason = "pinned by sculptor"
        display = claim.text
    elif obj.sculptor_state == "folded":
        tag = "folded"
        reason = "folded by sculptor"
        display = _fold_text(claim.text, policy.folded_text_max)
    elif obj.sculptor_state == "released":
        tag = "released"
        reason = "released by sculptor"
        display = claim.text
    else:
        tag = "focused"
        reason = claim.selection_reason or "runtime active set"
        display = claim.text
    estimate = max(policy.min_budget_token_estimate, len(display) // 4)
    return tag, reason, display, estimate


def _fold_text(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return f"[folded] {text}"
    return f"[folded] {text[:max_len].rstrip()}..."


def _fit_budget(
    candidates: list[PacketCandidate],
    budget_tokens: int,
    omitted: list[OmittedCandidate],
) -> list[PacketCandidate]:
    priority = {"pinned": 0, "focused": 1, "folded": 2, "released": 3}
    ordered = sorted(
        candidates,
        key=lambda c: (
            priority[c.tag],
            -c.claim.confidence,
            c.claim.requires_verification,
            c.claim.claim_id,
        ),
    )
    selected: list[PacketCandidate] = []
    used = 0
    for cand in ordered:
        if cand.tag == "pinned":
            selected.append(cand)
            used += cand.token_estimate
            continue
        if used + cand.token_estimate <= budget_tokens:
            selected.append(cand)
            used += cand.token_estimate
        else:
            reason = (
                f"{cand.selection_reason}; budget pressure"
                if cand.tag == "released"
                else "budget pressure"
            )
            omitted.append(OmittedCandidate(claim_id=cand.claim.claim_id, reason=reason))
    return selected


def _is_high_risk(query: str, policy: RuntimeSelectionPolicy) -> bool:
    lowered = query.lower()
    return any(token in lowered for token in policy.high_risk_query_tokens)
```

- [ ] **Step 4: Export selection types**

Edit `src/mbr/runtime/__init__.py` to add the new symbols. Replace the file with:

```python
"""Runtime layer public exports."""

from mbr.runtime.models import ClaimSummary, ContextPacket, RuntimeSession
from mbr.runtime.selection import (
    PacketCandidate,
    RuntimeSelectionPolicy,
    RuntimeSelectionResult,
    select_for_packet,
)

__all__ = [
    "ClaimSummary",
    "ContextPacket",
    "PacketCandidate",
    "Runtime",
    "RuntimeSelectionPolicy",
    "RuntimeSelectionResult",
    "RuntimeSession",
    "select_for_packet",
]


def __getattr__(name: str):
    if name == "Runtime":
        from mbr.runtime.service import Runtime

        return Runtime
    raise AttributeError(name)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_runtime_selection.py -v`

Expected: both tests PASS.

- [ ] **Step 6: Commit**

```
git add src/mbr/runtime/selection.py src/mbr/runtime/__init__.py tests/test_runtime_selection.py
git commit -m "runtime: add RuntimeSelectionPolicy and session-led packet selection"
```

---

## Task 3 — Wire `ContextPacketBuilder` to use `select_for_packet`

**Files:**
- Modify: `src/mbr/runtime/packet.py`
- Test: `tests/test_runtime_selection.py`

The builder becomes a thin assembler over the selection result. It no longer calls `IR.resolve_entity` or `IR.claims_for_neighborhood`. It still uses `IR.get_provenance` for citations.

- [ ] **Step 1: Write the failing integration test (full packet build via session)**

Append to `tests/test_runtime_selection.py`:

```python
def test_packet_build_reflects_session_active_set(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    packet = client.request_context(session.id)
    current_ids = {c.claim_id for c in packet.current_claims}
    assert {alpha, beta}.issubset(current_ids)
    # Citation present for every selected claim
    cited = {c.claim_id for c in packet.citations}
    assert cited == current_ids
```

- [ ] **Step 2: Run test to verify it fails or passes incidentally**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_runtime_selection.py::test_packet_build_reflects_session_active_set -v`

Expected: likely PASS (existing IR-led path may already include both claims). The next tests will force divergence, so we must rewire even if this one passes. Continue regardless.

- [ ] **Step 3: Replace `ContextPacketBuilder.build` to consume selection**

Replace the entire contents of `src/mbr/runtime/packet.py` with:

```python
"""Context packet construction over runtime-led selection."""

from __future__ import annotations

from mbr.ir.repository import IRRepository
from mbr.runtime.models import (
    Citation,
    ClaimSummary,
    ContextPacket,
    OmittedClaim,
    RuntimeSession,
)
from mbr.runtime.selection import (
    PacketCandidate,
    RuntimeSelectionPolicy,
    RuntimeSelectionResult,
    select_for_packet,
)


class ContextPacketBuilder:
    def __init__(
        self,
        ir: IRRepository,
        policy: RuntimeSelectionPolicy | None = None,
    ) -> None:
        self.ir = ir
        self.policy = policy or RuntimeSelectionPolicy()

    def build(
        self, session: RuntimeSession, query: str | None = None
    ) -> ContextPacket:
        intent = query or session.task_frame.intent
        result = select_for_packet(session, self.ir, query=query, policy=self.policy)

        selected_claims = [_with_reason(c) for c in result.selected]
        active_constraints = [c.display_text for c in result.selected]
        citations = [self._citation(c.claim, session.build_id) for c in result.selected]
        warnings_text = [f"{c.claim_id}: {c.text}" for c in result.warnings]
        if result.verification_required:
            warnings_text.insert(0, "Source verification required before high-risk use.")
        for claim_id, item in sorted(session.verification_queue.items()):
            if item.status != "released":
                warnings_text.append(f"verification {item.status}: {claim_id}")

        decisions = [c for c in selected_claims if _looks_like("decision", c)]
        procedures = [c for c in selected_claims if _looks_like("procedure", c)]
        omitted = [
            OmittedClaim(claim_id=item.claim_id, reason=item.reason)
            for item in result.omitted
        ]
        selection_reasons = {c.claim_id: c.selection_reason for c in selected_claims}

        return ContextPacket(
            build_id=session.build_id,
            task_session_id=session.id,
            goal=session.task_frame.goal,
            intent=intent,
            active_constraints=active_constraints,
            current_claims=selected_claims,
            historical_context=result.historical,
            relevant_procedures=procedures,
            decisions=decisions,
            warnings=warnings_text,
            verification_required=result.verification_required,
            citations=citations,
            omitted_but_reachable=omitted,
            rendered_markdown=_render_markdown(
                intent,
                selected_claims,
                result.historical,
                procedures,
                decisions,
                result.warnings,
                omitted,
                result.verification_required,
            ),
            selection_reasons=selection_reasons,
        )

    def _citation(self, claim: ClaimSummary, build: str) -> Citation:
        provenance = self.ir.get_provenance(claim.claim_id, build=build)
        spans = [span for record in provenance for span in record.spans]
        return Citation(
            claim_id=claim.claim_id,
            evidence_ids=claim.evidence_ids,
            spans=spans,
        )


def _with_reason(cand: PacketCandidate) -> ClaimSummary:
    return cand.claim.model_copy(update={"selection_reason": cand.selection_reason})


def _looks_like(prefix: str, claim: ClaimSummary) -> bool:
    return claim.artifact_id.startswith(prefix) or claim.entity_id.startswith(f"{prefix}:")


def _render_markdown(
    intent: str,
    current: list[ClaimSummary],
    historical: list[ClaimSummary],
    procedures: list[ClaimSummary],
    decisions: list[ClaimSummary],
    warnings: list[ClaimSummary],
    omitted: list[OmittedClaim],
    verification: list[str],
) -> str:
    lines = ["# MBR Context Packet", "", "## Active Constraints", ""]
    if current:
        for claim in current:
            lines.extend(
                [
                    f"- `{claim.claim_id}` {claim.text}",
                    f"  - evidence: {', '.join(claim.evidence_ids)}",
                    f"  - selection_reason: {claim.selection_reason}",
                ]
            )
    else:
        lines.append("No current claims matched.")
    lines.extend(["", "## Warnings And Verification", ""])
    if warnings or verification:
        for claim in warnings:
            lines.append(f"- `{claim.claim_id}` [{claim.status}] {claim.text}")
        for claim_id in verification:
            lines.append(f"- verify `{claim_id}` against source before high-risk use")
    else:
        lines.append("No warnings.")
    lines.extend(["", "## Goal And Intent", "", f"- intent: {intent}", ""])
    lines.extend(["## Decisions", ""])
    lines.extend(
        [f"- `{claim.claim_id}` {claim.text}" for claim in decisions]
        or ["No decision claims matched."]
    )
    lines.extend(["", "## Procedures", ""])
    lines.extend(
        [f"- `{claim.claim_id}` {claim.text}" for claim in procedures]
        or ["No procedure claims matched."]
    )
    lines.extend(["", "## Historical Context", ""])
    lines.extend(
        [f"- `{claim.claim_id}` {claim.text}" for claim in historical]
        or ["No historical claims matched."]
    )
    lines.extend(["", "## Omitted But Reachable", ""])
    lines.extend(
        [f"- `{item.claim_id}` {item.reason}" for item in omitted]
        or ["No reachable claims omitted."]
    )
    lines.extend(["", "## End Constraints", ""])
    lines.append(
        "Use current claims over stale or historical claims; verify warnings before action."
    )
    return "\n".join(lines) + "\n"
```

- [ ] **Step 4: Run all tests**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest`

Expected: ALL existing tests PASS (the public packet shape is preserved). The new `test_packet_build_reflects_session_active_set` passes. If any existing test fails, the most likely cause is that a test relied on packet entries that came only from IR-level fan-out (claims that were not in the session active set). The fix is to expect a smaller, session-driven set — do not weaken the new selection.

- [ ] **Step 5: Commit**

```
git add src/mbr/runtime/packet.py tests/test_runtime_selection.py
git commit -m "runtime: build context packets from session working set"
```

---

## Task 4 — Sculptor-driven packet behavior tests

**Files:**
- Test: `tests/test_runtime_selection.py`

Five tests, one per Sculptor operation, plus one for verification queue. Each test is independent and uses the existing `_client` / `_seed_two_claims` helpers.

- [ ] **Step 1: Write hidden-claim test**

Append to `tests/test_runtime_selection.py`:

```python
def test_hidden_claim_absent_from_active_constraints(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    client.hide(session.id, beta, reason="too noisy")
    packet = client.request_context(session.id)
    current_ids = [c.claim_id for c in packet.current_claims]
    assert beta not in current_ids
    assert all(beta not in text for text in packet.active_constraints)
    omitted_reasons = {o.claim_id: o.reason for o in packet.omitted_but_reachable}
    assert "hidden" in omitted_reasons.get(beta, "").lower()
```

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_runtime_selection.py::test_hidden_claim_absent_from_active_constraints -v`

Expected: PASS.

- [ ] **Step 2: Write pinned-survives-budget test**

Append:

```python
def test_pinned_claim_survives_tight_budget(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default", budget_tokens=4)
    client.pin(session.id, beta)
    packet = client.request_context(session.id)
    current_ids = [c.claim_id for c in packet.current_claims]
    assert beta in current_ids
    # alpha may or may not survive; the contract is only that pinned survives
    omitted_ids = {o.claim_id for o in packet.omitted_but_reachable}
    assert beta not in omitted_ids
```

Run that single test. Expected: PASS.

- [ ] **Step 3: Write folded-compact test**

Append:

```python
def test_folded_claim_appears_compactly(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, _beta = _seed_two_claims(client)
    session = client.open_session("user default")
    client.fold(session.id, alpha)
    packet = client.request_context(session.id)
    assert any("[folded]" in text for text in packet.active_constraints)
    reasons = packet.selection_reasons
    assert "folded" in reasons.get(alpha, "").lower()
```

Run. Expected: PASS.

- [ ] **Step 4: Write released-omittable test**

Append:

```python
def test_released_claim_can_be_omitted_under_budget(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default", budget_tokens=6)
    client.release(session.id, beta)
    packet = client.request_context(session.id)
    omitted_ids = {o.claim_id for o in packet.omitted_but_reachable}
    # released is the lowest priority so it should be the one omitted
    assert beta in omitted_ids
    omitted_reasons = {o.claim_id: o.reason for o in packet.omitted_but_reachable}
    assert "released" in omitted_reasons[beta].lower()
```

Run. Expected: PASS.

- [ ] **Step 5: Write verification-queue surfaces-in-warnings test**

Append:

```python
def test_verification_queue_surfaces_in_warnings(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, _beta = _seed_two_claims(client)
    session = client.open_session("user default")
    client.verify(session.id, alpha, status="requested", note="confirm with source")
    packet = client.request_context(session.id)
    assert alpha in packet.verification_required
    assert any("requested" in w and alpha in w for w in packet.warnings)
```

Run. Expected: PASS.

- [ ] **Step 6: Write evidence-still-cited test**

Append:

```python
def test_packet_still_cites_evidence(tmp_path):
    client = _client(tmp_path / ".memory")
    alpha, beta = _seed_two_claims(client)
    session = client.open_session("user default")
    packet = client.request_context(session.id)
    by_claim = {c.claim_id: c for c in packet.citations}
    assert set(by_claim) == {alpha, beta}
    for citation in packet.citations:
        assert citation.evidence_ids, f"expected evidence ids for {citation.claim_id}"
```

Run. Expected: PASS.

- [ ] **Step 7: Run full suite then commit**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest`

Expected: full green.

Commit:
```
git add tests/test_runtime_selection.py
git commit -m "tests: assert sculptor state drives packet output"
```

---

## Task 5 — Extract architecture simulation into `src/mbr/testing/architecture_simulation.py`

**Files:**
- Create: `src/mbr/testing/architecture_simulation.py`
- Modify: `scripts/mbr_architecture_simulation.py`

The simulation logic is real-flow exercise code that should be importable, testable, and reusable. The CLI script becomes a 20-line wrapper.

- [ ] **Step 1: Move logic into `src/mbr/testing/architecture_simulation.py`**

Create `src/mbr/testing/architecture_simulation.py` with the same scenario A/B/C/D functions, plus a typed `SimulationConfig` and `run_simulation` entry point. Use this exact content:

```python
"""Reusable architecture-review simulation against the local MBR implementation.

Exercises real `MemoryClient`, `EvidenceStore`, `SourceRepository`, compiler, IR,
runtime, sculptor, and context packet paths. Stays deterministic and offline by
design; live provider credentials are never required.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mbr.api.client import MemoryClient
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.evidence.models import EventInput, Scope
from mbr.source.models import (
    AddClaimOp,
    AddLinkOp,
    ArtifactDraft,
    ArtifactPatch,
    Claim,
    CreateArtifactOp,
    Link,
    MarkStaleOp,
    QuarantineOp,
    SupersedeClaimOp,
)


@dataclass
class SimulationConfig:
    root: Path = Path("/tmp/mbr-architecture-sim")
    output: Path | None = Path("docs/architecture-review/simulation-results.json")
    stress_events: int = 2000
    stress_artifacts: int = 180
    reset_root: bool = True


@dataclass
class SimulationReport:
    root: str
    started_at: str
    finished_at: str
    scenario_a: dict[str, Any] = field(default_factory=dict)
    scenario_b: dict[str, Any] = field(default_factory=dict)
    scenario_c: dict[str, Any] = field(default_factory=dict)
    scenario_d: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "started_at": self.started_at,
            "scenario_a": self.scenario_a,
            "scenario_b": self.scenario_b,
            "scenario_c": self.scenario_c,
            "scenario_d": self.scenario_d,
            "finished_at": self.finished_at,
        }


def run_simulation(config: SimulationConfig | None = None) -> SimulationReport:
    config = config or SimulationConfig()
    if config.reset_root and config.root.exists():
        shutil.rmtree(config.root)
    config.root.parent.mkdir(parents=True, exist_ok=True)
    client = MemoryClient(config.root)
    client.init()

    started = now_iso()
    report = SimulationReport(root=str(config.root), started_at=started, finished_at=started)
    report.scenario_a = scenario_a(client)
    report.scenario_b = scenario_b(client)
    report.scenario_c = scenario_c(client)
    report.scenario_d = scenario_d(
        client,
        event_count=config.stress_events,
        artifact_count=config.stress_artifacts,
    )
    report.finished_at = now_iso()

    if config.output is not None:
        config.output.parent.mkdir(parents=True, exist_ok=True)
        config.output.write_text(
            json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    return report


def scenario_a(client: MemoryClient) -> dict[str, Any]:
    events = [
        _submit(client, "user_msg", "User prefers compact packets", "scenario-a:user:1"),
        _submit(client, "agent_msg", "Assistant will keep context packets compact.", "scenario-a:assistant:1"),
        _submit(client, "tool_call", "Read src/mbr/runtime/packet.py", "scenario-a:tool:1"),
        _submit(client, "tool_result", "packet builder reads IR every request", "scenario-a:tool-result:1"),
        _submit(client, "user_msg", "Correction: user now prefers detailed packets for architecture reviews", "scenario-a:user:2"),
        _submit(client, "test_result", "context packet test failed for stale warning ordering", "scenario-a:test:1"),
        _submit(client, "user_msg", "Conflicting note: compact packets are still required for quick status updates", "scenario-a:user:3"),
    ]
    now = now_iso()
    seed = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event.id for event in events[:4]],
        rationale="seed conversational memory",
        proposed_by="architecture-simulation",
        proposed_at=now,
        ops=[
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="user-default",
                    kind="entity",
                    title="Default User",
                    entity_refs=["user:default"],
                    last_modified=now,
                    claims=[
                        _claim("claim_packet_compact", "current", "User prefers compact packets.", events[0].id, predicate="preference", obj="compact packets"),
                        _claim("claim_packet_builder_reads_ir", "current", "Runtime packet construction reads the IR on every context request.", events[3].id, predicate="implementation", obj="packet reads IR"),
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="task-architecture-review",
                    kind="task",
                    title="Architecture Review",
                    entity_refs=["task:architecture-review"],
                    last_modified=now,
                    metadata={"state": "open"},
                    claims=[_claim("claim_review_task_open", "current", "Architecture review is an active task.", events[1].id, predicate="task", obj="architecture review")],
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="task-architecture-review",
                link=_link("link_task_user", "user:default", "depends_on", events[1].id),
            ),
        ],
    )
    client.apply_patch(seed)

    correction = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="user-default",
        evidence_ids=[event.id for event in events[4:]],
        rationale="exercise correction, stale, and conflict lifecycle",
        proposed_by="architecture-simulation",
        proposed_at=now_iso(),
        ops=[
            SupersedeClaimOp(
                kind="supersede_claim",
                artifact_id="user-default",
                old_claim_id="claim_packet_compact",
                new_claim=_claim(
                    "claim_packet_detailed_reviews",
                    "current",
                    "User prefers detailed packets for architecture reviews.",
                    events[4].id,
                    predicate="preference",
                    obj="detailed architecture packets",
                ),
            ),
            MarkStaleOp(kind="mark_stale", artifact_id="user-default", claim_id="claim_packet_builder_reads_ir", reason="implementation needs re-check"),
            AddClaimOp(
                kind="add_claim",
                artifact_id="user-default",
                claim=_claim(
                    "claim_quick_status_compact",
                    "conflicted",
                    "Compact packets may still be required for quick status updates.",
                    events[6].id,
                    predicate="preference",
                    obj="compact quick status",
                ),
            ),
            QuarantineOp(kind="quarantine", artifact_id="user-default", claim_id="claim_quick_status_compact", reason="conflicts with detailed architecture review preference"),
        ],
    )
    client.apply_patch(correction)
    packet = client.context("user packet preference architecture review", budget_tokens=300)
    artifact = client.source.load_artifact("user-default")
    return {
        "build_id": client.source.current_build_id(),
        "event_count": len(events),
        "claim_statuses": {item.id: item.status for item in artifact.claims},
        "packet_current": [item.claim_id for item in packet.current_claims],
        "packet_historical": [item.claim_id for item in packet.historical_context],
        "packet_warnings": packet.warnings,
        "verification_required": packet.verification_required,
    }


def scenario_b(client: MemoryClient) -> dict[str, Any]:
    first = client.open_session("architecture review packet preference", agent_id="sim-a", goal="review memory lifecycle")
    first_claim = next(iter(first.active), None)
    if first_claim:
        client.pin(first.id, first_claim)
        client.verify(first.id, first_claim, status="requested", note="source-sensitive architecture claim")
        client.close_session(first.id)
    resumed = client.open_session("resume architecture review packet preference", agent_id="sim-b", goal="resume review")
    resumed_packet = client.request_context(resumed.id)
    return {
        "first_session_id": first.id,
        "first_active_count": len(first.active),
        "first_pinned_claim": first_claim,
        "resumed_session_id": resumed.id,
        "resumed_active_count": len(resumed.active),
        "resumed_current_claims": [c.claim_id for c in resumed_packet.current_claims],
        "resumed_warnings": resumed_packet.warnings,
        "closed_marker_exists": (client.root / "runtime" / "sessions" / first.id / "closed_at").exists(),
    }


def scenario_c(client: MemoryClient) -> dict[str, Any]:
    build = client.source.current_build_id()
    build_dir = client.root / "artifacts" / build
    before_hashes = _tree_hashes(build_dir)
    client.render_all()
    after_render_hashes = _tree_hashes(build_dir)
    client.rebuild_ir(build)
    session = client.open_session("runtime hydration architecture review")
    loaded = client.request_context(session.id)
    orphan_edges = _count_orphan_edges(client, build)
    return {
        "build_id": build,
        "artifact_file_count": len(before_hashes),
        "deterministic_except_manifest": _compare_hashes(before_hashes, after_render_hashes),
        "session_roundtrip_id": loaded.task_session_id,
        "session_file_exists": (client.root / "runtime" / "sessions" / session.id / "session.json").exists(),
        "orphan_edges": orphan_edges,
    }


def scenario_d(client: MemoryClient, event_count: int, artifact_count: int) -> dict[str, Any]:
    started = time.perf_counter()
    events = [
        _submit(client, "document", f"stress evidence {idx} for entity {idx % artifact_count}", f"scenario-d:event:{idx}", scope=Scope(project_id="stress"))
        for idx in range(event_count)
    ]
    event_seconds = time.perf_counter() - started
    now = now_iso()
    ops = []
    for idx in range(artifact_count):
        evidence_id = events[idx % len(events)].id
        claims = [
            _claim(f"claim_stress_{idx}_{claim_idx}", "current", f"Stress entity {idx} claim {claim_idx}.", events[(idx + claim_idx) % len(events)].id, predicate="stress", obj=str(idx))
            for claim_idx in range(4)
        ]
        ops.append(
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id=f"stress-{idx}",
                    kind="entity",
                    title=f"Stress Entity {idx}",
                    entity_refs=[f"stress:{idx}"],
                    last_modified=now,
                    claims=claims,
                    links=[_link(f"link_stress_{idx}", f"stress:{(idx + 1) % artifact_count}", "depends_on", evidence_id)],
                ),
            )
        )
    patch_started = time.perf_counter()
    client.apply_patch(
        ArtifactPatch(
            patch_id=new_id("patch"),
            parent_build_id=client.source.current_build_id(),
            target_artifact_id="stress",
            evidence_ids=[event.id for event in events],
            rationale="stress and scale simulation",
            proposed_by="architecture-simulation",
            proposed_at=now_iso(),
            ops=ops,
        )
    )
    patch_seconds = time.perf_counter() - patch_started
    context_started = time.perf_counter()
    packet = client.context("stress:42", budget_tokens=220)
    context_seconds = time.perf_counter() - context_started
    build = client.source.current_build_id()
    with sqlite3.connect(client.ir.db_path(build)) as conn:
        counts = {
            "claims": conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0],
            "entities": conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
            "edges": conn.execute("SELECT COUNT(*) FROM temporal_edges").fetchone()[0],
        }
    return {
        "event_count": event_count,
        "artifact_count": artifact_count,
        "build_id": build,
        "event_append_seconds": round(event_seconds, 4),
        "patch_apply_seconds": round(patch_seconds, 4),
        "context_seconds": round(context_seconds, 4),
        "ir_counts": counts,
        "packet_current_count": len(packet.current_claims),
        "packet_omitted_count": len(packet.omitted_but_reachable),
        "packet_warning_count": len(packet.warnings),
    }


def _submit(client: MemoryClient, kind: str, content: str, pointer: str, scope: Scope | None = None):
    return client.submit_event(EventInput(kind=kind, content=content, source_pointer=pointer, scope=scope or Scope()))


def _claim(claim_id: str, status: str, text: str, evidence_id: str, *, predicate: str | None = None, obj: str | None = None) -> Claim:
    return Claim(
        id=claim_id,
        status=status,  # type: ignore[arg-type]
        confidence=0.82,
        text=text,
        predicate=predicate,
        object=obj,
        evidence=[evidence_id],
        section="simulation",
        asserted_at=now_iso(),
    )


def _link(link_id: str, to: str, relation: str, evidence_id: str) -> Link:
    return Link(id=link_id, to=to, relation=relation, confidence=0.75, evidence=[evidence_id], asserted_at=now_iso())  # type: ignore[arg-type]


def _tree_hashes(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            hashes[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _compare_hashes(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    changed = sorted(path for path, digest in before.items() if after.get(path) != digest)
    added = sorted(path for path in after if path not in before)
    removed = sorted(path for path in before if path not in after)
    return {"changed": changed, "added": added, "removed": removed}


def _count_orphan_edges(client: MemoryClient, build: str) -> dict[str, int]:
    with sqlite3.connect(client.ir.db_path(build)) as conn:
        rows = conn.execute("SELECT from_id, to_id FROM temporal_edges").fetchall()
        known = {row[0] for row in conn.execute("SELECT id FROM claims")}
        known.update(row[0] for row in conn.execute("SELECT id FROM entities"))
        known.update(row[0] for row in conn.execute("SELECT id FROM evidence_spans"))
    return {
        "total_edges": len(rows),
        "to_unknown": sum(1 for _from_id, to_id in rows if to_id not in known),
        "from_unknown": sum(1 for from_id, _to_id in rows if from_id not in known),
    }
```

- [ ] **Step 2: Replace `scripts/mbr_architecture_simulation.py` with a thin CLI wrapper**

Overwrite `scripts/mbr_architecture_simulation.py` with:

```python
"""CLI wrapper around `mbr.testing.architecture_simulation`.

The actual simulation lives in the library so it can be imported, tested, and
reused. This script just parses arguments, runs `run_simulation`, and prints the
output path.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from mbr.testing.architecture_simulation import SimulationConfig, run_simulation


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/tmp/mbr-architecture-sim"))
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("docs/architecture-review/simulation-results.json"),
    )
    parser.add_argument("--stress-events", type=int, default=2000)
    parser.add_argument("--stress-artifacts", type=int, default=180)
    args = parser.parse_args()
    config = SimulationConfig(
        root=args.root,
        output=args.output,
        stress_events=args.stress_events,
        stress_artifacts=args.stress_artifacts,
    )
    run_simulation(config)
    print(f"Wrote simulation results to {args.output}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 3: Run the CLI wrapper once to verify behavior matches**

Run:
```
PATH="$PWD/.venv/bin:$PATH" python scripts/mbr_architecture_simulation.py --stress-events 50 --stress-artifacts 5 --output /tmp/mbr-sim-smoke.json
```

Expected: exits 0, prints `Wrote simulation results to /tmp/mbr-sim-smoke.json`. The JSON file exists with non-empty `scenario_a/b/c/d` keys. Reduced stress counts keep this fast.

- [ ] **Step 4: Commit**

```
git add src/mbr/testing/architecture_simulation.py scripts/mbr_architecture_simulation.py
git commit -m "testing: extract architecture simulation into reusable module"
```

---

## Task 6 — Add `make architecture-sim` and a test for the simulation module

**Files:**
- Modify: `Makefile`
- Test: `tests/test_architecture_simulation.py` (new)

- [ ] **Step 1: Write failing test**

Create `tests/test_architecture_simulation.py`:

```python
from __future__ import annotations

from pathlib import Path

from mbr.testing.architecture_simulation import SimulationConfig, run_simulation


def test_run_simulation_offline(tmp_path: Path) -> None:
    output = tmp_path / "sim.json"
    report = run_simulation(
        SimulationConfig(
            root=tmp_path / ".memory-sim",
            output=output,
            stress_events=20,
            stress_artifacts=3,
        )
    )
    assert report.scenario_a["event_count"] == 7
    assert "packet_current" in report.scenario_a
    assert report.scenario_b["first_active_count"] >= 0
    assert "deterministic_except_manifest" in report.scenario_c
    assert report.scenario_d["event_count"] == 20
    assert output.exists()
    assert output.stat().st_size > 0
```

- [ ] **Step 2: Run test to verify it passes**

Run: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_architecture_simulation.py -v`

Expected: PASS (the module exists from Task 5).

- [ ] **Step 3: Add `architecture-sim` Makefile target**

Edit `Makefile`. Add `architecture-sim` to the `.PHONY` line and add the target. Final file should be:

```makefile
.PHONY: install sync test test-unit test-integration lint format typecheck coverage build docs-check dogfood smoke-cli smoke-http smoke-mcp architecture-sim

install:
	UV_CACHE_DIR=.uv-cache uv pip install -e ".[dev]"

sync:
	UV_CACHE_DIR=.uv-cache uv pip install -e ".[dev]"

test:
	pytest

test-unit:
	pytest tests -m "not integration"

test-integration:
	pytest tests -m integration || [ $$? -eq 5 ]

lint:
	ruff check src tests

format:
	ruff format src tests

typecheck:
	mypy src/mbr

coverage:
	pytest --cov=mbr --cov-report=term-missing

build:
	python -m build --no-isolation

docs-check:
	test -f docs/v2-architecture.md
	test -f docs/v2-noob-codebase-walkthrough.md
	test -f docs/v2-advanced-python-techniques.md
	test -f docs/v2-production-readiness-audit.md
	test -f docs/next-session-production-prompt.md
	test -f CLAUDE.md

dogfood:
	mbr dogfood

smoke-cli:
	mbr init /tmp/mbr-smoke-cli

smoke-http:
	python -c "from mbr.adapters.http import create_app; print(create_app)"

smoke-mcp:
	python -c "from mbr.adapters.mcp import create_mcp_server; print(create_mcp_server().tools())"

architecture-sim:
	python scripts/mbr_architecture_simulation.py
```

- [ ] **Step 4: Verify the Make target works**

Run:
```
PATH="$PWD/.venv/bin:$PATH" make architecture-sim
```

Expected: succeeds, writes `docs/architecture-review/simulation-results.json`. Note this updates the existing JSON file — that is intentional and matches the previous script's behavior. Inspect the file to confirm it has the four scenario blocks. Do not include the regenerated JSON in the commit unless its content meaningfully changed; if scenario_a output changes (it may, because runtime-led selection now drives packet_current), include it.

- [ ] **Step 5: Commit**

```
git add Makefile tests/test_architecture_simulation.py
# include the regenerated simulation JSON if scenario output changed:
git status docs/architecture-review/simulation-results.json
# if modified: git add docs/architecture-review/simulation-results.json
git commit -m "build: add architecture-sim make target and test"
```

---

## Task 7 — Update docs

**Files:**
- Modify: `docs/v2-architecture.md`
- Modify: `docs/v2-implementation-status.md`
- Modify: `docs/v2-testing-plan.md`
- Modify: `docs/architecture-review/next-session-execution-plan.md`
- Modify: `docs/architecture-review/simulation-findings.md`
- Modify: `docs/decisions.md`
- Modify: `README.md`

Each edit is small. Keep wording terse and implementation-aligned.

- [ ] **Step 1: `docs/v2-architecture.md` — describe runtime-led selection**

After the existing `mbr.runtime` bullet under `## Packages`, add a new subsection `## Runtime-Led Selection` (after `## Patch Discipline`, before `## Daemon Provider Modes`):

```markdown
## Runtime-Led Selection

`ContextPacketBuilder` selects packet content from the `RuntimeSession` working set, not from a fresh IR query. The selection layer (`mbr.runtime.selection`) reads `session.active/cold/quarantine`, hydrates claims through `IRRepository.get_claims_by_ids`, and applies Sculptor semantics:

- `hide` removes a claim from current claims and active constraints; it appears once in `omitted_but_reachable` with reason `hidden by sculptor`.
- `pin` forces the claim into the packet regardless of budget pressure.
- `fold` keeps the claim but renders a compact `[folded] ...` form in active constraints.
- `release` lowers the claim's priority so budget pressure can omit it.
- `verify` surfaces the claim in `verification_required` and `warnings`.

IR is still authoritative for claim text, status, evidence, and provenance. Runtime never mutates source artifacts; selection is read-only over the session.
```

- [ ] **Step 2: `docs/v2-implementation-status.md` — flip the runtime gap**

Update the runtime bullet under `## Done` from:

```
- runtime task frames, refs, generations, public Sculptor operations, verification queue lifecycle, packet builder, and fixed activation/session ID consistency
```

to:

```
- runtime task frames, refs, generations, public Sculptor operations, verification queue lifecycle, and runtime-led packet selection where the session working set (with Sculptor hide/pin/fold/release/verify state) drives packet output and IR is used only to hydrate claim content and provenance
```

- [ ] **Step 3: `docs/v2-testing-plan.md` — add Sculptor rows**

Open the file. Find the runtime/packet section (or the section listing covered behaviors). Append a subsection:

```markdown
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
```

If `docs/v2-testing-plan.md` does not already have a runtime section, add this at the end of the document.

- [ ] **Step 4: `docs/architecture-review/next-session-execution-plan.md` — mark P0 runtime item done**

Replace the `### P0: Make Runtime Actually Runtime-Led` body with a brief done notice while keeping the heading:

```markdown
### P0: Make Runtime Actually Runtime-Led — Done

`src/mbr/runtime/selection.py` plus `IRRepository.get_claims_by_ids` now drive packet construction from the session working set. Sculptor hide/pin/fold/release/verify operations produce observable packet differences. Tests live in `tests/test_runtime_selection.py`. The remaining runtime gaps (session lock/TTL, generation promotion automation, source-build invalidation) stay open.
```

Leave the other P0 sections (`Add Source Commit Journal`, `Evidence Hash Index`) intact.

- [ ] **Step 5: `docs/architecture-review/simulation-findings.md` — point to new module location**

Replace the first paragraph after `# Simulation Findings Report` (the "Simulator:" block) with:

```markdown
Simulator:

- Library: `src/mbr/testing/architecture_simulation.py`
- CLI: `scripts/mbr_architecture_simulation.py` (thin wrapper)
- Make target: `make architecture-sim`
- Output: `docs/architecture-review/simulation-results.json`
- Sandbox root: `/tmp/mbr-architecture-sim`

The simulation uses real `MemoryClient`, `EvidenceStore`, `SourceRepository`, compiler, IR, runtime session, sculptor, and context packet paths. It deliberately avoids live provider calls so results are deterministic.
```

If scenario_a output changed because runtime-led selection picked different claims, also update Scenario A's "What worked" block to reflect actual behavior. Do this only after re-running `make architecture-sim`.

- [ ] **Step 6: `docs/decisions.md` — add D010**

Append at the end of the file:

```markdown
## D010: Runtime-Led Packet Selection

`ContextPacketBuilder` no longer re-resolves the query against the IR to pick claims. The session working set (`active/cold/quarantine`) is now the selection surface, and the IR only hydrates claim text, status, evidence, and provenance. Sculptor `hide/pin/fold/release/verify` operations are observable in the packet output.

Tradeoff: when the working set is empty (for example, a brand new session before activation), the packet will also be empty. Activation, not packet construction, is now responsible for choosing what enters the session. This makes the runtime layer the single source of truth for packet content and removes a hidden coupling to IR query heuristics.
```

- [ ] **Step 7: `README.md` — list the new make target**

Find the `make ...` list in the Useful scripts block. Add `make architecture-sim` after `make smoke-mcp`:

```markdown
make architecture-sim
```

- [ ] **Step 8: Run full validation**

Run:
```
PATH="$PWD/.venv/bin:$PATH" make test
PATH="$PWD/.venv/bin:$PATH" make lint
PATH="$PWD/.venv/bin:$PATH" make typecheck
PATH="$PWD/.venv/bin:$PATH" make docs-check
```

Expected: all four targets exit 0.

- [ ] **Step 9: Commit docs**

```
git add docs/v2-architecture.md docs/v2-implementation-status.md docs/v2-testing-plan.md docs/architecture-review/next-session-execution-plan.md docs/architecture-review/simulation-findings.md docs/decisions.md README.md
git commit -m "docs: record runtime-led selection and simulation refactor"
```

---

## Final Validation Checklist

- [ ] `PATH="$PWD/.venv/bin:$PATH" make test` — all tests pass.
- [ ] `PATH="$PWD/.venv/bin:$PATH" make lint` — clean.
- [ ] `PATH="$PWD/.venv/bin:$PATH" make typecheck` — clean.
- [ ] `PATH="$PWD/.venv/bin:$PATH" make docs-check` — clean.
- [ ] `PATH="$PWD/.venv/bin:$PATH" make architecture-sim` — runs end-to-end and writes `docs/architecture-review/simulation-results.json`.
- [ ] `tests/test_runtime_selection.py` contains the nine listed tests, each passing.
- [ ] `tests/test_architecture_simulation.py::test_run_simulation_offline` passes without any provider credentials in the environment.

## Notes For The Implementing Engineer

- **Do not** add new provider backends or harness translators in this slice.
- **Do not** introduce a generation-promotion scheduler. Helpers in `runtime/generations.py` stay as they are.
- **Do not** change `RuntimeSession` model fields. The new behavior is entirely in the selection layer + packet builder + IR hydration.
- **Do not** delete `claims_for_neighborhood`, `resolve_entity`, or other IR helpers; activation and existing CLI inspection still use them.
- If an existing packet test starts failing because the IR-led path included claims the session active set does not, the correct fix is to update the test's expected set to match the runtime-led behavior — not to weaken the selection algorithm.
- Keep commits in order; each task is one commit. If a task fails verification, do not advance.
