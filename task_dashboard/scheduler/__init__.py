"""Scheduler backends: each takes a request dict and returns the parsed response.

Each has a `kind` (task naming rules) and a `label` (shown in messages).
"""

from .systemd import CREATE_PREFIX, Systemd
from .windows import powershell

__all__ = ["CREATE_PREFIX", "Systemd", "powershell"]
