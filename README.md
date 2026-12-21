# Task Scheduler Dashboard

[![Tests](https://github.com/msohaibali/task-scheduler-dashboard/actions/workflows/tests.yml/badge.svg)](https://github.com/msohaibali/task-scheduler-dashboard/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/msohaibali/task-scheduler-dashboard)](https://github.com/msohaibali/task-scheduler-dashboard/releases)
[![MCP server](https://img.shields.io/badge/MCP-server-6E56CF?logo=modelcontextprotocol&logoColor=white)](#ai-agents-mcp)
[![Downloads](https://img.shields.io/github/downloads/msohaibali/task-scheduler-dashboard/total)](https://github.com/msohaibali/task-scheduler-dashboard/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fmsohaibali%2Ftask-scheduler-dashboard%2Fmain%2Fpyproject.toml)](pyproject.toml)
[![License](https://img.shields.io/github/license/msohaibali/task-scheduler-dashboard)](LICENSE)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
![Platform](https://img.shields.io/badge/platform-windows-0078D6?logo=windows)
[![Contributor Covenant](https://img.shields.io/badge/Contributor%20Covenant-2.1-4baaaa.svg)](CODE_OF_CONDUCT.md)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-msohaibali-0A66C2?logo=linkedin)](https://www.linkedin.com/in/msohaibali)

A lightweight, self-hosted web dashboard for monitoring and managing selected **Windows Task Scheduler** jobs and reading their execution logs.

**Created by Sohaib**

![Task Scheduler Dashboard showing a Next 24 hours timeline of upcoming runs above a table of seven scheduled tasks with their state, last result, next run and actions](assets/dashboard.png)

The project is designed for automation engineers, RPA developers and system administrators who need a focused interface for existing scheduled tasks. It works with Windows Task Scheduler and, on Linux, with systemd timers. It is not a replacement for either and does not require Azure, a database server, Node.js or a frontend build step.

**What's new:** see the [latest release notes](https://github.com/msohaibali/task-scheduler-dashboard/releases/latest) or [all releases](https://github.com/msohaibali/task-scheduler-dashboard/releases).

> **Deployment boundary:** the application intentionally listens on loopback (`127.0.0.1:8765`) only. It does not establish remote connectivity, bypass VPN requirements, open firewall ports or install a remote-access agent. Use only on machines and tasks you are authorized to administer. Off-machine access requires a separately approved access design. Do not expose this local HTTP application directly to a network. For short-lived demonstrations, see the opt-in [Cloudflare Tunnel guide](#optional-temporary-public-url-with-cloudflare-tunnel).

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Quick start with uv](#quick-start-with-uv)
- [Configuration](#configuration)
- [Using the dashboard](#using-the-dashboard)
- [API reference](#api-reference)
- [Linux (systemd)](#linux-systemd)
- [AI agents (MCP)](#ai-agents-mcp)
- [Security and operational behavior](#security-and-operational-behavior)
- [Troubleshooting](#troubleshooting)
- [Testing and development](#testing-and-development)
- [Upgrade from an earlier version](#upgrade-from-an-earlier-version)
- [Project structure](#project-structure)
- [Publishing and contributing](#publishing-and-contributing)
- [Optional: Temporary public URL with Cloudflare Tunnel](#optional-temporary-public-url-with-cloudflare-tunnel)
- [License](#license)

## Features

| Feature | Description |
| --- | --- |
| Task inventory | Display only configured tasks, identified by exact Task Scheduler path and name. |
| Task management | Add, edit and remove dashboard tasks in the browser by picking them from Windows Task Scheduler. Every change requires the password. |
| Create tasks (opt-in) | Create a new Windows scheduled task from the browser: program, arguments and a Once, Daily, Weekly, sign-in or startup schedule. Off unless `TASK_DASHBOARD_ALLOW_CREATE=1`. |
| Manual execution | Trigger the existing task without changing its schedule. |
| Status monitoring | View state, last run, last reported result and next scheduled run (as "in 3 h 12 min" plus the exact time); refresh every 15 seconds. |
| Next 24 hours | A timeline of every task's next run, coloured by state, so you see what runs when at a glance. |
| Optional task controls | Stop, enable or disable individual tasks when explicitly permitted in configuration. |
| Execution logs | Browse and read `.log` files from each task's optional `log_path`. |
| Duplicate protection | Require the task's existing `IgnoreNew` policy, plus a short request cooldown. |
| Authentication | Single-operator password login, session expiry, CSRF protection and login rate limiting. |
| Audit activity | Store application requests and log access in local SQLite; show the latest 100 records. |
| Lightweight frontend | Responsive HTML, CSS and JavaScript with light and dark themes that follow your system; no JavaScript build or external CDN. |

## Architecture

```mermaid
flowchart TD
    A[Local browser] -->|Loopback HTTP| B[FastAPI application]
    B --> C[Task allowlist and authentication]
    C --> D[Windows PowerShell 5.1]
    D --> E[Windows Task Scheduler]
    C --> F[Configured local log folders]
    B --> G[(SQLite audit database)]
```

The browser calls authenticated JSON endpoints. The backend validates task identifiers and allowed operations, then calls the included PowerShell script. The script uses the ScheduledTasks module to operate on the existing task definition. Log content is read by Python from configured folders and displayed as text. Task definitions, credentials and triggers remain managed by Windows.

## Requirements

- A Windows machine with Windows PowerShell 5.1 and the `ScheduledTasks` module (for example, a supported Windows Server or Windows desktop edition), **or** a Linux machine with systemd (for example Ubuntu 22.04 or newer); see [Linux (systemd)](#linux-systemd).
- [uv](https://docs.astral.sh/uv/getting-started/installation/) installed and available in `PATH`.
- Python 3.11 or newer; `.python-version` selects Python 3.12 by default. uv can manage the interpreter subject to your environment's software policy.
- Permission to read and operate the selected tasks and to read the configured log folders. Prefer a dedicated, least-privilege Windows identity. Local administrator access is not a prerequisite if the required permissions are already granted.
- A trusted local installation directory. Installation or dependency downloads may require an approved package source or internet access.

## Quick start with uv

### 1. Install uv

Follow the [official uv installation instructions](https://docs.astral.sh/uv/getting-started/installation/). If uv is already installed, verify it:

```powershell
uv --version
```

### 2. Obtain the project

Download and extract the project ZIP to a trusted local directory, or clone your approved repository. In PowerShell, change into the project folder (the location below is an example):

```powershell
cd C:\Tools\task-scheduler-dashboard
```

### 3. Install Python dependencies

```powershell
uv sync
```

This creates `.venv` and resolves the dependencies from `pyproject.toml`. If a lockfile has not yet been generated, uv creates `uv.lock`. To install only runtime dependencies, use `uv sync --no-dev`. No separate `pip install` or virtual environment activation is needed.

### 4. Start the application

```powershell
uv run python app.py
```

On the same Windows machine, open **<http://127.0.0.1:8765>**. You can also use `http://localhost:8765`.

### 5. Create the application password

![First-time setup screen asking for a new password and confirmation](assets/first-run-setup.png)

The first time, the dashboard asks you to **create a password** (14–256 characters, typed twice) and then signs you in. Only a salted hash is saved, in `auth.json`; no plaintext password is stored. An empty `config.json` is created if it is missing.

The password can be created only from the computer running the dashboard (`127.0.0.1` or `localhost`), never through a public tunnel address.

To set or reset the password from PowerShell instead, run `uv run python configure.py` and restart the dashboard.

Keep the process running. Press `Ctrl+C` in PowerShell to stop the dashboard; the original scheduled jobs continue under Windows. To start it automatically in the background instead, see [Run in the background](#run-in-the-background).

### Run in the background

To start the dashboard with Windows, without anyone signed in, right-click **`scripts\windows\install-service.bat`** and choose **Run as administrator**. It runs once and:

1. installs the Python dependencies with `uv sync`
2. asks for the Windows account the dashboard runs as (default: you). Task Scheduler stores that account's password; the script never writes it to disk
3. registers a Task Scheduler task named **Task Scheduler Dashboard** that starts at boot, has no time limit, and restarts up to three times if it stops
4. starts it and checks that `http://127.0.0.1:8765` answers.

Output goes to `dashboard-service.log` in the project folder. To remove it, run **`scripts\windows\uninstall-service.bat`** as administrator; `config.json`, `auth.json` and `audit.sqlite3` are kept.

The dashboard can run and create tasks as that account, so prefer a dedicated, least-privilege account. It needs the **Log on as a batch job** right; administrators have it by default. If PowerShell blocks the script, see the execution policy notes under [Troubleshooting](#troubleshooting).

On Linux, run `sudo ./scripts/linux/install-service.sh` instead; see [Linux (systemd)](#linux-systemd).

Optional settings can go in a `.env` file next to `app.py` instead of the PowerShell session. It is read only when the dashboard starts, it is ignored by Git, and variables already set in PowerShell take precedence:

```ini
TASK_DASHBOARD_PUBLIC_HOST=example-random-words.trycloudflare.com
TASK_DASHBOARD_ALLOW_CREATE=1
```

Both are optional; see [Creating a new Windows task](#creating-a-new-windows-task) and the [Cloudflare Tunnel guide](#optional-temporary-public-url-with-cloudflare-tunnel).

### 6. Add your tasks

1. Select **Manage tasks**, then **+ Add task**.
2. Select **Browse Windows tasks**, search for your job and choose **Select**. The task path and name are filled in, and a label is suggested.
3. Optionally enter the job's log folder, and allow **Stop** or **Enable/Disable**.
4. Enter your password and select **Save task**.

The task appears on the dashboard immediately, with no restart. To configure tasks by editing a file instead, see [Configuration](#configuration).

## Configuration

The simplest way to configure tasks is **Manage tasks** in the dashboard (see [Managing tasks](#managing-tasks)). The dashboard stores them in `config.json`, which you can also edit by hand, for example to prepare an installation in advance.

The complete example below contains three tasks. The first two have execution logs; the third has no configured logs.

```json
{
  "tasks": [
    {
      "id": "daily-report",
      "label": "Daily Report",
      "path": "\\",
      "name": "DailyReport",
      "allow_stop": false,
      "allow_schedule_changes": false,
      "log_path": "C:\\Automation\\DailyReport\\logs"
    },
    {
      "id": "data-sync",
      "label": "Data Synchronization",
      "path": "\\Automation\\",
      "name": "DataSync",
      "allow_stop": false,
      "allow_schedule_changes": false,
      "log_path": "D:\\Automation\\DataSync\\logs"
    },
    {
      "id": "backup",
      "label": "Database Backup",
      "path": "\\",
      "name": "DatabaseBackup",
      "allow_stop": false,
      "allow_schedule_changes": false,
      "log_path": ""
    }
  ]
}
```

### Configuration reference

| Key | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | string | Yes | Unique application ID, 1–48 characters; letters, digits, hyphens and underscores. |
| `label` | string | Yes | Friendly dashboard name. |
| `path` | string | Yes | Exact Task Scheduler folder, with leading and trailing backslashes. Root is `"\\"` in JSON. |
| `name` | string | Yes | Exact Windows task name, not a script filename. |
| `allow_stop` | boolean | No | Defaults to `false`. Shows Stop when set to `true`; may interrupt running work. |
| `allow_schedule_changes` | boolean | No | Defaults to `false`. Enables Enable/Disable controls only; does not edit triggers, timing or arguments. |
| `log_path` | string or null | No | Absolute local filesystem folder containing `.log` files. Empty, omitted or `null` disables log viewing. |

Configure up to 50 tasks; an empty list is valid. Duplicate IDs and duplicate task path/name combinations are rejected. Wildcards in task names and scheduler paths are not allowed. The dashboard shows only configured tasks. The full list of Windows tasks is shown only in the **Browse Windows tasks** picker, to a signed-in operator.

### Task Scheduler path versus log path

`path` is the folder **inside Windows Task Scheduler**, whereas `log_path` is the **filesystem folder** where your existing job writes logs. JSON requires escaped backslashes. For example, the Windows folder `C:\Automation\DailyReport\logs` is written as `"C:\\Automation\\DailyReport\\logs"` in the configuration.

`log_path` is optional for each task independently:

| Value | Behavior |
| --- | --- |
| `"C:\\Automation\\Logs"` | Logs button appears; files are read from the configured folder. |
| `""` | Logs button is hidden. |
| `null` | Logs button is hidden. |
| Key omitted | Logs button is hidden (unless a legacy `log_dir` is present). |

Earlier installations can still use `log_dir` as a compatibility alias when `log_path` is absent. Explicit `log_path` takes precedence, including an empty string or `null`. Prefer the new key for all new configurations. UNC paths and relative paths are not supported on Windows. A missing or inaccessible folder produces a message when Logs is opened; it does not prevent task monitoring.

Changes made in **Manage tasks** apply immediately. Each change re-reads `config.json` first, so edits made by hand are kept. Edits made only by hand take effect after an application restart. Validate JSON syntax with `uv run python -m json.tool config.json` if needed. Do not paste real task configuration into public issue reports.

## Using the dashboard

### Managing tasks

Select **Manage tasks** to see the configured tasks with their Windows path, log folder and permissions.

![Manage tasks panel with the configured task list and the Browse Windows tasks picker](assets/manage-tasks.png)

- **+ Add task** opens a form. **Browse Windows tasks** lists the tasks that the application's Windows account can see, with Microsoft's built-in tasks hidden by default. You can also type the full path, for example `\Automation\DataSync`.
- **Edit** changes the label, log folder, permissions or the Windows task. The task ID never changes, so the activity history stays linked.
- **Remove** takes the task off the dashboard after you confirm with your password. The task in Windows Task Scheduler is not changed or deleted.

Every save or removal requires the application password. On save, the dashboard checks the following:
- the task exists in Windows Task Scheduler
- the log folder, if entered, exists
- the task isn't already on the dashboard.

Changes are written to `config.json` and recorded in the activity panel.

### Creating a new Windows task

This is off by default, because it lets anyone with the password make Windows run a program. To turn it on, set the variable in the same PowerShell window before starting the app:

```powershell
$env:TASK_DASHBOARD_ALLOW_CREATE = '1'
uv run python app.py
```

![Create a new Windows task form with a weekly NightlyBackup schedule, filled in with sample data](assets/create-task.png)

**Manage tasks** then shows **+ Create new task**. Fill in:

| Field | Notes |
| --- | --- |
| Task name | Saved as `\TaskDashboard\<name>`. No `\ / : * ? " < > \| [ ]`. |
| Program | Full local path, for example `C:\Scripts\backup.bat`. |
| Arguments, Start in | Optional. |
| Schedule | **Once**, **Daily** or **Weekly** at a start time, **When I sign in**, or **At computer startup**. |
| Repeat every | Optional, 1 to 1439 minutes, for Once, Daily and Weekly. Once repeats indefinitely; Daily and Weekly repeat for the rest of each day they run. |

The task runs as the Windows account running the dashboard, only while that account is signed in (startup tasks use S4U and need an administrator). No password is stored. It uses the `IgnoreNew` policy, so **Run now** works right away. The dashboard refuses a name that already exists, then adds the new task to `config.json`. To change or delete the Windows task later, use Windows Task Scheduler; **Remove** only takes it off the dashboard.

### Task operations

Sign in and use **Run now** on an enabled, Ready task with `IgnoreNew` configured. Confirm the action. The request is submitted to Windows; this is not a guarantee that the task completed successfully. Refresh the status or inspect the original Windows task history. Stop and Enable/Disable appear only if the respective flags are enabled.

The dashboard shows last and next execution timestamps in the Windows machine's local time. A zero last-result code is displayed as reported success; nonzero codes can be failures or informational Windows result codes. Always interpret them in context.

### Log viewer

Select **Logs** next to any task with a nonempty `log_path`. Files are sorted by last modification time, newest first. Select a filename to read its contents. **Refresh files** rescans the folder, and **Reload log** reads the selected file again. The viewer supports regular `.log` files (case insensitive) immediately inside the configured folder; subdirectories, links and non-log files are excluded.

Small files are displayed completely. For large files, the latest 1 MiB is shown, with a truncation notice. UTF-8 and BOM-marked UTF-16 are supported; invalid bytes are replaced for display. Log files are never edited or deleted. If a running process locks a file, try reloading after it releases the file. Modification times are formatted in the browser's local timezone.

### Operator activity

The recent activity panel shows up to 100 SQLite audit records (UTC), including requested actions, acceptance or rejection, sign-in attempts and viewed log filenames. It is not a substitute for Windows event history, the application's own execution logs, or a tamper-resistant compliance audit. The database is not automatically pruned.

## API reference

These are local application endpoints, not a public API. Interactive Swagger/OpenAPI pages are disabled. Authentication uses the session cookie; state-changing requests additionally require the same-origin header and `X-CSRF-Token` returned by login/session endpoints, except login itself, which requires the origin but no existing session. Requests with an agent token (`Authorization: Bearer tsd_…`, from `127.0.0.1` or `localhost` only) need no cookie, origin or CSRF token, and are limited to the token's permissions; see [AI agents (MCP)](#ai-agents-mcp).

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/setup` | `{ "needed": true }` until a password exists. No sign-in required. |
| GET / POST | `/api/agent-tokens` | List tokens, or create one: `{ "password", "name", "operate", "create" }`. The token is returned only once. Browser session only. |
| DELETE | `/api/agent-tokens/{id}` | Revoke a token: `{ "password": "…" }`. Browser session only. |
| GET | `/api/agent` | For agent tokens (`Authorization: Bearer tsd_…`): the token's name and permissions. |
| POST | `/mcp` | MCP over Streamable HTTP for AI agents. Agent token only (`Authorization: Bearer tsd_…`), from this computer only; tools follow the token's permissions. |
| POST | `/api/setup` | First-run only, from `127.0.0.1`/`localhost`: `{ "password": "…", "confirm": "…" }`. Saves `auth.json` and signs you in; `409` once a password exists. |
| POST | `/api/login` | Sign in with JSON `{ "password": "…" }`. |
| GET | `/api/session` | Validate the session and retrieve its CSRF token. |
| POST | `/api/logout` | End the active session. |
| GET | `/api/tasks` | Configured tasks and scheduler status; includes `has_logs`, not log folder paths. |
| POST | `/api/tasks/{task_id}/run` | Request execution of an allowed task. |
| POST | `/api/tasks/{task_id}/stop` | Stop a running task if enabled. |
| POST | `/api/tasks/{task_id}/enable` | Enable a task if permitted. |
| POST | `/api/tasks/{task_id}/disable` | Disable a task if permitted and not running. |
| GET | `/api/tasks/{task_id}/logs` | List approved log files. |
| GET | `/api/tasks/{task_id}/logs/content?name=example.log` | Read one approved log file. |
| GET | `/api/audit` | Retrieve latest 100 audit entries. |
| GET | `/api/config/tasks` | Configured tasks including log folders, for **Manage tasks**. |
| GET | `/api/windows-tasks` | Tasks visible in Windows Task Scheduler (`path`, `name`, `state`), for the picker. |
| POST | `/api/windows-tasks` | Create a Windows task (needs `TASK_DASHBOARD_ALLOW_CREATE=1`): `{ "password": "…", "task": { "name", "label", "program", "arguments", "working_dir", "trigger", "start", "days", "repeat_minutes", "log_path", "allow_stop", "allow_schedule_changes" } }`. `trigger` is `once`, `daily`, `weekly`, `logon` or `startup`; `start` is local `YYYY-MM-DDTHH:MM`. |
| POST | `/api/config/tasks` | Add a task: `{ "password": "…", "task": { "label", "path", "name", "log_path", "allow_stop", "allow_schedule_changes" } }`. |
| PUT | `/api/config/tasks/{task_id}` | Replace a task's settings; same body as POST. |
| DELETE | `/api/config/tasks/{task_id}` | Remove a task from the dashboard: `{ "password": "…" }`. |

Common response codes:

- `401`: not authenticated.
- `403`: operation or request not permitted, or incorrect password on a configuration change.
- `404`: unknown task or unavailable log filename.
- `409`: task operation not confirmed, duplicate request, task already configured, or the 50-task limit.
- `422`: invalid input, task not found in Windows, or missing log folder.
- `429`: sign-in rate limited.
- `503`: backend or folder unavailable.

The application never accepts scripts or shell commands from the browser. Task names, paths and log folders are accepted only through the password-confirmed configuration endpoints, and they are validated before they are saved.

## Linux (systemd)

On Linux the dashboard manages **systemd user timers** of the account it runs as, using `systemctl --user`. It needs no root access while running.

![Dashboard on Linux showing five systemd timers that are ready, running or disabled, with last and next runs and actions](assets/linux-dashboard.png)

| Dashboard | systemd |
| --- | --- |
| Task | A timer unit, shown by name without `.timer` (for example `backup`) |
| Ready / Running / Disabled | Timer enabled / its service is active / timer disabled |
| Run now | `systemctl --user start` on the timer's service; ignored while it runs, like `IgnoreNew` |
| Stop, Enable, Disable | Stop the service, enable or disable the timer, when permitted |
| Last result | The service's last exit status |

**Run it at boot.** From the project folder, as the account the dashboard should use:

```bash
sudo ./scripts/linux/install-service.sh
```

The script installs dependencies with `uv sync`, turns on lingering for that account (`loginctl enable-linger`) so its timers run from boot without a login, writes `/etc/systemd/system/task-scheduler-dashboard.service` that runs the dashboard **as that account**, starts it and checks that `http://127.0.0.1:8765` answers. Logs: `journalctl -u task-scheduler-dashboard`. Remove it with `sudo ./scripts/linux/uninstall-service.sh`; your config, password, audit history and timers are kept. To run it without a service, use `uv run python app.py` as on Windows.

**Adding tasks.** Use **Browse timers** or type a timer name such as `backup`. Only the account's user timers are listed, not system timers.

**Creating tasks** (with `TASK_DASHBOARD_ALLOW_CREATE=1`) writes `taskdashboard-<name>.service` and `.timer` to `~/.config/systemd/user/` and enables the timer. Differences from Windows:

- The program and start-in folder are absolute Linux paths, for example `/home/you/scripts/backup.sh`.
- **When I sign in** is not offered. With lingering on, the user manager starts at boot, so use **At computer startup**.
- **Repeat every** works with **Once** only, and repeats until the timer is disabled.
- **Daily** and **Weekly** use only the time (and days) you pick: they start running right away, not from the start date. Use **Once** for a single future run.
- Missed calendar runs are caught up after downtime (`Persistent=true`).

## AI agents (MCP)

AI agents such as Claude Desktop, Claude Code and Cursor can use the dashboard through its **MCP server**: check task status, read logs and recent activity, and, if you allow it, run, stop, enable, disable or create tasks.

![AI agents panel with two agent tokens, the new token form, and a newly created example token with its MCP client configuration](assets/ai-agents.png)

**1. Create a token.** Sign in, select **AI agents**, enter a name, choose the permissions and enter your password. Copy the token straight away: it is shown once and stored only as a hash.

| Permission | Tools the agent gets |
| --- | --- |
| Always | `list_tasks`, `get_task`, `list_log_files`, `read_log`, `recent_activity`, `list_scheduler_tasks` |
| Run, stop, enable and disable tasks | `run_task`, `stop_task`, `enable_task`, `disable_task` |
| Create tasks (also needs `TASK_DASHBOARD_ALLOW_CREATE=1`) | `create_task` |

**2. Connect your MCP client.** The panel shows everything below with your token and this computer's paths filled in.

*Over HTTP (recommended).* While the dashboard runs, it serves MCP at `http://127.0.0.1:8765/mcp`, so there is nothing else to start. If the dashboard runs as a service, MCP is always available. For Claude Code:

```bash
claude mcp add --transport http task-scheduler-dashboard http://127.0.0.1:8765/mcp --header "Authorization: Bearer tsd_..."
```

For Cursor, VS Code and other clients that take a URL:

```json
{ "mcpServers": { "task-scheduler-dashboard": { "type": "http", "url": "http://127.0.0.1:8765/mcp", "headers": { "Authorization": "Bearer tsd_..." } } } }
```

*Over stdio (Claude Desktop).* The client starts the MCP server itself. **Settings → Developer → Edit Config**, paste, and restart Claude Desktop:

```json
{
  "mcpServers": {
    "task-scheduler-dashboard": {
      "command": "C:\\Users\\you\\.local\\bin\\uv.exe",
      "args": ["--directory", "C:\\Tools\\task-scheduler-dashboard", "run", "python", "-m", "task_dashboard.mcp_server"],
      "env": { "TASK_DASHBOARD_TOKEN": "tsd_..." }
    }
  }
}
```

**3. Keep the dashboard running.** Both ways go through the dashboard at `http://127.0.0.1:8765` (for stdio, set `TASK_DASHBOARD_URL` to change it; only `127.0.0.1` and `localhost` are accepted). The `/mcp` endpoint accepts only agent tokens, and only from this computer. All the usual checks still apply: task permissions, the 15-second run cooldown, validation, and the create switch.

**Safety.**

![Recent operator activity showing an AI agent named Claude Desktop viewing a log, running a task and creating a task, each entry marked with the agent's name](assets/agent-activity.png)


- An agent sees only the tools its token allows, and the dashboard enforces the same limits on every request.
- Agents can't change the dashboard's task list, manage tokens or see your password.
- Tokens work only on this computer, never through a Cloudflare tunnel.
- Every agent action appears in **Recent operator activity** with the agent's name.
- Revoke a token in **AI agents** to cut an agent off immediately.
- Log files and task names can contain text written by anyone. A malicious log line could try to talk an agent into running or creating something, so give a token only the permissions it needs and keep **Create tasks** off unless you need it.

**Troubleshooting.** HTTP `401`: the token is missing, wrong or revoked; create a new one. HTTP `403`: you are not connecting from this computer. Connection refused: start the dashboard first. stdio "uv not found": MCP clients start servers with a short `PATH`, so use the full path to `uv` as the panel does.

## Security and operational behavior

- **Scope:** local-only by default (see the opt-in [Cloudflare Tunnel guide](#optional-temporary-public-url-with-cloudflare-tunnel)), one operator session at a time, no TLS on loopback, no enterprise SSO/RBAC. Existing authorization and network controls remain in effect.
- **Permissions:** use only authorized tasks and folders. Protect the installation directory, configuration, auth hash, audit database, scripts, task definitions and log directories (including parent folders) with Windows ACLs. No untrusted identities should be able to modify these locations. File checks are defense in depth, not a sandbox against a hostile local writer.
- **Authentication:** salted PBKDF2-HMAC-SHA256 (600,000 iterations); random session and CSRF tokens; HTTP-only, SameSite Strict cookie; one-hour session lifetime. Five failed attempts within five minutes block additional login attempts until the window passes. In-memory limits and sessions reset when the process restarts.
- **Task management:** anyone who signs in **and** re-enters the password can add any task the application's Windows account can see (and then run it), and can point a log folder at any local folder to read its `.log` files. Treat the password accordingly, especially when using the Cloudflare tunnel. Every change and every task-list lookup is recorded in the activity panel. With `TASK_DASHBOARD_ALLOW_CREATE=1` the same person can also create a task that runs any program as the dashboard's Windows account; leave it off unless you need it, and never combine it with a public tunnel casually.
- **Task execution:** runs under the task's existing configured account and settings. A 15-second application cooldown and Windows' existing `IgnoreNew` policy help avoid duplicate requests. This is not a distributed lock or a guarantee that a business operation is idempotent.
- **Logs:** authenticated, read-only, exact filename filtering, no recursive traversal or arbitrary filesystem path requests. Log contents may contain secrets or personal data; configure only appropriate folders and protect audit records and terminal output.
- **Diagnostics:** errors returned to the browser are intentionally limited. PowerShell failure details may appear in the local application terminal for authorized debugging. Do not publish raw diagnostic output without redacting sensitive information.
- **Backup:** back up `config.json`, `auth.json` and `audit.sqlite3` securely when the app is stopped. Reset the password using setup and restart. Never commit these files or actual logs.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `uv` not recognized | Install uv using its official instructions; reopen PowerShell and run `uv --version`. |
| Python dependency installation fails | Check Python availability and approved package/index connectivity. Run `uv sync` again after resolving the dependency error. |
| Browser cannot open dashboard | Verify the process is running and use `http://127.0.0.1:8765` on the same machine. Check terminal for port conflicts. |
| Task unavailable | Check exact `name`, `path`, Task Scheduler service and process permissions. |
| "Task not found in Windows Task Scheduler" when saving | Use **Browse Windows tasks** to pick the exact task, or check that the application's Windows account can read it. |
| "config.json is invalid" when saving | The file was edited by hand and is no longer valid JSON. Fix it (`uv run python -m json.tool config.json` shows the error), then save again. |
| Run button disabled | Task must be Ready, enabled, and use existing `IgnoreNew` multiple-instance policy. Do not change production scheduling settings solely to satisfy the dashboard. |
| Windows rejected the request | Review local terminal diagnostic details, PowerShell policy and task permissions. |
| Logs button missing | Check `log_path` and restart; blank/null/omitted means disabled. |
| Log folder unavailable | Check folder exists, is a local drive path and is readable by the application's Windows account. |
| Log file not visible | Only regular `.log` files immediately inside the folder are shown. Refresh files. |
| Password forgotten | Stop the app, run `uv run python configure.py`, approve password reset, then restart. |

Useful read-only Windows diagnostics:

```powershell
Get-Service -Name Schedule
Get-ExecutionPolicy -List
Get-Item .\task_dashboard\scheduler\windows.ps1 -Stream *
Get-ScheduledTask | Select-Object TaskPath, TaskName, State,
    @{Name='Enabled';Expression={$_.Settings.Enabled}},
    @{Name='MultipleInstances';Expression={$_.Settings.MultipleInstances}}
```

Downloaded PowerShell files may carry a `Zone.Identifier` marker. If script execution is blocked, inspect the script and follow the organization's signing or approval procedure. Do not globally disable execution policy or circumvent security controls.

To test the scheduler bridge **without executing tasks**, run the following from the project directory:

```powershell
$config = Get-Content .\config.json -Raw | ConvertFrom-Json
$env:TASK_DASHBOARD_REQUEST = @{
    operation = 'list'
    tasks = $config.tasks
} | ConvertTo-Json -Depth 10 -Compress
try { .\task_dashboard\scheduler\windows.ps1 } finally { Remove-Item Env:TASK_DASHBOARD_REQUEST }
```

A JSON list of scheduler statuses is expected. Verify task execution separately using a non-critical authorized task and Windows Task Scheduler history.

## Testing and development

```powershell
uv sync
uv run python -m unittest discover -v -s tests
```

The test suite uses a simulated scheduler, temporary log folders and a temporary SQLite database. It covers login, CSRF, task management (add, edit, remove, password confirmation, validation), task allowlists, duplicate-request handling, loopback host restrictions, log authentication and sorting, blocked filesystem paths, UTF-16/large logs, missing folders and optional/legacy log configuration. Tests do not execute real scheduled tasks. The included GitHub Actions workflow runs the simulated suite on Windows; local testing can also run on other platforms. Validate actual PowerShell behavior and permissions on your authorized Windows machine before production use.

## Upgrade from an earlier version

Check the [release notes](https://github.com/msohaibali/task-scheduler-dashboard/releases) for the versions you are skipping; each lists its own upgrade notes.

1. Stop the old application. Back up `config.json`, `auth.json`, `audit.sqlite3` and the installation directory.
2. Extract this release to a clean project folder. Copy only the three existing local data files into it. Do not copy the old `.venv` or old application code.
3. Replace `log_dir` with `log_path` in your existing configuration (optional; the old key remains supported). Review task permission flags and exact paths.
4. Run `uv sync` then `uv run python app.py`. The password hash format and audit schema are unchanged. Sign in again because sessions are not carried across versions.
5. Refresh the browser and verify task statuses and log files before triggering a real task. If rollback is needed, stop the new version and use the backed-up old installation.

## Project structure

```text
task-scheduler-dashboard/
├── .github/
│   ├── ISSUE_TEMPLATE/          # Bug report and feature request forms
│   ├── pull_request_template.md # Pull request checklist
│   └── workflows/tests.yml      # Windows CI for simulated tests
├── assets/                      # README screenshots (sample data)
├── scripts/
│   ├── windows/                 # install-service.bat / uninstall-service.bat (startup task)
│   └── linux/                   # install-service.sh / uninstall-service.sh (systemd service)
├── task_dashboard/              # Application package
│   ├── main.py                  # Startup: settings, checks, uvicorn
│   ├── web.py                   # FastAPI app: auth, task operations, config API
│   ├── models.py                # Request bodies
│   ├── tasks.py                 # Task config validation, storage and IDs
│   ├── logs.py                  # Safe log listing and reading
│   ├── agents.py                # Agent tokens for AI agents
│   ├── mcp_server.py            # MCP server (python -m task_dashboard.mcp_server)
│   ├── settings.py              # Shared constants and paths
│   ├── scheduler/
│   │   ├── windows.py           # Windows Task Scheduler backend
│   │   ├── systemd.py           # Linux systemd user-timer backend
│   │   └── windows.ps1          # Exact-task PowerShell bridge
│   └── static/
│       ├── index.html           # Dashboard markup
│       ├── style.css            # Responsive styling
│       └── app.js               # Dashboard and log viewer behavior
├── tests/
│   ├── test_app.py              # Simulated backend tests
│   ├── test_systemd.py          # systemd backend tests with a fake systemctl
│   └── test_mcp.py              # Agent tokens and MCP tools through a real MCP client
├── .gitattributes               # Line endings for .bat and .sh scripts
├── .gitignore                   # Excludes local secrets and runtime files
├── .python-version              # Default Python version
├── app.py                       # Start command (`uv run python app.py`)
├── configure.py                 # Set or reset the password from the command line
├── config.example.json          # Generic sample configuration
├── pyproject.toml               # uv dependency metadata
├── uv.lock                      # Pinned dependency versions
├── CODE_OF_CONDUCT.md           # Contributor Covenant 2.1
├── CONTRIBUTING.md              # How to set up, test and submit changes
├── LICENSE                      # MIT license
├── SECURITY.md                  # Vulnerability reporting policy
└── README.md                    # This guide
```

Generated locally: `.venv/`, `config.json`, `auth.json`, and `audit.sqlite3`. Keep this local state private; it is excluded by `.gitignore`.

## Publishing and contributing

The project uses generic examples and includes no real organization or task data. Before publishing, confirm you own or are authorized to publish the code and review the selected license. Create a public GitHub repository, inspect all staged files and include the generated `uv.lock` if available. Never commit live configuration, password hashes, databases, real logs, or client details. If any sensitive material was previously committed, simply adding `.gitignore` does not remove it from Git history.

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for the development setup and pull request steps, and use the issue templates for bug reports and feature requests. Keep local-only and task allowlist restrictions intact. For suspected security issues, follow [SECURITY.md](SECURITY.md) instead of posting sensitive reproduction data publicly.

Official references: [uv documentation](https://docs.astral.sh/uv/), [FastAPI](https://fastapi.tiangolo.com/), [Microsoft ScheduledTasks module](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/).

## Optional: Temporary public URL with Cloudflare Tunnel

> **Optional and for short-lived use only.** Use this to demonstrate the dashboard, or for brief remote access, from a machine you are authorized to administer. Confirm that your organization's network and security policy allows it before you start. For permanent remote access, use an approved design, for example a named Cloudflare Tunnel protected by Cloudflare Access.

A [Cloudflare Quick Tunnel](https://try.cloudflare.com) opens an outbound connection from this machine. Cloudflare then serves the dashboard on a random `https://<random-words>.trycloudflare.com` address. You do not need a Cloudflare account or domain, and you do not need to open any inbound firewall ports. The app keeps listening on `127.0.0.1:8765`. It accepts the tunnel hostname only when you set `TASK_DASHBOARD_PUBLIC_HOST` explicitly.

### 1. Install cloudflared

On Windows, install it with winget:

```powershell
winget install --id Cloudflare.cloudflared
```

Close and reopen PowerShell, then check the installation:

```powershell
cloudflared --version
```

If winget is unavailable, download `cloudflared-windows-amd64.exe` from the [official cloudflared releases](https://github.com/cloudflare/cloudflared/releases). Rename it to `cloudflared.exe` and put it in a folder that is in your `PATH`. On macOS, install it with `brew install cloudflared`.

### 2. Start the tunnel

In a **first** PowerShell window, run:

```powershell
cloudflared tunnel --url http://127.0.0.1:8765
```

After a few seconds, the output shows a public address similar to:

```text
Your quick Tunnel has been created! Visit it at (it may take some time to be reachable):
https://example-random-words.trycloudflare.com
```

Keep this window open. Each time the tunnel starts, it gets a new address.

### 3. Start the dashboard with the tunnel hostname

In a **second** PowerShell window, go to the project folder. Set the hostname from step 2 **without** `https://` or a trailing slash, then start the app:

```powershell
cd C:\Tools\task-scheduler-dashboard
$env:TASK_DASHBOARD_PUBLIC_HOST = 'example-random-words.trycloudflare.com'
uv run python app.py
```

The variable applies only to this PowerShell window. If you open a new window, the dashboard returns to local-only access.

### 4. Open the public URL

Open `https://example-random-words.trycloudflare.com` in any browser and sign in with the application password. Local access through `http://127.0.0.1:8765` keeps working at the same time.

### 5. Stop public access

1. Press `Ctrl+C` in the tunnel window. The public URL stops working immediately.
2. Press `Ctrl+C` in the dashboard window, then clear the variable:

   ```powershell
   Remove-Item Env:TASK_DASHBOARD_PUBLIC_HOST
   ```

3. Restart the dashboard normally with `uv run python app.py`. It is then local-only again.

### Security considerations

- Anyone who has the URL can reach the sign-in page. The random address is not a security control. The application password, the rate limit on sign-in attempts and CSRF protection still apply. Use a strong, unique password.
- Traffic between the browser and Cloudflare uses HTTPS. Cloudflare can see the requests, so do not use this method for data that must not pass through a third party.
- Quick Tunnels are intended for testing. They have no uptime guarantee and limit how many requests they handle at once. Do not use them for production or unattended access.
- Run the tunnel only while you need it. Check the dashboard's recent activity panel for unexpected sign-in attempts.

### Tunnel troubleshooting

| Symptom | What to check |
| --- | --- |
| `{"detail":"Local access only"}` | `TASK_DASHBOARD_PUBLIC_HOST` is missing or does not match the current tunnel hostname. Set it and restart the app. |
| Sign-in fails with `Invalid request origin` | Open the exact `https://` tunnel URL, not a copy that was modified or redirected. |
| App exits with a `TASK_DASHBOARD_PUBLIC_HOST` error | Use only the bare hostname, for example `example.trycloudflare.com`, without a scheme, port or slash. |
| Cloudflare error page (502 or 1033) | The dashboard is not running, or the tunnel has stopped. Start both, as described above. |
| Quick Tunnel does not start | A `config.yml` file in `%USERPROFILE%\.cloudflared\` blocks Quick Tunnels. Rename it temporarily, then try again. |

## License

MIT. Copyright (c) 2026 [Sohaib Ali](https://www.linkedin.com/in/msohaibali). See [LICENSE](LICENSE).
