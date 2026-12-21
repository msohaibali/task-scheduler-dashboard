"""Task Scheduler Dashboard: a local web UI for selected scheduled tasks."""

from .settings import MAX_LOG_BYTES
from .tasks import ConflictError, load_tasks, make_id, normalize_tasks, save_tasks
from .web import create_app

__all__ = [
    "ConflictError",
    "MAX_LOG_BYTES",
    "create_app",
    "load_tasks",
    "make_id",
    "normalize_tasks",
    "save_tasks",
]
