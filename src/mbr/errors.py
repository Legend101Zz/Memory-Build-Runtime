"""Compatibility exports for domain exceptions."""

from mbr.core.errors import AdapterUnavailable, ConcurrencyFailure, MBRError, NotFound, ValidationFailure

__all__ = ["AdapterUnavailable", "ConcurrencyFailure", "MBRError", "NotFound", "ValidationFailure"]
