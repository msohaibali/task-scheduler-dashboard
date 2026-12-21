"""Constants shared by the dashboard modules."""

import logging
import threading
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent  # config.json, auth.json and audit.sqlite3 live here
HOSTS = ("127.0.0.1:8765", "localhost:8765")
ORIGINS = tuple("http://" + x for x in HOSTS)
SESSION_TTL = 3600
MAX_LOG_BYTES = 1024 * 1024
LOCK = threading.RLock()
LOGGER = logging.getLogger("task_dashboard")
