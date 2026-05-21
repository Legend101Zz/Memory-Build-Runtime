"""Deterministic artifact markdown rendering."""

from __future__ import annotations

from mbr.source.models import Artifact, Claim, Link


def render_artifact(artifact: Artifact) -> str:
    current = [claim for claim in artifact.claims if claim.status == "current"]
    historical = [claim for claim in artifact.claims if claim.status == "historical"]
    stale = [claim for claim in artifact.claims if claim.status == "stale"]
    warnings = [claim for claim in artifact.claims if claim.status in {"conflicted", "quarantine"}]
    other = [claim for claim in artifact.claims if claim.status not in {"current", "historical", "stale", "conflicted", "quarantine"}]
    lines = [
        f"# {artifact.title}",
        "",
        f"- artifact_id: `{artifact.artifact_id}`",
        f"- kind: `{artifact.kind}`",
        f"- build_id: `{artifact.build_id}`",
        f"- entity_refs: {', '.join(f'`{ref}`' for ref in artifact.entity_refs) or 'none'}",
        f"- last_modified: {artifact.last_modified}",
        "",
        "## Current Claims",
        "",
        *_claim_block(current, "No current claims."),
        "",
        "## Historical Claims",
        "",
        *_claim_block(historical, "No historical claims."),
        "",
        "## Stale Claims",
        "",
        *_claim_block(stale, "No stale claims."),
        "",
        "## Warnings",
        "",
        *_claim_block(warnings, "No warning claims."),
        "",
        "## Other Claims",
        "",
        *_claim_block(other, "No other claims."),
        "",
        "## Links",
        "",
        *(["No links."] if not artifact.links else [_link_line(link) for link in sorted(artifact.links, key=lambda item: item.id)]),
        "",
    ]
    return "\n".join(lines)


def _claim_block(claims: list[Claim], empty: str) -> list[str]:
    if not claims:
        return [empty]
    return [_claim_line(claim) for claim in sorted(claims, key=lambda item: item.id)]


def _claim_line(claim: Claim) -> str:
    lines = [
        f"- `{claim.id}` [{claim.status}, confidence={claim.confidence:.2f}] {claim.text}",
        f"  - evidence: {', '.join(claim.evidence)}",
        f"  - asserted_at: {claim.asserted_at}",
        f"  - scope: {_scope_line(claim)}",
        f"  - selection_hint: {claim.section}",
    ]
    if claim.predicate or claim.object:
        lines.append(f"  - structured: {claim.predicate or '?'} = {claim.object or '?'}")
    if claim.valid_from or claim.valid_until:
        lines.append(f"  - valid: {claim.valid_from or 'unknown'} -> {claim.valid_until or 'current'}")
    if claim.superseded_by:
        lines.append(f"  - superseded_by: `{claim.superseded_by}`")
    if claim.requires_verification:
        lines.append(f"  - verification_required: {claim.verification_hint or 'verify source before high-risk use'}")
    return "\n".join(lines)


def _link_line(link: Link) -> str:
    return f"- `{link.id}` {link.relation} `{link.to}` (confidence={link.confidence:.2f}, evidence={', '.join(link.evidence)})"


def _scope_line(claim: Claim) -> str:
    data = claim.scope.model_dump(exclude_none=True)
    if not data:
        return "global"
    return ", ".join(f"{key}={value}" for key, value in sorted(data.items()))
