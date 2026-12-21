"""Agent tokens: let AI agents (through the MCP server) use the API without the operator's password.

A token is shown once when created; only its SHA-256 hash is stored. Every token
can read status, logs and activity. Running, stopping, enabling or disabling
tasks ("operate") and creating new scheduled tasks ("create") are separate
opt-ins chosen when the token is made. Tokens cannot manage tokens or change
the dashboard's task list.
"""

import hashlib
import secrets
from datetime import datetime, timezone

PREFIX = "tsd_"
SCHEMA = (
    "CREATE TABLE IF NOT EXISTS agent_tokens(id INTEGER PRIMARY KEY, name TEXT NOT NULL, "
    "hash TEXT NOT NULL UNIQUE, can_operate INTEGER NOT NULL, can_create INTEGER NOT NULL, "
    "created TEXT NOT NULL, last_used TEXT)"
)


def new_token():
    return PREFIX + secrets.token_urlsafe(32)


def token_hash(token):
    # Tokens are 256-bit random values, so a fast hash is enough (no salt or stretching needed).
    return hashlib.sha256(token.encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bearer(request):
    """Returns the bearer token from the Authorization header, or None."""
    value = request.headers.get("authorization", "")
    return value[7:].strip() if value[:7].lower() == "bearer " else None


def public(row):
    return {"id": row["id"], "name": row["name"], "operate": bool(row["can_operate"]),
            "create": bool(row["can_create"]), "created": row["created"], "last_used": row["last_used"]}
