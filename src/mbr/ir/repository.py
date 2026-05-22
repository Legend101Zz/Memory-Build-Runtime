"""SQLite IR rebuild and query repository."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from mbr.core.ids import new_id, slugify
from mbr.core.jsonio import read_json
from mbr.evidence.store import EvidenceStore
from mbr.ir.schema import SCHEMA, SCHEMA_VERSION
from mbr.runtime.models import ClaimSummary, ProvenanceRecord
from mbr.source.models import ARTIFACT_KIND_DIRS, Artifact


class IRRepository:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.evidence = EvidenceStore(self.root)

    def rebuild(self, build: str | None = None) -> Path:
        build_id = build or self.current_build_id()
        db_path = self.db_path(build_id)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        if db_path.exists():
            db_path.unlink()
        with closing(sqlite3.connect(db_path)) as conn:
            conn.executescript(SCHEMA)
            conn.execute("INSERT OR REPLACE INTO ir_metadata (key, value) VALUES (?, ?)", ("schema_version", str(SCHEMA_VERSION)))
            conn.execute("INSERT OR REPLACE INTO ir_metadata (key, value) VALUES (?, ?)", ("build_id", build_id))
            for span in self.evidence.load_spans().values():
                conn.execute(
                    """
                    INSERT INTO evidence_spans
                    (id, event_id, source_pointer, label, start_line, end_line, start_byte, end_byte, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        span.id,
                        span.event_id,
                        span.source_pointer,
                        span.label,
                        span.start_line,
                        span.end_line,
                        span.start_byte,
                        span.end_byte,
                        span.content_hash,
                    ),
                )
            for artifact in self._load_artifacts(build_id):
                self._insert_artifact(conn, artifact, build_id)
            conn.commit()
        return db_path

    def connect(self, build: str | None = None) -> sqlite3.Connection:
        build_id = build or self.current_build_id()
        db_path = self.db_path(build_id)
        if not db_path.exists():
            self.rebuild(build_id)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def db_path(self, build: str) -> Path:
        return self.root / "ir" / build / "memory.sqlite"

    def current_build_id(self) -> str:
        ref = read_json(self.root / "source" / "branches" / "main" / "ref.json")
        return str(ref["build_id"])

    def resolve_entity(self, query: str, limit: int = 8, build: str | None = None) -> list[str]:
        normalized = query.strip()
        if not normalized:
            return []
        with closing(self.connect(build)) as conn:
            exact = conn.execute("SELECT id FROM entities WHERE id = ? LIMIT 1", (normalized,)).fetchall()
            if exact:
                return [row["id"] for row in exact]
            like_rows = conn.execute(
                """
                SELECT id FROM entities
                WHERE id LIKE ? OR aliases LIKE ?
                ORDER BY id
                LIMIT ?
                """,
                (f"%{normalized}%", f"%{normalized}%", limit),
            ).fetchall()
            seen = [row["id"] for row in like_rows]
            if len(seen) >= limit:
                return seen
            try:
                fts_rows = conn.execute(
                    """
                    SELECT object_id FROM memory_fts
                    WHERE memory_fts MATCH ?
                    LIMIT ?
                    """,
                    (_fts_query(normalized), limit),
                ).fetchall()
            except sqlite3.OperationalError:
                fts_rows = []
        for row in fts_rows:
            object_id = row["object_id"]
            if object_id not in seen:
                seen.append(object_id)
        return seen[:limit]

    def get_current_claims(self, entity_ids: list[str], build: str | None = None) -> list[ClaimSummary]:
        return self._claims(entity_ids, ("current",), build, "current claim for resolved entity")

    def get_historical_claims(self, entity_ids: list[str], build: str | None = None) -> list[ClaimSummary]:
        return self._claims(entity_ids, ("historical", "stale"), build, "historical or stale linked claim")

    def get_warning_claims(self, entity_ids: list[str], build: str | None = None) -> list[ClaimSummary]:
        return self._claims(entity_ids, ("conflicted", "quarantine"), build, "warning linked to resolved entity")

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

    def traverse_temporal_edges(self, root_ids: list[str], depth: int = 1, build: str | None = None) -> list[dict[str, str]]:
        reached = set(root_ids)
        frontier = set(root_ids)
        paths: list[dict[str, str]] = []
        with closing(self.connect(build)) as conn:
            for _ in range(max(depth, 0)):
                if not frontier:
                    break
                placeholders = ",".join("?" for _ in frontier)
                rows = conn.execute(
                    f"""
                    SELECT from_id, to_id, relation FROM temporal_edges
                    WHERE from_id IN ({placeholders}) OR to_id IN ({placeholders})
                    ORDER BY relation, from_id, to_id
                    """,
                    [*frontier, *frontier],
                ).fetchall()
                next_frontier: set[str] = set()
                for row in rows:
                    paths.append({"from_id": row["from_id"], "to_id": row["to_id"], "relation": row["relation"]})
                    next_frontier.add(row["from_id"])
                    next_frontier.add(row["to_id"])
                next_frontier -= reached
                reached |= next_frontier
                frontier = next_frontier
        return paths

    def claims_for_neighborhood(self, root_ids: list[str], depth: int = 1, build: str | None = None) -> list[ClaimSummary]:
        reached = set(root_ids)
        for edge in self.traverse_temporal_edges(root_ids, depth=depth, build=build):
            reached.add(edge["from_id"])
            reached.add(edge["to_id"])
        return self._claims(
            sorted(reached),
            ("current", "historical", "stale", "conflicted", "quarantine", "tentative"),
            build,
            "temporal neighborhood",
        )

    def find_contradictions(self, build: str | None = None) -> list[ClaimSummary]:
        with closing(self.connect(build)) as conn:
            rows = conn.execute(
                """
                SELECT * FROM claims
                WHERE status IN ('conflicted', 'quarantine')
                   OR artifact_id IN (SELECT artifact_id FROM artifacts WHERE kind = 'contradiction')
                ORDER BY confidence DESC, id
                """
            ).fetchall()
        return [_row_to_claim(row, "contradiction or quarantine report") for row in rows]

    def get_provenance(self, claim_id: str, build: str | None = None) -> list[ProvenanceRecord]:
        with closing(self.connect(build)) as conn:
            claim = conn.execute("SELECT evidence_ids FROM claims WHERE id = ?", (claim_id,)).fetchone()
            if not claim:
                return []
            evidence_ids = json.loads(claim["evidence_ids"])
            rows = conn.execute(
                f"""
                SELECT * FROM evidence_spans
                WHERE event_id IN ({",".join("?" for _ in evidence_ids)})
                ORDER BY event_id, id
                """,
                evidence_ids,
            ).fetchall()
        spans_by_event: dict[str, list[str]] = {}
        for row in rows:
            spans_by_event.setdefault(row["event_id"], []).append(_span_text(row))
        return [ProvenanceRecord(evidence_id=event_id, spans=spans_by_event.get(event_id, [])) for event_id in evidence_ids]

    def explain_activation(self, query: str, build: str | None = None) -> dict[str, object]:
        roots = self.resolve_entity(query, build=build)
        edges = self.traverse_temporal_edges(roots, depth=2, build=build)
        claims = self.claims_for_neighborhood(roots, depth=2, build=build)
        return {
            "query": query,
            "roots": roots,
            "edge_count": len(edges),
            "claim_ids": [claim.claim_id for claim in claims],
            "paths": edges[:20],
        }

    def what_would_break_if_removed(self, object_id: str, build: str | None = None) -> list[str]:
        with closing(self.connect(build)) as conn:
            edge_rows = conn.execute(
                """
                SELECT from_id, to_id, relation FROM temporal_edges
                WHERE from_id = ? OR to_id = ?
                ORDER BY relation, from_id, to_id
                """,
                (object_id, object_id),
            ).fetchall()
            claim_rows = conn.execute(
                "SELECT id, text FROM claims WHERE entity_id = ? OR id = ? ORDER BY id",
                (object_id, object_id),
            ).fetchall()
        impacts = [f"{row['relation']}: {row['from_id']} -> {row['to_id']}" for row in edge_rows]
        impacts.extend(f"claim: {row['id']} {row['text']}" for row in claim_rows)
        return impacts

    def _claims(
        self,
        entity_ids: list[str],
        statuses: tuple[str, ...],
        build: str | None,
        reason: str,
    ) -> list[ClaimSummary]:
        if not entity_ids:
            return []
        entity_placeholders = ",".join("?" for _ in entity_ids)
        status_placeholders = ",".join("?" for _ in statuses)
        with closing(self.connect(build)) as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM claims
                WHERE (entity_id IN ({entity_placeholders}) OR id IN ({entity_placeholders}))
                  AND status IN ({status_placeholders})
                ORDER BY status = 'current' DESC, requires_verification ASC, confidence DESC, asserted_at DESC, id
                """,
                [*entity_ids, *entity_ids, *statuses],
            ).fetchall()
        return [_row_to_claim(row, reason) for row in rows]

    def _load_artifacts(self, build_id: str) -> list[Artifact]:
        base = self.root / "artifacts" / build_id
        artifacts: list[Artifact] = []
        for dirname in ARTIFACT_KIND_DIRS.values():
            for path in sorted((base / dirname).glob("*.json")):
                artifacts.append(Artifact.model_validate(read_json(path)))
        return artifacts

    def _insert_artifact(self, conn: sqlite3.Connection, artifact: Artifact, build_id: str) -> None:
        rel = f"{ARTIFACT_KIND_DIRS[artifact.kind]}/{slugify(artifact.artifact_id)}.json"
        conn.execute(
            "INSERT INTO artifacts (artifact_id, kind, title, build_id, path) VALUES (?, ?, ?, ?, ?)",
            (artifact.artifact_id, artifact.kind, artifact.title, build_id, rel),
        )
        entity_ids = artifact.entity_refs or [artifact.artifact_id]
        primary_entity = entity_ids[0]
        for entity_id in entity_ids:
            aliases = sorted({artifact.title, artifact.artifact_id, entity_id})
            conn.execute(
                """
                INSERT OR REPLACE INTO entities
                (id, kind, primary_artifact_id, aliases, last_touched_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (entity_id, _entity_kind(entity_id), artifact.artifact_id, json.dumps(aliases), artifact.last_modified),
            )
            conn.execute(
                "INSERT INTO memory_fts (object_id, kind, text, aliases) VALUES (?, ?, ?, ?)",
                (entity_id, "entity", artifact.title, " ".join(aliases)),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO memory_objects
                (id, kind, artifact_id, text, status, confidence, asserted_at, build_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entity_id,
                    "entity",
                    artifact.artifact_id,
                    artifact.title,
                    "current",
                    1.0,
                    artifact.last_modified,
                    build_id,
                ),
            )
        for claim in artifact.claims:
            scope = claim.scope
            conn.execute(
                """
                INSERT OR REPLACE INTO claims
                (id, artifact_id, entity_id, predicate, object, status, confidence, evidence_ids,
                 asserted_at, valid_from, valid_until, superseded_by, text, requires_verification,
                 verification_hint, scope_user_id, scope_project_id, scope_task_id, scope_branch_id,
                 scope_team_id, build_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim.id,
                    artifact.artifact_id,
                    primary_entity,
                    claim.predicate,
                    claim.object,
                    claim.status,
                    claim.confidence,
                    json.dumps(claim.evidence),
                    claim.asserted_at,
                    claim.valid_from,
                    claim.valid_until,
                    claim.superseded_by,
                    claim.text,
                    1 if claim.requires_verification else 0,
                    claim.verification_hint,
                    scope.user_id,
                    scope.project_id,
                    scope.task_id,
                    scope.branch_id,
                    scope.team_id,
                    build_id,
                ),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO memory_objects
                (id, kind, artifact_id, text, status, scope_user_id, scope_project_id,
                 scope_task_id, scope_branch_id, scope_team_id, confidence, valid_from,
                 valid_until, asserted_at, build_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    claim.id,
                    "claim",
                    artifact.artifact_id,
                    claim.text,
                    claim.status,
                    scope.user_id,
                    scope.project_id,
                    scope.task_id,
                    scope.branch_id,
                    scope.team_id,
                    claim.confidence,
                    claim.valid_from,
                    claim.valid_until,
                    claim.asserted_at,
                    build_id,
                ),
            )
            conn.execute(
                "INSERT INTO memory_fts (object_id, kind, text, aliases) VALUES (?, ?, ?, ?)",
                (claim.id, "claim", claim.text, " ".join([claim.predicate or "", claim.object or "", primary_entity])),
            )
            for event_id in claim.evidence:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO temporal_edges
                    (id, from_id, to_id, relation, evidence_ids, asserted_at, valid_from,
                     valid_until, confidence, build_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"edge_{event_id}_{claim.id}",
                        event_id,
                        claim.id,
                        "supports",
                        json.dumps([event_id]),
                        claim.asserted_at,
                        claim.valid_from,
                        claim.valid_until,
                        claim.confidence,
                        build_id,
                    ),
                )
            if claim.superseded_by:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO temporal_edges
                    (id, from_id, to_id, relation, evidence_ids, asserted_at, valid_from,
                     valid_until, confidence, build_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"edge_{claim.id}_{claim.superseded_by}",
                        claim.id,
                        claim.superseded_by,
                        "supersedes",
                        json.dumps(claim.evidence),
                        claim.asserted_at,
                        claim.valid_from,
                        claim.valid_until,
                        claim.confidence,
                        build_id,
                    ),
                )
        for link in artifact.links:
            conn.execute(
                """
                INSERT OR REPLACE INTO temporal_edges
                (id, from_id, to_id, relation, evidence_ids, asserted_at, valid_from,
                 valid_until, confidence, build_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    link.id or new_id("edge"),
                    primary_entity,
                    link.to,
                    link.relation,
                    json.dumps(link.evidence),
                    link.asserted_at,
                    link.valid_from,
                    link.valid_until,
                    link.confidence,
                    build_id,
                ),
            )


