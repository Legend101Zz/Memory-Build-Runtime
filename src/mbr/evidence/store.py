"""Append-only evidence storage."""

from __future__ import annotations

from pathlib import Path

from mbr.core.errors import ValidationFailure
from mbr.core.ids import content_hash, new_id
from mbr.core.jsonio import append_jsonl, iter_jsonl, write_json
from mbr.core.locks import writer_lock
from mbr.core.time import now_iso
from mbr.evidence.models import BlobKind, BlobRecord, EventInput, EvidenceEvent, RedactionRecord, RetentionPolicy, SourceSpan
from mbr.evidence.secrets import scan_and_redact


class EvidenceStore:
    """Filesystem-backed append-only evidence layer."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    @property
    def evidence_dir(self) -> Path:
        return self.root / "evidence"

    @property
    def events_path(self) -> Path:
        return self.evidence_dir / "events.jsonl"

    @property
    def spans_path(self) -> Path:
        return self.evidence_dir / "spans.jsonl"

    @property
    def blob_index_path(self) -> Path:
        return self.evidence_dir / "blobs" / "index.jsonl"

    @property
    def blob_dir(self) -> Path:
        return self.evidence_dir / "blobs" / "objects"

    @property
    def redactions_path(self) -> Path:
        return self.evidence_dir / "redactions.jsonl"

    def init(self) -> None:
        self.blob_dir.mkdir(parents=True, exist_ok=True)
        for path in [self.events_path, self.spans_path, self.blob_index_path, self.redactions_path]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(exist_ok=True)
        write_json(self.root / "config" / "retention-policy.json", RetentionPolicy())

    def append_event(self, event_input: EventInput) -> EvidenceEvent:
        """Append an event; duplicates are recorded but linked by content hash."""

        with writer_lock(self.root):
            observed_at = event_input.observed_at or now_iso()
            secret_scan = scan_and_redact(event_input.content)
            if secret_scan.findings and secret_scan.action == "reject":
                raise ValidationFailure("evidence content matched secret scanner policy: reject")
            original_digest = content_hash(event_input.content)
            content = secret_scan.content
            digest = content_hash(content)
            duplicate_of = self.find_event_by_hash(digest)
            event_id = new_id("event")
            spans: list[SourceSpan] = []
            for span in event_input.spans:
                spans.append(
                    span.model_copy(
                        update={
                            "id": span.id or new_id("span"),
                            "event_id": event_id,
                            "content_hash": span.content_hash or digest,
                        }
                    )
                )
            event = EvidenceEvent(
                id=event_id,
                kind=event_input.kind,
                observed_at=observed_at,
                content=content,
                content_hash=digest,
                source_pointer=event_input.source_pointer,
                scope=event_input.scope,
                span_ids=[span.id for span in spans],
                duplicate_of=duplicate_of,
                metadata=_metadata_with_redaction(event_input.metadata, secret_scan, original_digest, digest),
            )
            append_jsonl(self.events_path, event)
            for span in spans:
                append_jsonl(self.spans_path, span)
            if secret_scan.findings:
                self.record_redaction(
                    RedactionRecord(
                        id=new_id("redaction"),
                        event_id=event_id,
                        original_content_hash=original_digest,
                        redacted_content_hash=digest,
                        reason="secret_scan",
                        policy=secret_scan.action,
                        finding_kinds=sorted({finding.kind for finding in secret_scan.findings}),
                        created_at=now_iso(),
                        note=f"redacted {len(secret_scan.findings)} finding(s) before evidence append",
                    )
                )
            return event

    def append_span(self, span: SourceSpan) -> SourceSpan:
        with writer_lock(self.root):
            append_jsonl(self.spans_path, span)
        return span

    def write_blob(
        self,
        *,
        event_id: str,
        kind: BlobKind,
        content: bytes | str,
        source_pointer: str,
    ) -> BlobRecord:
        data = content.encode("utf-8") if isinstance(content, str) else content
        digest = content_hash(data)
        blob_id = new_id("blob")
        path = self.blob_dir / f"{blob_id}.blob"
        with writer_lock(self.root):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            record = BlobRecord(
                id=blob_id,
                event_id=event_id,
                kind=kind,
                path=str(path.relative_to(self.root)),
                content_hash=digest,
                size_bytes=len(data),
                source_pointer=source_pointer,
                created_at=now_iso(),
            )
            append_jsonl(self.blob_index_path, record)
        return record

    def load_events(self) -> dict[str, EvidenceEvent]:
        return {item["id"]: EvidenceEvent.model_validate(item) for item in iter_jsonl(self.events_path)}

    def load_spans(self) -> dict[str, SourceSpan]:
        return {item["id"]: SourceSpan.model_validate(item) for item in iter_jsonl(self.spans_path)}

    def load_blobs(self) -> dict[str, BlobRecord]:
        return {item["id"]: BlobRecord.model_validate(item) for item in iter_jsonl(self.blob_index_path)}

    def find_event_by_hash(self, digest: str) -> str | None:
        for item in iter_jsonl(self.events_path):
            if item.get("content_hash") == digest:
                return str(item["id"])
        return None

    def event_exists(self, event_id: str) -> bool:
        return event_id in self.load_events()

    def record_redaction(self, record: RedactionRecord) -> RedactionRecord:
        append_jsonl(self.redactions_path, record)
        return record

    def load_redactions(self) -> dict[str, RedactionRecord]:
        return {item["id"]: RedactionRecord.model_validate(item) for item in iter_jsonl(self.redactions_path)}


def _metadata_with_redaction(
    metadata: dict[str, str | int | float | bool | None],
    secret_scan,
    original_digest: str,
    redacted_digest: str,
) -> dict[str, str | int | float | bool | None]:
    merged = dict(metadata)
    if secret_scan.findings:
        merged["redacted"] = True
        merged["redaction_policy"] = secret_scan.action
        merged["redaction_count"] = len(secret_scan.findings)
        merged["original_content_hash"] = original_digest
        merged["redacted_content_hash"] = redacted_digest
    return merged
