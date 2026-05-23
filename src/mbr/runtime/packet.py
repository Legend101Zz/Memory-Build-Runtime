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
        omitted = list(result.omitted)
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
