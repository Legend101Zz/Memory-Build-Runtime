"""Runtime layer public exports."""

from mbr.runtime.models import ClaimSummary, ContextPacket, OmittedClaim, RuntimeSession
from mbr.runtime.selection import (
    PacketCandidate,
    RuntimeSelectionPolicy,
    RuntimeSelectionResult,
    select_for_packet,
)

__all__ = [
    "ClaimSummary",
    "ContextPacket",
    "OmittedClaim",
    "PacketCandidate",
    "Runtime",
    "RuntimeSelectionPolicy",
    "RuntimeSelectionResult",
    "RuntimeSession",
    "select_for_packet",
]


def __getattr__(name: str):
    if name == "Runtime":
        from mbr.runtime.service import Runtime

        return Runtime
    raise AttributeError(name)
