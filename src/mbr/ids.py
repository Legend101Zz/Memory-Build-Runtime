"""Compatibility exports for ID and timestamp helpers."""

from mbr.core.ids import build_id, content_hash, new_id, parse_build_number, slugify
from mbr.core.time import now_iso

__all__ = ["build_id", "content_hash", "new_id", "now_iso", "parse_build_number", "slugify"]
