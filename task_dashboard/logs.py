"""Safe listing and reading of a task's .log files."""

import os
import stat
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

from .settings import MAX_LOG_BYTES


def log_root(t):
    if not t or not t.get("log_path"):
        raise HTTPException(404, "Logs are not configured for this task.")
    try:
        folder = Path(t["log_path"]).resolve(strict=True)
        if not folder.is_dir():
            raise OSError()
        return folder
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(503, "Log folder is unavailable or inaccessible.")


def log_name_valid(name):
    return (
        isinstance(name, str)
        and 0 < len(name) <= 255
        and name.lower().endswith(".log")
        and not any(c in name for c in ("/", "\\", ":", "*", "?", "<", ">", "|", '"'))
        and not any(ord(c) < 32 for c in name)
    )


def regular_log(folder, name):
    if not log_name_valid(name):
        raise HTTPException(404, "Log file not found.")
    path = folder / name
    try:
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & 0x400
            or info.st_nlink > 1
            or path.resolve(strict=True).parent != folder
        ):
            raise OSError()
        return path, info
    except (OSError, RuntimeError, ValueError):
        raise HTTPException(404, "Log file not found or inaccessible.")


def read_log(folder, name):
    path, before = regular_log(folder, name)
    try:
        with path.open("rb") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != (
                before.st_dev,
                before.st_ino,
            ):
                raise OSError()
            size = info.st_size
            prefix = f.read(4)
            encoding = "utf-8"
            if prefix.startswith(b"\xff\xfe"):
                encoding = "utf-16-le"
            elif prefix.startswith(b"\xfe\xff"):
                encoding = "utf-16-be"
            start = max(0, size - MAX_LOG_BYTES)
            if encoding.startswith("utf-16") and start % 2:
                start += 1
            f.seek(start)
            raw = f.read(MAX_LOG_BYTES)
        content = raw.decode(encoding, errors="replace")
        if start == 0:
            content = content.lstrip("\ufeff")
        return {
            "name": name,
            "size": size,
            "modified": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
            "content": content,
            "truncated": start > 0,
            "max_bytes": MAX_LOG_BYTES,
        }
    except (OSError, ValueError, OverflowError):
        raise HTTPException(
            503, "Log file could not be read. It may be locked by the running job."
        )
