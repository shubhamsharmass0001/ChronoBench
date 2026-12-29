"""Standardized error types for ChronoBench Python."""

from __future__ import annotations


class CronError(ValueError):
    """Structured cron parsing, validation, timezone, or scheduling error."""

    def __init__(self, code: str, message: str, expression: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.expression = expression
