"""Build canonical source artifacts into derived markdown and reports."""

from __future__ import annotations

import shutil
from pathlib import Path

from mbr.compiler.manifests import BuildManifest, ManifestArtifact
from mbr.compiler.renderer import render_artifact
from mbr.core.ids import slugify
from mbr.core.jsonio import append_jsonl, read_json, write_json
from mbr.core.time import now_iso
from mbr.source.models import ARTIFACT_KIND_DIRS, Artifact


class Compiler:
    """Deterministic source-to-build compiler."""

    def __init__(self, root: str | Path, compiler_version: str = "mbr-v2") -> None:
        self.root = Path(root)
        self.compiler_version = compiler_version

    def compile(self, branch_id: str = "main", build: str | None = None) -> BuildManifest:
        ref = read_json(self.root / "source" / "branches" / slugify(branch_id) / "ref.json")
        build_id = build or ref["build_id"]
        source_dir = self.root / "source" / "branches" / slugify(branch_id) / "artifacts"
        build_dir = self.root / "artifacts" / build_id
        if build_dir.exists():
            shutil.rmtree(build_dir)
        for dirname in ARTIFACT_KIND_DIRS.values():
            (build_dir / dirname).mkdir(parents=True, exist_ok=True)
        (build_dir / "reports").mkdir(parents=True, exist_ok=True)

        artifacts = self._load_source_artifacts(source_dir)
        manifest_artifacts: list[ManifestArtifact] = []
        for artifact in artifacts:
            path = build_dir / ARTIFACT_KIND_DIRS[artifact.kind] / f"{slugify(artifact.artifact_id)}.json"
            write_json(path, artifact)
            md_path = path.with_suffix(".md")
            md_path.write_text(render_artifact(artifact), encoding="utf-8")
            manifest_artifacts.append(
                ManifestArtifact(
                    artifact_id=artifact.artifact_id,
                    kind=artifact.kind,
                    title=artifact.title,
                    path=str(path.relative_to(build_dir)),
                    claim_count=len(artifact.claims),
                )
            )

        self._render_index(build_dir, build_id, artifacts)
        self._render_project_state(build_dir, artifacts)
        self._render_current_task(build_dir, artifacts)
        stale_report = self._render_stale_report(build_dir, artifacts)
        contradiction_report = self._render_contradiction_report(build_dir, artifacts)
        self._write_time_links(build_dir, build_id, artifacts)
        manifest = BuildManifest(
            build_id=build_id,
            branch_id=branch_id,
            compiler_version=self.compiler_version,
            generated_at=now_iso(),
            artifact_count=len(artifacts),
            artifacts=manifest_artifacts,
            reports=[stale_report, contradiction_report],
        )
        write_json(build_dir / "manifest.json", manifest)
        return manifest

    def _load_source_artifacts(self, source_dir: Path) -> list[Artifact]:
        artifacts: list[Artifact] = []
        if not source_dir.exists():
            return artifacts
        for dirname in ARTIFACT_KIND_DIRS.values():
            for path in sorted((source_dir / dirname).glob("*.json")):
                artifacts.append(Artifact.model_validate(read_json(path)))
        return sorted(artifacts, key=lambda item: (item.kind, item.artifact_id))

    def _render_index(self, build_dir: Path, build_id: str, artifacts: list[Artifact]) -> None:
        lines = ["# MBR Index", "", f"- build_id: `{build_id}`", f"- artifact_count: {len(artifacts)}", ""]
        for kind in ARTIFACT_KIND_DIRS:
            subset = [artifact for artifact in artifacts if artifact.kind == kind]
            lines.extend([f"## {kind.title()} Artifacts", ""])
            if subset:
                for artifact in subset:
                    rel = f"{ARTIFACT_KIND_DIRS[artifact.kind]}/{slugify(artifact.artifact_id)}.md"
                    lines.append(f"- [{artifact.title}]({rel}) - `{artifact.artifact_id}`")
            else:
                lines.append("No artifacts.")
            lines.append("")
        (build_dir / "index.md").write_text("\n".join(lines), encoding="utf-8")

    def _render_project_state(self, build_dir: Path, artifacts: list[Artifact]) -> None:
        lines = ["# Project State", ""]
        projects = [artifact for artifact in artifacts if artifact.kind == "project"]
        if not projects:
            lines.append("No project artifact exists.")
        for artifact in projects:
            lines.extend([f"## {artifact.title}", ""])
            for claim in artifact.claims:
                if claim.status == "current":
                    lines.append(f"- `{claim.id}` {claim.text}")
            lines.append("")
        (build_dir / "project-state.md").write_text("\n".join(lines), encoding="utf-8")

    def _render_current_task(self, build_dir: Path, artifacts: list[Artifact]) -> None:
        tasks = [artifact for artifact in artifacts if artifact.kind == "task" and artifact.metadata.get("state", "open") not in {"closed", "done"}]
        if not tasks:
            return
        lines = ["# Current Task", ""]
        for artifact in tasks:
            lines.extend([f"## {artifact.title}", ""])
            for claim in artifact.claims:
                if claim.status == "current":
                    lines.append(f"- `{claim.id}` {claim.text}")
            lines.append("")
        (build_dir / "current-task.md").write_text("\n".join(lines), encoding="utf-8")

    def _render_stale_report(self, build_dir: Path, artifacts: list[Artifact]) -> str:
        path = build_dir / "reports" / "stale-claims.md"
        lines = ["# Stale Claims", ""]
        stale = [(artifact, claim) for artifact in artifacts for claim in artifact.claims if claim.status == "stale"]
        if not stale:
            lines.append("No stale claims.")
        for artifact, claim in stale:
            lines.append(f"- `{claim.id}` in `{artifact.artifact_id}`: {claim.text}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(path.relative_to(build_dir))

    def _render_contradiction_report(self, build_dir: Path, artifacts: list[Artifact]) -> str:
        path = build_dir / "reports" / "contradictions.md"
        lines = ["# Contradictions", ""]
        conflicts = [(artifact, claim) for artifact in artifacts for claim in artifact.claims if artifact.kind == "contradiction" or claim.status in {"conflicted", "quarantine"}]
        if not conflicts:
            lines.append("No contradictions or quarantined claims.")
        for artifact, claim in conflicts:
            lines.append(f"- `{claim.id}` in `{artifact.artifact_id}` [{claim.status}]: {claim.text}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(path.relative_to(build_dir))

    def _write_time_links(self, build_dir: Path, build_id: str, artifacts: list[Artifact]) -> None:
        path = build_dir / "time-links.jsonl"
        path.write_text("", encoding="utf-8")
        for artifact in artifacts:
            for claim in artifact.claims:
                for event_id in claim.evidence:
                    append_jsonl(
                        path,
                        {
                            "from_id": event_id,
                            "to_id": claim.id,
                            "relation": "supports",
                            "asserted_at": claim.asserted_at,
                            "valid_from": claim.valid_from,
                            "valid_until": claim.valid_until,
                            "build_id": build_id,
                            "confidence": claim.confidence,
                        },
                    )
                if claim.superseded_by:
                    append_jsonl(
                        path,
                        {
                            "from_id": claim.id,
                            "to_id": claim.superseded_by,
                            "relation": "superseded_by",
                            "asserted_at": claim.asserted_at,
                            "valid_from": claim.valid_from,
                            "valid_until": claim.valid_until,
                            "build_id": build_id,
                            "confidence": claim.confidence,
                        },
                    )
            for link in artifact.links:
                append_jsonl(
                    path,
                    {
                        "from_id": artifact.entity_refs[0] if artifact.entity_refs else artifact.artifact_id,
                        "to_id": link.to,
                        "relation": link.relation,
                        "asserted_at": link.asserted_at,
                        "valid_from": link.valid_from,
                        "valid_until": link.valid_until,
                        "build_id": build_id,
                        "confidence": link.confidence,
                        "evidence_ids": link.evidence,
                    },
                )