def _row_to_claim(row: sqlite3.Row, reason: str) -> ClaimSummary:
    return ClaimSummary(
        claim_id=row["id"],
        artifact_id=row["artifact_id"],
        entity_id=row["entity_id"],
        status=row["status"],
        confidence=float(row["confidence"]),
        text=row["text"],
        predicate=row["predicate"],
        object=row["object"],
        evidence_ids=json.loads(row["evidence_ids"]),
        asserted_at=row["asserted_at"],
        valid_from=row["valid_from"],
        valid_until=row["valid_until"],
        superseded_by=row["superseded_by"],
        requires_verification=bool(row["requires_verification"]),
        verification_hint=row["verification_hint"],
        selection_reason=reason,
    )


def _span_text(row: sqlite3.Row) -> str:
    parts = [row["source_pointer"]]
    if row["start_line"] is not None:
        parts.append(f"L{row['start_line']}-{row['end_line'] or row['start_line']}")
    if row["start_byte"] is not None:
        parts.append(f"bytes {row['start_byte']}-{row['end_byte'] or row['start_byte']}")
    return ":".join(parts)


def _entity_kind(entity_id: str) -> str:
    if ":" in entity_id:
        return entity_id.split(":", 1)[0]
    return "entity"


def _fts_query(query: str) -> str:
    tokens = [token.replace('"', "") for token in query.replace("_", " ").replace(":", " ").split() if token]
    return " OR ".join(f'"{token}"' for token in tokens) or '""'
