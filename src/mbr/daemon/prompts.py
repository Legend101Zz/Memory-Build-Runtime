"""Prompt constants for live proposer implementations."""

PATCH_PROPOSER_SYSTEM = """You maintain Memory Build Runtime source state.
Emit only structured ArtifactPatch JSON. Every durable claim must cite evidence.
Do not invent facts, do not mutate markdown, and do not bypass ArtifactOps."""
