# Task Scheduler Dashboard

[![Tests](https://github.com/msohaibali/task-scheduler-dashboard/actions/workflows/tests.yml/badge.svg)](https://github.com/msohaibali/task-scheduler-dashboard/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/msohaibali/task-scheduler-dashboard)](https://github.com/msohaibali/task-scheduler-dashboard/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Fmsohaibali%2Ftask-scheduler-dashboard%2Fmain%2Fpyproject.toml)](pyproject.toml)
[![License](https://img.shields.io/github/license/msohaibali/task-scheduler-dashboard)](LICENSE)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
![Platform](https://img.shields.io/badge/platform-windows-0078D6?logo=windows)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-msohaibali-0A66C2?logo=linkedin)](https://www.linkedin.com/in/msohaibali)

A lightweight, self-hosted web dashboard for monitoring and managing selected **Windows Task Scheduler** jobs and reading their execution logs.

**Created by Sohaib**

The project is designed for automation engineers, RPA developers and system administrators who need a focused interface for existing scheduled tasks. It is not a replacement for Windows Task Scheduler and does not require Azure, a database server, Node.js or a frontend build step.

> **Deployment boundary:** the application intentionally listens on loopback (`127.0.0.1:8765`) only. It does not establish remote connectivity, bypass VPN requirements, open firewall ports or install a remote-access agent. Use only on machines and tasks you are authorized to administer. Off-machine access requires a separately approved access design. Do not expose this local HTTP application directly to a network. For short-lived demonstrations, see the opt-in [Cloudflare Tunnel guide](#optional-temporary-public-url-with-cloudflare-tunnel).

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Requirements](#requirements)
- [Quick start with uv](#quick-start-with-uv)
- [Configuration](#configuration)
- [Using the dashboard](#using-the-dashboard)
- [API reference](#api-reference)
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
| Manual execution | Trigger the existing task without changing its schedule. |
| Status monitoring | View state, last run, last reported result and next scheduled run; refresh every 15 seconds. |
| Optional task controls | Stop, enable or disable individual tasks when explicitly permitted in configuration. |
| Execution logs | Browse and read `.log` files from each task's optional `log_path`. |
| Duplicate protection | Require the task's existing `IgnoreNew` policy, plus a short request cooldown. |
| Authentication | Single-operator password login, session expiry, CSRF protection and login rate limiting. |
| Audit activity | Store application requests and log access in local SQLite; show the latest 100 records. |
| Lightweight frontend | Responsive HTML, CSS and JavaScript; no JavaScript build or external CDN. |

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

- A Windows machine with Windows PowerShell 5.1 and the `ScheduledTasks` module (for example, a supported Windows Server or Windows desktop edition).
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

### 4. Create the application password

```powershell
uv run python configure.py
```

Setup copies `config.example.json` to `config.json` if missing and prompts for an application password (14–256 characters). A salted password hash is saved in `auth.json`; no plaintext password is stored. Running setup again preserves your existing configuration and asks before resetting the password.

### 5. Configure your tasks

```powershell
Get-ScheduledTask | Select-Object TaskPath, TaskName, State
notepad config.json
```

Replace the sample entries with your actual task names and paths. See [Configuration](#configuration) for the complete format.

### 6. Start the application

```powershell
uv run python app.py
```

On the same Windows machine, open **<http://127.0.0.1:8765>** and sign in. You can also use `http://localhost:8765`.

Keep the process running. Press `Ctrl+C` in PowerShell to stop the dashboard; the original scheduled jobs continue under Windows. The app does not install a Windows service or automatically start at boot. If a persistent process is needed, use your organization's approved service-management process and a dedicated identity.

## Configuration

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

Configure between 1 and 50 tasks. Duplicate IDs and duplicate task path/name combinations are rejected. Wildcards in task names and scheduler paths are not allowed. The application does not automatically enumerate every task to expose it in the dashboard.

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

Changes to `config.json` require an application restart. Validate JSON syntax with `uv run python -m json.tool config.json` if needed. Do not paste real task configuration into public issue reports.

## Using the dashboard

### Task operations

Sign in and use **Run now** on an enabled, Ready task with `IgnoreNew` configured. Confirm the action. The request is submitted to Windows; this is not a guarantee that the task completed successfully. Refresh the status or inspect the original Windows task history. Stop and Enable/Disable appear only if the respective flags are enabled.

The dashboard shows last and next execution timestamps in the Windows machine's local time. A zero last-result code is displayed as reported success; nonzero codes can be failures or informational Windows result codes. Always interpret them in context.

### Log viewer

Select **Logs** next to any task with a nonempty `log_path`. Files are sorted by last modification time, newest first. Select a filename to read its contents. **Refresh files** rescans the folder, and **Reload log** reads the selected file again. The viewer supports regular `.log` files (case insensitive) immediately inside the configured folder; subdirectories, links and non-log files are excluded.

Small files are displayed completely. For large files, the latest 1 MiB is shown, with a truncation notice. UTF-8 and BOM-marked UTF-16 are supported; invalid bytes are replaced for display. Log files are never edited or deleted. If a running process locks a file, try reloading after it releases the file. Modification times are formatted in the browser's local timezone.

### Operator activity

The recent activity panel shows up to 100 SQLite audit records (UTC), including requested actions, acceptance or rejection, sign-in attempts and viewed log filenames. It is not a substitute for Windows event history, the application's own execution logs, or a tamper-resistant compliance audit. The database is not automatically pruned.

## API reference

These are local application endpoints, not a public API. Interactive Swagger/OpenAPI pages are disabled. Authentication uses the session cookie; state-changing requests additionally require the same-origin header and `X-CSRF-Token` returned by login/session endpoints, except login itself, which requires the origin but no existing session.

| Method | Endpoint | Purpose |
| --- | --- | --- |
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

Common response codes: `401` not authenticated, `403` operation or request not permitted, `404` unknown task or unavailable log filename, `409` task operation not confirmed or duplicate request, `429` login rate limited, `503` backend or folder unavailable. The application deliberately does not accept arbitrary scripts, shell commands, task names or filesystem paths from the browser.

## Security and operational behavior

- **Scope:** local-only by default (see the opt-in [Cloudflare Tunnel guide](#optional-temporary-public-url-with-cloudflare-tunnel)), one operator session at a time, no TLS on loopback, no enterprise SSO/RBAC. Existing authorization and network controls remain in effect.
- **Permissions:** use only authorized tasks and folders. Protect the installation directory, configuration, auth hash, audit database, scripts, task definitions and log directories (including parent folders) with Windows ACLs. No untrusted identities should be able to modify these locations. File checks are defense in depth, not a sandbox against a hostile local writer.
- **Authentication:** salted PBKDF2-HMAC-SHA256 (600,000 iterations); random session and CSRF tokens; HTTP-only, SameSite Strict cookie; one-hour session lifetime. Five failed attempts within five minutes block additional login attempts until the window passes. In-memory limits and sessions reset when the process restarts.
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
Get-Item .\scheduler.ps1 -Stream *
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
try { .\scheduler.ps1 } finally { Remove-Item Env:TASK_DASHBOARD_REQUEST }
```

A JSON list of scheduler statuses is expected. Verify task execution separately using a non-critical authorized task and Windows Task Scheduler history.

## Testing and development

```powershell
uv sync
uv run python -m unittest discover -v -s tests
```

The test suite uses a simulated scheduler, temporary log folders and a temporary SQLite database. It covers login, CSRF, task allowlists, duplicate-request handling, loopback host restrictions, log authentication and sorting, blocked filesystem paths, UTF-16/large logs, missing folders and optional/legacy log configuration. Tests do not execute real scheduled tasks. The included GitHub Actions workflow runs the simulated suite on Windows; local testing can also run on other platforms. Validate actual PowerShell behavior and permissions on your authorized Windows machine before production use.

## Upgrade from an earlier version

1. Stop the old application. Back up `config.json`, `auth.json`, `audit.sqlite3` and the installation directory.
2. Extract this release to a clean project folder. Copy only the three existing local data files into it. Do not copy the old `.venv` or old application code.
3. Replace `log_dir` with `log_path` in your existing configuration (optional; the old key remains supported). Review task permission flags and exact paths.
4. Run `uv sync` then `uv run python app.py`. The password hash format and audit schema are unchanged. Sign in again because sessions are not carried across versions.
5. Refresh the browser and verify task statuses and log files before triggering a real task. If rollback is needed, stop the new version and use the backed-up old installation.

## Project structure

```text
task-scheduler-dashboard/
├── .github/workflows/tests.yml  # Windows CI for simulated tests
├── static/
│   ├── index.html               # Dashboard markup
│   ├── style.css                # Responsive styling
│   └── app.js                   # Dashboard and log viewer behavior
├── tests/
│   └── test_app.py              # Simulated backend tests
├── .gitignore                   # Excludes local secrets and runtime files
├── .python-version              # Default Python version
├── app.py                       # FastAPI server, auth, logs and audit
├── configure.py                 # Initial password and config setup
├── scheduler.ps1                # Exact-task PowerShell bridge
├── config.example.json          # Generic sample configuration
├── pyproject.toml               # uv dependency metadata
├── uv.lock                      # Pinned dependency versions
├── LICENSE                      # MIT license
├── SECURITY.md                  # Vulnerability reporting policy
└── README.md                    # This guide
```

Generated locally: `.venv/`, `config.json`, `auth.json`, and `audit.sqlite3`. Keep this local state private; it is excluded by `.gitignore`.

## Publishing and contributing

The project uses generic examples and includes no real organization or task data. Before publishing, confirm you own or are authorized to publish the code and review the selected license. Create a public GitHub repository, inspect all staged files and include the generated `uv.lock` if available. Never commit live configuration, password hashes, databases, real logs, or client details. If any sensitive material was previously committed, simply adding `.gitignore` does not remove it from Git history.

Contributions are welcome: open an issue with a minimal, sanitized reproduction, or submit a pull request with tests. Keep local-only and task allowlist restrictions intact. For suspected security issues, follow [SECURITY.md](SECURITY.md) instead of posting sensitive reproduction data publicly.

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
