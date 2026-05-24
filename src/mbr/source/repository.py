"""Versioned canonical artifact source repository."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any, assert_never

from pydantic import ValidationError

from mbr.compiler.builder import Compiler
from mbr.core.errors import NotFound, ValidationFailure
from mbr.core.ids import build_id, new_id, parse_build_number, slugify
from mbr.core.jsonio import append_jsonl, atomic_write_json, iter_jsonl, read_json, write_json
from mbr.core.locks import writer_lock
from mbr.core.time import now_iso
from mbr.evidence.store import EvidenceStore
from mbr.source.journal import STAGE_ORDER, JournalStore, SourceTransaction
from mbr.source.models import (
    ARTIFACT_KIND_DIRS,
    AddClaimOp,
    AddLinkOp,
    Artifact,
    ArtifactDraft,
    ArtifactPatch,
    BranchRef,
    Claim,
    Commit,
    CreateArtifactOp,
    MarkStaleOp,
    QuarantineOp,
    RejectAsNoiseOp,
    RemoveLinkOp,
    SupersedeClaimOp,
    UpdateClaimOp,
    ValidatorResult,
)


class SourceRepository:
    """Owns canonical artifact JSON and accepted/rejected patch commits."""

    def __init__(self, root: str | Path, compiler_version: str = "mbr-v2") -> None:
        self.root = Path(root)
        self.compiler_version = compiler_version
        self.evidence = EvidenceStore(self.root)

    @property
    def source_dir(self) -> Path:
        return self.root / "source"

    @property
    def branches_dir(self) -> Path:
        return self.source_dir / "branches"

    @property
    def commits_dir(self) -> Path:
        return self.root / "commits"

    @property
    def commit_log_path(self) -> Path:
        return self.commits_dir / "log.jsonl"

    @property
    def patches_dir(self) -> Path:
        return self.commits_dir / "patches"

    @property
    def artifacts_dir(self) -> Path:
        return self.root / "artifacts"

    def init(self) -> None:
        self.evidence.init()
        for status in ["proposed", "accepted", "rejected"]:
            (self.patches_dir / status).mkdir(parents=True, exist_ok=True)
        self.commit_log_path.parent.mkdir(parents=True, exist_ok=True)
        self.commit_log_path.touch(exist_ok=True)
        self._ensure_branch("main", build_id(1))
        Compiler(self.root, self.compiler_version).compile(branch_id="main", build=build_id(1))

    def current_build_id(self, branch_id: str = "main") -> str:
        return self.branch_ref(branch_id).build_id

    def next_build_id(self, branch_id: str = "main") -> str:
        return build_id(parse_build_number(self.current_build_id(branch_id)) + 1)

    def branch_ref(self, branch_id: str = "main") -> BranchRef:
        ref_path = self._branch_ref_path(branch_id)
        if not ref_path.exists():
            raise NotFound(f"Unknown branch: {branch_id}")
        return BranchRef.model_validate(read_json(ref_path))

    def create_branch(self, branch_id: str, from_branch: str = "main") -> BranchRef:
        with writer_lock(self.root):
            source = self._branch_artifacts_dir(from_branch)
            target = self._branch_artifacts_dir(branch_id)
            if target.exists():
                raise ValidationFailure(f"branch already exists: {branch_id}")
            if source.exists():
                shutil.copytree(source, target)
            else:
                target.mkdir(parents=True, exist_ok=True)
            base = self.branch_ref(from_branch)
            ref = BranchRef(
                branch_id=branch_id,
                head_commit_id=base.head_commit_id,
                build_id=base.build_id,
                updated_at=now_iso(),
            )
            write_json(self._branch_ref_path(branch_id), ref)
            return ref

    def list_artifacts(self, branch_id: str = "main", build: str | None = None) -> list[Artifact]:
        base = self._build_artifacts_dir(build) if build else self._branch_artifacts_dir(branch_id)
        result: list[Artifact] = []
        if not base.exists():
            return result
        for dirname in ARTIFACT_KIND_DIRS.values():
            for path in sorted((base / dirname).glob("*.json")):
                result.append(Artifact.model_validate(read_json(path)))
        return result

    def load_artifact(self, artifact_id: str, branch_id: str = "main") -> Artifact:
        for artifact in self.list_artifacts(branch_id=branch_id):
            if artifact.artifact_id == artifact_id:
                return artifact
        raise NotFound(f"Unknown artifact: {artifact_id}")

    def apply_patch(self, patch: ArtifactPatch) -> Commit:
        with writer_lock(self.root):
            self.write_patch(patch.patch_id, "proposed", patch)
            results: list[ValidatorResult] = []
            try:
                artifacts, noise_events = self._validate_and_apply_to_memory(patch, results)
            except Exception:
                self.write_patch(patch.patch_id, "rejected", patch)
                raise

            new_build = self.next_build_id(patch.branch_id)
            for artifact in artifacts.values():
                artifact.build_id = new_build

            tx_id = new_id("tx")
            commit_id = new_id("commit")
            parent_commit_id = self.branch_ref(patch.branch_id).head_commit_id
            branch_base = self._branch_artifacts_dir(patch.branch_id)
            backup_path = branch_base.with_name(f"{branch_base.name}.backup-{tx_id}")
            ref_path = self._branch_ref_path(patch.branch_id)
            now = now_iso()
            store = JournalStore(self.source_dir)
            tx = SourceTransaction(
                tx_id=tx_id,
                patch_id=patch.patch_id,
                branch_id=patch.branch_id,
                parent_build_id=self.current_build_id(patch.branch_id),
                next_build_id=new_build,
                parent_commit_id=parent_commit_id,
                commit_id=commit_id,
                branch_base_path=str(branch_base),
                branch_ref_path=str(ref_path),
                branch_base_backup_path=str(backup_path),
                tmp_branch_paths=[],
                stage="validated",
                created_at=now,
                last_updated_at=now,
            )
            store.write(tx)

            self._replace_branch_artifacts(patch.branch_id, artifacts.values(), tx_id=tx_id)
            tx = tx.advance("source_written", now_iso())
            store.write(tx)

            Compiler(self.root, self.compiler_version).compile(branch_id=patch.branch_id, build=new_build)
            tx = tx.advance("compiled", now_iso())
            store.write(tx)

            commit = Commit(
                id=commit_id,
                patch_id=patch.patch_id,
                parent_commit_id=parent_commit_id,
                branch_id=patch.branch_id,
                build_id=new_build,
                committed_at=now_iso(),
                validator_results=results,
                diff_summary=self.diff_summary(patch),
                daemon_model=patch.proposed_by,
                compiler_version=self.compiler_version,
            )
            self._write_branch_ref(
                BranchRef(
                    branch_id=patch.branch_id,
                    head_commit_id=commit.id,
                    build_id=new_build,
                    updated_at=commit.committed_at,
                )
            )
            tx = tx.advance("ref_written", now_iso())
            store.write(tx)

            append_jsonl(self.commit_log_path, commit)
            tx = tx.advance("commit_logged", now_iso())
            store.write(tx)

            for event_id, reason in noise_events:
                append_jsonl(self.source_dir / "noise.jsonl", {"event_id": event_id, "reason": reason, "commit_id": commit.id})

            self.write_patch(patch.patch_id, "accepted", patch)
            tx = tx.advance("accepted_patch_written", now_iso())
            store.write(tx)

            # Success: remove backup directory and move journal entry to .completed/.
            if backup_path.exists():
                shutil.rmtree(backup_path)
            store.complete(tx_id)
            return commit

    def validate_patch(self, patch: ArtifactPatch) -> list[ValidatorResult]:
        """Dry-run patch validation without mutating canonical source or derived builds."""

        results: list[ValidatorResult] = []
        self._validate_and_apply_to_memory(patch, results)
        return results

    def checkout_build(self, build: str, branch_id: str = "main") -> BranchRef:
        build_dir = self._build_artifacts_dir(build)
        if not build_dir.exists():
            raise NotFound(f"Unknown build: {build}")
        with writer_lock(self.root):
            artifacts = [artifact.model_copy(update={"build_id": build}) for artifact in self.list_artifacts(build=build)]
            self._replace_branch_artifacts(branch_id, artifacts)
            ref = self.branch_ref(branch_id).model_copy(update={"build_id": build, "updated_at": now_iso()})
            self._write_branch_ref(ref)
            return ref

    def recover_transactions(self, dry_run: bool = False) -> dict[str, Any]:
        """Scan source/journal/ for in-flight transactions; rollback or replay each.

        Returns a counts dict: replayable, rollbackable, requires_human, dry_run, entries.
        """

        store = JournalStore(self.source_dir)
        report: dict[str, Any] = {
            "replayable": 0,
            "rollbackable": 0,
            "requires_human": 0,
            "dry_run": dry_run,
            "entries": [],
        }
        if not store.root.exists():
            return report

        for path in sorted(store.root.glob("*.json")):
            try:
                tx = SourceTransaction.model_validate(read_json(path))
            except Exception as exc:
                report["requires_human"] += 1
                report["entries"].append({"path": str(path), "classification": "requires_human", "reason": str(exc)})
                continue
            classification = _classify_transaction(tx)
            report["entries"].append({"tx_id": tx.tx_id, "stage": tx.stage, "classification": classification})
            if classification == "requires_human":
                report["requires_human"] += 1
                continue
            if dry_run:
                if classification == "replayable":
                    report["replayable"] += 1
                else:
                    report["rollbackable"] += 1
                continue
            with writer_lock(self.root):
                if classification == "rollbackable":
                    self._rollback_transaction(tx, store)
                    report["rollbackable"] += 1
                else:
                    self._replay_transaction(tx, store)
                    report["replayable"] += 1
        return report

    def _rollback_transaction(self, tx: SourceTransaction, store: JournalStore) -> None:
        branch_base = Path(tx.branch_base_path)
        backup = Path(tx.branch_base_backup_path)
        # Remove orphan tmp dirs from this tx.
        for tmp_dir in branch_base.parent.glob(f"{branch_base.name}.tmp-{tx.tx_id}"):
            shutil.rmtree(tmp_dir, ignore_errors=True)
        if tx.stage == "source_written" and backup.exists():
            # Branch base currently holds the failed-commit artifacts; swap it for the backup.
            if branch_base.exists():
                aborted = branch_base.with_name(f"{branch_base.name}.aborted-{tx.tx_id}")
                if aborted.exists():
                    shutil.rmtree(aborted)
                os.rename(branch_base, aborted)
                shutil.rmtree(aborted, ignore_errors=True)
            os.rename(backup, branch_base)
        store.discard(tx.tx_id)

    def _replay_transaction(self, tx: SourceTransaction, store: JournalStore) -> None:
        # Recovery never rebuilds the patch; it finishes the remaining write stages.
        commit = self._reconstruct_commit_for(tx)
        ref = BranchRef(
            branch_id=tx.branch_id,
            head_commit_id=commit.id,
            build_id=tx.next_build_id,
            updated_at=commit.committed_at,
        )
        stage_index = STAGE_ORDER.index(tx.stage)
        if stage_index < STAGE_ORDER.index("ref_written"):
            self._write_branch_ref(ref)
        if stage_index < STAGE_ORDER.index("commit_logged"):
            self._append_commit_if_missing(commit)
        if stage_index < STAGE_ORDER.index("accepted_patch_written"):
            self._copy_proposed_to_accepted(tx.patch_id)
        backup = Path(tx.branch_base_backup_path)
        if backup.exists():
            shutil.rmtree(backup)
        store.complete(tx.tx_id)

    def _reconstruct_commit_for(self, tx: SourceTransaction) -> Commit:
        """Read the original commit from the log if already appended, else synthesize from tx."""

        for entry in iter_jsonl(self.commit_log_path):
            if entry.get("id") == tx.commit_id:
                return Commit.model_validate(entry)
        proposed_path = self.patches_dir / "proposed" / f"{slugify(tx.patch_id)}.json"
        patch = ArtifactPatch.model_validate(read_json(proposed_path))
        return Commit(
            id=tx.commit_id,
            patch_id=tx.patch_id,
            parent_commit_id=tx.parent_commit_id,
            branch_id=tx.branch_id,
            build_id=tx.next_build_id,
            committed_at=tx.last_updated_at,
            validator_results=[ValidatorResult(check="recovered", passed=True, detail=f"replayed from journal {tx.tx_id}")],
            diff_summary=self.diff_summary(patch),
            daemon_model=patch.proposed_by,
            compiler_version=self.compiler_version,
        )

    def _append_commit_if_missing(self, commit: Commit) -> None:
        for entry in iter_jsonl(self.commit_log_path):
            if entry.get("id") == commit.id:
                return
        append_jsonl(self.commit_log_path, commit)

    def _copy_proposed_to_accepted(self, patch_id: str) -> None:
        proposed_path = self.patches_dir / "proposed" / f"{slugify(patch_id)}.json"
        if not proposed_path.exists():
            return
        accepted_path = self.patches_dir / "accepted" / f"{slugify(patch_id)}.json"
        atomic_write_json(accepted_path, read_json(proposed_path))

    def write_patch(self, patch_id: str, status: str, payload: ArtifactPatch | dict[str, Any]) -> Path:
        path = self.patches_dir / status / f"{slugify(patch_id)}.json"
        atomic_write_json(path, payload)
        return path

    def last_commit_id(self) -> str | None:
        last: str | None = None
        for item in iter_jsonl(self.commit_log_path):
            last = item["id"]
        return last

    def diff_summary(self, patch: ArtifactPatch) -> str:
        counts: dict[str, int] = {}
        for op in patch.ops:
            counts[op.kind] = counts.get(op.kind, 0) + 1
        return ", ".join(f"{kind}={count}" for kind, count in sorted(counts.items()))

    def _validate_and_apply_to_memory(
        self,
        patch: ArtifactPatch,
        results: list[ValidatorResult],
    ) -> tuple[dict[str, Artifact], list[tuple[str, str]]]:
        current = self.current_build_id(patch.branch_id)
        if patch.parent_build_id != current:
            self._fail(results, "parent_build", f"expected {current}, got {patch.parent_build_id}")
        self._pass(results, "parent_build", current)

        events = self.evidence.load_events()
        missing = [event_id for event_id in patch.evidence_ids if event_id not in events]
        if missing:
            self._fail(results, "evidence_exists", f"missing patch evidence: {missing}")
        self._pass(results, "evidence_exists", "patch evidence exists")

        artifacts = {artifact.artifact_id: artifact.model_copy(deep=True) for artifact in self.list_artifacts(patch.branch_id)}
        noise_events: list[tuple[str, str]] = []
        for op in patch.ops:
            self._validate_op_evidence(op, events, results)
            noise = self._apply_op(op, artifacts, results)
            if noise:
                noise_events.append(noise)

        try:
            for artifact in artifacts.values():
                Artifact.model_validate(artifact.model_dump(mode="json"))
        except ValidationError as exc:
            self._fail(results, "schema_valid", str(exc))
        self._pass(results, "schema_valid", "all artifacts validate")
        return artifacts, noise_events

    def _validate_op_evidence(self, op: Any, events: dict[str, Any], results: list[ValidatorResult]) -> None:
        evidence_ids: list[str] = []
        if isinstance(op, CreateArtifactOp):
            for claim in op.artifact.claims:
                evidence_ids.extend(claim.evidence)
            for link in op.artifact.links:
                evidence_ids.extend(link.evidence)
        elif isinstance(op, AddClaimOp):
            evidence_ids.extend(op.claim.evidence)
        elif isinstance(op, SupersedeClaimOp):
            evidence_ids.extend(op.new_claim.evidence)
        elif isinstance(op, AddLinkOp):
            evidence_ids.extend(op.link.evidence)
        elif isinstance(op, RejectAsNoiseOp):
            evidence_ids.append(op.event_id)

        missing = [event_id for event_id in evidence_ids if event_id not in events]
        if missing:
            self._fail(results, "op_evidence_exists", f"{op.kind} missing evidence {missing}")
        if evidence_ids:
            self._pass(results, "op_evidence_exists", f"{op.kind} evidence exists")

    def _apply_op(
        self,
        op: Any,
        artifacts: dict[str, Artifact],
        results: list[ValidatorResult],
    ) -> tuple[str, str] | None:
        if isinstance(op, CreateArtifactOp):
            if op.artifact.artifact_id in artifacts:
                self._fail(results, "reference_integrity", f"artifact exists: {op.artifact.artifact_id}")
            artifacts[op.artifact.artifact_id] = _artifact_from_draft(op.artifact, self.current_build_id())
            self._pass(results, "reference_integrity", f"created {op.artifact.artifact_id}")
            return None

        if isinstance(op, RejectAsNoiseOp):
            self._pass(results, "reject_as_noise", op.reason)
            return (op.event_id, op.reason)

        artifact_id = getattr(op, "artifact_id", None)
        if not isinstance(artifact_id, str):
            self._fail(results, "reference_integrity", f"missing artifact id on op: {op}")
        if artifact_id not in artifacts:
            self._fail(results, "reference_integrity", f"missing artifact: {artifact_id}")
        assert isinstance(artifact_id, str)
        artifact = artifacts[artifact_id]

        if isinstance(op, AddClaimOp):
            if _claim_index(artifact, op.claim.id) is not None:
                self._fail(results, "reference_integrity", f"claim exists: {op.claim.id}")
            artifact.claims.append(op.claim)
            artifact.last_modified = now_iso()
            self._pass(results, "reference_integrity", f"added claim {op.claim.id}")
            return None

        if isinstance(op, UpdateClaimOp):
            idx = _require_claim_index(artifact, op.claim_id, results, self._fail)
            current = artifact.claims[idx].model_dump(mode="json")
            current.update(op.updates)
            artifact.claims[idx] = Claim.model_validate(current)
            artifact.last_modified = now_iso()
            self._pass(results, "reference_integrity", f"updated claim {op.claim_id}")
            return None

        if isinstance(op, SupersedeClaimOp):
            idx = _require_claim_index(artifact, op.old_claim_id, results, self._fail)
            old_claim = artifact.claims[idx]
            if old_claim.scope.key() != op.new_claim.scope.key():
                self._fail(results, "scope_integrity", "supersede must keep the old claim scope")
            if _claim_index(artifact, op.new_claim.id) is not None:
                self._fail(results, "reference_integrity", f"claim exists: {op.new_claim.id}")
            old_claim.status = "historical"
            old_claim.valid_until = old_claim.valid_until or now_iso()
            old_claim.superseded_by = op.new_claim.id
            new_claim = op.new_claim.model_copy(deep=True)
            new_claim.metadata["supersedes_claim_id"] = op.old_claim_id
            artifact.claims.append(new_claim)
            artifact.last_modified = now_iso()
            self._pass(results, "reference_integrity", f"superseded {op.old_claim_id}")
            return None

        if isinstance(op, MarkStaleOp):
            idx = _require_claim_index(artifact, op.claim_id, results, self._fail)
            claim = artifact.claims[idx]
            claim.status = "stale"
            claim.valid_until = claim.valid_until or now_iso()
            claim.metadata["stale_reason"] = op.reason
            artifact.last_modified = now_iso()
            self._pass(results, "reference_integrity", f"marked stale {op.claim_id}")
            return None

        if isinstance(op, QuarantineOp):
            idx = _require_claim_index(artifact, op.claim_id, results, self._fail)
            claim = artifact.claims[idx]
            claim.status = "quarantine"
            claim.metadata["quarantine_reason"] = op.reason
            claim.requires_verification = True
            artifact.last_modified = now_iso()
            self._pass(results, "reference_integrity", f"quarantined {op.claim_id}")
            return None

        if isinstance(op, AddLinkOp):
            if any(link.id == op.link.id for link in artifact.links):
                self._fail(results, "reference_integrity", f"link exists: {op.link.id}")
            artifact.links.append(op.link)
            artifact.last_modified = now_iso()
            self._pass(results, "reference_integrity", f"added link {op.link.id}")
            return None

        if isinstance(op, RemoveLinkOp):
            before = len(artifact.links)
            artifact.links = [link for link in artifact.links if link.id != op.link_id]
            if len(artifact.links) == before:
                self._fail(results, "reference_integrity", f"missing link: {op.link_id}")
            artifact.last_modified = now_iso()
            self._pass(results, "reference_integrity", f"removed link {op.link_id}")
            return None

        assert_never(op)

    def _ensure_branch(self, branch_id: str, initial_build: str) -> None:
        artifacts_dir = self._branch_artifacts_dir(branch_id)
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        for dirname in ARTIFACT_KIND_DIRS.values():
            (artifacts_dir / dirname).mkdir(parents=True, exist_ok=True)
        ref_path = self._branch_ref_path(branch_id)
        if not ref_path.exists():
            write_json(ref_path, BranchRef(branch_id=branch_id, build_id=initial_build, updated_at=now_iso()))

    def _replace_branch_artifacts(self, branch_id: str, artifacts: Any, *, tx_id: str | None = None) -> Path | None:
        """Atomically swap branch artifacts; return backup path (or None if no backup needed)."""

        branch_base = self._branch_artifacts_dir(branch_id)
        suffix = tx_id or new_id("write")
        tmp = branch_base.with_name(f"{branch_base.name}.tmp-{suffix}")
        backup = branch_base.with_name(f"{branch_base.name}.backup-{suffix}")
        if tmp.exists():
            shutil.rmtree(tmp)
        for dirname in ARTIFACT_KIND_DIRS.values():
            (tmp / dirname).mkdir(parents=True, exist_ok=True)
        for artifact in sorted(artifacts, key=lambda item: (item.kind, item.artifact_id)):
            path = tmp / ARTIFACT_KIND_DIRS[artifact.kind] / f"{slugify(artifact.artifact_id)}.json"
            write_json(path, artifact)
        if branch_base.exists():
            if backup.exists():
                shutil.rmtree(backup)
            os.rename(branch_base, backup)
            os.replace(tmp, branch_base)
            return backup
        os.replace(tmp, branch_base)
        return None

    def _write_branch_ref(self, ref: BranchRef) -> None:
        atomic_write_json(self._branch_ref_path(ref.branch_id), ref)

    def _branch_dir(self, branch_id: str) -> Path:
        return self.branches_dir / slugify(branch_id)

    def _branch_artifacts_dir(self, branch_id: str) -> Path:
        return self._branch_dir(branch_id) / "artifacts"

    def _branch_ref_path(self, branch_id: str) -> Path:
        return self._branch_dir(branch_id) / "ref.json"

    def _build_artifacts_dir(self, build: str) -> Path:
        return self.artifacts_dir / build

    def _pass(self, results: list[ValidatorResult], check: str, detail: str | None = None) -> None:
        results.append(ValidatorResult(check=check, passed=True, detail=detail))

    def _fail(self, results: list[ValidatorResult], check: str, detail: str | None = None) -> None:
        results.append(ValidatorResult(check=check, passed=False, detail=detail))
        raise ValidationFailure(f"{check}: {detail}")


def _artifact_from_draft(draft: ArtifactDraft, build: str) -> Artifact:
    return Artifact(**draft.model_dump(mode="json"), build_id=build)


def _claim_index(artifact: Artifact, claim_id: str) -> int | None:
    for idx, claim in enumerate(artifact.claims):
        if claim.id == claim_id:
            return idx
    return None


def _require_claim_index(artifact: Artifact, claim_id: str, results: list[ValidatorResult], fail: Any) -> int:
    idx = _claim_index(artifact, claim_id)
    if idx is None:
        fail(results, "reference_integrity", f"missing claim: {claim_id}")
    assert idx is not None
    return idx


def _classify_transaction(tx: SourceTransaction) -> str:
    stage = tx.stage
    if stage in ("validated", "source_written"):
        return "rollbackable"
    if stage in ("compiled", "ref_written", "commit_logged", "accepted_patch_written"):
        return "replayable"
    return "requires_human"
