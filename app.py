"""Start the dashboard with `uv run python app.py`. The code lives in the task_dashboard package."""

from task_dashboard import (  # noqa: F401  re-exported for tests and existing imports
    MAX_LOG_BYTES,
    ConflictError,
    create_app,
    load_tasks,
    make_id,
    normalize_tasks,
    save_tasks,
)
from task_dashboard.main import main

if __name__ == "__main__":
    main()
