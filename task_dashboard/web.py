"""The FastAPI application: authentication, task operations, logs and configuration."""

import hmac
import re
import secrets
import shutil
import sqlite3
import time
from contextlib import AsyncExitStack, asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agents, mcp_server
from .auth import MAX_LENGTH, MIN_LENGTH, create_auth_file, new_auth, verify
from .logs import log_root, read_log, regular_log
from .models import AgentTokenIn, Login, NewTaskChange, Setup, TaskChange
from .scheduler import CREATE_PREFIX, powershell
from .settings import HOSTS, LOCK, ORIGINS, PACKAGE_DIR, PROJECT_DIR, SESSION_TTL
from .tasks import (
    CREATE_PATH,
    ConflictError,
    load_tasks,
    make_id,
    new_task_problem,
    normalize_tasks,
    public_task,
    save_tasks,
)


def create_app(
    tasks,
    auth,
    db_path,
    backend=powershell,
    public_host=None,
    config_path=None,
    allow_create=False,
    auth_path=None,
    mcp_dash_for=None,
):
    # An empty auth dict means no password yet: the browser shows first-run setup.
    auth = auth if auth is not None else {}
    kind = getattr(backend, "kind", "windows")
    label = getattr(backend, "label", "Windows Task Scheduler")
    # Opt-in: one extra HTTPS hostname (e.g. a Cloudflare tunnel) that may reach the app.
    public_host = (public_host or "").strip().lower()
    if public_host and not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", public_host):
        raise ValueError(
            "TASK_DASHBOARD_PUBLIC_HOST must be a bare hostname, for example example.trycloudflare.com"
        )
    extra = (public_host,) if public_host else ()
    hosts = HOSTS + extra
    origins = ORIGINS + tuple("https://" + x for x in extra)
    # MCP over HTTP at /mcp: one server per permission combination, chosen per request by the agent token.
    can_create = bool(allow_create and config_path is not None)
    mcp_servers = mcp_server.http_variants(kind, can_create, **({"dash_for": mcp_dash_for} if mcp_dash_for else {}))
    mcp_apps = {key: srv.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True)
                for key, srv in mcp_servers.items()}

    @asynccontextmanager
    async def lifespan(_app):
        async with AsyncExitStack() as stack:
            for srv in mcp_servers.values():
                await stack.enter_async_context(srv.session_manager.run())
            yield

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", *extra]
    )
    sessions = {}
    failures = []
    pending = {}

    @contextmanager
    def database():
        db = sqlite3.connect(db_path)
        try:
            with db:
                yield db
        finally:
            db.close()

    def audit(task, action, result, agent=None):
        if agent:
            result += f" · agent {agent['name']}"
        with database() as db:
            db.execute(
                "INSERT INTO audit(ts,task,action,result) VALUES(?,?,?,?)",
                (
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    task,
                    action,
                    result,
                ),
            )

    with database() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts TEXT, task TEXT, action TEXT, result TEXT)"
        )
        db.execute(agents.SCHEMA)

    @app.middleware("http")
    async def guard(request, call_next):
        if request.headers.get("host") not in hosts:
            return JSONResponse({"detail": "Local access only"}, status_code=403)
        # Agent requests carry a bearer token instead of cookies; browsers can't add that header cross-site.
        if (
            request.method not in ("GET", "HEAD")
            and request.headers.get("origin") not in origins
            and not agents.bearer(request)
        ):
            return JSONResponse({"detail": "Invalid request origin"}, status_code=403)
        res = await call_next(request)
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            }
        )
        return res

    def session(request, write=False):
        """Returns the signed-in operator's session, or {"agent": {...}} for a valid agent token."""
        token = agents.bearer(request)
        if token is not None:
            if request.headers.get("host") not in HOSTS:
                raise HTTPException(403, "Agent tokens work only on this computer (127.0.0.1 or localhost).")
            with database() as db:
                db.row_factory = sqlite3.Row
                row = db.execute("SELECT * FROM agent_tokens WHERE hash=?", (agents.token_hash(token),)).fetchone()
                if not row:
                    raise HTTPException(401, "Invalid or revoked agent token.")
                db.execute("UPDATE agent_tokens SET last_used=? WHERE id=?", (agents.now(), row["id"]))
            return {"agent": agents.public(row)}
        sid = request.cookies.get("task_dashboard_session", "")
        with LOCK:
            s = sessions.get(sid)
            if not s or s["expires"] <= time.monotonic():
                sessions.pop(sid, None)
                raise HTTPException(401, "Please sign in.")
            if write and not hmac.compare_digest(
                s["csrf"], request.headers.get("x-csrf-token", "")
            ):
                raise HTTPException(403, "Invalid CSRF token.")
            return s

    @app.get("/")
    def index():
        return FileResponse(PACKAGE_DIR / "static" / "index.html")

    def check_password(password):
        # Caller holds LOCK. Shared by sign-in and task changes so both count toward one rate limit.
        now = time.monotonic()
        failures[:] = [v for v in failures if now - v < 300]
        if len(failures) >= 5:
            raise HTTPException(429, "Too many attempts. Try again in 5 minutes.")
        if not auth:
            raise HTTPException(409, "Create the application password first.")
        if verify(auth, password):
            failures.clear()
            return True
        failures.append(now)
        return False

    @app.post("/api/login")
    def login(data: Login):
        with LOCK:
            if not check_password(data.password):
                audit("-", "login", "denied")
                raise HTTPException(401, "Invalid password.")
            audit("-", "login", "accepted")
            return start_session()

    def start_session():
        # Caller holds LOCK.
        sessions.clear()  # single operator session
        sid = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        sessions[sid] = {"expires": time.monotonic() + SESSION_TTL, "csrf": csrf}
        response = JSONResponse({"csrf": csrf})
        response.set_cookie(
            "task_dashboard_session",
            sid,
            httponly=True,
            samesite="strict",
            max_age=SESSION_TTL,
            path="/",
        )
        return response

    @app.get("/api/setup")
    def setup_status():
        return {"needed": not auth}

    @app.post("/api/setup")
    def setup(data: Setup, request: Request):
        # Never over a tunnel: whoever reached a public URL first would own the dashboard.
        if request.headers.get("host") not in HOSTS:
            raise HTTPException(
                403,
                "Create the password on the computer running the dashboard, at http://127.0.0.1:8765.",
            )
        if not MIN_LENGTH <= len(data.password) <= MAX_LENGTH:
            raise HTTPException(422, f"Use {MIN_LENGTH} to {MAX_LENGTH} characters.")
        if not hmac.compare_digest(data.password.encode(), data.confirm.encode()):
            raise HTTPException(422, "Passwords do not match.")
        with LOCK:
            if auth:
                raise HTTPException(409, "A password is already set. Sign in instead.")
            if auth_path is None:
                raise HTTPException(503, "Run configure.py to create the password.")
            created = new_auth(data.password)
            try:
                create_auth_file(auth_path, created)
            except FileExistsError:
                raise HTTPException(409, "A password is already set. Restart the dashboard and sign in.")
            except OSError:
                raise HTTPException(503, "auth.json could not be saved. Check folder permissions.")
            auth.update(created)
            audit("-", "setup", "password created")
            return start_session()

    @app.get("/api/session")
    def get_session(request: Request):
        return {"csrf": session(request)["csrf"]}

    @app.post("/api/logout")
    def logout(request: Request):
        session(request, True)
        with LOCK:
            sessions.pop(request.cookies.get("task_dashboard_session", ""), None)
        response = JSONResponse({"ok": True})
        response.delete_cookie("task_dashboard_session")
        return response

    def statuses():
        rows = backend(
            {"operation": "list", "tasks": [public_task(t) for t in tasks.values()]}
        )
        if not isinstance(rows, list):
            raise RuntimeError("Invalid scheduler status.")
        by_id = {r["id"]: r for r in rows}
        return [
            {
                **public_task(t),
                **by_id.get(t["id"], {"state": "Unavailable"}),
                "has_logs": bool(t.get("log_path")),
                "pending": pending.get(t["id"], 0) > time.monotonic(),
            }
            for t in tasks.values()
        ]

    @app.get("/api/tasks")
    def list_tasks(request: Request):
        session(request)
        try:
            with LOCK:
                return {"tasks": statuses(), "platform": kind}
        except RuntimeError as e:
            raise HTTPException(503, str(e))

    @app.post("/api/tasks/{task_id}/{action}")
    def operate(task_id: str, action: str, request: Request):
        agent = session(request, True).get("agent")
        if agent and not agent["operate"]:
            raise HTTPException(403, "This agent token can't run, stop, enable or disable tasks.")
        t = tasks.get(task_id)
        if not t or action not in ("run", "stop", "enable", "disable"):
            raise HTTPException(404, "Unknown task or operation.")
        if (action == "stop" and not t["allow_stop"]) or (
            action in ("enable", "disable") and not t["allow_schedule_changes"]
        ):
            raise HTTPException(403, "Operation is not enabled for this task.")
        with LOCK:
            if action == "run" and pending.get(task_id, 0) > time.monotonic():
                raise HTTPException(
                    409, "Recent run request. Wait and check task status."
                )
            audit(task_id, action, "requested", agent)
            if action == "run":
                pending[task_id] = time.monotonic() + 15
            try:
                backend({"operation": action, "task": public_task(t)})
                audit(task_id, action, "accepted by scheduler; not completion", agent)
                return {
                    "message": f"Request accepted by {label}. Refresh to check actual status."
                }
            except RuntimeError as e:
                audit(task_id, action, "not confirmed: " + str(e), agent)
                raise HTTPException(409, str(e))

    @app.get("/api/tasks/{task_id}/logs")
    def list_logs(task_id: str, request: Request):
        session(request)
        folder = log_root(tasks.get(task_id))
        rows = []
        try:
            for p in folder.iterdir():
                try:
                    _, info = regular_log(folder, p.name)
                except HTTPException:
                    continue
                rows.append(
                    {
                        "name": p.name,
                        "size": info.st_size,
                        "modified": datetime.fromtimestamp(
                            info.st_mtime, timezone.utc
                        ).isoformat(),
                    }
                )
        except (OSError, ValueError, OverflowError):
            raise HTTPException(503, "Log folder could not be listed.")
        rows.sort(key=lambda row: (row["modified"], row["name"]), reverse=True)
        return {"files": rows}

    @app.get("/api/tasks/{task_id}/logs/content")
    def view_log(task_id: str, name: str, request: Request):
        agent = session(request).get("agent")
        result = read_log(log_root(tasks.get(task_id)), name)
        audit(task_id, "view_log", name, agent)
        return result

    def operator(request, write=False):
        s = session(request, write)
        if "agent" in s:
            raise HTTPException(403, "Agent tokens can't manage agent tokens.")
        return s

    @app.get("/api/agent")
    def agent_info(request: Request):
        """What the calling agent token may do; the MCP server uses it to decide which tools to offer."""
        agent = session(request).get("agent")
        if not agent:
            raise HTTPException(404, "Only for agent tokens.")
        return {**agent, "can_create": bool(agent["create"] and allow_create and config_path is not None), "platform": kind}

    @app.get("/api/agent-tokens")
    def list_agent_tokens(request: Request):
        operator(request)
        with database() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("SELECT * FROM agent_tokens ORDER BY id").fetchall()
        # project_dir and uv fill in the MCP client config shown to the signed-in operator. MCP clients
        # start servers with a minimal PATH, so the config needs uv's full path.
        return {"tokens": [agents.public(r) for r in rows], "can_create": allow_create,
                "project_dir": str(PROJECT_DIR), "uv": shutil.which("uv") or "uv"}

    @app.post("/api/agent-tokens", status_code=201)
    def create_agent_token(data: AgentTokenIn, request: Request):
        operator(request, True)
        name = data.name.strip()
        if not name or any(ord(c) < 32 for c in name):
            raise HTTPException(422, "Enter a name for the token, for example Claude Desktop.")
        with LOCK:
            if not check_password(data.password):
                audit("-", "agent-token-create", "denied: incorrect password")
                raise HTTPException(403, "Incorrect password.")
            token = agents.new_token()
            with database() as db:
                if db.execute("SELECT COUNT(*) FROM agent_tokens").fetchone()[0] >= 20:
                    raise HTTPException(409, "Revoke an unused token first (at most 20).")
                cur = db.execute(
                    "INSERT INTO agent_tokens(name,hash,can_operate,can_create,created) VALUES(?,?,?,?,?)",
                    (name, agents.token_hash(token), int(data.operate), int(data.create), agents.now()),
                )
            perms = ", ".join(["read"] + (["operate"] if data.operate else []) + (["create"] if data.create else []))
            audit("-", "agent-token-create", f"{name} ({perms})")
        # The token itself is returned only here; it cannot be shown again.
        return {"id": cur.lastrowid, "name": name, "operate": data.operate, "create": data.create, "token": token}

    @app.delete("/api/agent-tokens/{token_id}")
    def revoke_agent_token(token_id: int, data: Login, request: Request):
        operator(request, True)
        with LOCK:
            if not check_password(data.password):
                audit("-", "agent-token-revoke", "denied: incorrect password")
                raise HTTPException(403, "Incorrect password.")
            with database() as db:
                row = db.execute("SELECT name FROM agent_tokens WHERE id=?", (token_id,)).fetchone()
                if not row:
                    raise HTTPException(404, "Unknown token.")
                db.execute("DELETE FROM agent_tokens WHERE id=?", (token_id,))
            audit("-", "agent-token-revoke", row[0])
        return {"revoked": token_id}

    @app.get("/api/audit")
    def history(request: Request):
        session(request)
        with database() as db:
            db.row_factory = sqlite3.Row
            return {
                "entries": [
                    dict(r)
                    for r in db.execute(
                        "SELECT ts,task,action,result FROM audit ORDER BY id DESC LIMIT 100"
                    )
                ]
            }

    if config_path is not None:

        def apply_change(request, password, task_id, action, mutate, register=None):
            agent = session(request, True).get("agent")
            with LOCK:
                if agent:
                    # Agents may only create tasks (when allowed); the task list itself stays the operator's.
                    if action != "task-create" or not agent["create"]:
                        audit(task_id, action, "denied: not allowed for agent tokens", agent)
                        raise HTTPException(403, "Agent tokens can't change the dashboard's task list.")
                elif not password or not check_password(password):
                    audit(task_id, action, "denied: incorrect password")
                    raise HTTPException(403, "Incorrect password.")
                try:
                    current = load_tasks(config_path, kind)
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    raise HTTPException(
                        422, "config.json is invalid; fix the file and retry."
                    )
                entries = list(current.values())
                entry = mutate(entries, current)
                try:
                    new = normalize_tasks(entries, kind)
                except ConflictError as e:
                    raise HTTPException(409, str(e))
                except (ValueError, KeyError, TypeError) as e:
                    raise HTTPException(422, str(e))
                saved = new[entry["id"]] if entry else None
                if saved:
                    if saved.get("log_path") and not Path(saved["log_path"]).is_dir():
                        raise HTTPException(
                            422, "Log folder does not exist or is not accessible."
                        )
                    if register:
                        register(saved)
                    try:
                        rows = backend(
                            {"operation": "list", "tasks": [public_task(saved)]}
                        )
                    except RuntimeError as e:
                        raise HTTPException(503, str(e))
                    if (
                        not isinstance(rows, list)
                        or not rows
                        or rows[0].get("state") == "Unavailable"
                    ):
                        raise HTTPException(
                            422,
                            f"Task not found in {label} or access denied.",
                        )
                save_tasks(config_path, new)
                tasks.clear()
                tasks.update(new)
                audit(saved["id"] if saved else task_id, action, "saved", agent)
                return saved

        def index_of(entries, task_id):
            i = next((n for n, t in enumerate(entries) if t["id"] == task_id), None)
            if i is None:
                raise HTTPException(404, "Unknown task.")
            return i

        @app.get("/api/config/tasks")
        def config_tasks(request: Request):
            session(request)
            with LOCK:
                return {"tasks": list(tasks.values()), "can_create": allow_create, "platform": kind}

        @app.get("/api/windows-tasks")
        def windows_tasks(request: Request):
            agent = session(request).get("agent")
            try:
                with LOCK:
                    rows = backend({"operation": "discover"})
            except RuntimeError as e:
                raise HTTPException(503, str(e))
            if not isinstance(rows, list):
                raise HTTPException(503, "Unexpected scheduler response.")
            rows = sorted(
                (
                    {k: str(r.get(k) or "") for k in ("path", "name", "state")}
                    for r in rows
                    if isinstance(r, dict)
                ),
                key=lambda r: (r["path"].casefold(), r["name"].casefold()),
            )[:5000]
            audit("-", "discover", f"listed {len(rows)} tasks", agent)
            return {"tasks": rows}

        @app.post("/api/windows-tasks", status_code=201)
        def create_windows_task(data: NewTaskChange, request: Request):
            agent = session(request, True).get("agent")
            if agent and not agent["create"]:
                raise HTTPException(403, "This agent token can't create tasks.")
            if not allow_create:
                raise HTTPException(
                    403,
                    "Creating tasks is turned off. Set TASK_DASHBOARD_ALLOW_CREATE=1 and restart the dashboard.",
                )
            t = data.task
            problem = new_task_problem(t, kind)
            if problem:
                raise HTTPException(422, problem)
            timed = t.trigger in ("once", "daily", "weekly")
            spec = {
                "program": t.program,
                "arguments": t.arguments,
                "working_dir": t.working_dir or None,
                "trigger": t.trigger,
                "start": t.start if timed else None,
                "days": list(t.days) if t.trigger == "weekly" else [],
                "repeat_minutes": t.repeat_minutes,
            }

            def mutate(entries, current):
                entry = {
                    "id": make_id(t.label or t.name, set(current)),
                    "label": t.label or t.name,
                    # Windows: \TaskDashboard\<name>; Linux: taskdashboard-<name>.timer
                    "path": CREATE_PATH if kind == "windows" else "",
                    "name": t.name if kind == "windows" else CREATE_PREFIX + t.name,
                    "log_path": t.log_path,
                    "allow_stop": t.allow_stop,
                    "allow_schedule_changes": t.allow_schedule_changes,
                }
                entries.append(entry)
                return entry

            def register(saved):
                try:
                    backend(
                        {
                            "operation": "create",
                            "task": public_task(saved),
                            "spec": spec,
                        }
                    )
                except RuntimeError as e:
                    audit(saved["id"], "task-create", "not created: " + str(e), agent)
                    raise HTTPException(409, str(e))

            return apply_change(
                request, data.password, "-", "task-create", mutate, register
            )

        @app.post("/api/config/tasks", status_code=201)
        def add_task(data: TaskChange, request: Request):
            def mutate(entries, current):
                entry = {
                    "id": make_id(data.task.label, set(current)),
                    **data.task.model_dump(),
                }
                entries.append(entry)
                return entry

            return apply_change(request, data.password, "-", "config-add", mutate)

        @app.put("/api/config/tasks/{task_id}")
        def edit_task(task_id: str, data: TaskChange, request: Request):
            def mutate(entries, current):
                entry = {"id": task_id, **data.task.model_dump()}
                entries[index_of(entries, task_id)] = entry
                return entry

            return apply_change(request, data.password, task_id, "config-edit", mutate)

        @app.delete("/api/config/tasks/{task_id}")
        def delete_task(task_id: str, data: Login, request: Request):
            def mutate(entries, current):
                entries.pop(index_of(entries, task_id))
                return None

            apply_change(request, data.password, task_id, "config-delete", mutate)
            pending.pop(task_id, None)
            return {"deleted": task_id}

    class McpEndpoint:
        """ASGI endpoint for MCP clients: checks the agent token like every API call, then hands the
        request to the MCP server whose tools match that token's permissions."""

        async def __call__(self, scope, receive, send):
            request = Request(scope, receive)
            try:
                if agents.bearer(request) is None:
                    raise HTTPException(401, "Send an agent token: Authorization: Bearer tsd_...")
                agent = (await run_in_threadpool(session, request))["agent"]
            except HTTPException as e:
                await JSONResponse({"detail": e.detail}, status_code=e.status_code)(scope, receive, send)
                return
            await mcp_apps[(agent["operate"], bool(agent["create"] and can_create))](scope, receive, send)

    app.add_route("/mcp", McpEndpoint(), methods=["GET", "POST", "DELETE"])
    app.mount("/static", StaticFiles(directory=PACKAGE_DIR / "static"), name="static")
    return app
