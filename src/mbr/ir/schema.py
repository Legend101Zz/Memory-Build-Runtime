"""SQLite schema for the temporal memory IR."""

from __future__ import annotations

SCHEMA_VERSION = 1

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS ir_metadata (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artifacts (
  artifact_id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  build_id TEXT NOT NULL,
  path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memory_objects (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  artifact_id TEXT,
  text TEXT NOT NULL,
  status TEXT NOT NULL,
  scope_user_id TEXT,
  scope_project_id TEXT,
  scope_task_id TEXT,
  scope_branch_id TEXT,
  scope_team_id TEXT,
  confidence REAL,
  valid_from TEXT,
  valid_until TEXT,
  asserted_at TEXT,
  build_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_objects_kind ON memory_objects(kind);
CREATE INDEX IF NOT EXISTS idx_memory_objects_status ON memory_objects(status);

CREATE TABLE IF NOT EXISTS claims (
  id TEXT PRIMARY KEY,
  artifact_id TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  predicate TEXT,
  object TEXT,
  status TEXT NOT NULL,
  confidence REAL,
  evidence_ids TEXT NOT NULL,
  asserted_at TEXT,
  valid_from TEXT,
  valid_until TEXT,
  superseded_by TEXT,
  text TEXT NOT NULL,
  requires_verification INTEGER NOT NULL DEFAULT 0,
  verification_hint TEXT,
  scope_user_id TEXT,
  scope_project_id TEXT,
  scope_task_id TEXT,
  scope_branch_id TEXT,
  scope_team_id TEXT,
  build_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_claims_entity ON claims(entity_id);
CREATE INDEX IF NOT EXISTS idx_claims_status ON claims(status);
CREATE INDEX IF NOT EXISTS idx_claims_predicate ON claims(predicate);

CREATE TABLE IF NOT EXISTS entities (
  id TEXT PRIMARY KEY,
  kind TEXT,
  primary_artifact_id TEXT,
  aliases TEXT NOT NULL,
  last_touched_at TEXT
);

CREATE TABLE IF NOT EXISTS evidence_spans (
  id TEXT PRIMARY KEY,
  event_id TEXT NOT NULL,
  source_pointer TEXT NOT NULL,
  label TEXT,
  start_line INTEGER,
  end_line INTEGER,
  start_byte INTEGER,
  end_byte INTEGER,
  content_hash TEXT
);
CREATE INDEX IF NOT EXISTS idx_evidence_spans_event ON evidence_spans(event_id);

CREATE TABLE IF NOT EXISTS temporal_edges (
  id TEXT PRIMARY KEY,
  from_id TEXT NOT NULL,
  to_id TEXT NOT NULL,
  relation TEXT NOT NULL,
  evidence_ids TEXT NOT NULL,
  asserted_at TEXT,
  valid_from TEXT,
  valid_until TEXT,
  confidence REAL,
  build_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_edges_from ON temporal_edges(from_id);
CREATE INDEX IF NOT EXISTS idx_edges_to ON temporal_edges(to_id);
CREATE INDEX IF NOT EXISTS idx_edges_relation ON temporal_edges(relation);

CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
  object_id UNINDEXED,
  kind UNINDEXED,
  text,
  aliases
);
"""
