"""Linux backend: systemd user timers of the account running the dashboard.

A task is a timer unit; its name is the unit name without ".timer", and its
path is empty. Running the timer's service is "Run now". Starting a service
that is already running does nothing, which matches Windows' IgnoreNew policy.
"""

import os
import re
import subprocess
from datetime import datetime
from pathlib import Path

from ..settings import LOGGER

CREATE_PREFIX = "taskdashboard-"
RUNNING = ("active", "activating", "deactivating", "reloading")
SHOW_PROPS = "Id,LoadState,ActiveState,UnitFileState,NextElapseUSecRealtime,LastTriggerUSec,ExecMainStartTimestamp,ExecMainStatus"
CALENDAR_DAYS = {"Monday": "Mon", "Tuesday": "Tue", "Wednesday": "Wed", "Thursday": "Thu",
                 "Friday": "Fri", "Saturday": "Sat", "Sunday": "Sun"}


def _escape(value):
    # systemd expands %specifiers and $VARIABLES in unit files; keep user text literal.
    return value.replace("%", "%%").replace("$", "$$")


def unit_files(name, label, spec):
    """Returns (service, timer) unit file text for a task created from the dashboard."""
    program = _escape(spec["program"])
    exec_start = (f'"{program}"' if " " in program else program) + (
        " " + _escape(spec["arguments"]) if spec.get("arguments") else ""
    )
    service = ["[Unit]", f"Description={_escape(label)} (Task Scheduler Dashboard)", "",
               "[Service]", "Type=oneshot", f"ExecStart={exec_start}"]
    if spec.get("working_dir"):
        service.append(f"WorkingDirectory={_escape(spec['working_dir'])}")
    timer = ["[Unit]", f"Description=Schedule for {_escape(label)} (Task Scheduler Dashboard)", "", "[Timer]"]
    if spec["trigger"] == "startup":
        timer.append("OnStartupSec=1min")
    else:
        day, clock = spec["start"].split("T")
        if spec["trigger"] == "once":
            when = f"{day} {clock}:00"
        elif spec["trigger"] == "daily":
            when = f"*-*-* {clock}:00"
        else:
            when = ",".join(CALENDAR_DAYS[d] for d in spec["days"]) + f" *-*-* {clock}:00"
        timer += [f"OnCalendar={when}", "Persistent=true"]
        if spec.get("repeat_minutes"):
            timer.append(f"OnUnitActiveSec={int(spec['repeat_minutes'])}min")
    timer += ["", "[Install]", "WantedBy=timers.target"]
    return "\n".join(service) + "\n", "\n".join(timer) + "\n"


def _timestamp(value):
    """systemctl show prints e.g. 'Tue 2026-12-22 03:00:00 UTC' (local time) or '@1767225600'; empty when unset."""
    value = value or ""
    epoch = re.fullmatch(r"@(\d+)", value)
    if epoch:
        return datetime.fromtimestamp(int(epoch.group(1))).strftime("%Y-%m-%d %H:%M:%S") if int(epoch.group(1)) else None
    match = re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", value)
    return match.group(0) if match else None


