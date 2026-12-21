"""Dashboard task configuration: validation, storage and IDs."""

import json
import os
import re
from datetime import datetime
from pathlib import Path

CREATE_PATH = (
    "\\TaskDashboard\\"  # tasks made from the dashboard live in their own folder
)


UNIT_NAME = r"[A-Za-z0-9_.:-]{1,200}"


def systemd_name_problem(name):
    if not re.fullmatch(UNIT_NAME, name) or name.endswith((".timer", ".service")):
        return "Use the timer name without .timer: letters, digits and _ . : - only."
    return None


def new_task_problem(t, kind="windows"):
    """Returns a message for the first invalid field of a task to create, or None."""
    if kind == "systemd":
        return _new_systemd_task_problem(t)
    local = r'[A-Za-z]:\\[^<>"|?*:\x00-\x1f]*'
    if (
        not t.name
        or t.name != t.name.strip()
        or re.search(r'[\\/:*?"<>|\[\]\x00-\x1f]', t.name)
    ):
        return 'Enter a task name without \\ / : * ? " < > | [ ].'
    if not re.fullmatch(local, t.program) or t.program.endswith("\\"):
        return "Program must be a full path, for example C:\\Scripts\\job.bat."
    if any(ord(c) < 32 for c in t.arguments):
        return "Arguments cannot contain line breaks."
    if t.working_dir and not re.fullmatch(local, t.working_dir):
        return "Start-in folder must be a full path, for example C:\\Scripts."
    timed = t.trigger in ("once", "daily", "weekly")
    if timed:
        try:
            datetime.strptime(t.start or "", "%Y-%m-%dT%H:%M")
        except ValueError:
            return "Choose a start date and time."
    if t.trigger == "weekly" and not t.days:
        return "Pick at least one day of the week."
    if t.repeat_minutes and not timed:
        return "Repeat is only available for Once, Daily and Weekly schedules."
    return None


def _new_systemd_task_problem(t):
    path = r'/[^"\\\x00-\x1f]*'
    problem = systemd_name_problem(t.name)
    if problem:
        return problem
    if not re.fullmatch(path, t.program) or t.program.endswith("/"):
        return "Program must be a full path, for example /home/you/scripts/backup.sh."
    if any(ord(c) < 32 for c in t.arguments):
        return "Arguments cannot contain line breaks."
    if t.working_dir and not re.fullmatch(path, t.working_dir):
        return "Start-in folder must be a full path, for example /home/you/scripts."
    if t.trigger == "logon":
        return "When I sign in is not available on Linux. Use At computer startup."
    if t.trigger in ("once", "daily", "weekly"):
        try:
            datetime.strptime(t.start or "", "%Y-%m-%dT%H:%M")
        except ValueError:
            return "Choose a start date and time."
    if t.trigger == "weekly" and not t.days:
        return "Pick at least one day of the week."
    if t.repeat_minutes and t.trigger != "once":
        return "On Linux, Repeat is available only with Once."
    return None


class ConflictError(ValueError):
    """Duplicate task or task limit reached (HTTP 409); other ValueErrors are invalid input."""


def normalize_tasks(entries, kind="windows"):
    if not isinstance(entries, list):
        raise ValueError("tasks must be a list.")
    if len(entries) > 50:
        raise ConflictError("Configure at most 50 tasks.")
    result = {}
    identities = set()
    for t in entries:
        i = t["id"]
        n = t["name"]
        p = t["path"]
        label = t["label"]
        if not isinstance(i, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", i):
            raise ValueError("Invalid task ID.")
        if i in result:
            raise ConflictError("Duplicate task ID.")
        if kind == "systemd":
            # Linux tasks are systemd timers: no folder path, exact unit name.
            if not all(isinstance(v, str) and 0 < len(v) <= 240 and not any(ord(c) < 32 for c in v) for v in (n, label)) or p != "":
                raise ValueError("Invalid task metadata.")
            problem = systemd_name_problem(n)
            if problem:
                raise ValueError(problem)
        elif not all(
            isinstance(v, str) and 0 < len(v) <= 240 and not any(ord(c) < 32 for c in v)
            for v in (n, p, label)
        ):
            raise ValueError("Invalid task metadata.")
        elif (
            any(c in n + p for c in "*?[]")
            or "\\" in n
            or "/" in n + p
            or not p.startswith("\\")
            or not p.endswith("\\")
        ):
            raise ValueError("Use exact task name and path; no wildcards.")
        identity = (p.casefold(), n.casefold())
        if identity in identities:
            raise ConflictError("This task is already on the dashboard.")
        identities.add(identity)
        flags = {k: t.get(k, False) for k in ("allow_stop", "allow_schedule_changes")}
        if any(type(v) is not bool for v in flags.values()):
            raise ValueError("Permission flags must be booleans.")
        # Explicit blank/null disables logs; accept the legacy key only when absent.
        log_dir = t.get("log_path", t.get("log_dir"))
        if log_dir == "":
            log_dir = None
        if log_dir is not None and (
            not isinstance(log_dir, str)
            or not (
                Path(log_dir).is_absolute()
                or (os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", log_dir))
            )
            or any(ord(c) < 32 for c in log_dir)
        ):
            raise ValueError("log_path must be an absolute local folder path.")
        if (
            log_dir
            and os.name == "nt"
            and (not re.match(r"^[A-Za-z]:[\\/]", log_dir) or ":" in log_dir[2:])
        ):
            raise ValueError("log_path must be a local drive folder.")
        result[i] = {"id": i, "name": n, "path": p, "label": label, **flags}
        if log_dir:
            result[i]["log_path"] = log_dir
    return result


def load_tasks(path, kind="windows"):
    return normalize_tasks(json.loads(path.read_text(encoding="utf-8-sig"))["tasks"], kind)


def save_tasks(path, tasks):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps({"tasks": list(tasks.values())}, indent=2, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    os.replace(
        tmp, path
    )  # atomic: readers see the old or the new file, never half of one


def make_id(label, taken):
    base = (
        re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")[:44].strip("-") or "task"
    )
    candidate, n = base, 2
    while candidate in taken:
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def public_task(t):
    return {k: v for k, v in t.items() if k not in ("log_path", "log_dir")}
