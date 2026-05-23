"""Runtime-led packet selection.

Treats `RuntimeSession.active/cold/quarantine` as the authoritative selection
surface. Uses the IR purely to hydrate claim text, status, citations, and
provenance. Honors Sculptor state: hide/pin/fold/release/verify.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import Field

from mbr.runtime.models import ClaimSummary, OmittedClaim, RuntimeObject, RuntimeSession, StrictModel

if TYPE_CHECKING:
    from mbr.ir.repository import IRRepository

SelectedTag = Literal["pinned", "focused", "folded", "released"]

_TAG_PRIORITY: dict[str, int] = {"pinned": 0, "focused": 1, "folded": 2, "released": 3}
_HISTORICAL_STATUSES: frozenset[str] = frozenset({"historical", "stale"})
_OPEN_VERIFICATION_STATUSES: frozenset[str] = frozenset({"requested", "checked", "failed"})
_HIDDEN_REASON = "hidden by sculptor"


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


class RuntimeSelectionResult(StrictModel):
    selected: list[PacketCandidate] = Field(default_factory=list)
    warnings: list[ClaimSummary] = Field(default_factory=list)
    historical: list[ClaimSummary] = Field(default_factory=list)
    omitted: list[OmittedClaim] = Field(default_factory=list)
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

    omitted: list[OmittedClaim] = []
    candidates: list[PacketCandidate] = []
    for claim_id in active_ids:
        obj = session.active[claim_id]
        claim = hydrated.get(claim_id)
        if claim is None:
            omitted.append(
                OmittedClaim(claim_id=claim_id, reason="hydration-miss")
            )
            continue
        if claim_id in session.hidden or obj.sculptor_state == "hidden":
            omitted.append(
                OmittedClaim(claim_id=claim_id, reason=_HIDDEN_REASON)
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
                OmittedClaim(claim_id=claim_id, reason=_HIDDEN_REASON)
            )
            continue
        claim = hydrated.get(claim_id)
        if claim is None:
            continue
        if claim.status in _HISTORICAL_STATUSES:
            historical.append(claim)

    verification: list[str] = []
    seen_verification: set[str] = set()
    for cand in selected:
        if cand.runtime_object.must_verify_before_use or high_risk:
            if cand.claim.claim_id not in seen_verification:
                verification.append(cand.claim.claim_id)
                seen_verification.add(cand.claim.claim_id)
    for claim_id, item in session.verification_queue.items():
        if item.status in _OPEN_VERIFICATION_STATUSES:
            if claim_id not in seen_verification:
                verification.append(claim_id)
                seen_verification.add(claim_id)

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
    omitted: list[OmittedClaim],
) -> list[PacketCandidate]:
    ordered = sorted(
        candidates,
        key=lambda c: (
            _TAG_PRIORITY[c.tag],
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
            omitted.append(OmittedClaim(claim_id=cand.claim.claim_id, reason=reason))
    return selected


def _is_high_risk(query: str, policy: RuntimeSelectionPolicy) -> bool:
    lowered = query.lower()
    return any(token in lowered for token in policy.high_risk_query_tokens)
