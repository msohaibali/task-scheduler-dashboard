"""Windows Task Scheduler backend: runs windows.ps1 with the request as JSON."""

import json
import os
import subprocess
from pathlib import Path

from ..settings import LOGGER

SCRIPT = Path(__file__).resolve().parent / "windows.ps1"


def powershell(payload):
    if os.name != "nt":
        raise RuntimeError("Windows Task Scheduler is only available on Windows.")
    exe = (
        Path(os.environ["SystemRoot"])
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )
    env = os.environ.copy()
    env["TASK_DASHBOARD_REQUEST"] = json.dumps(payload, ensure_ascii=True)
    try:
        proc = subprocess.run(
            [
                str(exe),
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-File",
                str(SCRIPT),
            ],
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=45,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "Scheduler request timed out; check actual task state before retrying."
        ) from exc
    if proc.returncode:
        LOGGER.warning(
            "PowerShell request failed (exit %s): %s",
            proc.returncode,
            proc.stderr[:4000].strip(),
        )
        known = [
            "Task is not ready or is already running.",
            "Manual run requires existing IgnoreNew multiple-instance policy for duplicate protection.",
            "Task is not running.",
            "Stop running task before disabling.",
            "Configured task not found or access denied.",
            "A task with this name already exists in Windows Task Scheduler.",
            "Windows refused to create the task.",
        ]
        raise RuntimeError(
            next(
                (m for m in known if m in proc.stderr),
                "Windows rejected the request. Check task permissions, PowerShell policy and Task Scheduler.",
            )
        )
    try:
        return json.loads(proc.stdout)
    except ValueError as exc:
        raise RuntimeError(
            "Unexpected scheduler response; verify actual task state."
        ) from exc


powershell.kind = "windows"
powershell.label = "Windows Task Scheduler"
