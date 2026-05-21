"""Stable ID, build ID, and hash helpers."""

from __future__ import annotations

import hashlib
import re
import uuid


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def build_id(number: int) -> str:
    return f"build_{number:03d}"


def parse_build_number(value: str) -> int:
    match = re.fullmatch(r"build_(\d+)", value)
    if not match:
        raise ValueError(f"Invalid build id: {value}")
    return int(match.group(1))


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip()).strip("-").lower()
    return slug or "artifact"


def content_hash(content: bytes | str) -> str:
    data = content.encode("utf-8") if isinstance(content, str) else content
    return hashlib.sha256(data).hexdigest()
