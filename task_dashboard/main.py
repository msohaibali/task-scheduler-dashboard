"""Starts the dashboard: reads optional settings, checks setup, runs uvicorn."""

import json
import logging
import os
import sys

from .settings import PROJECT_DIR as ROOT
from .tasks import load_tasks
from .web import create_app


def main():
    import uvicorn
    from dotenv import load_dotenv

    # Only when the dashboard is started, so tests and imports never read a local env file.
    load_dotenv(ROOT / ".env")

    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    if os.name != "nt":
        sys.exit("Run on an authorized Windows machine.")
    if not (ROOT / "config.json").exists() or not (ROOT / "auth.json").exists():
        sys.exit("Run uv run python configure.py first.")
    app = create_app(
        load_tasks(ROOT / "config.json"),
        json.loads((ROOT / "auth.json").read_text(encoding="utf-8")),
        ROOT / "audit.sqlite3",
        public_host=os.environ.get("TASK_DASHBOARD_PUBLIC_HOST"),
        config_path=ROOT / "config.json",
        allow_create=os.environ.get("TASK_DASHBOARD_ALLOW_CREATE") == "1",
    )
    uvicorn.run(app, host="127.0.0.1", port=8765, workers=1, proxy_headers=False)