class Systemd:
    kind = "systemd"
    label = "systemd"

    def __init__(self, run=subprocess.run, unit_dir=None):
        self.run = run
        self.unit_dir = Path(unit_dir) if unit_dir else Path.home() / ".config" / "systemd" / "user"

    def systemctl(self, *args, check=True):
        env = os.environ.copy()
        # A system service running as this account has no session; point systemctl --user at its manager.
        if hasattr(os, "getuid"):
            env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
            env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={env['XDG_RUNTIME_DIR']}/bus")
        try:
            proc = self.run(["systemctl", "--user", *args], env=env, capture_output=True,
                            text=True, timeout=30, check=False)
        except FileNotFoundError as exc:
            raise RuntimeError("systemctl was not found. Linux support needs systemd.") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Scheduler request timed out; check actual task state before retrying.") from exc
        if check and proc.returncode:
            LOGGER.warning("systemctl %s failed (exit %s): %s", " ".join(args), proc.returncode, proc.stderr[:4000].strip())
            raise RuntimeError("systemd rejected the request. Check the unit and the dashboard account's permissions.")
        return proc

    def show(self, name):
        """Returns (timer, service) property dicts for one task."""
        out = self.systemctl("show", "-p", SHOW_PROPS, f"{name}.timer", f"{name}.service").stdout
        blocks = [dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
                  for block in out.strip().split("\n\n")]
        if len(blocks) != 2:
            raise RuntimeError("Unexpected scheduler response; verify actual task state.")
        return blocks[0], blocks[1]

    def find(self, item):
        timer, service = self.show(item["name"])
        if timer.get("LoadState") != "loaded":
            raise RuntimeError("Configured task not found or access denied.")
        return timer, service

    def status(self, item):
        try:
            timer, service = self.find(item)
        except RuntimeError:
            return {"id": item["id"], "state": "Unavailable", "error": "Task not found, inaccessible, or status query failed."}
        enabled = timer.get("UnitFileState", "").startswith("enabled") and timer.get("ActiveState") == "active"
        state = "Running" if service.get("ActiveState") in RUNNING else "Ready" if enabled else "Disabled"
        # A timer run sets LastTriggerUSec; Run now only starts the service, so take the newer of the two.
        runs = [t for t in (_timestamp(timer.get("LastTriggerUSec")), _timestamp(service.get("ExecMainStartTimestamp"))) if t]
        last_run = max(runs) if runs else None
        status = service.get("ExecMainStatus", "")
        return {"id": item["id"], "state": state, "last_run": last_run,
                "next_run": _timestamp(timer.get("NextElapseUSecRealtime")),
                "last_result": int(status) if last_run and status.isdigit() else None,
                "missed_runs": 0, "enabled": enabled, "multiple_instances": "IgnoreNew"}

    def discover(self):
        out = self.systemctl("list-unit-files", "--type=timer", "--no-legend", "--plain").stdout
        rows = []
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].endswith(".timer"):
                state = parts[1] if len(parts) > 1 else ""
                rows.append({"path": "", "name": parts[0][: -len(".timer")],
                             "state": {"enabled": "Ready", "disabled": "Disabled"}.get(state, state.capitalize())})
        return rows[:5000]

    def create(self, item, spec):
        name = item["name"]
        service_file = self.unit_dir / f"{name}.service"
        timer_file = self.unit_dir / f"{name}.timer"
        if service_file.exists() or timer_file.exists() or self.show(name)[0].get("LoadState") == "loaded":
            raise RuntimeError("A task with this name already exists in systemd.")
        service_text, timer_text = unit_files(name, item["label"], spec)
        self.unit_dir.mkdir(parents=True, exist_ok=True)
        service_file.write_text(service_text, encoding="utf-8")
        timer_file.write_text(timer_text, encoding="utf-8")
        try:
            self.systemctl("daemon-reload")
            self.systemctl("enable", "--now", f"{name}.timer")
        except RuntimeError:
            # Only files this call just wrote are removed.
            service_file.unlink(missing_ok=True)
            timer_file.unlink(missing_ok=True)
            self.systemctl("daemon-reload", check=False)
            raise RuntimeError("systemd refused to create the task.")

    def __call__(self, payload):
        op = payload["operation"]
        if op == "list":
            return [self.status(item) for item in payload["tasks"]]
        if op == "discover":
            return self.discover()
        if op == "create":
            self.create(payload["task"], payload["spec"])
            return {"accepted": True}
        name = payload["task"]["name"]
        timer, service = self.find(payload["task"])
        running = service.get("ActiveState") in RUNNING
        if op == "run":
            if running or not timer.get("UnitFileState", "").startswith("enabled"):
                raise RuntimeError("Task is not ready or is already running.")
            self.systemctl("start", "--no-block", f"{name}.service")
        elif op == "stop":
            if not running:
                raise RuntimeError("Task is not running.")
            self.systemctl("stop", f"{name}.service")
        elif op == "enable":
            self.systemctl("enable", "--now", f"{name}.timer")
        elif op == "disable":
            if running:
                raise RuntimeError("Stop running task before disabling.")
            self.systemctl("disable", "--now", f"{name}.timer")
        else:
            raise RuntimeError("Unsupported operation.")
        return {"accepted": True}
