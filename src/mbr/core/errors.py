"""Domain exceptions for Memory Build Runtime."""

from __future__ import annotations


class MBRError(Exception):
    """Base exception for Memory Build Runtime failures."""


class NotFound(MBRError):
    """Raised when requested memory state does not exist."""


class ValidationFailure(MBRError):
    """Raised when a patch, artifact, or event fails validation."""


class ConcurrencyFailure(MBRError):
    """Raised when a writer lock or atomic commit cannot be completed."""


class AdapterUnavailable(MBRError):
    """Raised when an optional adapter dependency is not installed."""


class ProviderError(MBRError):
    """Base class for daemon provider failures."""


class ProviderConfigurationError(ProviderError):
    """Raised when a provider backend is selected without usable config."""


class ProviderTransportError(ProviderError):
    """Raised when a provider request fails before a usable response is parsed."""


class ProviderResponseError(ProviderError):
    """Raised when a provider response cannot become a local ArtifactPatch."""
