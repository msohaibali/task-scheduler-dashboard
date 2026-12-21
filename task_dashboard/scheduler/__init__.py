"""Scheduler backends: each takes a request dict and returns the parsed response."""

from .windows import powershell

__all__ = ["powershell"]
