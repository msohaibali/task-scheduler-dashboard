"""Starts the dashboard: reads optional settings, checks setup, runs uvicorn."""

import json
import logging
import os
import shutil
import sys

from .scheduler import Systemd, powershell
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
    if os.name == "nt":
        backend = powershell
    elif sys.platform.startswith("linux") and shutil.which("systemctl"):
        backend = Systemd()
    else:
        sys.exit("Run on Windows, or on Linux with systemd.")
    config, auth_file = ROOT / "config.json", ROOT / "auth.json"
    if not config.exists():
        config.write_text(json.dumps({"tasks": []}, indent=2) + "\n", encoding="utf-8")
    auth = json.loads(auth_file.read_text(encoding="utf-8")) if auth_file.exists() else {}
    if not auth:
        logging.getLogger("task_dashboard").info(
            "No password yet. Open http://127.0.0.1:8765 on this computer to create it."
        )
    app = create_app(
        load_tasks(config, backend.kind),
        auth,
        ROOT / "audit.sqlite3",
        backend,
        public_host=os.environ.get("TASK_DASHBOARD_PUBLIC_HOST"),
        config_path=config,
        allow_create=os.environ.get("TASK_DASHBOARD_ALLOW_CREATE") == "1",
        auth_path=auth_file,
    )
    uvicorn.run(app, host="127.0.0.1", port=8765, workers=1, proxy_headers=False)
