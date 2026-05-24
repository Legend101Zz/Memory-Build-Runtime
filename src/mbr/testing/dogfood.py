"""Dogfood MBR on this repository."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from mbr.api.client import MemoryClient
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.evidence.models import EventInput, Scope
from mbr.source.models import AddLinkOp, ArtifactDraft, ArtifactPatch, Claim, CreateArtifactOp, Link


def run_dogfood(repo_root: Path, memory_root: Path) -> str:
    if memory_root.exists() and (memory_root.name.startswith(".memory-dogfood") or str(memory_root).startswith("/tmp/")):
        shutil.rmtree(memory_root)
    client = MemoryClient(memory_root)
    client.init()
    evidence = []
    for rel in [
        "AGENTS.md",
        "CLAUDE.md",
        "README.md",
        "pyproject.toml",
        "docs/v2-production-readiness-audit.md",
        "docs/v2-implementation-status.md",
        "src/mbr/source/repository.py",
        "src/mbr/daemon/config.py",
        "src/mbr/daemon/proposer.py",
        "tests/test_mbr_v2.py",
    ]:
        path = repo_root / rel
        if path.exists():
            evidence.append(
                client.submit_event(
                    EventInput(
                        kind="document" if rel.endswith(".md") else "file_diff",
                        content=path.read_text(encoding="utf-8", errors="replace")[:8000],
                        source_pointer=f"file:{rel}",
                        scope=Scope(project_id="mbr-v2"),
                    )
                )
            )
    try:
        output = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=repo_root, text=True, capture_output=True, timeout=120)
        test_event = client.submit_event(
            EventInput(
                kind="test_result",
                content=f"exit={output.returncode}\n{output.stdout}\n{output.stderr}"[:8000],
                source_pointer="command:pytest -q",
                scope=Scope(project_id="mbr-v2"),
            )
        )
        evidence.append(test_event)
    except Exception as exc:
        evidence.append(client.submit_event(EventInput(kind="test_result", content=f"pytest dogfood failed: {exc}", source_pointer="command:pytest -q")))
    event_ids = [event.id for event in evidence]
    now = now_iso()
    patch = ArtifactPatch(
        patch_id=new_id("patch"),
        parent_build_id=client.source.current_build_id(),
        target_artifact_id="mbr-v2-project",
        evidence_ids=event_ids,
        rationale="dogfood MBR v2 on its own repository",
        proposed_by="dogfood",
        proposed_at=now,
        ops=[
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="mbr-v2-project",
                    kind="project",
                    title="MBR V2 Project",
                    entity_refs=["project:mbr-v2"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id="claim_daemon_provider_validation",
                            status="current",
                            confidence=0.92,
                            text="The daemon chooses fake, OpenAI, OpenRouter, generic OpenAI-compatible, or local providers through config, then locally parses and validates provider output as ArtifactPatch before source apply.",
                            predicate="implementation",
                            object="daemon provider validation",
                            evidence=event_ids,
                            section="architecture",
                            asserted_at=now,
                            valid_from=now,
                        ),
                        Claim(
                            id="claim_v2_missing",
                            status="current",
                            confidence=0.85,
                            text=(
                                "Production usefulness still depends on real Codex HTTP attachment verification, "
                                "real Claude Code MCP attachment verification, live-provider verification, retention "
                                "tombstones, CI gates, IR migrations, and larger evaluation fixtures."
                            ),
                            predicate="gap",
                            object="production hardening",
                            evidence=event_ids,
                            section="status",
                            asserted_at=now,
                            valid_from=now,
                        ),
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="mbr-v2-procedure-validate-patch",
                    kind="procedure",
                    title="Validate Artifact Patch",
                    entity_refs=["procedure:validate-patch"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id="claim_procedure_daemon_validation",
                            status="current",
                            confidence=0.9,
                            text="To validate a daemon proposal, parse provider JSON, build an ArtifactPatch, dry-run source validation, feed structured errors back on failure, and persist failed proposal metadata without mutating source.",
                            predicate="procedure",
                            object="daemon validation",
                            evidence=event_ids,
                            section="steps",
                            asserted_at=now,
                            valid_from=now,
                        )
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="mbr-v2-decision-json-canonical",
                    kind="decision",
                    title="JSON Artifacts Are Canonical",
                    entity_refs=["decision:json-canonical"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id="claim_decision_json_canonical",
                            status="current",
                            confidence=0.95,
                            text="Artifact JSON is canonical; markdown, SQLite IR, and runtime packets are rebuildable derived layers.",
                            predicate="decision",
                            object="json canonical",
                            evidence=event_ids,
                            section="decision",
                            asserted_at=now,
                            valid_from=now,
                        )
                    ],
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="mbr-v2-task-build",
                    kind="task",
                    title="Build MBR V2",
                    entity_refs=["task:build-mbr-v2"],
                    last_modified=now,
                    metadata={"state": "open"},
                    claims=[
                        Claim(
                            id="claim_task_build_v2",
                            status="current",
                            confidence=0.9,
                            text="The active task is to build a harness-agnostic MBR v2 with evidence, source, compiler, IR, runtime, daemon, adapters, tests, dogfood, and docs.",
                            predicate="task",
                            object="build mbr v2",
                            evidence=event_ids,
                            section="task",
                            asserted_at=now,
                            valid_from=now,
                        )
                    ],
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="mbr-v2-task-build",
                link=Link(
                    id="link_task_project",
                    to="project:mbr-v2",
                    relation="depends_on",
                    confidence=0.9,
                    evidence=event_ids,
                    asserted_at=now,
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="mbr-v2-task-build",
                link=Link(
                    id="link_task_decision",
                    to="decision:json-canonical",
                    relation="depends_on",
                    confidence=0.9,
                    evidence=event_ids,
                    asserted_at=now,
                ),
            ),
            AddLinkOp(
                kind="add_link",
                artifact_id="mbr-v2-task-build",
                link=Link(
                    id="link_task_procedure",
                    to="procedure:validate-patch",
                    relation="depends_on",
                    confidence=0.9,
                    evidence=event_ids,
                    asserted_at=now,
                ),
            ),
            CreateArtifactOp(
                kind="create_artifact",
                artifact=ArtifactDraft(
                    artifact_id="mbr-v2-local-models",
                    kind="procedure",
                    title="Local Model Backends",
                    entity_refs=["procedure:local-model-backends"],
                    last_modified=now,
                    claims=[
                        Claim(
                            id="claim_local_model_backends",
                            status="current",
                            confidence=0.88,
                            text=(
                                "Local model backends use MBR_DAEMON_BACKEND=local, default to Ollama's "
                                "http://localhost:11434/v1 endpoint, and can target llama.cpp, vLLM, LM Studio, "
                                "or any OpenAI-compatible server by overriding MBR_DAEMON_BASE_URL."
                            ),
                            predicate="procedure",
                            object="local model backends",
                            evidence=event_ids,
                            section="steps",
                            asserted_at=now,
                            valid_from=now,
                        )
                    ],
                ),
            ),
        ],
    )
    commit = client.apply_patch(patch)
    packet_provider = client.context("how does the daemon choose and validate providers?", budget_tokens=900)
    packet_missing = client.context("what remains before production?", budget_tokens=900)
    packet_local = client.context("how do local model backends work?", budget_tokens=900)
    report = repo_root / "docs" / "v2-dogfood-report.md"
    report.write_text(
        "\n".join(
            [
                "# MBR V2 Dogfood Report",
                "",
                f"- memory_root: `{memory_root}`",
                f"- commit: `{commit.id}`",
                f"- build: `{commit.build_id}`",
                f"- evidence_count: {len(event_ids)}",
                "",
                "## Seven Inspection Questions",
                "",
                "- Why active? Selected claims have temporal-neighborhood selection reasons in the packet.",
                "- What evidence? Every selected dogfood claim cites the submitted repo evidence IDs.",
                "- Belief time? Claims carry `asserted_at` in canonical JSON and IR rows.",
                "- Replacement chain? Supersede chains are represented by `superseded_by` and time links; no dogfood claim was superseded in this run.",
                "- Blast radius? `IRRepository.what_would_break_if_removed` can report dependent links for selected objects.",
                "- Status? Packet separates current, historical, stale, conflicted, and quarantined claims.",
                "- Inclusion reason? Packet `selection_reasons` records why each claim was included.",
                "",
                "## Context: Daemon Provider Validation",
                "",
                packet_provider.rendered_markdown,
                "",
                "## Context: Remaining Production Gaps",
                "",
                packet_missing.rendered_markdown,
                "",
                "## Context: Local Model Backends",
                "",
                packet_local.rendered_markdown,
            ]
        ),
        encoding="utf-8",
    )
    return f"Dogfood complete: {report}"
