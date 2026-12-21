# Contributing

Thanks for helping improve Task Scheduler Dashboard. Bug reports, fixes, documentation improvements and small, focused features are all welcome.

## Before you start

- **Security issues:** do not open a public issue. Follow [SECURITY.md](SECURITY.md).
- **Questions and early ideas:** ask in [GitHub Discussions](https://github.com/msohaibali/task-scheduler-dashboard/discussions).
- **Bugs and ideas:** search the [existing issues](https://github.com/msohaibali/task-scheduler-dashboard/issues) first, then open one with the matching template.
- **Larger changes:** open an issue to discuss the approach before writing code, so your time isn't wasted on a direction that won't be merged.

Never include real task names, server names, file paths, passwords, `config.json`, `auth.json`, `audit.sqlite3` or log contents in issues, pull requests or screenshots. Replace them with sample values.

## Development setup

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11 or newer.

```bash
git clone https://github.com/msohaibali/task-scheduler-dashboard.git
cd task-scheduler-dashboard
uv sync
uv run python -m unittest discover -v -s tests
```

The tests use a simulated scheduler, so they run on Windows, macOS and Linux. The app itself (`uv run python app.py`) runs on Windows, where it calls Task Scheduler through `task_dashboard/scheduler/windows.ps1`, and on Linux with systemd, through `task_dashboard/scheduler/systemd.py`. Application code lives in the `task_dashboard/` package; `app.py` only starts it.

## Making a change

1. Create a branch from `main`.
2. Write a test that fails without your change, then make it pass. Tests live in `tests/test_app.py`.
3. Keep the change focused: one fix or feature per pull request, following the style of the surrounding code.
4. Run the full test suite and make sure it passes.
5. If behaviour changes, update `README.md` in the same pull request.
6. Open a pull request against `main`. Describe what changed, why, and how you tested it. CI runs the tests on Windows and must pass.

If you change the UI, include a screenshot that uses sample data.

## Ground rules for the code

These protect the people who run the dashboard. Pull requests that weaken them won't be merged:

- The app listens on `127.0.0.1` only. Remote access stays opt-in (see the Cloudflare Tunnel section of the README).
- The browser never sends scripts or shell commands. Task names, paths and log folders are accepted only through the password-confirmed **Manage tasks** endpoints, and they are validated on the server.
- Every state-changing request requires a signed-in session, a CSRF token and a same-origin request. Every configuration change also requires the password.
- No new runtime dependencies or frontend build step unless there is a clear need. Discuss them in an issue first.
- Windows tasks are never created, changed or deleted by the app beyond Run, Stop, Enable and Disable.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
