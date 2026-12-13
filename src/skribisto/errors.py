"""Exceptions with user-facing messages."""

from __future__ import annotations


class SkribistoError(Exception):
    """Base error. The CLI prints ``str(error)`` without a traceback."""


class ConfigError(SkribistoError):
    """Invalid or unreadable book manifest."""


class BuildError(SkribistoError):
    """The HTML/PDF/LaTeX build failed."""


class CheckFailed(SkribistoError):
    """Strict validation found errors."""


class ProjectNotFound(SkribistoError):
    """No book.yaml was found."""


class LatexUnavailable(SkribistoError):
    """A LaTeX engine or converter is missing."""
